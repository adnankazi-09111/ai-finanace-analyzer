import re
from typing import Dict, Any, List, Optional
from sqlalchemy.orm import Session

from finance_app.models.user import User
from finance_app.models.transaction import Transaction
from finance_app.schemas.chat import (
    FinancialInsightsResponse,
    InsightItem,
    ChatQueryResponse
)
from finance_app.services.analytics_engine import (
    get_dashboard_summary,
    get_category_breakdown,
    get_monthly_cashflow
)
from finance_app.services.ml_engine import (
    predict_next_month_expenses,
    detect_spending_anomalies
)

# ==========================================
# 1. AI Insights Generation Engine
# ==========================================
def generate_financial_insights(user: User, db: Session) -> FinancialInsightsResponse:
    """
    Synthesizes multi-dimensional analytics and ML forecasts into
    a financial health score, executive summary, and actionable recommendations.
    """
    summary = get_dashboard_summary(user=user, db=db)
    categories = get_category_breakdown(user_id=user.id, db=db)
    prediction = predict_next_month_expenses(user_id=user.id, db=db)
    curr = user.currency

    # Calculate Financial Health Score (0 - 100)
    score = 50
    # Savings Rate contribution (up to +30 pts)
    if summary.savings_rate_percentage > 0:
        score += min(30, int(summary.savings_rate_percentage * 0.6))
    elif summary.total_expenses > summary.total_income:
        score -= 25

    # Month over Month expense control (+10 or -10 pts)
    if summary.mom_expense_change_pct is not None:
        if summary.mom_expense_change_pct < -5.0:
            score += 10  # Reduced spending
        elif summary.mom_expense_change_pct > 20.0:
            score -= 10  # Significant surge

    # Net savings positivity (+10 pts)
    if summary.net_savings > 0:
        score += 10

    health_score = max(10, min(100, score))
    if health_score >= 85:
        grade = "A"
    elif health_score >= 70:
        grade = "B"
    elif health_score >= 50:
        grade = "C"
    else:
        grade = "D"

    # Identify top category & potential savings
    top_cat_name = categories[0].category_name if categories else "None"
    top_cat_amount = categories[0].total_amount if categories else 0.0

    # Calculate potential monthly savings (15% reduction in top discretionary categories)
    potential_savings = 0.0
    for cat in categories:
        if cat.category_name.lower() in ["food & dining", "entertainment & leisure", "shopping & gadgets"]:
            potential_savings += cat.total_amount * 0.15

    potential_savings = round(potential_savings, 2)
    insights: List[InsightItem] = []

    # Insight 1: Savings Achievement or Deficit
    if summary.savings_rate_percentage >= 20.0:
        insights.append(InsightItem(
            type="achievement",
            title="Healthy Savings Rate",
            description=f"You are saving {summary.savings_rate_percentage:.1f}% of your total income ({curr} {summary.net_savings:,.2f} net savings).",
            metric=f"{summary.savings_rate_percentage:.1f}%",
            actionable_recommendation="Maintain this momentum! Consider directing surplus savings into diversified index funds or an emergency buffer."
        ))
    elif summary.total_expenses > summary.total_income:
        insights.append(InsightItem(
            type="warning",
            title="Cash Flow Deficit",
            description=f"Your expenses exceed your income by {curr} {abs(summary.net_savings):,.2f}.",
            metric=f"-{curr} {abs(summary.net_savings):,.2f}",
            actionable_recommendation="Implement a 50/30/20 budget immediately and identify non-essential subscriptions to pause this month."
        ))

    # Insight 2: Top Spending Concentration
    if categories:
        top_cat = categories[0]
        if top_cat.percentage_of_total >= 30.0:
            insights.append(InsightItem(
                type="warning",
                title=f"High Concentration in {top_cat.category_name}",
                description=f"{top_cat.category_name} represents {top_cat.percentage_of_total:.1f}% ({curr} {top_cat.total_amount:,.2f}) of your total outflow.",
                metric=f"{top_cat.percentage_of_total:.1f}%",
                actionable_recommendation=f"Review individual purchases in {top_cat.category_name}. Trimming 10% can recover {curr} {top_cat.total_amount * 0.10:,.2f}."
            ))

    # Insight 3: Potential Savings Opportunity
    if potential_savings > 20.0:
        insights.append(InsightItem(
            type="opportunity",
            title="Actionable Monthly Savings Opportunity",
            description=f"Trimming 15% across dining, shopping, and entertainment creates substantial recurring room.",
            metric=f"+{curr} {potential_savings:,.2f}/mo",
            actionable_recommendation=f"Setting a monthly cap on discretionary orders could free up approximately {curr} {potential_savings:,.2f} per month."
        ))

    # Insight 4: ML Forecast Outlook
    if prediction.predicted_next_month_expense > 0:
        direction_phrase = "projected to increase" if prediction.trend_direction == "increasing" else "projected to remain stable or decrease"
        insights.append(InsightItem(
            type="tip",
            title="Predictive AI Forecast",
            description=f"Our Ridge time-series model projects your next month's outflow at {curr} {prediction.predicted_next_month_expense:,.2f} ({direction_phrase}).",
            metric=f"{curr} {prediction.predicted_next_month_expense:,.2f}",
            actionable_recommendation="Use this predicted threshold as your hard monthly spending limit to protect your net savings target."
        ))

    summary_text = (
        f"Your financial health score is {health_score}/100 (Grade {grade}). "
        f"You have recorded {curr} {summary.total_income:,.2f} in total income and {curr} {summary.total_expenses:,.2f} in total expenses, "
        f"yielding a net savings rate of {summary.savings_rate_percentage:.1f}%. "
        f"Your primary spending category is {top_cat_name}."
    )

    return FinancialInsightsResponse(
        executive_summary=summary_text,
        health_score=health_score,
        health_grade=grade,
        top_spending_category=top_cat_name,
        top_spending_amount=round(top_cat_amount, 2),
        potential_monthly_savings=potential_savings,
        insights=insights
    )

# ==========================================
# 2. Grounded Financial Conversational Chatbot
# ==========================================
def process_chat_query(user: User, query_text: str, db: Session) -> ChatQueryResponse:
    """
    Answers user natural-language questions by grounding responses in their
    authentic transaction history and financial calculations (zero hallucination).
    """
    q = query_text.strip().lower()
    curr = user.currency

    summary = get_dashboard_summary(user=user, db=db)
    categories = get_category_breakdown(user_id=user.id, db=db)
    prediction = predict_next_month_expenses(user_id=user.id, db=db)
    anomalies_res = detect_spending_anomalies(user_id=user.id, db=db)

    # 0. Intent: PDF_STATEMENT & INDIVIDUAL FINANCIAL DOSSIER
    is_pdf_query = (
        any(p in q for p in ["pdf", "statement", "export report", "print report"]) or
        (("income" in q or "expanse" in q or "expense" in q) and any(w in q for w in ["pdf", "format", "download", "document", "print"]))
    )
    if is_pdf_query:
        top_3_cats = ", ".join([f"**{c.category_name}** ({curr} {c.total_amount:,.2f})" for c in categories[:3]]) if categories else "None"
        reply = (
            f"### 📄 Individual Income & Expense Statement\n\n"
            f"Here is the verified financial summary for **{user.full_name}**:\n\n"
            f"- 💵 **Total Individual Income:** {curr} {summary.total_income:,.2f}\n"
            f"- 💳 **Total Individual Expenses:** {curr} {summary.total_expenses:,.2f}\n"
            f"- 📈 **Net Surplus / Savings:** {curr} {summary.net_savings:,.2f}\n"
            f"- 🎯 **Savings Rate:** {summary.savings_rate_percentage:.1f}%\n"
            f"- 📊 **Top Spending Categories:** {top_3_cats}\n\n"
            f"**Your PDF Statement is ready for export:**\n\n"
            f"- 📥 [Download Official PDF Document (.pdf)](/api/analytics/export/pdf)\n"
            f"- 🖨️ [Open & Print Certified Statement (Save as PDF)](/api/analytics/report/html?autoprint=true)"
        )
        return ChatQueryResponse(
            reply=reply,
            intent="PDF_STATEMENT",
            context_data={
                "total_income": summary.total_income,
                "total_expenses": summary.total_expenses,
                "net_savings": summary.net_savings,
                "savings_rate": summary.savings_rate_percentage,
                "pdf_url": "/api/analytics/export/pdf",
                "html_url": "/api/analytics/report/html?autoprint=true"
            },
            suggested_followups=[
                "Where am I spending the most?",
                "How much did I save this month?",
                "Predict my next month's spending"
            ]
        )

    # 1. Intent: TOP_SPENDING
    elif any(p in q for p in ["where am i spending", "spend the most", "highest spend", "top category", "biggest expense", "what do i spend most on", "most expensive category"]):
        if not categories:
            reply = "You don't have any recorded expense transactions yet. Add or import transactions to analyze your spending."
            top_cat = "None"
            top_amt = 0.0
        else:
            top = categories[0]
            top_cat = top.category_name
            top_amt = top.total_amount
            reply = (
                f"You are spending the most on **{top.category_name}**, with a total of **{curr} {top.total_amount:,.2f}**. "
                f"This represents **{top.percentage_of_total:.1f}%** of your total expenses across {top.transaction_count} transactions."
            )
            if len(categories) > 1:
                second = categories[1]
                reply += f" Your second highest category is **{second.category_name}** at {curr} {second.total_amount:,.2f} ({second.percentage_of_total:.1f}%)."

        return ChatQueryResponse(
            reply=reply,
            intent="TOP_SPENDING",
            context_data={"category": top_cat, "amount": top_amt},
            suggested_followups=[
                "How much did I save this month?",
                "How can I reduce my monthly expenses?",
                "Predict my next month's spending"
            ]
        )

    # 2. Intent: SAVINGS
    elif any(p in q for p in ["how much did i save", "saved this month", "my savings", "savings rate", "how much savings", "current balance", "net savings"]):
        reply = (
            f"Here is your savings breakdown:\n\n"
            f"- **Total Net Savings:** {curr} {summary.net_savings:,.2f}\n"
            f"- **Savings Rate:** {summary.savings_rate_percentage:.1f}%\n"
            f"- **Current Month Income:** {curr} {summary.current_month_income:,.2f}\n"
            f"- **Current Month Expenses:** {curr} {summary.current_month_expenses:,.2f}\n"
            f"- **Current Month Net Savings:** {curr} {summary.current_month_savings:,.2f}\n\n"
        )
        if summary.savings_rate_percentage >= 20.0:
            reply += "🎯 Great job! Your savings rate exceeds the recommended 20% benchmark."
        else:
            reply += "💡 Tip: Targeting a 20% savings rate can help build a robust 6-month emergency reserve."

        return ChatQueryResponse(
            reply=reply,
            intent="SAVINGS",
            context_data={
                "net_savings": summary.net_savings,
                "savings_rate": summary.savings_rate_percentage,
                "monthly_savings": summary.current_month_savings
            },
            suggested_followups=[
                "Where am I spending the most?",
                "How can I reduce my monthly expenses?",
                "Which category increased the most?"
            ]
        )

    # 3. Intent: CATEGORY_INCREASE
    elif any(p in q for p in ["which category increased", "increased the most", "biggest increase", "spending surge", "where did costs go up", "more this month"]):
        if summary.mom_expense_change_pct is not None:
            pct_str = f"+{summary.mom_expense_change_pct:.1f}%" if summary.mom_expense_change_pct > 0 else f"{summary.mom_expense_change_pct:.1f}%"
            reply = (
                f"Overall, your expenses changed by **{pct_str}** compared to the previous month. "
            )
            if categories:
                top_cat = categories[0]
                reply += f"The category with the largest total footprint driving your outflow is **{top_cat.category_name}** at {curr} {top_cat.total_amount:,.2f}."
        else:
            reply = "You currently have data for one primary month. Add transactions across multiple months to unlock Month-over-Month category surge analysis."

        return ChatQueryResponse(
            reply=reply,
            intent="CATEGORY_INCREASE",
            context_data={"mom_change": summary.mom_expense_change_pct},
            suggested_followups=[
                "Predict my next month's spending",
                "Where am I spending the most?",
                "Are there any unusual transactions?"
            ]
        )

    # 4. Intent: REDUCE_EXPENSES
    elif any(p in q for p in ["how can i reduce", "cut expenses", "saving opportunities", "how to save", "save more", "tips to save", "reduce my monthly"]):
        disc_cats = [c for c in categories if any(kw in c.category_name.lower() for kw in ["dining", "food", "entertainment", "shopping"])]
        if disc_cats:
            pot_savings = sum(c.total_amount * 0.15 for c in disc_cats)
            cat_list = ", ".join([f"**{c.category_name}** ({curr} {c.total_amount:,.2f})" for c in disc_cats[:3]])
            reply = (
                f"Based on your actual spending patterns, here are high-impact ways to cut expenses:\n\n"
                f"1. **Discretionary Trimming:** Your top discretionary areas are {cat_list}. "
                f"Reducing these by just 15% would save approximately **{curr} {pot_savings:,.2f}** per month.\n"
                f"2. **Recurring Subscriptions:** Check your recurring expenses for streaming or SaaS services you rarely use.\n"
                f"3. **Targeted Daily Cap:** Focus on micro-expenses under {curr} 30.00, which quietly accumulate over 30 days.\n"
                f"4. **50/30/20 Rule:** Structure your net income into 50% Essentials, 30% Lifestyle/Wants, and 20% Savings."
            )
        else:
            reply = (
                f"To reduce your monthly expenses:\n\n"
                f"1. Target a 50/30/20 budget: 50% Essentials, 30% Lifestyle, 20% Savings.\n"
                f"2. Your current total expense is **{curr} {summary.total_expenses:,.2f}**. Aim to cap non-essentials to 30% of your income.\n"
                f"3. Review your largest single transactions for immediate renegotiation opportunities."
            )

        return ChatQueryResponse(
            reply=reply,
            intent="REDUCE_EXPENSES",
            context_data={"total_expenses": summary.total_expenses},
            suggested_followups=[
                "Where am I spending the most?",
                "How much did I save this month?",
                "Predict my next month's spending"
            ]
        )

    # 5. Intent: PREDICTION
    elif any(p in q for p in ["predict", "forecast", "next month", "how much will i spend", "future spending", "next month's spending"]):
        if prediction.predicted_next_month_expense > 0:
            top_pred_cat = prediction.category_forecasts[0].category_name if prediction.category_forecasts else "General"
            reply = (
                f"🔮 **Next Month Spending Forecast ({prediction.predicted_next_month_label}):**\n\n"
                f"- **Predicted Total Outflow:** **{curr} {prediction.predicted_next_month_expense:,.2f}**\n"
                f"- **Historical Monthly Average:** {curr} {prediction.historical_monthly_average:,.2f}\n"
                f"- **Spending Trajectory:** **{prediction.trend_direction.capitalize()}**\n"
                f"- **Model Confidence:** {prediction.confidence_level.capitalize()} ({int(prediction.confidence_score * 100)}%)\n"
                f"- **Primary Projected Category:** {top_pred_cat}\n\n"
                f"{prediction.confidence_note} Evaluated Ridge alongside Last-Month and 3-Month Average baselines via walk-forward MAE."
            )
        else:
            reply = "I need at least a few recorded transactions to generate a statistically reliable expense projection."

        return ChatQueryResponse(
            reply=reply,
            intent="PREDICTION",
            context_data={
                "predicted_amount": prediction.predicted_next_month_expense,
                "label": prediction.predicted_next_month_label,
                "confidence": prediction.confidence_score
            },
            suggested_followups=[
                "How can I reduce my monthly expenses?",
                "Where am I spending the most?",
                "How much did I save this month?"
            ]
        )

    # 6. Intent: ANOMALIES
    elif any(p in q for p in ["unusual", "anomalies", "suspicious", "strange charges", "outlier", "weird"]):
        if anomalies_res.anomalies:
            top_outlier = anomalies_res.anomalies[0]
            reply = (
                f"⚠️ Our Scikit-Learn Isolation Forest flagged **{anomalies_res.total_anomalies_detected} unusual transactions**.\n\n"
                f"**Most Significant Anomaly:**\n"
                f"- **Merchant/Details:** {top_outlier.description}\n"
                f"- **Amount:** **{curr} {top_outlier.amount:,.2f}** ({top_outlier.category_name})\n"
                f"- **Date:** {top_outlier.date}\n"
                f"- **AI Explanation:** {top_outlier.reason}"
            )
        else:
            reply = "✅ Great news! Our Isolation Forest anomaly detector did not identify any unusual or outlier transactions in your recent spending."

        return ChatQueryResponse(
            reply=reply,
            intent="ANOMALIES",
            context_data={"anomaly_count": anomalies_res.total_anomalies_detected},
            suggested_followups=[
                "Where am I spending the most?",
                "Predict my next month's spending",
                "How much did I save this month?"
            ]
        )

    # 7. Default / General Financial Summary
    else:
        top_cat = categories[0].category_name if categories else "None"
        reply = (
            f"Here is a summary of your financial intelligence overview:\n\n"
            f"- **Total Income:** {curr} {summary.total_income:,.2f}\n"
            f"- **Total Expenses:** {curr} {summary.total_expenses:,.2f}\n"
            f"- **Net Balance:** {curr} {summary.net_savings:,.2f} ({summary.savings_rate_percentage:.1f}% savings rate)\n"
            f"- **Primary Expense Category:** **{top_cat}**\n\n"
            f"You can ask me specific questions like:\n"
            f"• *Where am I spending the most?*\n"
            f"• *How much did I save this month?*\n"
            f"• *Predict my next month's spending*\n"
            f"• *How can I reduce my monthly expenses?*"
        )

        return ChatQueryResponse(
            reply=reply,
            intent="GENERAL_SUMMARY",
            context_data={
                "total_income": summary.total_income,
                "total_expenses": summary.total_expenses,
                "net_savings": summary.net_savings
            },
            suggested_followups=[
                "Where am I spending the most?",
                "How much did I save this month?",
                "Predict my next month's spending"
            ]
        )
