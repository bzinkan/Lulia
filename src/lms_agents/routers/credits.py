"""Authenticated account credit balance, ledger and material price quotes."""
from fastapi import APIRouter, Depends
from pydantic import BaseModel, Field

from src.lms_agents.routers.billing import billing_status, credit_transactions
from src.lms_agents.tools.auth import require_teacher
from src.lms_agents.tools.credit_manager import check_credits, credits_enforced, estimate_cost

router = APIRouter(prefix="/credits", tags=["Credits"])
router.add_api_route("/status", billing_status, methods=["GET"])
router.add_api_route("/history", credit_transactions, methods=["GET"])


class CreditQuote(BaseModel):
    template_id: str = Field(default="worksheet", min_length=1, max_length=100)
    accommodation_count: int = Field(default=0, ge=0)


@router.post("/check")
def credit_check(quote: CreditQuote = CreditQuote(), teacher_id: str = Depends(require_teacher)):
    cost = estimate_cost(quote.template_id, quote.accommodation_count)
    return {**check_credits(teacher_id, cost), "enforced": credits_enforced()}
