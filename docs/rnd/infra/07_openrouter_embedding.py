"""Experiment 7: OpenRouter free embeddings in place of Gemini, measuring clause lookup against BM25 and Gemini.

Questions to answer: can the two `nvidia/nemotron-3.5-embed-*:free` models be called; do they work when the provider is forbidden
from storing data (`data_collection: deny`); how many dimensions; how often Vietnamese lookup finds the right clause (top 3, top 5,
scored like the BM25 lookup in clause_retrieval_eval.py); how many free requests are left today (at most 50 if fewer than 10 credits were ever bought).
Uses a cache so reruns cost no extra requests. Only sends fake clauses and fake claim descriptions.
Run: python 07_openrouter_embedding.py   (needs OPENROUTER_API_KEY; add -v for detailed errors)
"""
import hashlib
import json
import math
import sys
import time
from pathlib import Path

import httpx

from clause_retrieval_eval import Bm25Index, load_search_data, mean_recall, split_cell
from env_vars import require_env
from report import Report
from sample_texts import load_samples

BASE_URL = "https://openrouter.ai/api/v1"
FREE_MODELS = ["nvidia/nemotron-3.5-embed-1b:free", "nvidia/nemotron-3.5-embed-8b:free"]
BATCH_SIZE = 25
MIN_REQUESTS_LEFT = 20  # stop below this, to avoid using up the day's requests
CACHE_PATH = Path(__file__).parent / "openrouter_embedding_cache.json"  # hashes and vectors only, delete the file to embed again
SECONDS_BETWEEN_REQUESTS = 3.5  # limit is 20 requests per minute
CALLS = {"count": 0}
DENY_REJECTED = {}  # model id -> True when OpenRouter rejected data_collection=deny; saved in the cache so cached reruns stay truthful


def headers():
    """Build the headers for calling OpenRouter.

    Returns:
        dict: Authorization Bearer taken from OPENROUTER_API_KEY.
    Raises:
        SystemExit: if the environment variable is missing.
    """
    return {"Authorization": f"Bearer {require_env('OPENROUTER_API_KEY')}"}


def free_requests_left():
    """Ask OpenRouter how many free requests are left today.

    Returns:
        dict: used, limit, remaining of free_model_daily_requests (per the OpenRouter Limits page).
    Raises:
        httpx.HTTPError: if the call fails.
    """
    response = httpx.get(f"{BASE_URL}/key", headers=headers(), timeout=30)
    response.raise_for_status()
    return response.json()["data"].get("free_model_daily_requests") or {}


def cache_key(model, kind, text):
    """Cache key of one string.

    Args:
        model: model id (str).
        kind: "document" or "query" (str).
        text: the string to embed (str).
    Returns:
        str: sha256 hash; changing any of the three changes the key.
    """
    return hashlib.sha256(f"{model}\n{kind}\n{text}".encode("utf-8")).hexdigest()


def request_embeddings(model, texts, kind, deny_data_collection):
    """Call OpenRouter /embeddings for one batch of strings.

    Args:
        model: embedding model id (str).
        texts: the strings (list[str], non-empty).
        kind: "document" or "query", sent as input_type (str).
        deny_data_collection: if True, add provider.data_collection = "deny" (bool).
    Returns:
        tuple[list[list[float]], int]: the vectors in input order, total tokens used.
    Raises:
        RuntimeError: if the API returns an error (with code and body) or the vector count does not match.
    """
    body = {"model": model, "input": texts, "encoding_format": "float", "input_type": kind}
    if deny_data_collection:
        body["provider"] = {"data_collection": "deny"}
    for attempt in range(1, 4):
        time.sleep(SECONDS_BETWEEN_REQUESTS)
        CALLS["count"] += 1
        response = httpx.post(f"{BASE_URL}/embeddings", headers=headers(), json=body, timeout=120)
        if response.status_code == 429 and attempt < 3:
            time.sleep(20 * attempt)
            continue
        break
    if response.status_code != 200:
        raise RuntimeError(f"HTTP {response.status_code}: {response.text[:200]}")
    data = sorted(response.json()["data"], key=lambda d: d["index"])
    if len(data) != len(texts):
        raise RuntimeError(f"sent {len(texts)} strings but received {len(data)} vectors")
    return [d["embedding"] for d in data], response.json().get("usage", {}).get("total_tokens", 0)


def embed_with_cache(model, texts, kind, deny_data_collection, cache):
    """Get vectors for the strings: read the cache first and call the API only for strings not cached.

    Args:
        model: model id (str).
        texts: the strings to embed (list[str]).
        kind: "document" or "query" (str).
        deny_data_collection: see request_embeddings (bool).
        cache: key -> vector, updated in place (dict).
    Returns:
        list[list[float]]: one vector per string, same order.
    Raises:
        RuntimeError: see request_embeddings. Vectors already fetched stay in the cache.
    """
    missing = list(dict.fromkeys(t for t in texts if cache_key(model, kind, t) not in cache))
    for start in range(0, len(missing), BATCH_SIZE):
        batch = missing[start:start + BATCH_SIZE]
        vectors, _ = request_embeddings(model, batch, kind, deny_data_collection)
        for text, vector in zip(batch, vectors):
            cache[cache_key(model, kind, text)] = [round(x, 6) for x in vector]
        save_cache(cache)
    return [cache[cache_key(model, kind, t)] for t in texts]


def save_cache(cache):
    """Write the vector cache and the record of rejected data_collection=deny to disk.

    Args:
        cache: key -> vector (dict).
    Returns:
        None.
    """
    CACHE_PATH.write_text(json.dumps({"vectors": cache, "deny_rejected": DENY_REJECTED}), encoding="utf-8")


def cosine(a, b):
    """Cosine similarity of two vectors (they need not be normalized).

    Args:
        a, b: two vectors of the same length (list[float]).
    Returns:
        float: from -1 to 1.
    """
    return sum(x * y for x, y in zip(a, b)) / ((math.sqrt(sum(x * x for x in a)) * math.sqrt(sum(y * y for y in b))) or 1)


def main():
    """Call each free model, measure its dimensions and clause-lookup recall."""
    report = Report("OpenRouter: free embeddings for clause lookup")
    data = load_search_data()
    clauses, eval_cases, descriptions, rule_names_of = data["clauses"], data["eval_cases"], data["descriptions"], data["rule_names_of"]
    bm25 = Bm25Index(clauses)
    saved = json.loads(CACHE_PATH.read_text(encoding="utf-8")) if CACHE_PATH.exists() else {}
    cache = saved.get("vectors", {})
    DENY_REJECTED.update(saved.get("deny_rejected", {}))
    clause_ids = list(clauses)
    clause_texts = [clauses[c]["title"] + ". " + clauses[c]["content"] for c in clause_ids]
    claim_ids = list(eval_cases)
    description_texts = [descriptions[i] for i in claim_ids]
    rule_texts = [rule_names_of(eval_cases[i]) or load_samples()["no_rule_text"] for i in claim_ids]  # the text is part of the cache key, do not edit it

    with report.step("Key is valid and free requests are left today") as s:
        quota = free_requests_left()
        remaining = quota.get("remaining")
        s["ok"] = remaining is None or remaining >= MIN_REQUESTS_LEFT
        s["detail"] = f"used {quota.get('used')}/{quota.get('limit')}, {remaining} left (need at least {MIN_REQUESTS_LEFT})"
        if not s["ok"]:
            report.finish()
    with report.step("The embedding model list contains the two free models") as s:
        response = httpx.get(f"{BASE_URL}/embeddings/models", headers=headers(), timeout=30)
        response.raise_for_status()
        ids = {m["id"] for m in response.json()["data"]}
        s["ok"], s["detail"] = all(m in ids for m in FREE_MODELS), f"{len(ids)} models; both free models present: {all(m in ids for m in FREE_MODELS)}"

    print(f"\nBM25 baseline: customer description top3={mean_recall(lambda c: bm25.search(descriptions[c['claim_id']], 3), eval_cases):.0%} "
          f"top5={mean_recall(lambda c: bm25.search(descriptions[c['claim_id']], 5), eval_cases):.0%}; "
          f"rule names top3={mean_recall(lambda c: bm25.search(rule_names_of(c), 3), eval_cases):.0%} "
          f"top5={mean_recall(lambda c: bm25.search(rule_names_of(c), 5), eval_cases):.0%}")
    print("Gemini baseline, measured earlier: customer description 10% / 15%, rule names 65% / 78%\n")

    for model in FREE_MODELS:
        deny = not DENY_REJECTED.get(model)
        with report.step(f"{model}: embed the clauses (provider forbidden to store data)") as s:
            try:
                clause_vectors = embed_with_cache(model, clause_texts, "document", deny, cache)
            except RuntimeError as ex:  # possibly no provider accepts deny; retry without deny to learn the cause
                deny = False
                DENY_REJECTED[model] = True
                clause_vectors = embed_with_cache(model, clause_texts, "document", False, cache)
                s["detail"] = f"deny rejected ({str(ex)[:90]}); works when data storage is NOT forbidden"
            else:
                s["detail"] = ("works with data_collection=deny" if deny
                               else "deny was rejected in an earlier run (recorded in the cache); data storage is NOT forbidden")
            s["detail"] += f"; {len(clause_vectors[0])} dimensions"
        with report.step(f"{model}: embed the customer descriptions and rule names") as s:
            description_vectors = embed_with_cache(model, description_texts, "query", deny, cache)
            rule_vectors = embed_with_cache(model, rule_texts, "query", deny, cache)
            norm = math.sqrt(sum(x * x for x in clause_vectors[0]))
            s["detail"] = f"clause vector length {norm:.3f}"
        with report.step(f"{model}: clause lookup recall (top 3 / top 5)") as s:
            index = {cid: v for cid, v in zip(clause_ids, clause_vectors)}
            by_claim = {"customer description": dict(zip(claim_ids, description_vectors)), "rule names": dict(zip(claim_ids, rule_vectors))}
            parts = []
            for label, vectors in by_claim.items():
                for k in (3, 5):
                    finder = lambda c, vs=vectors, k=k: sorted(index, key=lambda cid: -cosine(vs[c["claim_id"]], index[cid]))[:k]
                    parts.append(f"{label} top{k}={mean_recall(finder, eval_cases):.0%}")
            s["detail"] = "; ".join(parts)
    with report.step("Free requests left after the experiment") as s:
        quota = free_requests_left()
        s["detail"] = f"sent {CALLS['count']} embedding requests in this run; {quota.get('remaining')} left today"
    report.finish()


if __name__ == "__main__":
    main()
