from fastapi import APIRouter, Depends
from sqlalchemy.orm import Session

from finance_app.database import get_db
from finance_app.models.user import User
from finance_app.auth.dependencies import get_current_user
from finance_app.schemas.chat import (
    FinancialInsightsResponse,
    ChatQueryRequest,
    ChatQueryResponse
)
from finance_app.services.ai_insights import (
    generate_financial_insights,
    process_chat_query
)

router = APIRouter(tags=["AI Financial Insights & Chatbot"])

@router.get("/insights", response_model=FinancialInsightsResponse)
def get_insights(
    current_user: User = Depends(get_current_user),
    db: Session = Depends(get_db)
):
    """
    Synthesizes financial metrics into a health score, executive summary,
    and personalized, actionable saving opportunities.
    """
    return generate_financial_insights(user=current_user, db=db)

@router.post("/chat", response_model=ChatQueryResponse)
def ask_chatbot(
    request: ChatQueryRequest,
    current_user: User = Depends(get_current_user),
    db: Session = Depends(get_db)
):
    """
    Answers natural-language financial questions strictly grounded in
    the authenticated user's actual database records with zero hallucination.
    """
    return process_chat_query(
        user=current_user,
        query_text=request.message,
        db=db
    )
