import os
import sys
import tempfile
import unittest

sys.path.insert(0, os.path.dirname(os.path.dirname(os.path.abspath(__file__))))

from Core.settings import BASE_DIR, Settings
from Data.seed_data import seed_database
from main import create_app

DEMO_USERS = ["aria", "kai", "mei", "demo", "admin", "yuki"]


# Every test gets a fresh copy of the demo database in a temporary folder,
# so tests never touch your real omnimics.db or uploads.
class OmnimicsTestCase(unittest.TestCase):
    def setUp(self):
        self.tmp = tempfile.TemporaryDirectory()
        self.settings = Settings(
            db_path=os.path.join(self.tmp.name, "test.db"),
            upload_dir=os.path.join(self.tmp.name, "uploads"),
            static_dir=str(BASE_DIR / "Web" / "static"),
            schema_path=str(BASE_DIR / "Data" / "schema.sql"),
        )
        seed_database(self.settings, verbose=False)
        self.app = create_app(self.settings)
        self.client = self.app.test_client()
        self.tokens = {}

    def tearDown(self):
        self.tmp.cleanup()

    def token(self, user):
        if user not in self.tokens:
            r = self.client.post("/api/login", json={"username": user, "password": "omnimics"})
            self.tokens[user] = r.get_json()["token"]
        return self.tokens[user]

    # call("post", "/api/...", "aria", json={...}) -> (status, body)
    def call(self, method, path, user=None, **kwargs):
        headers = {"Authorization": f"Bearer {self.token(user)}"} if user else {}
        r = getattr(self.client, method)(path, headers=headers, **kwargs)
        return r.status_code, r.get_json(silent=True)

    def assertError(self, result, status, text):
        code, body = result
        self.assertEqual(code, status, body)
        self.assertIn(text, body["error"])

    def assertOk(self, result):
        code, body = result
        self.assertEqual(code, 200, body)
        return body
