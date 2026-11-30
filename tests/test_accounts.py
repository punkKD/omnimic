import unittest

from helpers import OmnimicsTestCase


class AccountTests(OmnimicsTestCase):
    def test_login_with_username_or_email(self):
        self.assertOk(self.call("post", "/api/login", json={"username": "mei", "password": "omnimics"}))
        self.assertOk(self.call("post", "/api/login", json={"username": "MEI@example.com", "password": "omnimics"}))

    def test_wrong_password(self):
        self.assertError(self.call("post", "/api/login", json={"username": "mei", "password": "nope"}),
                         401, "Wrong username/email or password")

    def test_register_validation(self):
        self.assertError(self.call("post", "/api/register", json={"username": "a!", "password": "secret1"}),
                         400, "3–20 letters")
        self.assertError(self.call("post", "/api/register", json={"username": "newbie", "password": "123"}),
                         400, "at least 6")
        self.assertOk(self.call("post", "/api/register", json={"username": "newbie", "password": "secret1"}))
        self.assertError(self.call("post", "/api/register", json={"username": "newbie", "password": "secret1"}),
                         400, "taken")

    def test_suspended_user_is_logged_out_and_cannot_log_in(self):
        self.token("demo")
        self.assertOk(self.call("post", "/api/mod/users/4", "admin", json={"account_status": "suspended"}))
        self.assertIsNone(self.call("get", "/api/me", "demo")[1]["user"])
        self.assertError(self.call("post", "/api/login", json={"username": "demo", "password": "omnimics"}),
                         403, "suspended")

    def test_deactivate_then_log_in_again_reactivates(self):
        self.assertOk(self.call("post", "/api/me/deactivate", "yuki"))
        self.assertError(self.call("get", "/api/users/yuki"), 404, "not found")
        self.assertOk(self.call("post", "/api/login", json={"username": "yuki", "password": "omnimics"}))
        self.assertOk(self.call("get", "/api/users/yuki"))

    def test_settings_keep_fields_not_sent(self):
        self.assertOk(self.call("put", "/api/me", "kai", json={"bio": "Hello"}))
        user = self.call("get", "/api/me", "kai")[1]["user"]
        self.assertEqual(user["bio"], "Hello")
        self.assertEqual(user["email"], "kai@example.com")

    def test_email_must_be_unique(self):
        self.assertError(self.call("put", "/api/me", "kai", json={"email": "aria@example.com"}), 400, "already used")

    def test_private_profile_shows_only_name(self):
        self.assertOk(self.call("put", "/api/me", "kai", json={"is_private": True}))
        profile = self.call("get", "/api/users/kai")[1]
        self.assertTrue(profile["private"])
        self.assertNotIn("bio", profile)
        self.assertFalse(self.call("get", "/api/users/kai", "admin")[1]["private"])

    def test_password_change_logs_out_other_devices(self):
        other = self.client.post("/api/login", json={"username": "mei", "password": "omnimics"}).get_json()["token"]
        self.assertError(self.call("post", "/api/me/password", "mei", json={"current": "x", "new": "newpass1"}),
                         403, "wrong")
        self.assertOk(self.call("post", "/api/me/password", "mei", json={"current": "omnimics", "new": "newpass1"}))
        me = self.client.get("/api/me", headers={"Authorization": f"Bearer {other}"}).get_json()
        self.assertIsNone(me["user"])


if __name__ == "__main__":
    unittest.main()
