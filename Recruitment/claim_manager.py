from Comics.series_queries import can_see_series
from Core.actor import Actor, is_mod
from Core.omnimics_error import OmnimicsError
from Data.DataStorage import DataStorage
from Moderation.activity_log import ActivityLog
from Translation.stages import STAGES

STAGE_NAMES = {"clean": "Cleaning", "translate": "Translating", "typeset": "Typesetting",
               "proofread": "Proofreading", "qc": "Quality check"}


# Claims: which crew holds the exclusive right to translate a series into a language.
# A claim starts on a trial, becomes active after enough approved episodes, and can be put
# on probation or released by the creator, or revoked by moderators.
class ClaimManager:
    LIVE = ("trial", "active", "probation")
    INACTIVE_DAYS = 30   # creator silent this long => moderators may decide for them
    MAX_SCHEDULE_DAYS = 60

    def __init__(self, storage: DataStorage, log: ActivityLog) -> None:
        self.__db = storage
        self.__log = log

    # ---------------------------------------------------------- lookups used by other managers
    def live_claim(self, series_id: int, lang: str) -> dict | None:
        return self.__db.query_one(
            f"SELECT * FROM claims WHERE series_id = ? AND lang = ? AND status IN "
            f"({','.join('?' * len(self.LIVE))})", (series_id, lang, *self.LIVE))

    def members(self, claim_id: int) -> list[dict]:
        return self.__db.query_all(
            "SELECT m.user_id, m.stage, u.username, u.display_name FROM claim_members m "
            "JOIN users u ON u.id = m.user_id WHERE m.claim_id = ? ORDER BY m.stage", (claim_id,))

    def holder_name(self, claim: dict) -> str:
        if claim["team_id"]:
            return self.__db.query_scalar("SELECT name FROM teams WHERE id = ?", (claim["team_id"],))
        return ", ".join(sorted({m["display_name"] for m in self.members(claim["id"])}))

    def days_since(self, timestamp: str | None) -> int | None:
        return self.__db.query_scalar("SELECT CAST(julianday('now') - julianday(?) AS INTEGER)",
                                      (timestamp,)) if timestamp else None

    def creator_inactive(self, series_id: int) -> bool:
        last = self.__db.query_scalar("SELECT u.last_active FROM series s JOIN users u ON u.id = s.creator_id "
                                      "WHERE s.id = ?", (series_id,))
        days = self.days_since(last)
        return days is None or days >= self.INACTIVE_DAYS

    # each approved episode counts toward passing the trial
    def record_approved_episode(self, actor: Actor, claim_id: int) -> None:
        c = self.__db.query_one("SELECT * FROM claims WHERE id = ?", (claim_id,))
        if not c or c["status"] != "trial":
            return
        left = max(0, c["trial_left"] - 1)
        self.__db.execute("UPDATE claims SET trial_left = ?, status = ?, updated_at = datetime('now') WHERE id = ?",
                          (left, "active" if left == 0 else "trial", c["id"]))
        if left == 0:
            self.__log.record("CLAIM_TRIAL_PASSED", f"claim {c['id']}", actor=actor, team_id=c["team_id"])

    # ---------------------------------------------------------- series page
    # Per-language status: who holds it and any open call. Creator/mods also see claim health.
    def series_translations(self, actor: Actor | None, sid: int) -> dict:
        db = self.__db
        s = db.query_one("SELECT id, creator_id, original_lang, accept_translations, status FROM series WHERE id = ?",
                         (sid,))
        if not s or not can_see_series(s, actor):
            raise OmnimicsError("Series not found.", 404)
        insider = bool(actor and (actor.id == s["creator_id"] or is_mod(actor)))
        out = []
        for lang in db.query_all("SELECT code, name FROM languages WHERE code != ? ORDER BY name",
                                 (s["original_lang"],)):
            c = self.live_claim(sid, lang["code"])
            call = db.query_one("SELECT id, mode, status, created_at FROM recruitment_calls WHERE series_id = ? "
                                "AND lang = ? AND status = 'open'", (sid, lang["code"]))
            if not c and not call and not insider:
                continue
            row = {"lang": lang["code"], "name": lang["name"], "call": call, "claim": None}
            if c:
                members = self.members(c["id"])
                row["claim"] = {"id": c["id"], "holder": self.holder_name(c), "team_id": c["team_id"],
                                "is_member": bool(actor and actor.id in {m["user_id"] for m in members})}
                if insider or row["claim"]["is_member"]:
                    row["claim"].update(status=c["status"], trial_left=c["trial_left"], members=members)
                row["progress"] = self.progress(c)
            row["approved"] = db.query_scalar(
                "SELECT COUNT(*) FROM translations t JOIN episodes e ON e.id = t.episode_id "
                "WHERE e.series_id = ? AND t.lang = ? AND t.status = 'approved' AND t.is_sample = 0",
                (sid, lang["code"]))
            out.append(row)
        return {"languages": out, "is_creator": bool(actor and actor.id == s["creator_id"]),
                "accept_translations": s["accept_translations"]}

    # ---------------------------------------------------------- changing a claim
    # Creator: probation, release, or lift a probation back to active. Moderators: anything.
    def set_status(self, actor: Actor, claim_id: int, status: str | None, note: str | None) -> dict:
        c = self.__db.query_one("SELECT c.*, s.creator_id FROM claims c JOIN series s ON s.id = c.series_id "
                                "WHERE c.id = ?", (claim_id,))
        if not c:
            raise OmnimicsError("Claim not found.", 404)
        if is_mod(actor):
            allowed = {"trial", "active", "probation", "released", "revoked"}
        elif actor.id == c["creator_id"]:
            allowed = {"probation", "released", "active"}
        else:
            allowed = set()
        if status not in allowed:
            raise OmnimicsError("You can't set that status.", 403)
        if actor.id == c["creator_id"] and not is_mod(actor) and status == "active" and c["status"] != "probation":
            raise OmnimicsError("You can only lift a probation back to active.", 403)
        if c["status"] in ("released", "revoked") and status in self.LIVE and self.live_claim(c["series_id"], c["lang"]):
            raise OmnimicsError("Another crew already holds this language.")
        self.__db.execute("UPDATE claims SET status = ?, status_note = ?, updated_at = datetime('now') WHERE id = ?",
                          (status, (note or "")[:500], claim_id))
        self.__log.record("CLAIM_STATUS_CHANGED", f"claim {claim_id}: {c['status']} -> {status}. {note or ''}"[:300],
                          actor=actor, team_id=c["team_id"])
        self.__db.commit()
        return {"ok": True}

    # ---------------------------------------------------------- release progress
    # What readers see: the next untranslated episode, which stage it's at, and when to expect it.
    def progress(self, claim: dict) -> dict:
        db = self.__db
        nxt = db.query_one(
            "SELECT e.id, e.number FROM episodes e WHERE e.series_id = ? AND NOT EXISTS (SELECT 1 FROM translations t "
            "WHERE t.episode_id = e.id AND t.lang = ? AND t.status = 'approved' AND t.is_sample = 0) "
            "ORDER BY e.number LIMIT 1", (claim["series_id"], claim["lang"]))
        approved = [r["reviewed_at"] for r in db.query_all(
            "SELECT reviewed_at FROM translations WHERE claim_id = ? AND status = 'approved' AND reviewed_at IS NOT NULL "
            "ORDER BY reviewed_at DESC LIMIT 6", (claim["id"],))]
        pace = None
        if len(approved) >= 2:
            span = db.query_scalar("SELECT julianday(?) - julianday(?)", (approved[0], approved[-1]))
            pace = round(span / (len(approved) - 1), 1)
        out = {"every_days": claim.get("release_every_days"), "pace_days": pace, "up_to_date": nxt is None,
               "next_episode": nxt["number"] if nxt else None, "stage": None, "stage_label": "Up to date",
               "step": None, "steps": len(STAGES), "expected_at": None, "late": False}
        if not nxt:
            return out
        t = db.query_one("SELECT stage, status FROM translations WHERE episode_id = ? AND lang = ? AND is_sample = 0 "
                         "AND claim_id = ? ORDER BY id DESC LIMIT 1", (nxt["id"], claim["lang"], claim["id"]))
        if not t:
            out["stage_label"] = "Not started"
        elif t["status"] == "submitted":
            out.update(stage="review", stage_label="Waiting for the creator's approval", step=len(STAGES))
        else:
            out.update(stage=t["stage"], step=STAGES.index(t["stage"]) + 1,
                       stage_label=("Being revised: " if t["status"] == "rejected" else "") + STAGE_NAMES[t["stage"]])
        if claim.get("release_every_days"):
            base = approved[0] if approved else claim["created_at"]
            row = db.query_one("SELECT date(?, '+' || ? || ' days') AS due, date('now') > date(?, '+' || ? || ' days') AS late",
                               (base, claim["release_every_days"], base, claim["release_every_days"]))
            out.update(expected_at=row["due"], late=bool(row["late"]))
        return out

    # The crew promises a pace ("every 7 days"); 0 or empty removes the promise.
    def set_schedule(self, actor: Actor, claim_id: int, every_days) -> dict:
        c = self.__db.query_one("SELECT * FROM claims WHERE id = ?", (claim_id,))
        if not c or c["status"] not in self.LIVE:
            raise OmnimicsError("Claim not found.", 404)
        if actor.id not in {m["user_id"] for m in self.members(claim_id)} and not is_mod(actor):
            raise OmnimicsError("Only the crew can set its schedule.", 403)
        try:
            days = int(every_days or 0)
        except (TypeError, ValueError):
            raise OmnimicsError("Use a number of days.")
        if not 0 <= days <= self.MAX_SCHEDULE_DAYS:
            raise OmnimicsError(f"Pick between 1 and {self.MAX_SCHEDULE_DAYS} days (or 0 for no schedule).")
        self.__db.execute("UPDATE claims SET release_every_days = ?, updated_at = datetime('now') WHERE id = ?",
                          (days or None, claim_id))
        self.__db.commit()
        return {"ok": True}

    # anyone can raise a concern; moderators see it in the claims panel
    def report(self, actor: Actor, claim_id: int, body: str) -> dict:
        body = (body or "").strip()
        if not body:
            raise OmnimicsError("Say what the problem is.")
        if not self.__db.query_scalar("SELECT 1 FROM claims WHERE id = ?", (claim_id,)):
            raise OmnimicsError("Claim not found.", 404)
        self.__db.execute("INSERT INTO claim_reports (claim_id, user_id, body) VALUES (?,?,?)",
                          (claim_id, actor.id, body[:1000]))
        self.__log.record("CLAIM_REPORTED", f"claim {claim_id}", actor=actor)
        self.__db.commit()
        return {"ok": True}
