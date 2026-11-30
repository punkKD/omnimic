import unittest

from helpers import OmnimicsTestCase

# Seeded claims: 1 = Chinese (Lavender Scans, active), 2 = Korean (trial), 3 = Malay (kai, trial).
# Translation 1 = Chinese ep 1 (approved). Translation 2 = Malay ep 1 (submitted).


class ClaimTests(OmnimicsTestCase):
    def test_trial_counts_down_on_each_approval(self):
        self.assertOk(self.call("post", "/api/translations/2/review", "aria", json={"approve": True}))
        claim = [c for c in self.call("get", "/api/mod/claims", "admin")[1]["claims"] if c["id"] == 3][0]
        self.assertEqual((claim["status"], claim["trial_left"]), ("trial", 2))

    def test_creator_can_put_on_probation_but_not_revoke(self):
        self.assertOk(self.call("post", "/api/claims/1/status", "aria", json={"status": "probation", "note": "tone"}))
        self.assertError(self.call("post", "/api/claims/1/status", "aria", json={"status": "revoked"}), 403, "can't set")
        self.assertOk(self.call("post", "/api/claims/1/status", "aria", json={"status": "active"}))
        self.assertError(self.call("post", "/api/claims/1/status", "demo", json={"status": "released"}), 403, "can't set")
        self.assertOk(self.call("post", "/api/claims/1/status", "admin", json={"status": "revoked"}))

    def test_released_language_can_be_recruited_again(self):
        self.assertOk(self.call("post", "/api/claims/1/status", "aria", json={"status": "released"}))
        self.assertOk(self.call("post", "/api/series/1/calls", "aria", json={"lang": "zh"}))

    def test_concerns_reach_moderators(self):
        self.assertError(self.call("post", "/api/claims/1/reports", "demo", json={"body": " "}), 400, "Say what")
        self.assertOk(self.call("post", "/api/claims/1/reports", "demo", json={"body": "names inconsistent"}))
        claim = [c for c in self.call("get", "/api/mod/claims", "admin")[1]["claims"] if c["id"] == 1][0]
        self.assertEqual(claim["reports"][0]["body"], "names inconsistent")
        self.assertError(self.call("get", "/api/mod/claims", "demo"), 403, "Moderators only")


class RatingTests(OmnimicsTestCase):
    def ratings(self):
        claims = self.call("get", "/api/mod/claims", "admin")[1]["claims"]
        return [c for c in claims if c["id"] == 1][0]["ratings"]

    def test_crew_votes_are_kept_but_not_counted(self):
        before = self.ratings()
        self.assertOk(self.call("post", "/api/translations/1/rate", "kai", json={"stars": 5}))
        after = self.ratings()
        self.assertEqual(after["votes"], before["votes"])
        self.assertEqual(after["crew_votes"], before["crew_votes"] + 1)

    def test_rating_again_replaces_and_unknown_tags_are_dropped(self):
        self.assertOk(self.call("post", "/api/translations/1/rate", "demo", json={"stars": 2, "tags": ["typos", "bogus"]}))
        mine = self.call("get", "/api/episodes/1?lang=zh", "demo")[1]["my_rating"]
        self.assertEqual(mine, {"stars": 2, "tags": "typos"})
        self.assertError(self.call("post", "/api/translations/1/rate", "demo", json={"stars": 9}), 400, "1 to 5")

    def test_score_is_a_bayesian_average(self):
        # seeded non-crew votes on Chinese ep 1: demo 5, yuki 3 -> site mean 4, n = 2
        r = self.ratings()
        self.assertEqual((r["votes"], r["raw_avg"], r["enough_votes"]), (2, 4.0, False))
        self.assertAlmostEqual(r["score"], (10 * 4.0 + 8) / (10 + 2), places=2)


if __name__ == "__main__":
    unittest.main()
