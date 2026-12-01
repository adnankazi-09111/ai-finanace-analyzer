import os
import sys
from pathlib import Path

# Automatically route to backend directory
BACKEND_DIR = Path(__file__).resolve().parent / "backend"
sys.path.insert(0, str(BACKEND_DIR))
os.chdir(str(BACKEND_DIR))

import uvicorn

if __name__ == "__main__":
    print("=" * 60)
    print(" Starting AI-Powered Personal Finance Analyzer Backend")
    print(" Local URL: http://127.0.0.1:8000")
    print(" API Documentation: http://127.0.0.1:8000/docs")
    print("=" * 60)
    uvicorn.run("finance_app.main:app", host="127.0.0.1", port=8000, reload=True)
