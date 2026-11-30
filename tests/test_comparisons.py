import unittest

from helpers import OmnimicsTestCase

from Recruitment.bradley_terry import chance_vs_average, fit
from Recruitment.comparison_manager import ruin

# Seeded: call 1 (Japanese). Bid 1 = yuki (solo), bid 2 = Lavender Scans (kai, mei). Both consented to decoys.
# hana and ren are Japanese readers with 60-day-old accounts who haven't voted yet.
# sora and kenji already voted for bid 1 (2:0).


class BradleyTerryTests(unittest.TestCase):
    def test_more_wins_means_stronger(self):
        s = fit(["a", "b"], {("a", "b"): 7, ("b", "a"): 3})
        self.assertGreater(s["a"], s["b"])
        # with the phantom's 1 win + 1 loss each, a beats b in (7+1)/(7+3+2) of games against the field
        self.assertAlmostEqual(s["a"] / (s["a"] + s["b"]), 0.68, delta=0.05)

    def test_transitive_ranking_without_direct_votes(self):
        s = fit(["a", "b", "c"], {("a", "b"): 8, ("b", "a"): 2, ("b", "c"): 8, ("c", "b"): 2})
        self.assertGreater(s["a"], s["b"])
        self.assertGreater(s["b"], s["c"])   # a vs c never compared, still ranked

    def test_unbeaten_stays_finite_and_unseen_is_average(self):
        s = fit(["a", "b", "new"], {("a", "b"): 5})
        self.assertLess(s["a"], 100)
        self.assertAlmostEqual(chance_vs_average(s["new"]), 0.5, places=3)

    def test_vote_order_does_not_matter(self):
        one, two = fit(["a", "b"], {("a", "b"): 2, ("b", "a"): 1}), fit(["b", "a"], {("b", "a"): 1, ("a", "b"): 2})
        for k in one:
            self.assertAlmostEqual(one[k], two[k], places=6)


class DecoyTests(unittest.TestCase):
    def test_ruined_copy_is_obviously_worse(self):
        blocks = [{"page_id": 1, "x": 10, "y": 10, "w": 50, "h": 10, "text": "今の、聞こえた？", "font_size": 18},
                  {"page_id": 1, "x": 10, "y": 40, "w": 50, "h": 10, "text": "Fine. Just this once.", "font_size": 18}]
        ruined = ruin(blocks, seed=1)
        self.assertEqual(len(ruined), 1)            # every other box dropped
        self.assertNotEqual(ruined[0]["text"], blocks[0]["text"])
        self.assertEqual(ruined[0]["font_size"], 9)
        self.assertEqual(ruin(blocks, seed=1), ruined)   # same prompt -> same decoy


class ComparisonTests(OmnimicsTestCase):
    def setUp(self):
        super().setUp()
        self.comparisons = self.app.extensions["omnimics"].comparisons
        self.comparisons.FIRST_DECOY_CHANCE = 0.0   # real pairs unless a test asks for a decoy
        self.comparisons.DECOY_CHANCE = 0.0

    def prompt(self, user="hana"):
        return self.assertOk(self.call("get", "/api/calls/1/compare", user))

    def answer(self, pid, choice, user="hana"):
        return self.assertOk(self.call("post", f"/api/compare/{pid}", user, json={"choice": choice}))

    def test_who_can_vote(self):
        self.assertIn("creator", self.prompt("aria")["reason"])
        self.assertIn("reading language", self.prompt("demo")["reason"])   # prefers Chinese
        self.assertTrue(self.prompt("hana")["eligible"])
        with self.app.app_context():
            storage = self.app.extensions["omnimics"].storage
            storage.execute("UPDATE users SET created_at = datetime('now') WHERE username = 'ren'")
            storage.commit()
        self.assertIn("7 days old", self.prompt("ren")["reason"])

    def test_prompt_never_reveals_who_made_a_sample(self):
        p = self.prompt()
        text = str(p)
        for secret in ("yuki", "Lavender Scans", "Yuki Tanaka", "bidder", "team_id", "rate", "SGD"):
            self.assertNotIn(secret, text)
        self.assertTrue(p["a"]["pages"] and p["b"]["pages"])

    def test_unanswered_prompt_is_shown_again(self):
        self.assertEqual(self.prompt()["prompt_id"], self.prompt()["prompt_id"])

    def test_real_vote_earns_a_coin_once(self):
        p = self.prompt()
        r = self.answer(p["prompt_id"], "left")
        self.assertTrue(r["coin"])
        self.assertEqual(r["coins"], 1)
        self.assertError(self.call("post", f"/api/compare/{p['prompt_id']}", "hana", json={"choice": "left"}), 400, "already")
        self.assertError(self.call("post", f"/api/compare/{p['prompt_id']}", "ren", json={"choice": "left"}), 404, "not found")

    def decoy_for(self, user):
        self.comparisons.FIRST_DECOY_CHANCE = 1.0
        p = self.prompt(user)
        with self.app.app_context():
            decoy = self.app.extensions["omnimics"].storage.query_scalar(
                "SELECT decoy_side FROM comparison_prompts WHERE id = ?", (p["prompt_id"],))
        self.assertIsNotNone(decoy)
        return p["prompt_id"], decoy

    def weight(self, user):
        with self.app.app_context():
            return self.app.extensions["omnimics"].storage.query_scalar(
                "SELECT vote_weight FROM users WHERE username = ?", (user,))

    def test_picking_the_ruined_copy_costs_the_coin_and_halves_weight(self):
        pid, decoy_side = self.decoy_for("hana")
        r = self.answer(pid, decoy_side)
        self.assertFalse(r["coin"])
        self.assertAlmostEqual(self.weight("hana"), 0.5)

    def test_spotting_the_ruined_copy_earns_a_coin(self):
        pid, decoy_side = self.decoy_for("ren")
        r = self.answer(pid, "left" if decoy_side == "right" else "right", "ren")
        self.assertTrue(r["coin"])
        self.assertAlmostEqual(self.weight("ren"), 1.0)

    def test_daily_coin_cap(self):
        storage = self.app.extensions["omnimics"].storage
        with self.app.app_context():
            for _ in range(5):
                storage.execute("INSERT INTO coin_ledger (user_id, amount, reason) "
                                "VALUES ((SELECT id FROM users WHERE username = 'hana'), 1, 'comparison x')")
            storage.commit()
        p = self.prompt()
        self.assertFalse(self.answer(p["prompt_id"], "left")["coin"])

    def test_crew_votes_kept_but_not_counted(self):
        with self.app.app_context():
            storage = self.app.extensions["omnimics"].storage
            storage.execute("UPDATE users SET preferred_lang = 'ja' WHERE username = 'mei'")   # mei is in bid 2's team
            storage.commit()
        before = self.call("get", "/api/calls/1", "aria")[1]["bids"][1]["preference"]
        p = self.prompt("mei")
        r = self.answer(p["prompt_id"], "left", "mei")
        self.assertFalse(r["coin"])   # self-votes earn nothing
        after = self.call("get", "/api/calls/1", "aria")[1]["bids"][1]["preference"]
        self.assertEqual(after["votes"], before["votes"])
        self.assertEqual(after["self_votes"], before["self_votes"] + 1)
        self.assertLess(after["reliability"], 1)

    def test_scorecard_only_for_the_decider_and_mods(self):
        bids = self.call("get", "/api/calls/1", "aria")[1]["bids"]
        yuki, team = bids[0]["preference"], bids[1]["preference"]
        self.assertGreater(yuki["chance_vs_average"], team["chance_vs_average"])   # seeded 2:0
        self.assertFalse(yuki["enough_votes"])
        self.assertIn("preference", self.call("get", "/api/calls/1", "admin")[1]["bids"][0])
        self.assertEqual(self.call("get", "/api/calls/1", "hana")[1]["bids"], [])

    def test_decoys_only_while_real_pairs_remain(self):
        p = self.prompt()
        self.answer(p["prompt_id"], "left")          # the only real pair (2 bids)
        self.comparisons.FIRST_DECOY_CHANCE = 1.0
        self.assertTrue(self.prompt()["done"])        # no decoy-only coin farming

    def test_bid_records_decoy_consent(self):
        sample = self.call("post", "/api/calls/1/samples", "demo", json={})[1]["id"]
        self.assertOk(self.call("post", "/api/calls/1/bids", "demo",
                                json={"roles": ["clean"], "sample_translation_id": sample, "allow_decoys": True}))
        with self.app.app_context():
            self.assertEqual(self.app.extensions["omnimics"].storage.query_scalar(
                "SELECT allow_decoys FROM bids WHERE bidder_id = (SELECT id FROM users WHERE username = 'demo')"), 1)


if __name__ == "__main__":
    unittest.main()
