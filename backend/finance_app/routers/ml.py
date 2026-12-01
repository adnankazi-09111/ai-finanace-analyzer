from fastapi import APIRouter, Depends
from sqlalchemy.orm import Session

from finance_app.database import get_db
from finance_app.models.user import User
from finance_app.auth.dependencies import get_current_user
from finance_app.schemas.ml import (
    ExpensePredictionResponse,
    AnomalyDetectionResponse,
    ClusteringResponse,
    SimulationRequest,
    SimulationResponse
)
from finance_app.services.ml_engine import (
    predict_next_month_expenses,
    detect_spending_anomalies,
    cluster_spending_behavior,
    simulate_budget_scenario
)

router = APIRouter(prefix="/ml", tags=["Machine Learning"])

@router.get("/predict-expense", response_model=ExpensePredictionResponse)
def get_expense_prediction(
    current_user: User = Depends(get_current_user),
    db: Session = Depends(get_db)
):
    """
    Predicts next month's total and category-level expenses using
    historical time-series regression with lag features and rolling averages.
    """
    return predict_next_month_expenses(user_id=current_user.id, db=db)

@router.get("/anomalies", response_model=AnomalyDetectionResponse)
def get_spending_anomalies(
    current_user: User = Depends(get_current_user),
    db: Session = Depends(get_db)
):
    """
    Identifies unusual transactions using Scikit-Learn Isolation Forest
    and provides natural-language explainability for each flagged item.
    """
    return detect_spending_anomalies(user_id=current_user.id, db=db)

@router.get("/clusters", response_model=ClusteringResponse)
def get_spending_clusters(
    current_user: User = Depends(get_current_user),
    db: Session = Depends(get_db)
):
    """
    Groups spending habits into behavioral clusters using K-Means
    and returns human-understandable persona profiles and characteristics.
    """
    return cluster_spending_behavior(user_id=current_user.id, db=db)

@router.post("/simulate", response_model=SimulationResponse)
def simulate_scenario(
    request: SimulationRequest,
    current_user: User = Depends(get_current_user),
    db: Session = Depends(get_db)
):
    """
    Simulates custom discretionary spending cuts and income changes on top of
    the Ridge ML forecast, calculating real-time savings velocity boosts.
    """
    return simulate_budget_scenario(user_id=current_user.id, req=request, db=db)
