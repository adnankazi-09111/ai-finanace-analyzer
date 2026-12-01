from typing import List, Optional, Dict
from pydantic import BaseModel, Field

# Prediction Schemas
class CategoryForecast(BaseModel):
    category_name: str
    category_color: str
    predicted_amount: float
    percentage_of_total: float

class ActualVsPredictedItem(BaseModel):
    month_year: str
    month_label: str
    actual_expense: float
    predicted_expense: float
    variance_amount: float
    variance_percentage: float

class ModelComparisonItem(BaseModel):
    model_name: str
    mae: float
    predicted_next_month: float
    is_selected: bool = False


class ExpensePredictionResponse(BaseModel):
    predicted_next_month_expense: float
    predicted_next_month_label: str
    historical_monthly_average: float
    trend_direction: str  # 'increasing', 'decreasing', 'stable'
    confidence_score: float  # 0.0 to 1.0
    confidence_level: str = "low"  # 'low', 'medium', 'high'
    confidence_note: str = ""
    one_off_excluded_count: int = 0
    one_off_excluded_total: float = 0.0
    model_used: str
    model_comparison: List[ModelComparisonItem] = []
    category_forecasts: List[CategoryForecast]
    actual_vs_predicted: List[ActualVsPredictedItem]

# Anomaly Detection Schemas
class AnomalyItem(BaseModel):
    transaction_id: int
    amount: float
    date: str
    description: str
    category_name: str
    category_color: str
    anomaly_score: float
    severity: str  # 'high', 'medium'
    reason: str

class AnomalyDetectionResponse(BaseModel):
    anomalies: List[AnomalyItem]
    total_anomalies_detected: int
    total_transactions_analyzed: int
    contamination_rate: float

# Clustering Schemas
class ClusterProfile(BaseModel):
    cluster_id: int
    name: str
    description: str
    transaction_count: int
    total_spent: float
    avg_amount: float
    percentage_of_total_spend: float
    key_characteristics: List[str]

class ClusteringResponse(BaseModel):
    clusters: List[ClusterProfile]
    total_clusters: int
    dominant_cluster: str
    summary_insight: str

# NEW: What-If Scenario Simulation Schemas
class SimulationRequest(BaseModel):
    dining_cut_pct: float = Field(default=0.0, ge=0.0, le=100.0)
    shopping_cut_pct: float = Field(default=0.0, ge=0.0, le=100.0)
    entertainment_cut_pct: float = Field(default=0.0, ge=0.0, le=100.0)
    income_change: float = Field(default=0.0)

class SimulationResponse(BaseModel):
    baseline_predicted_expense: float
    simulated_expense: float
    monthly_savings_boost: float
    annual_savings_boost: float
    baseline_savings_rate: float
    simulated_savings_rate: float
    months_saved_to_10k_goal: float
    ai_recommendation: str
