import io
import unittest

from helpers import OmnimicsTestCase


class SeriesTests(OmnimicsTestCase):
    def test_fan_work_needs_permission(self):
        self.assertOk(self.call("post", "/api/series", "demo", json={"title": "Fan", "parent_series_id": 1}))
        self.assertOk(self.call("put", "/api/series/1", "aria", json={"allow_fan_works": 0}))
        self.assertError(self.call("post", "/api/series", "demo", json={"title": "Fan 2", "parent_series_id": 1}),
                         403, "hasn't opened it to fan works")

    def test_creator_cannot_set_removed(self):
        self.assertOk(self.call("put", "/api/series/2", "aria", json={"status": "dropped"}))
        self.assertError(self.call("put", "/api/series/2", "aria", json={"status": "removed"}), 403, "can't set")

    def test_episode_upload_numbers_and_rejects_bad_files(self):
        sid = self.call("post", "/api/series", "demo", json={"title": "Mine"})[1]["id"]
        pages = {"pages": [(io.BytesIO(b"<svg/>"), "01.svg"), (io.BytesIO(b"<svg/>"), "02.svg")]}
        ep = self.assertOk(self.call("post", f"/api/series/{sid}/episodes", "demo", data=pages,
                                     content_type="multipart/form-data"))
        self.assertEqual(ep["number"], 1)
        self.assertError(self.call("post", f"/api/series/{sid}/episodes", "demo",
                                   data={"pages": [(io.BytesIO(b"x"), "a.exe")]}, content_type="multipart/form-data"),
                         400, "Unsupported file type")
        self.assertError(self.call("post", "/api/series/1/episodes", "demo",
                                   data={"pages": [(io.BytesIO(b"<svg/>"), "01.svg")]}, content_type="multipart/form-data"),
                         403, "Only the creator")

    def test_uploaded_images_are_served(self):
        r = self.client.get("/static/uploads/cover_lavender.svg")
        self.assertEqual(r.status_code, 200)
        r.close()


class ModerationTests(OmnimicsTestCase):
    def test_removed_series_hidden_except_from_creator_and_mods(self):
        self.assertOk(self.call("post", "/api/mod/series/2", "admin", json={"remove": True}))
        self.assertError(self.call("get", "/api/series/2"), 404, "not found")
        self.assertOk(self.call("get", "/api/series/2", "aria"))
        self.assertNotIn(2, [s["id"] for s in self.call("get", "/api/series?kind=all")[1]])

    def test_only_admins_ban_and_change_roles(self):
        self.assertOk(self.call("post", "/api/mod/users/4", "admin", json={"site_role": "moderator"}))
        self.assertError(self.call("post", "/api/mod/users/6", "demo", json={"account_status": "banned"}),
                         403, "Only admins can ban")
        self.assertOk(self.call("post", "/api/mod/users/6", "demo", json={"account_status": "suspended"}))
        self.assertError(self.call("post", "/api/mod/users/5", "demo", json={"account_status": "suspended"}),
                         403, "Only admins can act on admins")
        self.assertError(self.call("post", "/api/mod/users/5", "admin", json={"account_status": "suspended"}),
                         400, "yourself")

    def test_failed_request_saves_nothing(self):
        # the status change is written before the role check fails; it must be rolled back
        self.assertOk(self.call("post", "/api/mod/users/4", "admin", json={"site_role": "moderator"}))
        self.assertError(self.call("post", "/api/mod/users/6", "demo",
                                   json={"account_status": "suspended", "site_role": "admin"}), 403, "Only admins")
        users = {u["username"]: u for u in self.call("get", "/api/mod/users?q=yuki", "admin")[1]}
        self.assertEqual(users["yuki"]["account_status"], "active")

    def test_actions_are_logged(self):
        self.call("post", "/api/mod/series/2", "admin", json={"remove": True})
        events = [l["event_type"] for l in self.call("get", "/api/mod/logs", "admin")[1]]
        self.assertIn("SERIES_REMOVED", events)


if __name__ == "__main__":
    unittest.main()
