from Core.actor import Actor
from Core.omnimics_error import OmnimicsError
from Data.DataStorage import DataStorage
from Moderation.activity_log import ActivityLog
from Recruitment.claim_manager import ClaimManager
from Recruitment.rating_manager import RatingManager


# Moderator tools: account status, site roles, removing series, the activity log and claim health.
# Moderators can suspend; only admins can ban, change roles, or act on other admins.
class ModerationManager:
    SITE_ROLES = ("reader", "moderator", "admin")

    def __init__(self, storage: DataStorage, log: ActivityLog, claims: ClaimManager, ratings: RatingManager) -> None:
        self.__db = storage
        self.__log = log
        self.__claims = claims
        self.__ratings = ratings

    def find_users(self, query: str) -> list[dict]:
        like = f"%{query.strip().lower()}%"
        return self.__db.query_all("SELECT id, username, display_name, email, site_role, account_status, created_at, "
                                   "last_active FROM users WHERE username LIKE ? OR email LIKE ? "
                                   "ORDER BY created_at DESC, id DESC LIMIT 100", (like, like))

    def set_user(self, actor: Actor, uid: int, data: dict) -> dict:
        target = self.__db.query_one("SELECT * FROM users WHERE id = ?", (uid,))
        if not target:
            raise OmnimicsError("User not found.", 404)
        if uid == actor.id:
            raise OmnimicsError("You can't moderate yourself.")
        if target["site_role"] == "admin" and not actor.is_admin:
            raise OmnimicsError("Only admins can act on admins.", 403)
        status, role = data.get("account_status"), data.get("site_role")
        if status:
            allowed = {"active", "suspended"} | ({"banned"} if actor.is_admin else set())
            if status not in allowed:
                raise OmnimicsError("You can't set that status." + (" Only admins can ban." if status == "banned" else ""),
                                    403)
            self.__db.execute("UPDATE users SET account_status = ? WHERE id = ?", (status, uid))
            if status != "active":
                self.__db.execute("DELETE FROM sessions WHERE user_id = ?", (uid,))
            self.__log.record("USER_STATUS_CHANGED", f"{target['username']}: {target['account_status']} -> {status}",
                              actor=actor)
        if role:
            if not actor.is_admin:
                raise OmnimicsError("Only admins can change roles.", 403)
            if role not in self.SITE_ROLES:
                raise OmnimicsError("Unknown role.")
            self.__db.execute("UPDATE users SET site_role = ? WHERE id = ?", (role, uid))
            self.__log.record("USER_ROLE_CHANGED", f"{target['username']}: {target['site_role']} -> {role}", actor=actor)
        self.__db.commit()
        return {"ok": True}

    # removing hides the series; restoring sets it back to ongoing
    def set_series_removed(self, actor: Actor, sid: int, remove: bool) -> dict:
        s = self.__db.query_one("SELECT * FROM series WHERE id = ?", (sid,))
        if not s:
            raise OmnimicsError("Series not found.", 404)
        self.__db.execute("UPDATE series SET status = ? WHERE id = ?", ("removed" if remove else "ongoing", sid))
        self.__log.record("SERIES_REMOVED" if remove else "SERIES_RESTORED", f"series {sid}: {s['title']}", actor=actor)
        self.__db.commit()
        return {"ok": True}

    def recent_activity(self, event: str | None = None) -> list[dict]:
        sql = ("SELECT l.*, u.username FROM logs l LEFT JOIN users u ON u.id = l.user_id "
               + ("WHERE l.event_type = ? " if event else "") + "ORDER BY l.id DESC LIMIT 200")
        return self.__db.query_all(sql, (event,) if event else ())

    # every claim with its ratings, inactivity and open reports, problems first
    def claims_overview(self) -> dict:
        db = self.__db
        out = db.query_all("SELECT c.*, s.title AS series_title, s.id AS series_id, l.name AS lang_name, "
                           "u.username AS creator_username, u.last_active AS creator_last_active FROM claims c "
                           "JOIN series s ON s.id = c.series_id JOIN languages l ON l.code = c.lang "
                           "JOIN users u ON u.id = s.creator_id ORDER BY CASE c.status WHEN 'probation' THEN 0 "
                           "WHEN 'trial' THEN 1 WHEN 'active' THEN 2 ELSE 3 END, c.updated_at DESC, c.id DESC")
        for c in out:
            c["holder"] = self.__claims.holder_name(c)
            c["members"] = self.__claims.members(c["id"])
            c["ratings"] = self.__ratings.summary("t.claim_id = ?", (c["id"],))
            last_work = db.query_scalar("SELECT MAX(k.done_at) FROM translation_tasks k JOIN translations t "
                                        "ON t.id = k.translation_id WHERE t.claim_id = ?", (c["id"],))
            c["days_inactive"] = self.__claims.days_since(last_work or c["created_at"])
            c["creator_days_inactive"] = self.__claims.days_since(c["creator_last_active"])
            c["reports"] = db.query_all("SELECT r.*, u.username FROM claim_reports r JOIN users u ON u.id = r.user_id "
                                        "WHERE r.claim_id = ? AND r.resolved = 0 ORDER BY r.created_at DESC, r.id DESC",
                                        (c["id"],))
        stale_calls = [c for c in db.query_all(
            "SELECT c.id, c.lang, c.created_at, s.id AS series_id, s.title AS series_title "
            "FROM recruitment_calls c JOIN series s ON s.id = c.series_id WHERE c.status = 'open'")
            if self.__claims.creator_inactive(c["series_id"])]
        return {"claims": out, "stale_calls": stale_calls, "inactive_days": ClaimManager.INACTIVE_DAYS,
                "min_votes": RatingManager.MIN_VOTES}

    def resolve_report(self, report_id: int) -> dict:
        self.__db.execute("UPDATE claim_reports SET resolved = 1 WHERE id = ?", (report_id,))
        self.__db.commit()
        return {"ok": True}
