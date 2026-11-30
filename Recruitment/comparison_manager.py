import random
import re

from Core.actor import Actor, is_mod
from Core.omnimics_error import OmnimicsError
from Data.DataStorage import DataStorage
from Recruitment.bradley_terry import chance_vs_average, fit
from Teams.team_manager import TeamManager


# Blind reader comparisons between bid samples.
# - Voters see two samples labelled A and B and pick the one that reads better.
# - Some prompts are decoys: a real sample next to a deliberately ruined copy of itself (only for
#   bids that consented). A voter's first prompt is a decoy half the time, later ones a quarter of
#   the time, and decoys only appear while real pairs are left (so they can't be farmed for coins).
#   Picking the ruined copy earns no coin and halves the voter's weight; spotting it restores some.
# - Votes from a bidder's own crew are kept but left out of the ranking. Their share is the bid's
#   "reliability" figure, shown to the creator and moderators.
# - The ranking uses Bradley-Terry (see bradley_terry.py), weighted by each voter's weight.
class ComparisonManager:
    FIRST_DECOY_CHANCE = 0.5   # until a voter has seen a decoy
    DECOY_CHANCE = 0.25        # afterwards
    COINS_PER_VOTE = 1
    DAILY_COIN_CAP = 5
    MIN_ACCOUNT_DAYS = 7
    MIN_VOTES_FOR_RANKING = 10
    WEIGHT_FLOOR, WEIGHT_PENALTY, WEIGHT_RECOVERY = 0.1, 0.5, 0.1
    PAGES_PER_SIDE = 2

    def __init__(self, storage: DataStorage, teams: TeamManager, rng: random.Random | None = None) -> None:
        self.__db = storage
        self.__teams = teams
        self.rng = rng or random.Random()

    # ---------------------------------------------------------- who can vote
    def __call(self, cid: int) -> dict:
        c = self.__db.query_one("SELECT c.*, s.creator_id, s.title AS series_title FROM recruitment_calls c "
                                "JOIN series s ON s.id = c.series_id WHERE c.id = ?", (cid,))
        if not c:
            raise OmnimicsError("Call not found.", 404)
        return c

    def __candidates(self, cid: int) -> list[dict]:
        return self.__db.query_all("SELECT * FROM bids WHERE call_id = ? AND status = 'pending' "
                                   "AND sample_translation_id IS NOT NULL ORDER BY id", (cid,))

    # None if this person may vote, otherwise the reason they can't (shown as-is)
    def why_not_eligible(self, actor: Actor | None, call: dict) -> str | None:
        if not actor:
            return "Log in to help choose."
        if call["status"] != "open":
            return "This call has closed."
        if actor.id == call["creator_id"]:
            return "You're the creator. You decide, so you don't vote."
        u = self.__db.query_one("SELECT preferred_lang, CAST(julianday('now') - julianday(created_at) AS INTEGER) AS age "
                                "FROM users WHERE id = ?", (actor.id,))
        if u["preferred_lang"] != call["lang"]:
            return "Only readers of this language vote. Set it as your reading language in Preferences."
        if u["age"] < self.MIN_ACCOUNT_DAYS:
            return f"Accounts can vote once they're {self.MIN_ACCOUNT_DAYS} days old."
        if len(self.__candidates(call["id"])) < 2:
            return "There aren't two samples to compare yet."
        return None

    def __crew_of(self, bid: dict) -> set[int]:
        ids = {bid["bidder_id"]}
        if bid["team_id"]:
            ids |= {r["user_id"] for r in self.__db.query_all("SELECT user_id FROM team_members WHERE team_id = ?",
                                                              (bid["team_id"],))}
        return ids

    # ---------------------------------------------------------- serving prompts
    def next_prompt(self, actor: Actor | None, cid: int) -> dict:
        call = self.__call(cid)
        reason = self.why_not_eligible(actor, call)
        if reason:
            return {"eligible": False, "reason": reason}
        db = self.__db
        # an unanswered prompt is shown again, so skipping can't be used to dodge decoys
        prompt = db.query_one("SELECT * FROM comparison_prompts WHERE call_id = ? AND voter_id = ? AND choice IS NULL "
                              "ORDER BY id DESC LIMIT 1", (cid, actor.id))
        if not prompt:
            prompt = self.__new_prompt(actor, cid)
            if not prompt:
                return {"eligible": True, "done": True, "reason": "You've compared every pair. Thank you!",
                        **self.__coin_status(actor)}
        bids = {b["id"]: b for b in db.query_all("SELECT * FROM bids WHERE id IN (?, ?)",
                                                 (prompt["left_bid_id"], prompt["right_bid_id"]))}
        sides = {}
        for side in ("left", "right"):
            bid = bids[prompt[f"{side}_bid_id"]]
            sides[side] = self.__side(bid, ruined=(prompt["decoy_side"] == side), seed=prompt["id"])
        return {"eligible": True, "done": False, "prompt_id": prompt["id"], "series_title": call["series_title"],
                "lang": call["lang"], "a": sides["left"], "b": sides["right"], **self.__coin_status(actor)}

    def __new_prompt(self, actor: Actor, cid: int) -> dict | None:
        db = self.__db
        candidates = self.__candidates(cid)
        done = {frozenset((r["left_bid_id"], r["right_bid_id"])) for r in db.query_all(
            "SELECT left_bid_id, right_bid_id FROM comparison_prompts WHERE call_id = ? AND voter_id = ? "
            "AND decoy_side IS NULL", (cid, actor.id))}
        pairs = [(a, b) for i, a in enumerate(candidates) for b in candidates[i + 1:]
                 if frozenset((a["id"], b["id"])) not in done]
        if not pairs:
            return None
        consenting = [b for b in candidates if b["allow_decoys"]]
        seen_decoy = db.query_scalar("SELECT COUNT(*) FROM comparison_prompts WHERE call_id = ? AND voter_id = ? "
                                     "AND decoy_side IS NOT NULL", (cid, actor.id))
        chance = self.DECOY_CHANCE if seen_decoy else self.FIRST_DECOY_CHANCE
        if consenting and self.rng.random() < chance:
            bid = min(consenting, key=lambda b: db.query_scalar(
                "SELECT COUNT(*) FROM comparison_prompts WHERE left_bid_id = ? AND decoy_side IS NOT NULL", (b["id"],)))
            pid = db.execute("INSERT INTO comparison_prompts (call_id, voter_id, left_bid_id, right_bid_id, decoy_side) "
                             "VALUES (?,?,?,?,?)", (cid, actor.id, bid["id"], bid["id"], self.rng.choice(["left", "right"])))
        else:
            # the pair with the fewest votes so far, so every pair gets compared
            def count(pair):
                return db.query_scalar("SELECT COUNT(*) FROM comparison_prompts WHERE decoy_side IS NULL AND "
                                       "choice IS NOT NULL AND ((left_bid_id = ? AND right_bid_id = ?) OR "
                                       "(left_bid_id = ? AND right_bid_id = ?))",
                                       (pair[0]["id"], pair[1]["id"], pair[1]["id"], pair[0]["id"]))
            counts = [count(p) for p in pairs]
            a, b = self.rng.choice([p for p, n in zip(pairs, counts) if n == min(counts)])
            if self.rng.random() < 0.5:
                a, b = b, a
            pid = db.execute("INSERT INTO comparison_prompts (call_id, voter_id, left_bid_id, right_bid_id) "
                             "VALUES (?,?,?,?)", (cid, actor.id, a["id"], b["id"]))
        db.commit()
        return db.query_one("SELECT * FROM comparison_prompts WHERE id = ?", (pid,))

    # What a voter sees for one side: the sample's first pages and its text boxes. Never who made it.
    def __side(self, bid: dict, ruined: bool, seed: int) -> dict:
        db = self.__db
        t = db.query_one("SELECT id, episode_id, lang FROM translations WHERE id = ?", (bid["sample_translation_id"],))
        pages = db.query_all("SELECT p.id, COALESCE(tp.image_url, p.image_url) AS image_url FROM pages p "
                             "LEFT JOIN translation_pages tp ON tp.page_id = p.id AND tp.translation_id = ? "
                             "WHERE p.episode_id = ? ORDER BY p.position LIMIT ?",
                             (t["id"], t["episode_id"], self.PAGES_PER_SIDE))
        ids = {p["id"] for p in pages}
        blocks = [{k: b[k] for k in ("page_id", "x", "y", "w", "h", "text", "font_size")}
                  for b in db.query_all("SELECT * FROM translation_blocks WHERE translation_id = ? ORDER BY id", (t["id"],))
                  if b["page_id"] in ids]
        return {"pages": pages, "blocks": ruin(blocks, seed) if ruined else blocks}

    # ---------------------------------------------------------- answering
    def answer(self, actor: Actor, prompt_id: int, choice: str | None) -> dict:
        db = self.__db
        p = db.query_one("SELECT * FROM comparison_prompts WHERE id = ?", (prompt_id,))
        if not p or p["voter_id"] != actor.id:
            raise OmnimicsError("Comparison not found.", 404)
        if p["choice"]:
            raise OmnimicsError("You've already answered this one.")
        if choice not in ("left", "right"):
            raise OmnimicsError("Pick A or B.")
        weight = db.query_scalar("SELECT vote_weight FROM users WHERE id = ?", (actor.id,))
        bids = {b["id"]: b for b in db.query_all("SELECT * FROM bids WHERE id IN (?, ?)",
                                                 (p["left_bid_id"], p["right_bid_id"]))}
        self_vote = any(actor.id in self.__crew_of(b) for b in bids.values())
        earned = False
        if p["decoy_side"]:
            passed = choice != p["decoy_side"]
            new_weight = min(1.0, weight + self.WEIGHT_RECOVERY) if passed else max(self.WEIGHT_FLOOR, weight * self.WEIGHT_PENALTY)
            db.execute("UPDATE users SET vote_weight = ? WHERE id = ?", (new_weight, actor.id))
            earned = passed and self.__coins_today(actor) < self.DAILY_COIN_CAP
        else:
            earned = not self_vote and self.__coins_today(actor) < self.DAILY_COIN_CAP
        if earned:
            db.execute("INSERT INTO coin_ledger (user_id, amount, reason) VALUES (?,?,?)",
                       (actor.id, self.COINS_PER_VOTE, f"comparison {prompt_id}"))
            db.execute("UPDATE users SET coins = coins + ? WHERE id = ?", (self.COINS_PER_VOTE, actor.id))
        db.execute("UPDATE comparison_prompts SET choice = ?, weight = ?, self_vote = ?, coin_awarded = ?, "
                   "answered_at = datetime('now') WHERE id = ?", (choice, weight, int(self_vote), int(earned), prompt_id))
        db.commit()
        # The reply never says whether it was a decoy, so decoys can't be learned.
        return {"ok": True, "coin": earned, **self.__coin_status(actor)}

    def __coins_today(self, actor: Actor) -> int:
        return self.__db.query_scalar("SELECT COALESCE(SUM(amount), 0) FROM coin_ledger WHERE user_id = ? "
                                      "AND reason LIKE 'comparison %' AND date(created_at) = date('now')", (actor.id,))

    def __coin_status(self, actor: Actor) -> dict:
        return {"coins": self.__db.query_scalar("SELECT coins FROM users WHERE id = ?", (actor.id,)),
                "coins_today": self.__coins_today(actor), "daily_cap": self.DAILY_COIN_CAP}

    # ---------------------------------------------------------- results (creator / moderators only)
    def scores(self, cid: int) -> dict:
        db = self.__db
        bids = db.query_all("SELECT id FROM bids WHERE call_id = ? AND sample_translation_id IS NOT NULL "
                            "AND status != 'withdrawn'", (cid,))
        ids = [b["id"] for b in bids]
        rows = db.query_all("SELECT * FROM comparison_prompts WHERE call_id = ? AND choice IS NOT NULL", (cid,))
        wins, counted, self_votes, decoys = {}, {i: 0 for i in ids}, {i: 0 for i in ids}, {i: [0, 0] for i in ids}
        for r in rows:
            left, right = r["left_bid_id"], r["right_bid_id"]
            if r["decoy_side"]:
                if left in decoys:
                    decoys[left][0] += 1
                    decoys[left][1] += int(r["choice"] != r["decoy_side"])
                continue
            for b in (left, right):
                if b in counted:
                    if r["self_vote"]:
                        self_votes[b] += 1
                    else:
                        counted[b] += 1
            if r["self_vote"] or left not in counted or right not in counted:
                continue
            winner, loser = (left, right) if r["choice"] == "left" else (right, left)
            wins[(winner, loser)] = wins.get((winner, loser), 0) + (r["weight"] or 1.0)
        strengths = fit(ids, wins) if ids else {}
        out = {}
        for i in ids:
            total = counted[i] + self_votes[i]
            out[i] = {"strength": round(strengths[i], 3), "chance_vs_average": round(chance_vs_average(strengths[i]), 3),
                      "votes": counted[i], "self_votes": self_votes[i],
                      "reliability": round(1 - self_votes[i] / total, 2) if total else None,
                      "enough_votes": counted[i] >= self.MIN_VOTES_FOR_RANKING,
                      "decoys_shown": decoys[i][0], "decoys_caught": decoys[i][1]}
        return out


# ---------------------------------------------------------- decoys
# A deliberately ruined copy of a sample: text scrambled, every other box dropped, the rest pushed
# off their bubbles and shrunk. Meant to be obviously worse to anyone who reads the language.
def ruin(blocks: list[dict], seed: int) -> list[dict]:
    rng = random.Random(seed)
    out = []
    for i, b in enumerate(blocks):
        if i % 2 == 1:
            continue
        text = b["text"]
        if re.search(r"\s", text.strip()):
            words = text.split()
            rng.shuffle(words)
            text = " ".join(w[::-1] if rng.random() < 0.5 else w for w in words)
        else:
            chars = list(text)
            rng.shuffle(chars)
            text = "".join(chars) + "".join(rng.choice(chars) for _ in range(len(chars) // 2))
        out.append({**b, "text": text, "x": min(90.0, b["x"] + 18), "y": min(92.0, b["y"] + 10), "font_size": 9})
    return out
