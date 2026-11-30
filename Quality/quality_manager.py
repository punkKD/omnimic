import json

from Core.actor import Actor, is_mod
from Core.omnimics_error import OmnimicsError
from Data.DataStorage import DataStorage
from Moderation.activity_log import ActivityLog
from Quality.art_changed_check import ArtChangedCheck
from Quality.check import CheckContext, TranslationCheck
from Quality.glossary_check import GlossaryCheck
from Quality.layout_checks import PageWithoutTextCheck, TinyTextCheck
from Quality.overflow_check import OverflowCheck
from Quality.untranslated_check import UntranslatedCheck
from Translation.pipeline_manager import PipelineManager

NOW = "strftime('%Y-%m-%d %H:%M:%f', 'now')"   # sub-second, so "edited after the last run" is exact


# Runs the automatic checks, stores each finding with its evidence, and records people's verdicts.
# Every check's track record is public to moderators: a check that's wrong too often (30%+ false
# alarms over 10+ verdicts) is demoted to a warning and stops blocking submission.
class QualityManager:
    DEMOTE_MIN_VERDICTS = 10
    DEMOTE_FALSE_ALARM_RATE = 0.3
    VERDICTS = ("confirmed", "false_alarm")

    def __init__(self, storage: DataStorage, log: ActivityLog, pipeline: PipelineManager, upload_dir: str,
                 checks: list[TranslationCheck] | None = None) -> None:
        self.__db = storage
        self.__log = log
        self.__pipeline = pipeline
        self.__upload_dir = upload_dir
        self.checks = checks or [OverflowCheck(), UntranslatedCheck(), GlossaryCheck(), ArtChangedCheck(),
                                 TinyTextCheck(), PageWithoutTextCheck()]
        self.__by_code = {c.code: c for c in self.checks}
        pipeline.add_submit_gate(self.require_ready_to_submit)

    # ---------------------------------------------------------- permissions
    def __load_for(self, actor: Actor, tid: int) -> dict:
        t = self.__pipeline.load(tid)
        if not t or not (actor.id in self.__pipeline.crew(t) or actor.id == t["creator_id"] or is_mod(actor)):
            raise OmnimicsError("Translation not found.", 404)
        return t

    # ---------------------------------------------------------- running
    # measurements: overflow numbers from the browser, [{block_id, needed_px, available_px, line_px, page_width_px}]
    def run(self, actor: Actor, tid: int, measurements: list[dict] | None = None) -> dict:
        t = self.__load_for(actor, tid)
        db = self.__db
        pages = db.query_all("SELECT p.id, p.position, p.image_url AS original_url, tp.image_url AS cleaned_url "
                             "FROM pages p LEFT JOIN translation_pages tp ON tp.page_id = p.id AND tp.translation_id = ? "
                             "WHERE p.episode_id = ? ORDER BY p.position", (tid, t["episode_id"]))
        ctx = CheckContext(
            translation=t,
            original_lang=db.query_scalar("SELECT original_lang FROM series WHERE id = ?", (t["series_id"],)),
            pages=pages,
            blocks=db.query_all("SELECT * FROM translation_blocks WHERE translation_id = ? ORDER BY id", (tid,)),
            glossary=self.glossary(t["series_id"], t["lang"]),
            measurements=[m for m in (measurements or []) if isinstance(m, dict)],
            upload_dir=self.__upload_dir)
        findings = [f for check in self.checks for f in check.run(ctx)]
        seen = set()
        for f in findings:
            fp = f.fingerprint()
            if fp in seen:
                continue
            seen.add(fp)
            existing = db.query_one("SELECT id, status FROM check_flags WHERE translation_id = ? AND fingerprint = ?",
                                    (tid, fp))
            if existing is None:
                db.execute("INSERT INTO check_flags (translation_id, check_code, fingerprint, severity, page_id, "
                           "message, evidence) VALUES (?,?,?,?,?,?,?)",
                           (tid, f.code, fp, f.severity, f.page_id, f.message, json.dumps(f.evidence, ensure_ascii=False)))
            elif existing["status"] == "fixed":   # the problem came back
                db.execute("UPDATE check_flags SET status = 'open', message = ?, evidence = ?, resolved_at = NULL, "
                           "verdict_by = NULL, verdict_note = '' WHERE id = ?",
                           (f.message, json.dumps(f.evidence, ensure_ascii=False), existing["id"]))
            else:   # open / confirmed / false_alarm: keep the verdict, refresh the evidence
                db.execute("UPDATE check_flags SET message = ?, evidence = ? WHERE id = ?",
                           (f.message, json.dumps(f.evidence, ensure_ascii=False), existing["id"]))
        # anything no longer found has been fixed (false alarms stay as they were). Checks that need the
        # browser's measurements can't say "fixed" when none were sent, so their flags are left alone.
        unmeasured = set() if ctx.measurements else {c.code for c in self.checks if c.needs_browser}
        for row in db.query_all("SELECT id, fingerprint, check_code FROM check_flags WHERE translation_id = ? "
                                "AND status IN ('open','confirmed')", (tid,)):
            if row["fingerprint"] not in seen and row["check_code"] not in unmeasured:
                db.execute(f"UPDATE check_flags SET status = 'fixed', resolved_at = {NOW} WHERE id = ?", (row["id"],))
        db.execute(f"UPDATE translations SET checks_run_at = {NOW} WHERE id = ?", (tid,))
        db.commit()
        return self.report(actor, tid)

    # ---------------------------------------------------------- reading results
    def report(self, actor: Actor, tid: int) -> dict:
        t = self.__load_for(actor, tid)
        trust = self.trust_table()
        flags = self.__db.query_all("SELECT f.*, u.display_name AS verdict_by_name FROM check_flags f "
                                    "LEFT JOIN users u ON u.id = f.verdict_by WHERE f.translation_id = ? "
                                    "ORDER BY f.status = 'fixed', f.status = 'false_alarm', f.severity, f.id", (tid,))
        for f in flags:
            f["evidence"] = json.loads(f["evidence"])
            check = self.__by_code.get(f["check_code"])
            f["title"] = check.title if check else f["check_code"]
            f["explanation"] = check.explanation if check else ""
            f["trust"] = trust.get(f["check_code"])
            f["effective_severity"] = self.__effective_severity(f, trust)
        return {"flags": flags, "stale": self.__is_stale(t), "blocking": self.__blocking_count(tid, trust),
                "checks_run_at": t["checks_run_at"], "can_decide": self.__can_decide(actor, t)}

    def __can_decide(self, actor: Actor, t: dict) -> bool:
        return actor.id in self.__pipeline.crew(t) or actor.id == t["creator_id"] or is_mod(actor)

    def __effective_severity(self, flag: dict, trust: dict) -> str:
        return "warning" if trust.get(flag["check_code"], {}).get("demoted") else flag["severity"]

    def __blocking_count(self, tid: int, trust: dict | None = None) -> int:
        trust = trust if trust is not None else self.trust_table()
        flags = self.__db.query_all("SELECT check_code, severity FROM check_flags WHERE translation_id = ? "
                                    "AND status IN ('open','confirmed')", (tid,))
        return sum(1 for f in flags if self.__effective_severity(f, trust) == "error")

    @staticmethod
    def __is_stale(t: dict) -> bool:
        if not t["checks_run_at"]:
            return True
        return bool(t["blocks_saved_at"] and t["blocks_saved_at"] > t["checks_run_at"])

    # How often each check has been right, judged by people's verdicts.
    def trust_table(self) -> dict:
        out = {}
        for c in self.checks:
            row = self.__db.query_one(
                "SELECT SUM(status = 'confirmed') AS confirmed, SUM(status = 'false_alarm') AS false_alarms, "
                "SUM(status = 'fixed' AND verdict_by IS NOT NULL) AS fixed_after_confirm "
                "FROM check_flags WHERE check_code = ?", (c.code,))
            confirmed = (row["confirmed"] or 0) + (row["fixed_after_confirm"] or 0)
            false_alarms = row["false_alarms"] or 0
            verdicts = confirmed + false_alarms
            rate = false_alarms / verdicts if verdicts else None
            out[c.code] = {"code": c.code, "title": c.title, "severity": c.severity, "explanation": c.explanation,
                           "verdicts": verdicts, "confirmed": confirmed, "false_alarms": false_alarms,
                           "false_alarm_rate": round(rate, 2) if rate is not None else None,
                           "demoted": bool(c.severity == "error" and verdicts >= self.DEMOTE_MIN_VERDICTS
                                           and rate >= self.DEMOTE_FALSE_ALARM_RATE)}
        return out

    # ---------------------------------------------------------- people's verdicts
    def verdict(self, actor: Actor, flag_id: int, verdict: str | None, note: str | None) -> dict:
        f = self.__db.query_one("SELECT * FROM check_flags WHERE id = ?", (flag_id,))
        if not f:
            raise OmnimicsError("Check result not found.", 404)
        t = self.__load_for(actor, f["translation_id"])
        if not self.__can_decide(actor, t):
            raise OmnimicsError("Only the crew, the creator or moderators can judge this.", 403)
        if verdict not in self.VERDICTS:
            raise OmnimicsError("Mark it as a real problem or a false alarm.")
        if f["status"] == "fixed":
            raise OmnimicsError("This was already fixed.")
        if verdict == "false_alarm" and not (note or "").strip():
            raise OmnimicsError("Say briefly why it's a false alarm. It helps us improve the check.")
        self.__db.execute("UPDATE check_flags SET status = ?, verdict_by = ?, verdict_note = ?, resolved_at = "
                          f"CASE WHEN ? = 'false_alarm' THEN {NOW} ELSE NULL END WHERE id = ?",
                          (verdict, actor.id, (note or "")[:300], verdict, flag_id))
        self.__db.commit()
        return {"ok": True}

    # Called by PipelineManager before QC submits a (non-sample) translation to the creator.
    def require_ready_to_submit(self, t: dict) -> None:
        if t["is_sample"]:
            return
        fresh = self.__pipeline.load(t["id"])
        if self.__is_stale(fresh):
            raise OmnimicsError("Run the automatic checks first (the text changed since the last run).")
        n = self.__blocking_count(t["id"])
        if n:
            raise OmnimicsError(f"{n} automatic check{'s' if n > 1 else ''} still need{'' if n > 1 else 's'} "
                                "attention: fix them, or mark them as false alarms with a reason.")

    # ---------------------------------------------------------- glossary
    def glossary(self, series_id: int, lang: str) -> list[dict]:
        return self.__db.query_all("SELECT * FROM glossary_terms WHERE series_id = ? AND lang = ? ORDER BY source_term",
                                   (series_id, lang))

    def __can_edit_glossary(self, actor: Actor, series_id: int, lang: str) -> bool:
        if is_mod(actor) or self.__db.query_scalar("SELECT creator_id FROM series WHERE id = ?", (series_id,)) == actor.id:
            return True
        return bool(self.__db.query_scalar(
            "SELECT 1 FROM claims c JOIN claim_members m ON m.claim_id = c.id WHERE c.series_id = ? AND c.lang = ? "
            "AND c.status IN ('trial','active','probation') AND m.user_id = ?", (series_id, lang, actor.id)))

    def add_term(self, actor: Actor, series_id: int, data: dict) -> dict:
        lang = data.get("lang")
        if not self.__can_edit_glossary(actor, series_id, lang):
            raise OmnimicsError("Only the creator or this language's crew can edit the glossary.", 403)
        source, translation = (data.get("source_term") or "").strip(), (data.get("translation") or "").strip()
        if not source or not translation:
            raise OmnimicsError("Fill in the term and its translation.")
        variants = ",".join(v.strip() for v in (data.get("wrong_variants") or "").split(",") if v.strip())
        self.__db.execute("INSERT INTO glossary_terms (series_id, lang, source_term, translation, wrong_variants, "
                          "created_by) VALUES (?,?,?,?,?,?) ON CONFLICT(series_id, lang, source_term) DO UPDATE SET "
                          "translation = excluded.translation, wrong_variants = excluded.wrong_variants",
                          (series_id, lang, source[:80], translation[:80], variants[:300], actor.id))
        self.__db.commit()
        return {"ok": True}

    def delete_term(self, actor: Actor, term_id: int) -> dict:
        term = self.__db.query_one("SELECT * FROM glossary_terms WHERE id = ?", (term_id,))
        if not term:
            raise OmnimicsError("Term not found.", 404)
        if not self.__can_edit_glossary(actor, term["series_id"], term["lang"]):
            raise OmnimicsError("Only the creator or this language's crew can edit the glossary.", 403)
        self.__db.execute("DELETE FROM glossary_terms WHERE id = ?", (term_id,))
        self.__db.commit()
        return {"ok": True}
