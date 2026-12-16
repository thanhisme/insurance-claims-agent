"""Write tools: they change data, so they must always run behind the gate and leave an audit event."""
from datetime import datetime
from enum import StrEnum

from langchain_core.tools import StructuredTool
from pydantic import BaseModel, Field

from claims_agent.claims.audit_log import AuditEvent, EventType
from claims_agent.claims.fraud_signals import FraudSignal
from claims_agent.tool_names import ToolName

REQUESTED_STATUS = "requested"
FLAGGED_STATUS = "flagged"
ALREADY_FLAGGED_STATUS = "already_flagged"


class RequestableField(StrEnum):
    """Claim information the agent may ask the customer to supply; a closed list so the model cannot ask for anything else."""

    POLICE_REPORT_NUMBER = "police_report_number"
    DRIVER_LICENSE_VALID_UNTIL = "driver_license_valid_until"
    REPAIR_QUOTE_AMOUNT = "repair_quote_amount"


class RequestMoreInfoArguments(BaseModel):
    """Arguments of request_more_info."""

    claim_id: str = Field(description='claim id, for example "CL-1053"')
    fields: list[RequestableField] = Field(min_length=1, description="which pieces of information the customer must supply")


class FlagFraudArguments(BaseModel):
    """Arguments of flag_fraud."""

    claim_id: str = Field(description='claim id, for example "CL-1061"')
    signals: list[FraudSignal] = Field(min_length=1, description="the fraud signals observed: F1, F2, F3 or F4")


def now_iso():
    """Current local time as an ISO 8601 string without sub-seconds.

    Returns:
        str: for example "2026-12-16T09:30:00".
    """
    return datetime.now().replace(microsecond=0).isoformat()


def build_request_more_info_tool(audit_log, identity, clock=now_iso):
    """Create request_more_info: it records that the customer was asked for more information.

    It writes one audit event and nothing else: the claim status does not change, and nothing is sent to the customer yet.

    Args:
        audit_log: where the event is written (AuditLog).
        identity: who is acting, set by code (Identity); becomes the event's actor.
        clock: returns the current time as an ISO string (callable); replaced in tests.
    Returns:
        StructuredTool: the tool. It still has to be wrapped by guard_tool.
    """
    def request_more_info(claim_id: str, fields: list[RequestableField]) -> dict:
        """Ask the customer to supply missing information for a claim (for example a police report number).

        Args:
            claim_id: claim id, for example "CL-1053".
            fields: which pieces of information the customer must supply.
        Returns:
            claim_id, status "requested" and the requested fields.
        """
        names = [str(field) for field in fields]
        audit_log.record(AuditEvent(claim_id, EventType.INFO_REQUESTED, identity.user_id, clock(),
                                    f"Requested: {', '.join(names)}"))
        return {"claim_id": claim_id, "status": REQUESTED_STATUS, "fields": names}

    return StructuredTool.from_function(request_more_info, name=ToolName.REQUEST_MORE_INFO,
                                        args_schema=RequestMoreInfoArguments, handle_tool_error=True)


def build_flag_fraud_tool(claim_writer, claim_directory, audit_log, identity, clock=now_iso):
    """Create flag_fraud: it marks a claim as suspected fraud and records why.

    Flagging blocks every later payment on the claim (rule G03). Flagging a claim that is already flagged writes nothing,
    so a retry does not create a second event.

    Args:
        claim_writer: where the flag is stored (ClaimWriter).
        claim_directory: where the current flag is read (ClaimDirectory).
        audit_log: where the event is written (AuditLog).
        identity: who is acting, set by code (Identity); becomes the event's actor.
        clock: returns the current time as an ISO string (callable); replaced in tests.
    Returns:
        StructuredTool: the tool. It still has to be wrapped by guard_tool.
    """
    def flag_fraud(claim_id: str, signals: list[FraudSignal]) -> dict:
        """Flag a claim as suspected fraud. Use it when two or more fraud signals are present; no payment can be made afterwards.

        Args:
            claim_id: claim id, for example "CL-1061".
            signals: the fraud signals observed: F1, F2, F3 or F4.
        Returns:
            claim_id, status "flagged" (or "already_flagged" when nothing changed) and the signals.
        """
        names = [str(signal) for signal in signals]
        if claim_directory.get_scope(claim_id).fraud_flag:
            return {"claim_id": claim_id, "status": ALREADY_FLAGGED_STATUS, "signals": names}
        claim_writer.set_fraud_flag(claim_id)
        audit_log.record(AuditEvent(claim_id, EventType.FRAUD_FLAGGED, identity.user_id, clock(), f"Signals: {', '.join(names)}"))
        return {"claim_id": claim_id, "status": FLAGGED_STATUS, "signals": names}

    return StructuredTool.from_function(flag_fraud, name=ToolName.FLAG_FRAUD, args_schema=FlagFraudArguments,
                                        handle_tool_error=True)
