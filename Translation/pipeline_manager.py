from Comics.upload_storage import UploadStorage
from Core.actor import Actor, is_mod
from Core.omnimics_error import OmnimicsError
from Data.DataStorage import DataStorage
from Moderation.activity_log import ActivityLog
from Recruitment.claim_manager import ClaimManager
from Teams.team_manager import TeamManager
from Translation.stages import BLOCK_STAGES, OPEN_STATUSES, STAGES


# The translation pipeline: clean -> translate -> typeset -> proofread -> qc -> creator review.
# Each stage has an assignee. The lead (whoever started it, or the team owner) can do or
# assign any stage. Translations are text boxes over the original pages, never re-drawn art.
class PipelineManager:
    def __init__(self, storage: DataStorage, log: ActivityLog, uploads: UploadStorage,
                 claims: ClaimManager, teams: TeamManager) -> None:
        self.__db = storage
        self.__log = log
        self.__uploads = uploads
        self.__claims = claims
        self.__teams = teams
        self.__submit_gates = []   # callables(translation) that raise OmnimicsError to stop a submission

    # Other managers (e.g. the automatic checks) can refuse a QC submission.
    def add_submit_gate(self, gate) -> None:
        self.__submit_gates.append(gate)

    # ---------------------------------------------------------- helpers
    # Inserts a translation and its five stage tasks. With a claim, each stage goes to the
    # crew member hired for it; otherwise to whoever started it.
    def create_translation(self, eid: int, lang: str, uid: int, team_id: int | None = None,
                           claim: dict | None = None, is_sample: bool = False) -> int:
        tid = self.__db.execute(
            "INSERT INTO translations (episode_id, lang, translator_id, team_id, claim_id, is_sample) "
            "VALUES (?,?,?,?,?,?)", (eid, lang, uid, team_id, claim["id"] if claim else None, int(is_sample)))
        by_stage = {m["stage"]: m["user_id"] for m in self.__claims.members(claim["id"])} if claim else {}
        self.__db.execute_many("INSERT INTO translation_tasks (translation_id, stage, assignee_id) VALUES (?,?,?)",
                               [(tid, st, by_stage.get(st, uid)) for st in STAGES])
        return tid

    def load(self, tid: int) -> dict | None:
        return self.__db.query_one(
            "SELECT t.*, e.series_id, s.creator_id, s.title AS series_title, e.title AS episode_title, "
            "e.number FROM translations t JOIN episodes e ON e.id = t.episode_id "
            "JOIN series s ON s.id = e.series_id WHERE t.id = ?", (tid,))

    # people who may be assigned stages: the lead, the claim's crew, and team members
    def crew(self, t: dict) -> set[int]:
        ids = {t["translator_id"]}
        if t["claim_id"]:
            ids |= {m["user_id"] for m in self.__claims.members(t["claim_id"])}
        if t["team_id"]:
            ids |= {r["user_id"] for r in self.__db.query_all("SELECT user_id FROM team_members WHERE team_id = ?",
                                                              (t["team_id"],))}
        return ids

    def is_lead(self, t: dict, uid: int) -> bool:
        return uid == t["translator_id"] or bool(t["team_id"] and self.__teams.role_of(t["team_id"], uid) == "owner")

    def can_work_stage(self, t: dict, uid: int) -> bool:
        if t["status"] not in OPEN_STATUSES:
            return False
        assignee = self.__db.query_scalar("SELECT assignee_id FROM translation_tasks WHERE translation_id = ? "
                                          "AND stage = ?", (t["id"], t["stage"]))
        return self.is_lead(t, uid) or uid == assignee

    def __require_turn(self, actor: Actor, tid: int) -> dict:
        t = self.load(tid)
        if not t or not self.can_work_stage(t, actor.id):
            raise OmnimicsError("It's not your turn on this translation.", 403)
        return t

    # ---------------------------------------------------------- starting
    # Only the crew holding the live claim for this language may start real work.
    def start(self, actor: Actor, eid: int, lang: str | None) -> dict:
        e = self.__db.query_one("SELECT e.series_id, s.original_lang, s.accept_translations FROM episodes e "
                                "JOIN series s ON s.id = e.series_id WHERE e.id = ?", (eid,))
        if not e:
            raise OmnimicsError("Episode not found.", 404)
        if not e["accept_translations"]:
            raise OmnimicsError("This creator isn't accepting translations.", 403)
        if not lang or lang == e["original_lang"]:
            raise OmnimicsError("Pick a language different from the original.")
        claim = self.__claims.live_claim(e["series_id"], lang)
        if not claim:
            call = self.__db.query_scalar("SELECT id FROM recruitment_calls WHERE series_id = ? AND lang = ? "
                                          "AND status = 'open'", (e["series_id"], lang))
            raise OmnimicsError("Nobody holds this language yet. " + ("Bid on the open call to get it."
                                if call else "The creator hasn't opened a call for it."), 403)
        if actor.id not in {m["user_id"] for m in self.__claims.members(claim["id"])}:
            raise OmnimicsError("Another crew holds this language for this series.", 403)
        existing = self.__db.query_one("SELECT id FROM translations WHERE episode_id = ? AND lang = ? "
                                       "AND is_sample = 0 AND claim_id = ?", (eid, lang, claim["id"]))
        if existing:
            return existing
        tid = self.create_translation(eid, lang, actor.id, claim["team_id"], claim)
        self.__log.record("TRANSLATION_STARTED", f"episode {eid} -> {lang}", actor=actor, team_id=claim["team_id"])
        self.__db.commit()
        return {"id": tid}

    # ---------------------------------------------------------- the editor
    def get(self, actor: Actor, tid: int) -> dict:
        t = self.load(tid)
        if not t or not (actor.id in self.crew(t) or actor.id == t["creator_id"] or is_mod(actor)):
            raise OmnimicsError("Translation not found.", 404)
        db = self.__db
        t["pages"] = db.query_all("SELECT id, position, image_url FROM pages WHERE episode_id = ? ORDER BY position",
                                  (t["episode_id"],))
        cleaned = {r["page_id"]: r["image_url"] for r in db.query_all(
            "SELECT page_id, image_url FROM translation_pages WHERE translation_id = ?", (tid,))}
        for p in t["pages"]:
            p["original_url"] = p["image_url"]
            p["cleaned_url"] = cleaned.get(p["id"])
            p["image_url"] = cleaned.get(p["id"], p["image_url"])
        t["blocks"] = db.query_all("SELECT * FROM translation_blocks WHERE translation_id = ?", (tid,))
        t["tasks"] = db.query_all("SELECT k.*, a.username AS assignee, a.display_name AS assignee_name, "
                                  "d.display_name AS done_by_name FROM translation_tasks k "
                                  "LEFT JOIN users a ON a.id = k.assignee_id LEFT JOIN users d ON d.id = k.done_by "
                                  "WHERE k.translation_id = ?", (tid,))
        t["tasks"].sort(key=lambda k: STAGES.index(k["stage"]))
        t["team_name"] = db.query_scalar("SELECT name FROM teams WHERE id = ?", (t["team_id"],)) if t["team_id"] else None
        crew = self.crew(t)
        t["crew"] = db.query_all(f"SELECT id, username, display_name FROM users WHERE id IN "
                                 f"({','.join('?' * len(crew))})", tuple(crew))
        t["can_work"] = self.can_work_stage(t, actor.id)
        t["can_assign"] = bool(self.is_lead(t, actor.id) and t["status"] in OPEN_STATUSES)
        t["can_review"] = actor.id == t["creator_id"] and t["status"] == "submitted" and not t["is_sample"]
        t["sample_call_id"] = db.query_scalar("SELECT id FROM recruitment_calls WHERE series_id = ? AND lang = ? "
                                              "ORDER BY status = 'open' DESC, id DESC LIMIT 1",
                                              (t["series_id"], t["lang"])) if t["is_sample"] else None
        t["is_creator"] = actor.id == t["creator_id"]
        t["stages"] = STAGES
        return t

    def assign(self, actor: Actor, tid: int, stage: str, user_id) -> dict:
        t = self.load(tid)
        if not t or stage not in STAGES:
            raise OmnimicsError("Not found.", 404)
        if not self.is_lead(t, actor.id):
            raise OmnimicsError("Only the lead or team owner can assign stages.", 403)
        if user_id not in self.crew(t):
            raise OmnimicsError("Assignees must be in the team.")
        self.__db.execute("UPDATE translation_tasks SET assignee_id = ? WHERE translation_id = ? AND stage = ?",
                          (user_id, tid, stage))
        self.__log.record("STAGE_ASSIGNED", f"translation {tid} {stage} -> user {user_id}", actor=actor,
                          team_id=t["team_id"])
        self.__db.commit()
        return {"ok": True}

    # replaces every text box; positions are clamped to the page, font size to 8–48px
    def save_blocks(self, actor: Actor, tid: int, blocks: list[dict]) -> dict:
        t = self.__require_turn(actor, tid)
        if t["stage"] not in BLOCK_STAGES:
            raise OmnimicsError(f"Text boxes can't be edited during the {t['stage']} stage.")
        page_ids = {r["id"] for r in self.__db.query_all("SELECT id FROM pages WHERE episode_id = ?",
                                                         (t["episode_id"],))}

        def clamp(v):
            return max(0.0, min(100.0, float(v)))

        clean = [(tid, b["page_id"], clamp(b["x"]), clamp(b["y"]), clamp(b["w"]), clamp(b["h"]),
                  str(b["text"])[:500], max(8.0, min(48.0, float(b.get("font_size", 14)))))
                 for b in blocks if b.get("page_id") in page_ids and str(b.get("text", "")).strip()]
        self.__db.execute("DELETE FROM translation_blocks WHERE translation_id = ?", (tid,))
        self.__db.execute_many("INSERT INTO translation_blocks (translation_id, page_id, x, y, w, h, text, "
                               "font_size) VALUES (?,?,?,?,?,?,?,?)", clean)
        self.__db.execute("UPDATE translations SET blocks_saved_at = strftime('%Y-%m-%d %H:%M:%f', 'now') "
                          "WHERE id = ?", (tid,))
        self.__db.commit()
        return {"saved": len(clean)}

    def upload_cleaned_page(self, actor: Actor, tid: int, page_id: int, file) -> dict:
        t = self.load(tid)
        if not t or not self.can_work_stage(t, actor.id) or t["stage"] != "clean":
            raise OmnimicsError("Cleaned pages can only be uploaded during the clean stage, by its assignee.", 403)
        if not self.__db.query_scalar("SELECT 1 FROM pages WHERE id = ? AND episode_id = ?",
                                      (page_id, t["episode_id"])):
            raise OmnimicsError("Page not found.", 404)
        url = self.__uploads.save(file)
        self.__db.execute("INSERT INTO translation_pages (translation_id, page_id, image_url) VALUES (?,?,?) "
                          "ON CONFLICT(translation_id, page_id) DO UPDATE SET image_url = excluded.image_url",
                          (tid, page_id, url))
        self.__db.commit()
        return {"url": url}

    # ---------------------------------------------------------- moving through the stages
    # Finish (or skip, for clean) the current stage. Finishing QC submits it to the creator.
    def advance(self, actor: Actor, tid: int, skip: bool) -> dict:
        t = self.__require_turn(actor, tid)
        if skip and t["stage"] != "clean":
            raise OmnimicsError("Only the clean stage can be skipped.")
        n_blocks = self.__db.query_scalar("SELECT COUNT(*) FROM translation_blocks WHERE translation_id = ?", (tid,))
        if t["stage"] in BLOCK_STAGES and n_blocks == 0:
            raise OmnimicsError("Add at least one text box first.")
        if t["stage"] == "qc" and not skip:
            for gate in self.__submit_gates:
                gate(t)
        self.__db.execute("UPDATE translation_tasks SET done_by = ?, done_at = datetime('now'), skipped = ? "
                          "WHERE translation_id = ? AND stage = ?", (actor.id, int(skip), tid, t["stage"]))
        self.__log.record("STAGE_SKIPPED" if skip else "STAGE_DONE", f"translation {tid} {t['stage']}",
                          actor=actor, team_id=t["team_id"])
        if t["stage"] == "qc":
            self.__db.execute("UPDATE translations SET status = 'submitted' WHERE id = ?", (tid,))
            self.__log.record("TRANSLATION_SUBMITTED", f"translation {tid}", actor=actor, team_id=t["team_id"])
            result = {"stage": "qc", "status": "submitted"}
        else:
            nxt = STAGES[STAGES.index(t["stage"]) + 1]
            self.__db.execute("UPDATE translations SET stage = ? WHERE id = ?", (nxt, tid))
            result = {"stage": nxt, "status": t["status"]}
        self.__db.commit()
        return result

    # QC (or a lead) sends the job back to an earlier stage, e.g. proofreading missed typos
    def send_back(self, actor: Actor, tid: int, to: str | None) -> dict:
        t = self.__require_turn(actor, tid)
        if to not in STAGES or STAGES.index(to) >= STAGES.index(t["stage"]):
            raise OmnimicsError("Pick an earlier stage.")
        reopen = STAGES[STAGES.index(to):]
        self.__db.execute(f"UPDATE translation_tasks SET done_by = NULL, done_at = NULL, skipped = 0 "
                          f"WHERE translation_id = ? AND stage IN ({','.join('?' * len(reopen))})", (tid, *reopen))
        self.__db.execute("UPDATE translations SET stage = ? WHERE id = ?", (to, tid))
        self.__log.record("STAGE_SENT_BACK", f"translation {tid} {t['stage']} -> {to}", actor=actor,
                          team_id=t["team_id"])
        self.__db.commit()
        return {"stage": to}

    # The creator approves (it goes live) or rejects (back to proofread with a note).
    def review(self, actor: Actor, tid: int, approve: bool, note: str) -> dict:
        t = self.load(tid)
        if not t or t["creator_id"] != actor.id:
            raise OmnimicsError("Only the series creator can review.", 403)
        if t["status"] != "submitted" or t["is_sample"]:
            raise OmnimicsError("Nothing to review.")
        if approve:
            self.__db.execute("UPDATE translations SET status = 'approved', review_note = ?, "
                              "reviewed_at = datetime('now') WHERE id = ?", (note, tid))
            self.__log.record("TRANSLATION_APPROVED", f"translation {tid}", actor=actor, team_id=t["team_id"])
            status = "approved"
            if t["claim_id"]:
                self.__claims.record_approved_episode(actor, t["claim_id"])
        else:
            self.__db.execute("UPDATE translations SET status = 'rejected', stage = 'proofread', review_note = ?, "
                              "reviewed_at = datetime('now') WHERE id = ?", (note, tid))
            self.__db.execute("UPDATE translation_tasks SET done_by = NULL, done_at = NULL WHERE translation_id = ? "
                              "AND stage IN ('proofread','qc')", (tid,))
            self.__log.record("TRANSLATION_REJECTED", f"translation {tid}", actor=actor, team_id=t["team_id"])
            status = "rejected"
        self.__db.commit()
        return {"status": status}
