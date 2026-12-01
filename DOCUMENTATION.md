# FinanceAI — AI-Powered Personal Finance Analyzer

> **Official Technical & Product Documentation**  
> **Created & Engineered by:** **Adnan Kazi**  
> **Version:** `2.0.0` • **Backend:** FastAPI + SQLAlchemy 2.0 + Scikit-Learn • **3D Spatial Engine:** Three.js Custom GLSL WebGL + Chart.js

---

## Executive Summary

**FinanceAI (AI-Powered Personal Finance Analyzer)** is a full-stack, multi-tenant personal financial intelligence platform designed and developed by **Adnan Kazi**. It combines deterministic financial accounting, interactive **3D WebGL visualizations**, classical **Scikit-Learn machine learning pipelines**, multi-format bank statement ingestion, tax-deductible write-off tracking, and a voice-enabled **grounded AI financial assistant** inside a unified dark/light glassmorphic workspace.

---

## Live Application Showcase

### 1. Spatial 3D Landing Portal & Authentication Studio

The public entry point (`/login.html` / `/showcase`) opens with an interactive full-viewport Three.js WebGL plasma energy sphere driven by 3D Simplex Noise and Fractional Brownian Motion (`fbmNoise`) shaders. Users can drag to orbit, trigger wave pulses on click, switch telemetry modes (**Equilibrium**, **Forecast Surge**, **Anomaly Spike**, **Compound Flow**), pause 3D motion cleanly, or launch the native top-layer `<dialog id="auth-dialog">` authentication studio (including **Instant Demo Access** with preloaded portfolio data).

![FinanceAI 3D Spatial Landing Showcase](./docs/screenshots/01_3d_landing_showcase.png)

---

### 2. Overview Dashboard, 3D Neural Wealth Core & KPIs

Upon authentication, the Overview Dashboard computes headline KPIs across the user's ledger (`Total Income`, `Total Expenses`, `Net Savings`, `Savings Rate %`, and Month-over-Month momentum deltas) alongside the interactive **3D Neural Wealth Core**, dynamic multi-currency converter (`USD`, `INR`, `EUR`, `GBP`, `CAD`, `AUD`, `JPY`), and one-click statement exports (`.pdf`, `.xlsx`, printable HTML dossier, and Tax Deduction report).

![Overview Dashboard with 3D Neural Wealth Core and Executive KPIs](./docs/screenshots/02_overview_dashboard.png)

---

### 3. Interactive 3D Financial Charts & Voice-Enabled 3D AI Assistant

Every chart supports toggling between clean 2D Chart.js canvases and interactive **3D WebGL visualizations** (draggable 3D monthly cashflow bars, 3D exploded category donuts, 3D velocity ribbons, and 3D dual-tube ML backtesting curves). Floating in the bottom-right corner is a 3D plasma orb FAB that opens the **3D Financial AI Core** assistant drawer with Web Speech API voice input/read-aloud, dynamic quick-prompt chips, and grounded database-backed answers.

![Interactive 3D Monthly Cashflow Bars and 3D AI Financial Core Chat Drawer](./docs/screenshots/03_3d_charts_and_ai_chat.png)

---

### 4. Transactions Ledger, Multi-Format CSV Importer & Receipt Scanner

The Transactions module supports paginated filtering by keyword, type (`income` / `expense`), category, date range, and **Tax Deductible** status. Its intelligent CSV importer (`csv_parser.py`) auto-sniffs column synonyms across varied bank exports (`Date`, `Posted Date`, `Debit`, `Credit`, `Memo`, `Payee`), strips currency formatting, infers categories from merchant keywords, and guards against duplicate imports using `(date, amount, type, normalized_description)` signatures. Users can also scan `.pdf`, `.txt`, `.csv`, or image receipts via `/api/transactions/scan-receipt` to prefill transaction forms automatically.

![Transactions Ledger with Filtering, Tax Tagging, and CSV Tools](./docs/screenshots/04_transactions_ledger.png)

---

### 5. Savings Goals & Velocity Completion Forecaster

Users can define financial targets (e.g., Emergency Fund, Travel, Hardware Upgrades), top up balances incrementally, and monitor completion progress. The backend calculates monthly savings velocity from historical net cash flow to project realistic completion dates and track whether each goal is `AHEAD OF TARGET` or `ON TRACK`.

![Savings Goals Tracker with Velocity-Projected Completion Dates](./docs/screenshots/05_savings_goals.png)

---

### 6. Subscriptions & Bills ("Silent Money Leak" Hunter)

The Recurring Subscription Manager enforces strict cadence verification (`evaluate_recurring_subscription`): it requires repeated charges at regular billing intervals with similar amounts (while still detecting month-over-month **Price Hike alerts**), excluding one-off purchases such as hardware workstations. Paired with custom user-tracked bills (`SubscriptionStatus`), it quantifies monthly burn and lets users toggle **Simulate Cancel** to preview reclaimed annual cash flow.

![Recurring Bills, Price Hike Detection, and Cancellation Simulator](./docs/screenshots/06_subscriptions_hunter.png)

---

### 7. Machine Learning Forecasting & Interactive "What-If" Simulator

Before forecasting next-month expenses, `ml_engine.py` isolates extreme non-recurring one-off spikes so capital purchases don't inflate recurring baselines, then runs strict walk-forward out-of-sample backtesting comparing **Scikit-Learn `Ridge`**, **Same as Last Month**, and **3-Month Average** using **MAE** (`Mean Absolute Error`). Confidence is calibrated honestly from sample size and error variance—displaying **`Low Confidence`** when fewer than 6 months of history exist—above the real-time **Interactive "What-If" Budget Simulator**.

![Scikit-Learn Ridge Expense Forecasting, Walk-Forward MAE Comparison, and What-If Simulator](./docs/screenshots/07_ml_forecasting_simulator.png)

---

### 8. Explainable Anomaly Detection (`IsolationForest`)

To highlight true financial anomalies without false-positive noise, `ml_engine.py` evaluates log-scaled amounts ($\log_{10}(\text{amount} + 1)$), category-median multiples, and day-of-week vectors using `IsolationForest`, paired with minimum amount/score materiality rules and automatic exclusion of stable recurring bills. Flagged outliers display calibrated anomaly scores, priority badges, and human-readable explanations.

![Explainable Isolation Forest Outlier Detection Alerts](./docs/screenshots/08_anomaly_detection.png)

---

### 9. Behavioral Spending Personas (`KMeans`)

Using `StandardScaler` normalization paired with `KMeans` over log-scaled ticket magnitude, weekend occurrence ratio, and discretionary category affinity, FinanceAI segments spending into **strictly unique** behavioral personas—such as **Major Fixed & Essential Spender**, **Big-Ticket Lifestyle & Travel Spender**, and **The Weekend Social & Dining Spender**—surfacing exact ticket averages and share of total outflow.

![K-Means Spending Behavior Clustering Personas](./docs/screenshots/09_behavioral_clusters.png)

---

### 10. Additional Financial Modules

- **Smart Category Budgets & Burn-Rate Alerts (`/api/budgets`):** Tracks monthly category spending caps against current-month outflows and pace-projected end-of-month burn.
- **Net Worth & Debt Payoff Strategist (`/api/wealth/summary`):** Consolidates assets and debts (`APR`, minimum monthly payment) to compute live net worth and simulate **Debt Avalanche** vs. **Debt Snowball** payoff schedules and interest saved.

---

## System Architecture

```mermaid
flowchart TD
    U["Web Browser (HTML5 / CSS3 / Vanilla ES Modules)"] -->|"HTTPS / REST JSON + Bearer JWT"| M["FastAPI Middleware (CORS, Rate Limiter, Security Headers, Cache-Control)"]
    U -->|"Interactive WebGL"| THREE["Three.js Engine (sphere_3d.js, charts_3d.js) & Chart.js"]
    M --> R["FastAPI Routers (auth, transactions, analytics, ml, chat, goals, budgets, subscriptions, wealth)"]
    R --> A["Auth & Security (Argon2id Hashing, HS256 JWT)"]
    R --> S1["Ingestion & Currency (csv_parser.py, receipt_scanner.py, currency.py)"]
    R --> S2["Analytics & Export Engine (analytics_engine.py: KPIs, PDF 1.4, XLSX, HTML)"]
    R --> S3["ML Engine (ml_engine.py: Ridge, IsolationForest, KMeans, What-If Simulator)"]
    R --> S4["AI Assistant (ai_insights.py: Health Score & Grounded Query Engine)"]
    A & S1 & S2 & S3 & S4 --> DB[("SQLAlchemy 2.0 ORM (SQLite / PostgreSQL)")]
```

---

## Database Schema

All user records are tenant-isolated via indexed `user_id` foreign keys with `ON DELETE CASCADE`.

```mermaid
erDiagram
    USERS ||--o{ CATEGORIES : owns
    USERS ||--o{ TRANSACTIONS : records
    USERS ||--o{ GOALS : tracks
    USERS ||--o{ BUDGETS : sets
    USERS ||--o{ SUBSCRIPTION_STATUSES : manages
    USERS ||--o{ ACCOUNT_ITEMS : holds
    CATEGORIES ||--o{ TRANSACTIONS : classifies
    CATEGORIES ||--o{ BUDGETS : constrains

    USERS {
        int id PK
        string email UK
        string full_name
        string hashed_password
        string currency
        datetime created_at
    }
    CATEGORIES {
        int id PK
        int user_id FK
        string name
        string type
        string icon
        string color
        bool is_default
    }
    TRANSACTIONS {
        int id PK
        int user_id FK
        int category_id FK
        string type
        float amount
        date date
        string description
        string payment_method
        bool is_recurring
        bool is_tax_deductible
        datetime created_at
    }
    GOALS {
        int id PK
        int user_id FK
        string title
        float target_amount
        float current_amount
        date target_date
        string category
    }
    BUDGETS {
        int id PK
        int user_id FK
        int category_id FK
        float monthly_limit
        float alert_threshold
    }
    SUBSCRIPTION_STATUSES {
        int id PK
        int user_id FK
        string merchant_key
        string display_name
        string status
        float custom_amount
        int billing_day
    }
    ACCOUNT_ITEMS {
        int id PK
        int user_id FK
        string name
        string kind
        string category
        float balance
        float apr
        float min_payment
    }
```

---

## REST API Reference

| Domain | Method & Endpoint | Purpose |
| :--- | :--- | :--- |
| **System** | `GET /api/health` | Health status, version, and active environment |
| **Auth** | `POST /api/auth/register` | Register user, hash password (Argon2id), seed 14 categories, issue JWT |
| **Auth** | `POST /api/auth/login` | Authenticate credentials and issue JWT + cookie |
| **Auth** | `POST /api/auth/reset-password` | Update account password and issue fresh session token |
| **Auth** | `GET /api/auth/me` | Fetch authenticated user profile |
| **Auth** | `GET /api/auth/currencies`, `PUT /api/auth/currency` | List supported currencies and switch/convert base currency |
| **Transactions** | `GET /api/transactions`, `POST /api/transactions` | Paginated filtering & transaction creation with FX conversion |
| **Transactions** | `GET/PUT/DELETE /api/transactions/{transaction_id}` | Single-record read, update (incl. `is_tax_deductible`), delete |
| **Transactions** | `GET /api/transactions/categories/list` | User-scoped & default category catalog |
| **Transactions** | `POST /api/transactions/upload-csv`, `GET /api/transactions/export/csv` | Auto-sniffing CSV import (with duplicate guard) & CSV export |
| **Transactions** | `POST /api/transactions/scan-receipt` | Extract merchant, amount, date, category & tax hint from PDF/text/image |
| **Analytics** | `GET /api/analytics/summary` | Income, expenses, net savings, savings rate, and MoM deltas |
| **Analytics** | `GET /api/analytics/categories`, `daily-trend`, `monthly-cashflow` | Spending distributions & time-series cash flows |
| **Analytics** | `GET /api/analytics/subscriptions`, `tax-summary` | Recurring charge detection and tax write-off summary |
| **Analytics** | `GET /api/analytics/export/pdf`, `excel`, `tax-report`, `report/html` | Pure-Python PDF 1.4 statement, multi-tab `.xlsx`, HTML & CPA tax dossiers |
| **Machine Learning** | `GET /api/ml/predict-expense` | Ridge regression next-month forecast, backtest & category allocations |
| **Machine Learning** | `GET /api/ml/anomalies` | Isolation Forest anomaly detection with severity & AI rationales |
| **Machine Learning** | `GET /api/ml/clusters` | K-Means behavioral spending personas & characteristics |
| **Machine Learning** | `POST /api/ml/simulate` | Real-time What-If budget reduction & income simulation |
| **AI & Insights** | `GET /api/insights`, `POST /api/chat` | Health score (0–100, Grade A–D) & grounded conversational assistant |
| **Planning** | `GET/POST /api/goals`, `PUT/DELETE /api/goals/{goal_id}` | Savings goals lifecycle & velocity completion ETAs |
| **Planning** | `GET/POST /api/budgets`, `DELETE /api/budgets/{budget_id}` | Category monthly spending limits & burn-rate alerts |
| **Subscriptions** | `GET /api/subscriptions`, `POST /api/subscriptions/toggle`, `custom` | Subscription tracker, Keep/Cancel simulation & custom recurring bills |
| **Wealth** | `GET /api/wealth/summary`, `POST /api/wealth/items`, `PUT/DELETE /api/wealth/items/{item_id}` | Assets, liabilities, net worth & Avalanche vs. Snowball payoff comparison |

---

## Project Directory Structure

```text
ai-finance-analyzer/
├── .github/workflows/ci.yml        # Automated CI test suite
├── docs/screenshots/               # Captured live UI & WebGL screenshots
├── backend/
│   ├── finance_app/
│   │   ├── main.py                 # FastAPI entrypoint, security headers, rate limiter
│   │   ├── config.py               # Environment config & production secret validator
│   │   ├── database.py             # SQLAlchemy 2.0 engine & session management
│   │   ├── auth/                   # Argon2id hashing, HS256 JWT, dependencies
│   │   ├── models/                 # User, Category, Transaction, Goal, Budget, Wealth, Subscription
│   │   ├── schemas/                # Pydantic v2 request/response schemas
│   │   ├── routers/                # 9 modular REST routers
│   │   └── services/               # ML engine, analytics/PDF/XLSX, CSV sniffer, receipt scanner, rate limiter
│   ├── tests/                      # 8 automated test modules (39 unit tests)
│   ├── requirements.txt            # Production dependencies
│   ├── seed_demo_data.py           # 6-month showcase dataset generator
│   └── run.py
├── frontend/
│   ├── index.html                  # Main 3D SPA Workspace
│   ├── login.html                  # 3D Spatial Landing Showcase & Auth Dialog
│   ├── css/                        # Dark/Light theme tokens, grids, components
│   └── js/                         # Modular ES6 client, Three.js shaders & 3D charts
├── Dockerfile
├── docker-compose.yml
├── DOCUMENTATION.md
├── README.md
└── run.py
```

---

## Quickstart & Testing

```bash
# 1. Install backend dependencies
cd backend
pip install -r requirements.txt

# 2. Seed optional demo portfolio data (demo@finance.ai / DemoPassword2026!)
python seed_demo_data.py

# 3. Launch application from repository root
cd ..
python run.py
```

Open **`http://127.0.0.1:8000`** in your browser.

### Automated Unit Tests

```bash
cd backend
python -m unittest discover -s tests -p "test_*.py" -v
```

Latest verified result: **39 tests ran and passed in 4.619s (`OK`)** across `test_analytics.py`, `test_auth.py`, `test_chat.py`, `test_frontend_routes.py`, `test_goals.py`, `test_ml.py`, `test_new_features.py`, and `test_transactions.py`.

---

## Author & Ownership

**Created & Developed by Adnan Kazi**  
© 2026 **Adnan Kazi** — AI-Powered Personal Finance Analyzer. Licensed under the MIT License.
