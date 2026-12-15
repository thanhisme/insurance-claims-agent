"""Experiment 1: connect to Supabase from this machine through the pooler string (session mode), check pgvector and write access.

Questions to answer: is the IPv4 pooler usable, do prepared statements work, is the vector extension available,
what is the latency of one query round trip. Only creates and drops its own temporary schema; touches no other table.
Run: python 01_supabase_connection.py   (needs SUPABASE_DB_URL)
"""
import socket
import statistics
import time
from urllib.parse import urlsplit

import psycopg

from env_vars import require_env
from report import Report
from sample_texts import load_samples

TEST_SCHEMA = "rnd_experiment_conn"  # temporary schema, dropped at the end


def main():
    """Run the Supabase connection checks and print the results."""
    url = require_env("SUPABASE_DB_URL")
    parts = urlsplit(url)
    report = Report("Supabase: connection, pgvector, write access")

    with report.step("Host resolves over IPv4 / IPv6") as s:
        v4 = bool(socket.getaddrinfo(parts.hostname, parts.port, socket.AF_INET))
        try:
            v6 = bool(socket.getaddrinfo(parts.hostname, parts.port, socket.AF_INET6))
        except socket.gaierror:
            v6 = False
        s["detail"] = f"host {parts.hostname}, port {parts.port}, IPv4={v4}, IPv6={v6}"
        s["ok"] = v4

    with psycopg.connect(url, connect_timeout=15) as conn:
        with report.step("Connect and read the Postgres version") as s:
            s["detail"] = conn.execute("select version()").fetchone()[0][:60]

        with report.step("Connection from this machine to the pooler uses SSL") as s:
            # Ask the client side: pg_stat_ssl only reflects the pooler-to-database leg, not ours.
            s["ok"], s["detail"] = conn.pgconn.ssl_in_use, f"ssl_in_use={conn.pgconn.ssl_in_use}"

        with report.step("The vector extension is available / enabled") as s:
            row = conn.execute("select default_version, installed_version from pg_available_extensions where name='vector'").fetchone()
            s["ok"], s["detail"] = row is not None, f"available={row is not None}, default={row and row[0]}, installed={row and row[1]}"

        with report.step("Prepared statements (session mode)") as s:
            for _ in range(3):
                value = conn.execute("select %s::int + 1", (41,), prepare=True).fetchone()[0]
            s["ok"], s["detail"] = value == 42, f"result {value}"

        with report.step("Latency of one simple query (10 runs)") as s:
            times = []
            for _ in range(10):
                t0 = time.perf_counter()
                conn.execute("select 1").fetchone()
                times.append((time.perf_counter() - t0) * 1000)
            s["detail"] = f"median {statistics.median(times):.0f} ms, max {max(times):.0f} ms (from this machine, not from AWS)"

        with report.step(f"Write access: create, write, read, drop schema {TEST_SCHEMA}") as s:
            utf8_text = load_samples()["utf8_round_trip_text"]
            conn.execute(f"drop schema if exists {TEST_SCHEMA} cascade")
            conn.execute(f"create schema {TEST_SCHEMA}")
            conn.execute(f"create table {TEST_SCHEMA}.t (id int primary key, note text)")
            conn.execute(f"insert into {TEST_SCHEMA}.t values (1, %s)", (utf8_text,))
            got = conn.execute(f"select note from {TEST_SCHEMA}.t where id = 1").fetchone()[0]
            conn.execute(f"drop schema {TEST_SCHEMA} cascade")
            conn.commit()
            s["ok"], s["detail"] = got == utf8_text, f"read back: {got}"  # non-ASCII text checks the UTF-8 round trip

    report.finish()


if __name__ == "__main__":
    main()
