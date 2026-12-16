"""Routes about the server itself; they need no sign-in."""
from fastapi import APIRouter

router = APIRouter()


@router.get("/health")
def health():
    """Tell that the server is up (used by the load balancer's health check)."""
    return {"status": "ok"}
