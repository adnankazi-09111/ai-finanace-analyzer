import math
import statistics
from collections import defaultdict
from datetime import datetime, date
from typing import List, Dict, Tuple, Set

import numpy as np
from sqlalchemy.orm import Session
from sklearn.cluster import KMeans
from sklearn.ensemble import IsolationForest
from sklearn.linear_model import Ridge
from sklearn.preprocessing import StandardScaler

from finance_app.models.transaction import Transaction
from finance_app.schemas.ml import (
    ExpensePredictionResponse,
    ModelComparisonItem,
    CategoryForecast,
    ActualVsPredictedItem,
    AnomalyDetectionResponse,
    AnomalyItem,
    ClusteringResponse,
    ClusterProfile,
    SimulationRequest,
    SimulationResponse,
)
from finance_app.services.analytics_engine import evaluate_recurring_subscription

DISCRETIONARY_KEYWORDS = [
    "entertainment", "dining", "food", "cafe", "restaurant", "shopping",
    "gadget", "movie", "game", "leisure", "vacation", "trip", "travel", "donation",
]

ESSENTIAL_KEYWORDS = [
    "housing", "rent", "utilities", "utility", "groceries", "healthcare",
    "insurance", "bill", "energy", "mortgage", "lease",
]


def _next_month_str(year: int, month: int) -> tuple[str, str]:
    if month == 12:
        ny, nm = year + 1, 1
    else:
        ny, nm = year, month + 1
    dt = datetime(ny, nm, 1)
    return f"{ny:04d}-{nm:02d}", dt.strftime("%b %Y")


def _merchant_key(desc: str) -> str:
    words = (desc or "").strip().lower().split()
    return " ".join(words[:2]) if len(words) >= 2 else (desc or "").strip().lower()


def _identify_stable_recurring_tx_ids(transactions: List[Transaction]) -> Set[int]:
    """
    Identifies expense transactions that belong to regular recurring bills,
    subscriptions, or consistent monthly housing rent, excluding sudden spikes (>= 1.6x).
    """
    groups: Dict[str, List[Transaction]] = defaultdict(list)
    for t in transactions:
        groups[_merchant_key(t.description)].append(t)

    stable_ids: Set[int] = set()
    for _, txs in groups.items():
        if not txs:
            continue
        evaluated = evaluate_recurring_subscription(txs)
        is_monthly_rent = False
        if not evaluated and len(txs) >= 2:
            # Check fixed housing rent / leases (consistent amount across monthly dates)
            unique_dates = sorted({t.date for t in txs}, reverse=True)
            gaps = [(unique_dates[i] - unique_dates[i + 1]).days for i in range(len(unique_dates) - 1)]
            amounts = [float(t.amount) for t in txs if t.amount > 0]
            if gaps and all(18 <= g <= 45 for g in gaps) and amounts and (max(amounts) / max(min(amounts), 1e-6)) <= 1.25:
                is_monthly_rent = True

        if evaluated or is_monthly_rent:
            med_amt = float(statistics.median(t.amount for t in txs))
            for t in txs:
                # Only treat as stable recurring if this specific charge didn't spike >= 1.6x merchant median
                if t.amount <= med_amt * 1.60 + 5.0:
                    stable_ids.add(t.id)
    return stable_ids


def _identify_one_off_spikes(
    transactions: List[Transaction],
    stable_recurring_ids: Set[int],
) -> Set[int]:
    """
    Flags large non-recurring one-off purchases (e.g. hardware workstations, flights,
    major medical/donations) that distort sparse multi-month expense baselines.
    """
    if len(transactions) < 4:
        return set()

    all_amounts = [float(t.amount) for t in transactions if t.amount > 0]
    if not all_amounts:
        return set()

    overall_median = float(statistics.median(all_amounts))
    cat_groups: Dict[str, List[float]] = defaultdict(list)
    for t in transactions:
        c_name = t.category.name if t.category else "Uncategorized"
        cat_groups[c_name].append(float(t.amount))
    cat_medians = {c: float(statistics.median(vals)) for c, vals in cat_groups.items()}

    one_off_ids: Set[int] = set()
    fixed_essential_terms = {"housing", "rent", "mortgage", "utilities", "utility"}
    for t in transactions:
        if t.id in stable_recurring_ids or bool(t.is_recurring):
            continue
        c_name = t.category.name if t.category else "Uncategorized"
        c_and_desc = f"{c_name} {t.description}".lower()
        if any(term in c_and_desc for term in fixed_essential_terms):
            continue
        cat_med = cat_medians.get(c_name, t.amount)
        cat_ratio = t.amount / max(cat_med, 1e-6)
        global_ratio = t.amount / max(overall_median, 1e-6)

        is_extreme_cat = cat_ratio >= 2.5 and t.amount >= max(500.0, overall_median * 2.0)
        is_extreme_global = global_ratio >= 3.0 and t.amount >= 800.0
        if is_extreme_cat or is_extreme_global:
            one_off_ids.add(t.id)

    return one_off_ids


def _mae(actuals: List[float], preds: List[float]) -> float:
    if not actuals:
        return 0.0
    return float(np.mean([abs(a - p) for a, p in zip(actuals, preds)]))


# ==========================================
# 1. Expense Prediction Engine (Walk-Forward MAE Comparison + Ridge)
# ==========================================
def predict_next_month_expenses(user_id: int, db: Session) -> ExpensePredictionResponse:
    transactions = db.query(Transaction).filter(
        Transaction.user_id == user_id,
        Transaction.type == "expense",
    ).order_by(Transaction.date.asc()).all()

    today = date.today()
    _, next_label = _next_month_str(today.year, today.month)

    if not transactions:
        return ExpensePredictionResponse(
            predicted_next_month_expense=0.0,
            predicted_next_month_label=next_label,
            historical_monthly_average=0.0,
            trend_direction="stable",
            confidence_score=0.0,
            confidence_level="low",
            confidence_note="Low confidence: no historical expense transactions.",
            one_off_excluded_count=0,
            one_off_excluded_total=0.0,
            model_used="No Historical Transactions",
            model_comparison=[],
            category_forecasts=[],
            actual_vs_predicted=[],
        )

    stable_recurring_ids = _identify_stable_recurring_tx_ids(transactions)
    one_off_ids = _identify_one_off_spikes(transactions, stable_recurring_ids)

    raw_monthly: Dict[str, float] = defaultdict(float)
    core_monthly: Dict[str, float] = defaultdict(float)
    monthly_cat_core: Dict[str, Dict[str, float]] = defaultdict(lambda: defaultdict(float))
    monthly_cat_raw: Dict[str, Dict[str, float]] = defaultdict(lambda: defaultdict(float))
    cat_metadata: Dict[str, str] = {}

    one_off_total = 0.0
    for t in transactions:
        m_key = t.date.strftime("%Y-%m")
        raw_monthly[m_key] += t.amount
        c_name = t.category.name if t.category else "Uncategorized"
        c_color = t.category.color if t.category else "#6B7280"
        monthly_cat_raw[m_key][c_name] += t.amount
        cat_metadata[c_name] = c_color

        if t.id in one_off_ids:
            one_off_total += t.amount
        else:
            core_monthly[m_key] += t.amount
            monthly_cat_core[m_key][c_name] += t.amount

    sorted_months = sorted(raw_monthly.keys())
    raw_values = [raw_monthly[m] for m in sorted_months]
    use_core = bool(one_off_ids) and all(core_monthly.get(m, 0.0) > 0 for m in sorted_months)
    series = [core_monthly[m] for m in sorted_months] if use_core else raw_values
    cat_source = monthly_cat_core if use_core else monthly_cat_raw

    hist_avg = float(np.mean(series))
    n = len(sorted_months)

    if n == 1:
        pred_val = series[0]
        actual_vs_pred = [
            ActualVsPredictedItem(
                month_year=sorted_months[0],
                month_label=datetime.strptime(sorted_months[0], "%Y-%m").strftime("%b %Y"),
                actual_expense=round(raw_values[0], 2),
                predicted_expense=round(pred_val, 2),
                variance_amount=0.0,
                variance_percentage=0.0,
            )
        ]
        cat_forecasts = []
        total_m0 = sum(cat_source[sorted_months[0]].values())
        for c_name, amt in cat_source[sorted_months[0]].items():
            pct = (amt / total_m0 * 100) if total_m0 > 0 else 0.0
            cat_forecasts.append(CategoryForecast(
                category_name=c_name,
                category_color=cat_metadata.get(c_name, "#6B7280"),
                predicted_amount=round(amt, 2),
                percentage_of_total=round(pct, 2),
            ))
        cat_forecasts.sort(key=lambda x: x.predicted_amount, reverse=True)

        return ExpensePredictionResponse(
            predicted_next_month_expense=round(pred_val, 2),
            predicted_next_month_label=next_label,
            historical_monthly_average=round(hist_avg, 2),
            trend_direction="stable",
            confidence_score=0.25,
            confidence_level="low",
            confidence_note="Low confidence: only 1 month of expense data available.",
            one_off_excluded_count=len(one_off_ids) if use_core else 0,
            one_off_excluded_total=round(one_off_total, 2) if use_core else 0.0,
            model_used="Single-Month Baseline Projection",
            model_comparison=[],
            category_forecasts=cat_forecasts,
            actual_vs_predicted=actual_vs_pred,
        )

    # Walk-forward out-of-sample evaluation for t = 1 .. n-1
    eval_actuals = series[1:]
    naive_preds = [series[t - 1] for t in range(1, n)]
    ma3_preds = [float(np.mean(series[max(0, t - 3):t])) for t in range(1, n)]

    ridge_preds: List[float] = []
    for t in range(1, n):
        if t < 3:
            # Insufficient expanding-window pairs before t; fall back to prior average to avoid look-ahead leakage
            ridge_preds.append(float(np.mean(series[:t])))
        else:
            X_train = np.array([[j, series[j - 1], float(np.mean(series[max(0, j - 3):j]))] for j in range(1, t)])
            y_train = np.array([series[j] for j in range(1, t)])
            scaler = StandardScaler()
            X_scaled = scaler.fit_transform(X_train)
            reg = Ridge(alpha=5.0)
            reg.fit(X_scaled, y_train)
            feat = scaler.transform(np.array([[t, series[t - 1], float(np.mean(series[max(0, t - 3):t]))]]))
            p = float(reg.predict(feat)[0])
            prior_mean = float(np.mean(series[:t]))
            p = max(prior_mean * 0.5, min(max(series[:t]) * 1.4, p))
            ridge_preds.append(p)

    # Next-month candidate forecasts
    next_naive = float(series[-1])
    next_ma3 = float(np.mean(series[-3:] if n >= 3 else series))

    X_full = np.array([[j, series[j - 1], float(np.mean(series[max(0, j - 3):j]))] for j in range(1, n)])
    y_full = np.array([series[j] for j in range(1, n)])
    scaler_full = StandardScaler()
    X_full_scaled = scaler_full.fit_transform(X_full)
    ridge_full = Ridge(alpha=5.0)
    ridge_full.fit(X_full_scaled, y_full)
    next_feat = scaler_full.transform(np.array([[n, series[-1], next_ma3]]))
    raw_ridge_next = float(ridge_full.predict(next_feat)[0])
    next_ridge = max(hist_avg * 0.5, min(max(series) * 1.35, raw_ridge_next))

    naive_mae = _mae(eval_actuals, naive_preds)
    ma3_mae = _mae(eval_actuals, ma3_preds)
    ridge_mae = _mae(eval_actuals, ridge_preds)

    candidates = [
        {"key": "ridge", "name": "Scikit-Learn Ridge", "mae": ridge_mae, "next": next_ridge, "bt": ridge_preds},
        {"key": "naive", "name": "Same as Last Month", "mae": naive_mae, "next": next_naive, "bt": naive_preds},
        {"key": "ma3", "name": "3-Month Average", "mae": ma3_mae, "next": next_ma3, "bt": ma3_preds},
    ]

    # Guard against sparse linear extrapolation: require >= 4 months before Ridge can win selection
    eligible = candidates if n >= 4 else [c for c in candidates if c["key"] != "ridge"]
    winner = min(eligible, key=lambda c: c["mae"])

    predicted_expense = winner["next"]
    best_mae = winner["mae"]

    model_comparison = [
        ModelComparisonItem(
            model_name=c["name"],
            mae=round(c["mae"], 2),
            predicted_next_month=round(c["next"], 2),
            is_selected=(c["key"] == winner["key"]),
        )
        for c in candidates
    ]

    # Walk-forward backtest series (compare modeled baseline vs predicted)
    actual_vs_pred: List[ActualVsPredictedItem] = []
    for i, m_key in enumerate(sorted_months):
        m_label = datetime.strptime(m_key, "%Y-%m").strftime("%b %Y")
        act = series[i]
        pred_bt = act if i == 0 else max(0.0, winner["bt"][i - 1])
        diff = act - pred_bt
        diff_pct = (diff / act * 100) if act > 0 else 0.0
        actual_vs_pred.append(ActualVsPredictedItem(
            month_year=m_key,
            month_label=m_label,
            actual_expense=round(act, 2),
            predicted_expense=round(pred_bt, 2),
            variance_amount=round(diff, 2),
            variance_percentage=round(diff_pct, 2),
        ))

    if predicted_expense > hist_avg * 1.05:
        trend = "increasing"
    elif predicted_expense < hist_avg * 0.95:
        trend = "decreasing"
    else:
        trend = "stable"

    # Calibrated confidence score strictly reflecting sample size, MAE error, and volatility
    norm_mae = best_mae / max(hist_avg, 1e-6)
    cv = float(np.std(series) / max(hist_avg, 1e-6))
    raw_conf = max(0.10, min(0.94, 1.0 - (0.65 * norm_mae + 0.35 * cv)))

    if n < 4:
        confidence = round(max(0.20, min(0.42, raw_conf * 0.45)), 2)
        confidence_level = "low"
        base_note = f"Low confidence: only {n} months of history (6+ months recommended)"
    elif n < 6:
        confidence = round(max(0.30, min(0.66, raw_conf * 0.72)), 2)
        confidence_level = "medium" if confidence >= 0.50 else "low"
        base_note = f"{confidence_level.capitalize()} confidence: {n} months of history analyzed (6+ optimal)"
    else:
        confidence = round(max(0.25, min(0.92, raw_conf)), 2)
        confidence_level = "high" if confidence >= 0.72 else ("medium" if confidence >= 0.50 else "low")
        base_note = f"{confidence_level.capitalize()} confidence based on {n}-month walk-forward MAE"

    if use_core and one_off_ids:
        confidence_note = f"{base_note}; {len(one_off_ids)} one-off spike(s) (${one_off_total:,.2f}) excluded from trend."
    else:
        confidence_note = f"{base_note}."

    # Category allocations from core spending profile
    cat_weights: Dict[str, float] = defaultdict(float)
    total_recent_weight = 0.0
    for idx, m_key in enumerate(sorted_months[-3:]):
        w = idx + 1
        for c_name, amt in cat_source[m_key].items():
            cat_weights[c_name] += amt * w
        total_recent_weight += sum(cat_source[m_key].values()) * w

    category_forecasts: List[CategoryForecast] = []
    for c_name, weighted_amt in cat_weights.items():
        ratio = (weighted_amt / total_recent_weight) if total_recent_weight > 0 else 0.0
        allocated_amt = predicted_expense * ratio
        category_forecasts.append(CategoryForecast(
            category_name=c_name,
            category_color=cat_metadata.get(c_name, "#6B7280"),
            predicted_amount=round(allocated_amt, 2),
            percentage_of_total=round(ratio * 100, 2),
        ))
    category_forecasts.sort(key=lambda x: x.predicted_amount, reverse=True)

    return ExpensePredictionResponse(
        predicted_next_month_expense=round(predicted_expense, 2),
        predicted_next_month_label=next_label,
        historical_monthly_average=round(hist_avg, 2),
        trend_direction=trend,
        confidence_score=confidence,
        confidence_level=confidence_level,
        confidence_note=confidence_note,
        one_off_excluded_count=len(one_off_ids) if use_core else 0,
        one_off_excluded_total=round(one_off_total, 2) if use_core else 0.0,
        model_used=f"{winner['name']} (vs. Ridge / Baseline MAE)",
        model_comparison=model_comparison,
        category_forecasts=category_forecasts,
        actual_vs_predicted=actual_vs_pred,
    )


# ==========================================
# 2. Anomaly Detection Engine (Isolation Forest + Materiality Gates)
# ==========================================
def detect_spending_anomalies(user_id: int, db: Session) -> AnomalyDetectionResponse:
    transactions = db.query(Transaction).filter(
        Transaction.user_id == user_id,
        Transaction.type == "expense",
    ).order_by(Transaction.date.desc()).all()

    if not transactions:
        return AnomalyDetectionResponse(
            anomalies=[],
            total_anomalies_detected=0,
            total_transactions_analyzed=0,
            contamination_rate=0.08,
        )

    stable_recurring_ids = _identify_stable_recurring_tx_ids(transactions)
    amounts = np.array([t.amount for t in transactions], dtype=float)
    overall_median = float(np.median(amounts))
    overall_90th = float(np.percentile(amounts, 90)) if len(amounts) >= 5 else float(np.max(amounts))
    min_amount_threshold = max(35.0, overall_median * 1.25)

    cat_amounts: Dict[str, List[float]] = defaultdict(list)
    for t in transactions:
        c_name = t.category.name if t.category else "Uncategorized"
        cat_amounts[c_name].append(t.amount)
    cat_medians = {c: float(np.median(vals)) for c, vals in cat_amounts.items()}

    anomalies: List[AnomalyItem] = []

    if len(transactions) < 5:
        for t in transactions:
            if t.id in stable_recurring_ids or t.amount < min_amount_threshold:
                continue
            c_name = t.category.name if t.category else "Uncategorized"
            med = cat_medians.get(c_name, t.amount)
            ratio = t.amount / max(med, 1e-6)
            if ratio >= 2.5 and t.amount >= 100:
                score = min(0.95, round(0.55 + min(0.4, (ratio - 2.5) * 0.1), 2))
                reason = f"Amount of ${t.amount:.2f} is {ratio:.1f}x higher than your typical {c_name} median (${med:.2f})."
                anomalies.append(AnomalyItem(
                    transaction_id=t.id,
                    amount=round(t.amount, 2),
                    date=t.date.strftime("%Y-%m-%d"),
                    description=t.description,
                    category_name=c_name,
                    category_color=t.category.color if t.category else "#EF4444",
                    anomaly_score=score,
                    severity="high" if ratio >= 4.0 else "medium",
                    reason=reason,
                ))
    else:
        candidates = [t for t in transactions if t.id not in stable_recurring_ids]
        if len(candidates) >= 5:
            feature_matrix = []
            for t in candidates:
                c_name = t.category.name if t.category else "Uncategorized"
                med = cat_medians.get(c_name, t.amount)
                ratio = t.amount / max(med, 1e-6)
                dow = t.date.weekday()
                feature_matrix.append([math.log10(t.amount + 1.0), ratio, dow])

            X = np.array(feature_matrix)
            iso_forest = IsolationForest(contamination=0.08, random_state=42, n_estimators=100)
            preds = iso_forest.fit_predict(X)
            scores = iso_forest.decision_function(X)
            eval_rows = list(zip(candidates, preds, scores))
        else:
            eval_rows = [(t, 1, 0.0) for t in candidates]

        for t, pred, score in eval_rows:
            c_name = t.category.name if t.category else "Uncategorized"
            med = cat_medians.get(c_name, t.amount)
            ratio = t.amount / max(med, 1e-6)
            global_ratio = t.amount / max(overall_median, 1e-6)

            # Enforce minimum amount & meaningful statistical deviation (eliminates low-score noise)
            if t.amount < min_amount_threshold:
                continue

            deviation_signal = min(0.75, max(0.0, (max(ratio, global_ratio) - 1.5) / 5.5))
            iforest_margin = max(0.0, float(-score)) * 2.5 if pred == -1 else 0.0
            norm_score = round(min(0.99, iforest_margin + deviation_signal), 2)

            strong_deviation = (ratio >= 2.2) or (t.amount >= overall_90th and global_ratio >= 2.2)
            if norm_score < 0.35 or not (pred == -1 or strong_deviation):
                continue
            if not strong_deviation:
                continue

            if ratio >= 3.0:
                reason = f"Amount of ${t.amount:.2f} is {ratio:.1f}x higher than your {c_name} median (${med:.2f})."
            elif ratio >= 2.2:
                reason = f"Amount of ${t.amount:.2f} is {ratio:.1f}x above your normal {c_name} spend (${med:.2f})."
            else:
                reason = f"This ${t.amount:.2f} expense is {global_ratio:.1f}x your overall median spend (${overall_median:.2f})."

            severity = "high" if (ratio >= 3.5 or (t.amount >= overall_90th and global_ratio >= 3.0)) else "medium"
            anomalies.append(AnomalyItem(
                transaction_id=t.id,
                amount=round(t.amount, 2),
                date=t.date.strftime("%Y-%m-%d"),
                description=t.description,
                category_name=c_name,
                category_color=t.category.color if t.category else "#EF4444",
                anomaly_score=norm_score,
                severity=severity,
                reason=reason,
            ))

    anomalies.sort(key=lambda x: x.amount, reverse=True)
    return AnomalyDetectionResponse(
        anomalies=anomalies,
        total_anomalies_detected=len(anomalies),
        total_transactions_analyzed=len(transactions),
        contamination_rate=0.08,
    )


# ==========================================
# 3. Spending Behavior Clustering (K-Means with Unique Personas)
# ==========================================
def cluster_spending_behavior(user_id: int, db: Session) -> ClusteringResponse:
    transactions = db.query(Transaction).filter(
        Transaction.user_id == user_id,
        Transaction.type == "expense",
    ).all()

    if len(transactions) < 4:
        total_spent = sum(t.amount for t in transactions)
        avg = total_spent / len(transactions) if transactions else 0.0
        return ClusteringResponse(
            clusters=[
                ClusterProfile(
                    cluster_id=0,
                    name="The Emerging Spender",
                    description="Initial baseline segment based on your early transaction history.",
                    transaction_count=len(transactions),
                    total_spent=round(total_spent, 2),
                    avg_amount=round(avg, 2),
                    percentage_of_total_spend=100.0,
                    key_characteristics=[
                        "Developing baseline data",
                        f"Average expense: ${avg:.2f}",
                        "Add more transactions to unlock multi-cluster segmentation",
                    ],
                )
            ],
            total_clusters=1,
            dominant_cluster="The Emerging Spender",
            summary_insight="Your spending profile will automatically segment into detailed clusters as more transactions are recorded.",
        )

    feature_rows = []
    total_spent_all = 0.0
    for t in transactions:
        total_spent_all += t.amount
        c_name = (t.category.name if t.category else "").lower()
        is_disc = 1.0 if any(kw in c_name for kw in DISCRETIONARY_KEYWORDS) else 0.0
        is_wknd = 1.0 if t.date.weekday() in (5, 6) else 0.0
        feature_rows.append([math.log10(t.amount + 1.0), is_wknd, is_disc])

    X = np.array(feature_rows)
    scaler = StandardScaler()
    X_scaled = scaler.fit_transform(X)

    k = min(3, len(transactions) // 2)
    kmeans = KMeans(n_clusters=k, random_state=42, n_init=10)
    labels = kmeans.fit_predict(X_scaled)

    cluster_groups: Dict[int, List[Transaction]] = defaultdict(list)
    for idx, lbl in enumerate(labels):
        cluster_groups[int(lbl)].append(transactions[idx])

    raw_stats = []
    for c_id, subset_tx in cluster_groups.items():
        count = len(subset_tx)
        spent = sum(t.amount for t in subset_tx)
        avg_amt = spent / count if count > 0 else 0.0
        pct_spend = (spent / total_spent_all * 100) if total_spent_all > 0 else 0.0
        weekend_ratio = sum(1 for t in subset_tx if t.date.weekday() in (5, 6)) / count
        disc_ratio = sum(
            1 for t in subset_tx if any(kw in (t.category.name if t.category else "").lower() for kw in DISCRETIONARY_KEYWORDS)
        ) / count
        essential_ratio = sum(
            1 for t in subset_tx if any(kw in f"{t.category.name if t.category else ''} {t.description}".lower() for kw in ESSENTIAL_KEYWORDS)
        ) / count

        raw_stats.append({
            "c_id": c_id,
            "count": count,
            "spent": spent,
            "avg_amt": avg_amt,
            "pct_spend": pct_spend,
            "weekend_ratio": weekend_ratio,
            "disc_ratio": disc_ratio,
            "essential_ratio": essential_ratio,
        })

    # Rank-order candidates to assign strictly unique persona labels per cluster
    persona_catalog = [
        (
            "Major Fixed & Essential Spender",
            "High-value recurring commitments such as housing, utilities, insurance, and core living bills.",
            lambda s: (s["essential_ratio"] * 3.0) + min(2.0, s["avg_amt"] / 500.0) - s["disc_ratio"],
            lambda s: [
                f"Essential commitments averaging ${s['avg_amt']:,.2f} per charge",
                f"Represents {s['pct_spend']:.1f}% of your total outflow ({s['count']} txns)",
                "Anchored in scheduled housing, utilities, and household obligations",
            ],
        ),
        (
            "Big-Ticket Lifestyle & Travel Spender",
            "Concentrated large discretionary purchases including flights, hardware, dining, and upgrades.",
            lambda s: (s["disc_ratio"] * 2.5) + min(2.5, s["avg_amt"] / 400.0) + (0.5 * s["weekend_ratio"]),
            lambda s: [
                f"High-ticket discretionary buys averaging ${s['avg_amt']:,.2f}",
                f"Accounts for {s['pct_spend']:.1f}% of total spending ({s['count']} txns)",
                "Opportunity: Pre-fund major travel and gear goals separately",
            ],
        ),
        (
            "The Weekend Social & Dining Spender",
            "Leisure, dining, and social experiences skewed toward weekends and social evenings.",
            lambda s: (s["weekend_ratio"] * 3.0) + s["disc_ratio"],
            lambda s: [
                f"{s['weekend_ratio'] * 100:.0f}% of cluster charges occur on weekends",
                f"Average social/lifestyle ticket of ${s['avg_amt']:,.2f}",
                "Opportunity: Set a dedicated weekend leisure envelope",
            ],
        ),
        (
            "The High-Volume Micro-Spender",
            "Frequent low-ticket transactions like cafes, rideshares, and streaming memberships.",
            lambda s: max(0.0, 2.5 - (s["avg_amt"] / 60.0)) + min(1.5, s["count"] / 10.0),
            lambda s: [
                f"{s['count']} smaller charges averaging ${s['avg_amt']:,.2f}",
                f"Cumulative share: {s['pct_spend']:.1f}% of total outflow",
                "Opportunity: Bundle recurring micro-purchases and trim unused subs",
            ],
        ),
        (
            "The Steady Everyday Spender",
            "Balanced, routine weekday and household living expenses with predictable cadence.",
            lambda s: 1.5 - abs(s["weekend_ratio"] - 0.3) - abs(s["disc_ratio"] - 0.5),
            lambda s: [
                f"Routine transactions averaging ${s['avg_amt']:,.2f}",
                f"{s['pct_spend']:.1f}% of total spend across {s['count']} transactions",
                "Predictable day-to-day cadence with low volatility",
            ],
        ),
    ]

    # Sort clusters by total_spent desc for assignment priority, guarantee distinct names
    raw_stats.sort(key=lambda s: s["spent"], reverse=True)
    used_names: Set[str] = set()
    clusters: List[ClusterProfile] = []

    for s in raw_stats:
        available = [p for p in persona_catalog if p[0] not in used_names]
        if available:
            best_persona = max(available, key=lambda p: p[2](s))
            name, desc, _, char_fn = best_persona
            chars = char_fn(s)
        else:
            name = f"Balanced Spending Segment #{s['c_id'] + 1}"
            desc = "Secondary transaction cluster segmented by K-Means behavior."
            chars = [
                f"Average ticket of ${s['avg_amt']:,.2f} across {s['count']} txns",
                f"Accounts for {s['pct_spend']:.1f}% of total outflow",
            ]
        used_names.add(name)

        clusters.append(ClusterProfile(
            cluster_id=s["c_id"],
            name=name,
            description=desc,
            transaction_count=s["count"],
            total_spent=round(s["spent"], 2),
            avg_amount=round(s["avg_amt"], 2),
            percentage_of_total_spend=round(s["pct_spend"], 2),
            key_characteristics=chars,
        ))

    clusters.sort(key=lambda x: x.total_spent, reverse=True)
    dominant = clusters[0].name if clusters else "Balanced"
    insight = (
        f"Your highest financial outflow is driven by '{dominant}', "
        f"which accounts for {clusters[0].percentage_of_total_spend:.1f}% of total spending."
    )

    return ClusteringResponse(
        clusters=clusters,
        total_clusters=len(clusters),
        dominant_cluster=dominant,
        summary_insight=insight,
    )


# =====================================================================
# NEW: Interactive "What-If" Scenario Simulation Engine
# =====================================================================
def simulate_budget_scenario(
    user_id: int,
    req: SimulationRequest,
    db: Session,
) -> SimulationResponse:
    """
    Simulates budget reductions and income adjustments on top of the
    ML forecast, estimating savings velocity and goal acceleration.
    """
    baseline_pred = predict_next_month_expenses(user_id=user_id, db=db)
    base_expense = baseline_pred.predicted_next_month_expense

    income_txs = db.query(Transaction).filter(
        Transaction.user_id == user_id,
        Transaction.type == "income",
    ).all()
    if income_txs:
        monthly_inc_dict: Dict[str, float] = defaultdict(float)
        for t in income_txs:
            monthly_inc_dict[t.date.strftime("%Y-%m")] += t.amount
        base_income = float(np.mean(list(monthly_inc_dict.values())))
    else:
        base_income = max(base_expense * 1.25, 4000.0)

    total_cuts = 0.0
    for fc in baseline_pred.category_forecasts:
        c_name = fc.category_name.lower()
        if "dining" in c_name or "food" in c_name:
            total_cuts += fc.predicted_amount * (req.dining_cut_pct / 100.0)
        elif "shopping" in c_name or "gadget" in c_name:
            total_cuts += fc.predicted_amount * (req.shopping_cut_pct / 100.0)
        elif "entertainment" in c_name or "leisure" in c_name or "subscription" in c_name:
            total_cuts += fc.predicted_amount * (req.entertainment_cut_pct / 100.0)

    sim_expense = max(base_expense - total_cuts, 0.0)
    sim_income = max(base_income + req.income_change, 0.0)

    base_savings = base_income - base_expense
    sim_savings = sim_income - sim_expense

    monthly_boost = sim_savings - base_savings
    annual_boost = monthly_boost * 12.0

    base_rate = (base_savings / base_income * 100.0) if base_income > 0 else 0.0
    sim_rate = (sim_savings / sim_income * 100.0) if sim_income > 0 else 0.0

    target_fund = 10000.0
    base_months = (target_fund / base_savings) if base_savings > 0 else 999.0
    sim_months = (target_fund / sim_savings) if sim_savings > 0 else 999.0
    months_saved = max(0.0, round(base_months - sim_months, 1)) if base_months < 999.0 and sim_months < 999.0 else 0.0

    rec_parts = []
    if total_cuts > 0:
        rec_parts.append(f"Cutting non-essentials saves ${total_cuts:,.2f}/mo.")
    if req.income_change > 0:
        rec_parts.append(f"Income boost adds ${req.income_change:,.2f}/mo.")
    if not rec_parts:
        rec = "Adjust the sliders to see how small daily habits compound into thousands of dollars in annual wealth."
    else:
        rec = f"{' '.join(rec_parts)} This lifts your savings rate from {base_rate:.1f}% to {sim_rate:.1f}%!"

    return SimulationResponse(
        baseline_predicted_expense=round(base_expense, 2),
        simulated_expense=round(sim_expense, 2),
        monthly_savings_boost=round(monthly_boost, 2),
        annual_savings_boost=round(annual_boost, 2),
        baseline_savings_rate=round(base_rate, 1),
        simulated_savings_rate=round(sim_rate, 1),
        months_saved_to_10k_goal=months_saved,
        ai_recommendation=rec,
    )
