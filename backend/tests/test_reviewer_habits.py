"""Reviewer habits: mined from past decisions, kept per garage, turned into a suggestion that never changes the payout."""
from pathlib import Path

import pytest
from langchain_core.messages import AIMessage

from claims_agent.accounts import load_accounts
from claims_agent.agent.claim_session import run_claim_agent
from claims_agent.claims.csv_repository import CsvClaimRepository
from claims_agent.claims.in_memory_approval_queue import InMemoryApprovalQueue
from claims_agent.claims.in_memory_audit_log import InMemoryAuditLog
from claims_agent.claims.policy_clauses import PolicyClauses
from claims_agent.identity import Identity
from claims_agent.llm.scripted_model import ScriptedChatModel
from claims_agent.memory.adjustment_suggestion import NO_HABIT_REASON, adjustment_suggestion, suggestion_sentence
from claims_agent.memory.build_habit_memory import build_habit_memory
from claims_agent.memory.decision_history import PastModification, load_past_modifications
from claims_agent.memory.habit_memory import InMemoryHabitMemory, seed_habit_memory
from claims_agent.memory.habit_mining import mine_labour_reduction_habits
from claims_agent.memory.habits import HabitKind, ReviewerHabit, scope_for_garage
from claims_agent.memory.mem0_habit_memory import Mem0HabitMemory
from claims_agent.memory.settings import MemoryBackend, MemorySettings, load_memory_settings
from claims_agent.roles import Role
from claims_agent.tool_names import ToolName
from claims_agent.tools.guarded_tools import build_guarded_tools

DATA_DIR = Path(__file__).resolve().parents[2] / "data" / "csv"
REPOSITORY = CsvClaimRepository(DATA_DIR)
POLICY = PolicyClauses(DATA_DIR)
GARAGE = "Minh Phat Garage"
HABIT = ReviewerHabit(GARAGE, HabitKind.LABOUR_REDUCTION, 15, ("CL-020", "CL-021", "CL-022", "CL-023"))
MINH_PHAT_CLAIM, OTHER_GARAGE_CLAIM = "CL-1002", "CL-1004"  # labour 6,000,000 and payout 16,000,000 / another garage
LATE_MINH_PHAT_CLAIM = "CL-1018"  # a Minh Phat Garage claim reported too late (R06), assigned to A04


def modification(claim_id, garage=GARAGE, labour=10_000_000, cut=1_500_000):
    """A past lowered proposal.

    Args:
        claim_id: the claim (str).
        garage: the garage (str).
        labour: labour cost in VND (int).
        cut: how much the person took off, in VND (int).
    Returns:
        PastModification: with a proposed payout of 20,000,000.
    """
    return PastModification(claim_id, garage, labour, 20_000_000, 20_000_000 - cut)


def memory_with_habit():
    """A local memory holding the Minh Phat habit.

    Returns:
        InMemoryHabitMemory: with HABIT stored.
    """
    memory = InMemoryHabitMemory()
    memory.remember(HABIT)
    return memory


# mining

def test_the_sample_decisions_give_one_habit_minh_phat_15_percent_on_four_claims():
    habits = mine_labour_reduction_habits(load_past_modifications(DATA_DIR))
    assert habits == [HABIT]


def test_fewer_than_three_cases_are_not_a_habit():
    assert mine_labour_reduction_habits([modification("A"), modification("B")]) == []


def test_cuts_that_differ_too_much_are_not_a_habit():
    cases = [modification("A", cut=1_500_000), modification("B", cut=1_500_000), modification("C", cut=3_000_000)]
    assert mine_labour_reduction_habits(cases) == []


def test_each_garage_is_judged_on_its_own_cases():
    cases = [modification(f"A{i}") for i in range(3)] + [modification("B1", "Other Garage"), modification("B2", "Other Garage")]
    assert [h.garage for h in mine_labour_reduction_habits(cases)] == [GARAGE]


def test_scopes_are_stable_and_differ_between_garages():
    assert scope_for_garage("Minh Phat Garage") == "garage:minh-phat-garage"
    assert scope_for_garage("Hoa Binh Garage") != scope_for_garage("Minh Phat Garage")


# stores

def test_a_garage_sees_only_its_own_habits_and_a_new_habit_of_a_kind_replaces_the_old():
    memory = memory_with_habit()
    assert memory.recall(GARAGE) == [HABIT] and memory.recall("Hoa Binh Garage") == []
    newer = ReviewerHabit(GARAGE, HabitKind.LABOUR_REDUCTION, 10, ("CL-030",))
    memory.remember(newer)
    assert memory.recall(GARAGE) == [newer]


def test_seeding_counts_the_habits_given():
    assert seed_habit_memory(InMemoryHabitMemory(), [HABIT, HABIT]) == 2


class FakeMem0:
    """Stands in for mem0.Memory: same add, get_all and delete, results shaped like Mem0's."""

    def __init__(self):
        self.records = []
        self.added = 0

    def add(self, messages, *, user_id, infer, metadata):
        assert infer is False  # habits are stored as written, no model rewrites them
        self.added += 1
        self.records.append({"id": f"m{self.added}", "memory": messages, "user_id": user_id, "metadata": metadata})

    def get_all(self, *, filters):
        return {"results": [r for r in self.records if r["user_id"] == filters["user_id"]]}

    def delete(self, memory_id):
        self.records = [r for r in self.records if r["id"] != memory_id]


def test_mem0_keeps_a_habit_once_and_gives_it_back_from_the_metadata():
    fake = FakeMem0()
    memory = Mem0HabitMemory(fake)
    memory.remember(HABIT)
    memory.remember(HABIT)
    assert fake.added == 1 and memory.recall(GARAGE) == [HABIT]
    assert "Minh Phat Garage" in fake.records[0]["memory"] and fake.records[0]["user_id"] == "garage:minh-phat-garage"


def test_mem0_replaces_a_changed_habit_and_keeps_garages_apart():
    fake = FakeMem0()
    memory = Mem0HabitMemory(fake)
    memory.remember(HABIT)
    changed = ReviewerHabit(GARAGE, HabitKind.LABOUR_REDUCTION, 12, ("CL-020", "CL-021", "CL-022"))
    memory.remember(changed)
    assert memory.recall(GARAGE) == [changed] and len(fake.records) == 1
    assert memory.recall("Hoa Binh Garage") == []


def test_mem0_ignores_records_that_are_not_habits():
    fake = FakeMem0()
    fake.records.append({"id": "x", "memory": "free text", "user_id": scope_for_garage(GARAGE), "metadata": {}})
    assert Mem0HabitMemory(fake).recall(GARAGE) == []


# suggestion

def test_the_suggestion_is_worked_out_from_the_claims_own_labour_and_leaves_the_payout_alone():
    suggestion = adjustment_suggestion(memory_with_habit(), REPOSITORY, MINH_PHAT_CLAIM)
    assert (suggestion["percent"], suggestion["reduction"], suggestion["payout_after_reduction"]) == (15, 900_000, 15_100_000)
    assert suggestion["evidence_claims"] == ["CL-020", "CL-021", "CL-022", "CL-023"] and "CL-020" in suggestion["reason"]
    assert "not applied" in suggestion_sentence(suggestion)


def test_another_garage_gets_no_suggestion():
    assert adjustment_suggestion(memory_with_habit(), REPOSITORY, OTHER_GARAGE_CLAIM) is None


def tools_for(identity, memory):
    """Guarded tools by name with a habit memory.

    Args:
        identity: the caller (Identity).
        memory: the habit memory (HabitMemory or None).
    Returns:
        tuple: (tools by name, approval queue).
    """
    queue = InMemoryApprovalQueue()
    tools, _ = build_guarded_tools(REPOSITORY, InMemoryAuditLog(), queue, identity, POLICY, habit_memory=memory)
    return {t.name: t for t in tools}, queue


def test_the_tool_gives_the_suggestion_and_says_it_is_apart_from_the_payout():
    tools, _ = tools_for(Identity("A01", Role.JUNIOR), memory_with_habit())
    answer = tools[ToolName.GET_ADJUSTMENT_SUGGESTION].invoke({"claim_id": MINH_PHAT_CLAIM})
    assert answer["suggestion"]["percent"] == 15 and "does not change the payout" in answer["note"]
    assert tools[ToolName.CALCULATE_PAYOUT].invoke({"claim_id": MINH_PHAT_CLAIM})["payout"] == 16_000_000


def test_the_tool_for_another_garage_says_there_is_no_pattern():
    tools, _ = tools_for(Identity("A04", Role.JUNIOR), memory_with_habit())
    answer = tools[ToolName.GET_ADJUSTMENT_SUGGESTION].invoke({"claim_id": OTHER_GARAGE_CLAIM})
    assert answer["suggestion"] is None and answer["note"] == NO_HABIT_REASON


def test_the_gate_stops_a_person_from_reading_a_suggestion_for_a_claim_that_is_not_theirs():
    tools, _ = tools_for(Identity("A04", Role.JUNIOR), memory_with_habit())
    assert "BLOCKED" in tools[ToolName.GET_ADJUSTMENT_SUGGESTION].invoke({"claim_id": MINH_PHAT_CLAIM})


def test_without_a_habit_memory_there_is_no_such_tool():
    tools, _ = tools_for(Identity("A01", Role.JUNIOR), None)
    assert ToolName.GET_ADJUSTMENT_SUGGESTION not in tools


def test_a_proposal_carries_the_suggestion_in_its_explanation_and_keeps_the_computed_amount():
    tools, queue = tools_for(Identity("A01", Role.JUNIOR), memory_with_habit())
    tools[ToolName.SUBMIT_FOR_APPROVAL].invoke({"claim_id": MINH_PHAT_CLAIM, "decision": "NEEDS_ADJUSTER", "primary_rule": "R12b",
                                                "explanation": "Valid claim."})
    waiting = queue.pending_for(MINH_PHAT_CLAIM)
    assert waiting.payout == 16_000_000 and "reduce the labour cost by 15%" in waiting.explanation and "CL-023" in waiting.explanation


def test_a_proposal_for_another_garage_or_a_denial_has_no_suggestion_line():
    tools, queue = tools_for(Identity("A04", Role.JUNIOR), memory_with_habit())
    tools[ToolName.SUBMIT_FOR_APPROVAL].invoke({"claim_id": OTHER_GARAGE_CLAIM, "decision": "NEEDS_ADJUSTER", "primary_rule": "R12b",
                                                "explanation": "Valid claim."})
    assert queue.pending_for(OTHER_GARAGE_CLAIM).explanation == "Valid claim."
    tools, queue = tools_for(Identity("A04", Role.JUNIOR), memory_with_habit())
    tools[ToolName.SUBMIT_FOR_APPROVAL].invoke({"claim_id": LATE_MINH_PHAT_CLAIM, "decision": "DENY", "primary_rule": "R06",
                                                "explanation": "Not covered."})
    assert queue.pending_for(LATE_MINH_PHAT_CLAIM).explanation == "Not covered."


def test_a_whole_agent_run_reports_the_suggestion_and_proposes_the_unchanged_amount():
    replies = [AIMessage(content="", tool_calls=[{"name": ToolName.GET_ADJUSTMENT_SUGGESTION, "args": {"claim_id": MINH_PHAT_CLAIM}, "id": "a"}]),
               AIMessage(content="", tool_calls=[{"name": ToolName.SUBMIT_FOR_APPROVAL, "id": "b", "args": {
                   "claim_id": MINH_PHAT_CLAIM, "decision": "NEEDS_ADJUSTER", "primary_rule": "R12b", "explanation": "Valid."}}]),
               AIMessage(content="Proposed 16,000,000 VND; past reviewers cut labour by 15% (CL-020 to CL-023).")]
    queue = InMemoryApprovalQueue()
    result = run_claim_agent(ScriptedChatModel(replies=replies), REPOSITORY, InMemoryAuditLog(), queue,
                             load_accounts(DATA_DIR)["A01"].identity, MINH_PHAT_CLAIM, POLICY, habit_memory=memory_with_habit())
    assert queue.pending_for(MINH_PHAT_CLAIM).payout == 16_000_000
    assert [c.name for c in result.tool_calls] == [ToolName.GET_ADJUSTMENT_SUGGESTION, ToolName.SUBMIT_FOR_APPROVAL]


# settings and builder

def test_the_local_memory_is_filled_from_the_decision_history():
    memory = build_habit_memory(MemorySettings(), DATA_DIR)
    assert memory.recall(GARAGE) == [HABIT]


def test_the_none_backend_gives_no_memory():
    assert build_habit_memory(MemorySettings(backend=MemoryBackend.NONE), DATA_DIR) is None


def test_mem0_needs_keys_and_a_database():
    with pytest.raises(ValueError, match="GEMINI_API_KEY"):
        load_memory_settings({"CLAIMS_MEMORY": "mem0", "OPENROUTER_API_KEY": "k"})
    with pytest.raises(ValueError, match="CLAIMS_STORAGE=postgres"):
        build_habit_memory(MemorySettings(backend=MemoryBackend.MEM0, gemini_key="g", openrouter_key="o"), DATA_DIR)


def test_an_unknown_backend_is_refused_and_local_is_the_default():
    with pytest.raises(ValueError):
        load_memory_settings({"CLAIMS_MEMORY": "elephant"})
    assert load_memory_settings({}).backend == MemoryBackend.LOCAL
