import unittest

from helpers import OmnimicsTestCase

# Seeded: call 1 = Lavender Hollow -> Japanese (open, teams or individuals).
# Bid 1 = yuki, solo, translate/typeset/proofread/qc. Bid 2 = Lavender Scans team (kai).


class BiddingTests(OmnimicsTestCase):
    def test_nobody_else_can_start_a_held_language(self):
        self.assertError(self.call("post", "/api/episodes/1/translations", "demo", json={"lang": "zh"}),
                         403, "Another crew holds")
        self.assertError(self.call("post", "/api/episodes/1/translations", "demo", json={"lang": "ja"}),
                         403, "Bid on the open call")
        self.assertError(self.call("post", "/api/episodes/1/translations", "demo", json={"lang": "es"}),
                         403, "hasn't opened a call")

    def test_bids_and_rates_are_private_to_the_creator_and_mods(self):
        self.assertEqual(len(self.call("get", "/api/calls/1", "aria")[1]["bids"]), 2)
        self.assertEqual(len(self.call("get", "/api/calls/1", "admin")[1]["bids"]), 2)
        other = self.call("get", "/api/calls/1", "demo")[1]
        self.assertEqual((other["bids"], other["bid_count"]), ([], 2))

    def test_sample_then_bid_then_update(self):
        sample = self.assertOk(self.call("post", "/api/calls/1/samples", "demo", json={}))["id"]
        self.assertError(self.call("post", "/api/calls/1/bids", "demo", json={"sample_translation_id": sample}),
                         400, "at least one role")
        bid = self.assertOk(self.call("post", "/api/calls/1/bids", "demo",
                                      json={"roles": ["clean"], "sample_translation_id": sample}))["id"]
        again = self.assertOk(self.call("post", "/api/calls/1/bids", "demo",
                                        json={"roles": ["clean", "typeset"], "sample_translation_id": sample}))["id"]
        self.assertEqual(bid, again)   # one live bid per person: updated, not duplicated

    def test_sample_must_belong_to_bidder(self):
        self.assertError(self.call("post", "/api/calls/1/bids", "demo",
                                   json={"roles": ["clean"], "sample_translation_id": 1}), 400, "isn't yours")

    def test_samples_never_reach_review_or_readers(self):
        sample = self.call("post", "/api/calls/1/samples", "demo", json={})[1]["id"]
        self.assertError(self.call("post", f"/api/translations/{sample}/review", "aria", json={"approve": True}),
                         400, "Nothing to review")
        self.assertError(self.call("post", f"/api/translations/{sample}/rate", "demo", json={"stars": 3}),
                         404, "published")

    def test_award_rules(self):
        self.assertError(self.call("post", "/api/calls/1/award", "admin", json={"bid_ids": [1]}),
                         403, "Only the creator decides")
        self.assertError(self.call("post", "/api/calls/1/award", "aria", json={"bid_ids": [1, 2]}),
                         400, "team bid covers every stage")
        sample = self.call("post", "/api/calls/1/samples", "demo", json={})[1]["id"]
        clean_bid = self.call("post", "/api/calls/1/bids", "demo",
                              json={"roles": ["clean", "qc"], "sample_translation_id": sample})[1]["id"]
        self.assertError(self.call("post", "/api/calls/1/award", "aria", json={"bid_ids": [clean_bid]}),
                         400, "Still uncovered: translate, typeset, proofread")
        self.assertError(self.call("post", "/api/calls/1/award", "aria", json={"bid_ids": [1, clean_bid]}),
                         400, "both cover qc")

    def test_award_creates_trial_claim_and_assigns_stages(self):
        claim = self.assertOk(self.call("post", "/api/calls/1/award", "aria", json={"bid_ids": [1]}))["claim_id"]
        langs = {l["lang"]: l for l in self.call("get", "/api/series/1/translations", "aria")[1]["languages"]}
        self.assertEqual((langs["ja"]["claim"]["id"], langs["ja"]["claim"]["status"]), (claim, "trial"))
        tid = self.assertOk(self.call("post", "/api/episodes/2/translations", "yuki", json={"lang": "ja"}))["id"]
        tasks = {k["stage"]: k["assignee"] for k in self.call("get", f"/api/translations/{tid}", "yuki")[1]["tasks"]}
        self.assertEqual(tasks["translate"], "yuki")
        self.assertError(self.call("post", "/api/episodes/2/translations", "kai", json={"lang": "ja"}),
                         403, "Another crew holds")

    def test_moderators_decide_once_the_creator_goes_quiet(self):
        storage = self.app.extensions["omnimics"].storage
        with self.app.app_context():
            storage.execute("UPDATE users SET last_active = datetime('now', '-31 days') WHERE username = 'aria'")
            storage.commit()
        self.assertTrue(self.call("get", "/api/calls/1", "admin")[1]["can_decide"])
        self.assertOk(self.call("post", "/api/calls/1/award", "admin", json={"bid_ids": [1]}))

    def test_one_open_call_per_language(self):
        self.assertError(self.call("post", "/api/series/1/calls", "aria", json={"lang": "zh"}), 400, "already holds")
        self.assertOk(self.call("post", "/api/series/1/calls", "aria", json={"lang": "es"}))
        self.assertError(self.call("post", "/api/series/1/calls", "aria", json={"lang": "es"}), 400, "already an open call")
        self.assertError(self.call("post", "/api/series/1/calls", "demo", json={"lang": "id"}), 403, "Only the creator")

    def test_team_only_and_individual_only_calls(self):
        call = self.call("post", "/api/series/1/calls", "aria", json={"lang": "es", "mode": "individuals"})[1]["id"]
        self.assertError(self.call("post", f"/api/calls/{call}/bids", "kai", json={"team_id": 1, "sample_translation_id": 1}),
                         400, "for individuals")


if __name__ == "__main__":
    unittest.main()
