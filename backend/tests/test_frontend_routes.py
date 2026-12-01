import sys
import unittest
from pathlib import Path

BACKEND_DIR = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(BACKEND_DIR))

from finance_app.main import FRONTEND_DIR, serve_frontend_index, serve_frontend_login

class TestFrontendRouting(unittest.TestCase):
    def test_frontend_files_exist(self):
        """Verifies all static assets and HTML templates are in place."""
        self.assertTrue(FRONTEND_DIR.exists(), "Frontend directory must exist")
        self.assertTrue((FRONTEND_DIR / "index.html").exists(), "index.html must exist")
        self.assertTrue((FRONTEND_DIR / "login.html").exists(), "login.html must exist")
        self.assertTrue((FRONTEND_DIR / "css" / "style.css").exists(), "style.css must exist")
        self.assertTrue((FRONTEND_DIR / "css" / "dashboard.css").exists(), "dashboard.css must exist")
        self.assertTrue((FRONTEND_DIR / "css" / "components.css").exists(), "components.css must exist")
        self.assertTrue((FRONTEND_DIR / "js" / "api.js").exists(), "api.js must exist")
        self.assertTrue((FRONTEND_DIR / "js" / "auth.js").exists(), "auth.js must exist")
        self.assertTrue((FRONTEND_DIR / "js" / "dashboard.js").exists(), "dashboard.js must exist")
        self.assertTrue((FRONTEND_DIR / "js" / "transactions.js").exists(), "transactions.js must exist")
        self.assertTrue((FRONTEND_DIR / "js" / "ml_views.js").exists(), "ml_views.js must exist")
        self.assertTrue((FRONTEND_DIR / "js" / "chat.js").exists(), "chat.js must exist")
        self.assertTrue((FRONTEND_DIR / "js" / "sphere_3d.js").exists(), "sphere_3d.js must exist")
        self.assertTrue((FRONTEND_DIR / "js" / "charts_3d.js").exists(), "charts_3d.js must exist")
        self.assertTrue((FRONTEND_DIR / "js" / "vendor" / "three.min.js").exists(), "vendor/three.min.js must exist")

if __name__ == "__main__":
    unittest.main()
