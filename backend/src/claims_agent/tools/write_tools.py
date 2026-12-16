"""Write tools: they change data, so they must always run behind the gate and leave an audit event."""
from datetime import datetime
from enum import StrEnum

from langchain_core.tools import StructuredTool
from pydantic import BaseModel, Field

from claims_agent.claims.audit_log import AuditEvent, EventType
from claims_agent.tool_names import ToolName

REQUESTED_STATUS = "requested"


class RequestableField(StrEnum):
    """Claim information the agent may ask the customer to supply; a closed list so the model cannot ask for anything else."""

    POLICE_REPORT_NUMBER = "police_report_number"
    DRIVER_LICENSE_VALID_UNTIL = "driver_license_valid_until"
    REPAIR_QUOTE_AMOUNT = "repair_quote_amount"


class RequestMoreInfoArguments(BaseModel):
    """Arguments of request_more_info."""

    claim_id: str = Field(description='claim id, for example "CL-1053"')
    fields: list[RequestableField] = Field(min_length=1, description="which pieces of information the customer must supply")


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
