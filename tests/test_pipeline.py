import unittest

from helpers import OmnimicsTestCase

# Seeded translation 5: Lavender Hollow ep 2 -> Korean, team Lavender Scans, at proofread, assigned to mei.
KO = 5


class PipelineTests(OmnimicsTestCase):
    # fixes the seeded box that was deliberately left in English, then runs the checks
    def make_submittable(self):
        t = self.call("get", f"/api/translations/{KO}", "mei")[1]
        blocks = [{**b, "text": "좋아. 이번 한 번만."} if b["text"].startswith("Fine") else b for b in t["blocks"]]
        self.assertOk(self.call("put", f"/api/translations/{KO}/blocks", "mei", json={"blocks": blocks}))
        self.assertOk(self.call("post", f"/api/translations/{KO}/checks", "mei", json={"measurements": []}))

    def test_only_the_assignee_or_lead_can_work(self):
        self.assertError(self.call("put", f"/api/translations/{KO}/blocks", "demo", json={"blocks": []}),
                         403, "not your turn")
        self.assertTrue(self.call("get", f"/api/translations/{KO}", "mei")[1]["can_work"])

    def test_advance_moves_through_stages_and_submits(self):
        self.make_submittable()
        self.assertEqual(self.assertOk(self.call("post", f"/api/translations/{KO}/advance", "mei", json={}))["stage"], "qc")
        done = self.assertOk(self.call("post", f"/api/translations/{KO}/advance", "mei", json={}))
        self.assertEqual(done["status"], "submitted")
        self.assertIn(KO, [t["id"] for t in self.call("get", "/api/me", "aria")[1]["to_review"]])

    def test_send_back_reopens_later_stages(self):
        self.call("post", f"/api/translations/{KO}/advance", "mei", json={})
        self.assertOk(self.call("post", f"/api/translations/{KO}/send-back", "mei", json={"stage": "typeset"}))
        t = self.call("get", f"/api/translations/{KO}", "kai")[1]
        self.assertEqual(t["stage"], "typeset")
        self.assertIsNone({k["stage"]: k for k in t["tasks"]}["proofread"]["done_at"])
        self.assertError(self.call("post", f"/api/translations/{KO}/advance", "mei", json={}), 403, "not your turn")

    def test_lead_assigns_only_team_members(self):
        self.assertOk(self.call("put", f"/api/translations/{KO}/tasks/typeset", "kai", json={"user_id": 3}))
        self.assertError(self.call("put", f"/api/translations/{KO}/tasks/qc", "kai", json={"user_id": 4}),
                         400, "must be in the team")
        self.assertError(self.call("put", f"/api/translations/{KO}/tasks/qc", "mei", json={"user_id": 3}),
                         403, "Only the lead")

    def test_text_boxes_are_clamped_and_empty_ones_dropped(self):
        page = self.call("get", f"/api/translations/{KO}", "mei")[1]["pages"][0]["id"]
        saved = self.assertOk(self.call("put", f"/api/translations/{KO}/blocks", "mei", json={"blocks": [
            {"page_id": page, "x": -5, "y": 200, "w": 50, "h": 10, "text": "hi", "font_size": 99},
            {"page_id": page, "x": 1, "y": 1, "w": 1, "h": 1, "text": "   "},
            {"page_id": 99999, "x": 1, "y": 1, "w": 1, "h": 1, "text": "other episode"}]}))
        self.assertEqual(saved["saved"], 1)
        block = self.call("get", f"/api/translations/{KO}", "mei")[1]["blocks"][0]
        self.assertEqual((block["x"], block["y"], block["font_size"]), (0, 100, 48))

    def test_cannot_finish_text_stage_without_boxes(self):
        self.call("put", f"/api/translations/{KO}/blocks", "mei", json={"blocks": []})
        self.assertError(self.call("post", f"/api/translations/{KO}/advance", "mei", json={}), 400, "at least one text box")

    def test_reject_returns_to_proofread_with_note(self):
        self.make_submittable()
        self.call("post", f"/api/translations/{KO}/advance", "mei", json={})
        self.call("post", f"/api/translations/{KO}/advance", "mei", json={})
        self.assertError(self.call("post", f"/api/translations/{KO}/review", "kai", json={"approve": True}),
                         403, "Only the series creator")
        self.assertOk(self.call("post", f"/api/translations/{KO}/review", "aria", json={"approve": False, "note": "tone"}))
        t = self.call("get", f"/api/translations/{KO}", "mei")[1]
        self.assertEqual((t["status"], t["stage"], t["review_note"]), ("rejected", "proofread", "tone"))

    def test_readers_only_see_approved_translations(self):
        langs = self.call("get", "/api/episodes/2", "demo")[1]["available_langs"]
        self.assertIn("zh", langs)
        self.assertNotIn("ko", langs)   # still in progress
        self.assertNotIn("ja", self.call("get", "/api/episodes/1")[1]["available_langs"])   # only a bid sample

    def test_preferred_language_opens_automatically(self):
        self.assertEqual(self.call("get", "/api/episodes/1", "demo")[1]["lang"], "zh")
        self.assertEqual(self.call("get", "/api/episodes/1?lang=en", "demo")[1]["lang"], "en")


if __name__ == "__main__":
    unittest.main()
