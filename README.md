# FinanceAI — AI-Powered Personal Finance Analyzer

**Created & Engineered by [Adnan Kazi](https://github.com/)**

[![Python](https://img.shields.io/badge/Python-3.10%2B-blue?logo=python&logoColor=white)](https://www.python.org/)
[![FastAPI](https://img.shields.io/badge/FastAPI-0.115%2B-009688?logo=fastapi&logoColor=white)](https://fastapi.tiangolo.com/)
[![Scikit-Learn](https://img.shields.io/badge/Scikit--Learn-ML%20Pipelines-F7931E?logo=scikit-learn&logoColor=white)](https://scikit-learn.org/)
[![SQLAlchemy](https://img.shields.io/badge/SQLAlchemy-2.0%20ORM-D71F00?logo=sqlalchemy&logoColor=white)](https://www.sqlalchemy.org/)
[![Three.js](https://img.shields.io/badge/Three.js-3D%20WebGL%20Shaders-black?logo=threedotjs&logoColor=white)](https://threejs.org/)
[![Tests](https://img.shields.io/badge/Unit%20Tests-39%20Passing-brightgreen)](#running-automated-unit-tests)
[![License](https://img.shields.io/badge/License-MIT-green.svg)](LICENSE)

An interactive **3D Spatial AI Personal Finance Intelligence Platform** built by **Adnan Kazi** with **FastAPI**, **Scikit-Learn**, **SQLAlchemy 2.0**, **Chart.js**, and custom **Three.js GLSL WebGL shaders**.

> For full technical architecture, ER diagrams, API specs, security details, and all 9 feature walkthrough screenshots, see [**`DOCUMENTATION.md`**](./DOCUMENTATION.md).

---

## Live Preview Gallery

| Spatial 3D Landing & Auth Studio | Overview Dashboard & 3D Neural Core |
| :---: | :---: |
| ![3D Landing](./docs/screenshots/01_3d_landing_showcase.png) | ![Overview Dashboard](./docs/screenshots/02_overview_dashboard.png) |

| 3D Charts & Voice AI Assistant | ML Forecasting & What-If Simulator |
| :---: | :---: |
| ![3D Charts & AI Chat](./docs/screenshots/03_3d_charts_and_ai_chat.png) | ![ML Forecasting](./docs/screenshots/07_ml_forecasting_simulator.png) |

| Explainable Anomaly Detection | K-Means Behavioral Personas |
| :---: | :---: |
| ![Anomaly Detection](./docs/screenshots/08_anomaly_detection.png) | ![Behavioral Clusters](./docs/screenshots/09_behavioral_clusters.png) |

---

## Core Capabilities

- **3D Spatial WebGL UI (`sphere_3d.js`, `charts_3d.js`):** Interactive GLSL Simplex/FBM plasma spheres and draggable 3D financial charts with raycast hover tooltips, 2D/3D switching, and `prefers-reduced-motion` Pause 3D controls.
- **Machine Learning Intelligence (`ml_engine.py`):**
  - **Walk-Forward Expense Forecasting:** Separates one-off purchases from core spending, compares **Scikit-Learn Ridge**, **Same as Last Month**, and **3-Month Average** using **MAE**, and calibrates confidence honestly (`Low Confidence` when data is sparse).
  - **Isolation Forest Anomaly Detection:** Flags high-materiality spending outliers with minimum score/amount thresholds while automatically skipping stable recurring subscriptions.
  - **K-Means Behavioral Clustering:** Segments habits into **strictly unique** spending personas (*Major Fixed & Essential Spender*, *Big-Ticket Lifestyle & Travel Spender*, *Weekend Social & Dining Spender*).
  - **What-If Budget Simulator:** Real-time sliders projecting monthly/annual savings velocity boosts.
- **Transactions, CSV Sniffer & Receipt Scanner:** Auto-sniffing bank CSV import with duplicate-signature protection, receipt PDF/text/image metadata extraction, multi-currency conversion, and Tax-Deductible write-off tagging.
- **Planning, Wealth & Subscriptions:** Savings goals with velocity ETAs, category budgets with burn-rate alerts, subscription price-hike hunter with Keep/Cancel simulation, and Net Worth + **Debt Avalanche vs. Snowball** payoff engine.
- **Executive Exports & Grounded AI Chat:** Pure-Python PDF 1.4 statements, multi-tab `.xlsx` Excel workbooks, printable HTML/Tax dossiers, and a voice-enabled conversational assistant (`ai_insights.py`).
- **Hardened Security Middleware:** Argon2id password hashing, HS256 JWT authentication, sliding-window API rate limiting (`rate_limiter.py`), strict CORS allow-listing, upload size guards, and browser security headers.

---

## Quickstart Guide

### 1. Local Setup

```bash
cd backend
pip install -r requirements.txt

# Optional: populate 6 months of demo data (demo@finance.ai / DemoPassword2026!)
python seed_demo_data.py

# Launch server from root
cd ..
python run.py
```

Open **`http://127.0.0.1:8000`** in your browser (`http://127.0.0.1:8000/docs` for Swagger UI in development mode).

### 2. Running Automated Unit Tests

```bash
cd backend
python -m unittest discover -s tests -p "test_*.py" -v
```

**39/39 tests passing** across 8 modules (`test_analytics.py`, `test_auth.py`, `test_chat.py`, `test_frontend_routes.py`, `test_goals.py`, `test_ml.py`, `test_new_features.py`, `test_transactions.py`).

---

## Author

**Adnan Kazi** — Creator & Lead Developer  
Built with Python, FastAPI, Scikit-Learn, SQLAlchemy, Three.js, and Chart.js.
