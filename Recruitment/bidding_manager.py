from Core.actor import Actor, is_mod
from Core.omnimics_error import OmnimicsError
from Data.DataStorage import DataStorage
from Data.storage_errors import ConstraintError
from Moderation.activity_log import ActivityLog
from Recruitment.claim_manager import ClaimManager
from Recruitment.comparison_manager import ComparisonManager
from Teams.team_manager import TeamManager
from Translation.pipeline_manager import PipelineManager
from Translation.stages import REQUIRED_STAGES, STAGES


# Recruitment calls and bids. The creator opens a call for a language, crews bid with a
# sample and a rate, and the creator awards it. Moderators decide only once the creator
# has been inactive for ClaimManager.INACTIVE_DAYS.
class BiddingManager:
    MODES = ("team", "individuals", "either")

    def __init__(self, storage: DataStorage, log: ActivityLog, claims: ClaimManager,
                 pipeline: PipelineManager, teams: TeamManager, comparisons: ComparisonManager) -> None:
        self.__db = storage
        self.__log = log
        self.__claims = claims
        self.__pipeline = pipeline
        self.__teams = teams
        self.__comparisons = comparisons

    def __load_call(self, cid: int) -> dict | None:
        return self.__db.query_one("SELECT c.*, s.title AS series_title, s.creator_id, s.original_lang, s.cover_url "
                                   "FROM recruitment_calls c JOIN series s ON s.id = c.series_id WHERE c.id = ?", (cid,))

    def can_decide(self, call: dict, actor: Actor | None) -> bool:
        return bool(actor and (actor.id == call["creator_id"]
                               or (is_mod(actor) and self.__claims.creator_inactive(call["series_id"]))))

    def __open_call_or_404(self, cid: int) -> dict:
        c = self.__load_call(cid)
        if not c or c["status"] != "open":
            raise OmnimicsError("This call isn't open.", 404)
        return c

    # ---------------------------------------------------------- calls
    def open_call(self, actor: Actor, sid: int, data: dict) -> dict:
        s = self.__db.query_one("SELECT * FROM series WHERE id = ?", (sid,))
        if not s or s["creator_id"] != actor.id:
            raise OmnimicsError("Only the creator can open a call.", 403)
        if not s["accept_translations"] or s["status"] == "removed":
            raise OmnimicsError("Turn on 'accept community translations' first.")
        lang, mode = data.get("lang"), data.get("mode", "either")
        if not self.__db.query_scalar("SELECT 1 FROM languages WHERE code = ?", (lang,)) or lang == s["original_lang"]:
            raise OmnimicsError("Pick a language other than the original.")
        if mode not in self.MODES:
            raise OmnimicsError("Mode must be team, individuals or either.")
        if self.__claims.live_claim(sid, lang):
            raise OmnimicsError("A crew already holds this language. Release or revoke that claim first.")
        sample_ep = data.get("sample_episode_id") or None
        if sample_ep and not self.__db.query_scalar("SELECT 1 FROM episodes WHERE id = ? AND series_id = ?",
                                                    (sample_ep, sid)):
            raise OmnimicsError("Sample episode must be from this series.")
        try:
            cid = self.__db.execute(
                "INSERT INTO recruitment_calls (series_id, lang, mode, sample_episode_id, description, created_by, "
                "closes_at) VALUES (?,?,?,?,?,?,?)", (sid, lang, mode, sample_ep, (data.get("description") or "")[:1000],
                                                      actor.id, data.get("closes_at") or None))
        except ConstraintError:
            raise OmnimicsError("There's already an open call for this language.")
        self.__log.record("CALL_OPENED", f"series {sid} -> {lang} ({mode})", actor=actor)
        self.__db.commit()
        return {"id": cid}

    def list_open_calls(self) -> list[dict]:
        return self.__db.query_all(
            "SELECT c.*, s.title AS series_title, s.cover_url, l.name AS lang_name, "
            "(SELECT COUNT(*) FROM bids b WHERE b.call_id = c.id AND b.status = 'pending') AS bid_count "
            "FROM recruitment_calls c JOIN series s ON s.id = c.series_id JOIN languages l ON l.code = c.lang "
            "WHERE c.status = 'open' AND s.status != 'removed' ORDER BY c.created_at DESC, c.id DESC")

    # Bids and rates are visible to whoever decides, and to moderators. Others see only their own.
    def get_call(self, actor: Actor | None, cid: int) -> dict:
        db = self.__db
        c = self.__load_call(cid)
        if not c:
            raise OmnimicsError("Call not found.", 404)
        c["can_decide"] = self.can_decide(c, actor)
        c["creator_inactive"] = self.__claims.creator_inactive(c["series_id"])
        c["episodes"] = db.query_all("SELECT id, number, title FROM episodes WHERE series_id = ? ORDER BY number",
                                     (c["series_id"],))
        bids = db.query_all("SELECT b.*, u.username, u.display_name, t.name AS team_name FROM bids b "
                            "JOIN users u ON u.id = b.bidder_id LEFT JOIN teams t ON t.id = b.team_id "
                            "WHERE b.call_id = ? AND b.status != 'withdrawn' ORDER BY b.created_at, b.id", (cid,))
        for b in bids:
            b["sample"] = db.query_one(
                "SELECT t.id, t.lang, t.status, t.is_sample, e.number, e.id AS episode_id, s.title AS series_title "
                "FROM translations t JOIN episodes e ON e.id = t.episode_id "
                "JOIN series s ON s.id = e.series_id WHERE t.id = ?", (b["sample_translation_id"],)) \
                if b["sample_translation_id"] else None
            b["checks"] = db.query_one(
                "SELECT COUNT(*) AS flagged, SUM(severity = 'error') AS errors, SUM(status = 'false_alarm') AS false_alarms "
                "FROM check_flags WHERE translation_id = ? AND status != 'fixed'", (b["sample_translation_id"],)) \
                if b["sample_translation_id"] else None
            b["track_record"] = db.query_scalar(
                "SELECT COUNT(*) FROM translations WHERE status = 'approved' AND is_sample = 0 AND "
                + ("team_id = ?" if b["team_id"] else "translator_id = ?"), (b["team_id"] or b["bidder_id"],))
        if c["can_decide"] or is_mod(actor):   # readers' blind preference, only for whoever decides
            prefs = self.__comparisons.scores(cid)
            for b in bids:
                b["preference"] = prefs.get(b["id"])
        c["compare_blocked_reason"] = self.__comparisons.why_not_eligible(actor, c)
        c["bids"] = bids if (c["can_decide"] or is_mod(actor)) else \
            [b for b in bids if actor and b["bidder_id"] == actor.id]
        c["bid_count"] = len(bids)
        if actor:
            c["my_samples"] = db.query_all(
                "SELECT t.id, e.number, t.stage, t.status FROM translations t JOIN episodes e ON e.id = t.episode_id "
                "WHERE t.is_sample = 1 AND t.translator_id = ? AND t.lang = ? AND e.series_id = ?",
                (actor.id, c["lang"], c["series_id"]))
            c["my_portfolio"] = db.query_all(
                "SELECT t.id, t.lang, e.number, s.title AS series_title FROM translations t "
                "JOIN episodes e ON e.id = t.episode_id JOIN series s ON s.id = e.series_id "
                "WHERE t.translator_id = ? AND t.status = 'approved' AND t.is_sample = 0", (actor.id,))
            c["my_owned_teams"] = db.query_all("SELECT t.id, t.name FROM team_members m JOIN teams t "
                                               "ON t.id = m.team_id WHERE m.user_id = ? AND m.role = 'owner'",
                                               (actor.id,))
        else:
            c["my_samples"], c["my_portfolio"], c["my_owned_teams"] = [], [], []
        return c

    def cancel_call(self, actor: Actor, cid: int) -> dict:
        c = self.__load_call(cid)
        if not c or c["creator_id"] != actor.id or c["status"] != "open":
            raise OmnimicsError("You can't cancel this call.", 403)
        self.__db.execute("UPDATE recruitment_calls SET status = 'cancelled' WHERE id = ?", (cid,))
        self.__db.execute("UPDATE bids SET status = 'lost' WHERE call_id = ? AND status = 'pending'", (cid,))
        self.__log.record("CALL_CANCELLED", f"call {cid}", actor=actor)
        self.__db.commit()
        return {"ok": True}

    # ---------------------------------------------------------- bids
    # A sample uses the normal editor but never reaches readers or the review queue.
    def start_sample(self, actor: Actor, cid: int, data: dict) -> dict:
        c = self.__open_call_or_404(cid)
        eid = data.get("episode_id") or c["sample_episode_id"]
        if not self.__db.query_scalar("SELECT 1 FROM episodes WHERE id = ? AND series_id = ?", (eid, c["series_id"])):
            raise OmnimicsError("Pick an episode from this series.")
        team_id = data.get("team_id") or None
        if team_id and not self.__teams.role_of(team_id, actor.id):
            raise OmnimicsError("You're not in that team.", 403)
        existing = self.__db.query_scalar("SELECT id FROM translations WHERE episode_id = ? AND lang = ? "
                                          "AND translator_id = ? AND is_sample = 1", (eid, c["lang"], actor.id))
        if existing:
            return {"id": existing}
        tid = self.__pipeline.create_translation(eid, c["lang"], actor.id, team_id, is_sample=True)
        self.__log.record("SAMPLE_STARTED", f"call {cid} episode {eid}", actor=actor, team_id=team_id)
        self.__db.commit()
        return {"id": tid}

    # One live bid per person per call: bidding again updates it.
    # A team bid covers every stage; a solo bid names the roles it covers.
    def submit_bid(self, actor: Actor, cid: int, data: dict) -> dict:
        c = self.__open_call_or_404(cid)
        if actor.id == c["creator_id"]:
            raise OmnimicsError("You can't bid on your own call.")
        team_id = data.get("team_id") or None
        if team_id:
            if c["mode"] == "individuals":
                raise OmnimicsError("This call is for individuals, not teams.")
            if self.__teams.role_of(team_id, actor.id) != "owner":
                raise OmnimicsError("Only the team owner can bid for the team.", 403)
            roles = list(STAGES)
        else:
            if c["mode"] == "team":
                raise OmnimicsError("This call is for teams only.")
            roles = [r for r in STAGES if r in (data.get("roles") or [])]
            if not roles:
                raise OmnimicsError("Pick at least one role you're bidding for.")
        sample_id = data.get("sample_translation_id")
        self.__check_sample(actor, c, team_id, sample_id)
        fields = (team_id, ",".join(roles), (data.get("message") or "")[:1000], (data.get("rate") or "")[:80],
                  sample_id, (data.get("sample_note") or "")[:500], int(bool(data.get("allow_decoys"))))
        existing = self.__db.query_scalar("SELECT id FROM bids WHERE call_id = ? AND bidder_id = ? "
                                          "AND status = 'pending'", (cid, actor.id))
        if existing:
            self.__db.execute("UPDATE bids SET team_id = ?, roles = ?, message = ?, rate = ?, "
                              "sample_translation_id = ?, sample_note = ?, allow_decoys = ? WHERE id = ?",
                              (*fields, existing))
            bid = existing
        else:
            bid = self.__db.execute("INSERT INTO bids (team_id, roles, message, rate, sample_translation_id, "
                                    "sample_note, allow_decoys, call_id, bidder_id) VALUES (?,?,?,?,?,?,?,?,?)",
                                    (*fields, cid, actor.id))
        self.__log.record("BID_SUBMITTED", f"call {cid} bid {bid} roles={','.join(roles)}", actor=actor,
                          team_id=team_id)
        self.__db.commit()
        return {"id": bid}

    # the sample must be the bidder's: made for this call, or their own approved past work
    def __check_sample(self, actor: Actor, call: dict, team_id, sample_id) -> None:
        sample = self.__db.query_one("SELECT t.*, e.series_id FROM translations t JOIN episodes e "
                                     "ON e.id = t.episode_id WHERE t.id = ?", (sample_id,)) if sample_id else None
        if not sample:
            raise OmnimicsError("Attach a sample: one made for this call, or one of your approved translations.")
        mine = sample["translator_id"] == actor.id or (team_id and sample["team_id"] == team_id)
        made_for_call = sample["is_sample"] and sample["series_id"] == call["series_id"] and sample["lang"] == call["lang"]
        portfolio = not sample["is_sample"] and sample["status"] == "approved"
        if not mine or not (made_for_call or portfolio):
            raise OmnimicsError("That sample isn't yours, or isn't for this call.")

    def withdraw_bid(self, actor: Actor, bid: int) -> dict:
        b = self.__db.query_one("SELECT * FROM bids WHERE id = ?", (bid,))
        if not b or b["bidder_id"] != actor.id or b["status"] != "pending":
            raise OmnimicsError("You can't withdraw this bid.", 403)
        self.__db.execute("UPDATE bids SET status = 'withdrawn' WHERE id = ?", (bid,))
        self.__log.record("BID_WITHDRAWN", f"bid {bid}", actor=actor)
        self.__db.commit()
        return {"ok": True}

    # ---------------------------------------------------------- awarding
    # One team bid, or individual bids that together cover every required stage, each
    # stage only once. Creates the claim on a trial and closes the call.
    def award(self, actor: Actor, cid: int, bid_ids: list) -> dict:
        c = self.__open_call_or_404(cid)
        if not self.can_decide(c, actor):
            raise OmnimicsError("Only the creator decides (moderators may, once the creator has been inactive "
                                f"for {ClaimManager.INACTIVE_DAYS} days).", 403)
        ids = [int(i) for i in bid_ids or []]
        chosen = [self.__db.query_one("SELECT * FROM bids WHERE id = ? AND call_id = ? AND status = 'pending'",
                                      (i, cid)) for i in ids]
        if not ids or None in chosen:
            raise OmnimicsError("Pick at least one pending bid.")
        if any(b["team_id"] for b in chosen) and len(chosen) > 1:
            raise OmnimicsError("A team bid covers every stage on its own. Pick it alone.")
        members = self.__crew_from_bids(chosen)
        try:
            claim = self.__db.execute("INSERT INTO claims (series_id, lang, team_id, call_id) VALUES (?,?,?,?)",
                                      (c["series_id"], c["lang"], chosen[0]["team_id"], cid))
        except ConstraintError:
            raise OmnimicsError("A crew already holds this language.")
        self.__db.execute_many("INSERT OR IGNORE INTO claim_members (claim_id, user_id, stage) VALUES (?,?,?)",
                               [(claim, uid, st) for uid, st in members])
        self.__db.execute(f"UPDATE bids SET status = CASE WHEN id IN ({','.join('?' * len(ids))}) THEN 'won' "
                          f"ELSE 'lost' END WHERE call_id = ? AND status = 'pending'", (*ids, cid))
        self.__db.execute("UPDATE recruitment_calls SET status = 'awarded' WHERE id = ?", (cid,))
        self.__log.record("CLAIM_AWARDED", f"call {cid} -> claim {claim} (bids {ids})", actor=actor,
                          team_id=chosen[0]["team_id"])
        self.__db.commit()
        return {"claim_id": claim}

    # [(user_id, stage)] for the new crew; 'all' means every stage
    def __crew_from_bids(self, chosen: list[dict]) -> list[tuple]:
        if chosen[0]["team_id"]:
            return [(r["user_id"], "all") for r in self.__db.query_all(
                "SELECT user_id FROM team_members WHERE team_id = ?", (chosen[0]["team_id"],))]
        covered = {}
        for b in chosen:
            for st in b["roles"].split(","):
                if st in covered:
                    raise OmnimicsError(f"Two of the bids you picked both cover {st}. Pick one per stage.")
                covered[st] = b["bidder_id"]
        missing = [st for st in REQUIRED_STAGES if st not in covered]
        if missing:
            raise OmnimicsError("Still uncovered: " + ", ".join(missing) + ". (Cleaning is optional.)")
        return [(uid, st) for st, uid in covered.items()]
