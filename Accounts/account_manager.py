import secrets

from werkzeug.security import check_password_hash, generate_password_hash

from Comics.series_queries import SERIES_LIST_SQL
from Core.actor import Actor, is_mod
from Core.omnimics_error import OmnimicsError
from Data.DataStorage import DataStorage
from Data.storage_errors import ConstraintError
from Moderation.activity_log import ActivityLog

PROFILE_COLS = ("id, username, email, phone, country_code, display_name, bio, avatar_url, "
                "site_role, account_status, is_private, preferred_lang, timezone, created_at, coins")


# Sign-up, log-in, sessions, settings and public profiles.
class AccountManager:
    def __init__(self, storage: DataStorage, log: ActivityLog) -> None:
        self.__db = storage
        self.__log = log

    # ---------------------------------------------------------- sessions
    def __new_session(self, user_id: int) -> str:
        token = secrets.token_urlsafe(32)
        self.__db.execute("INSERT INTO sessions (token, user_id) VALUES (?, ?)", (token, user_id))
        self.__db.execute("UPDATE users SET last_active = datetime('now') WHERE id = ?", (user_id,))
        return token

    # Suspended, banned and deactivated accounts are treated as logged out everywhere.
    def actor_from_token(self, token: str, ip: str | None = None) -> Actor | None:
        u = self.__db.query_one(
            "SELECT u.id, u.username, u.display_name, u.site_role, u.account_status, u.preferred_lang "
            "FROM sessions s JOIN users u ON u.id = s.user_id WHERE s.token = ?", (token,))
        if not u or u["account_status"] != "active":
            return None
        # Being logged in counts as active (at most one write an hour). Moderators may only step in
        # for creators inactive 30+ days, so this must reflect use, not just the last log-in.
        self.__db.execute(
            "UPDATE users SET last_active = datetime('now') WHERE id = ? AND "
            "(last_active IS NULL OR last_active < datetime('now', '-1 hour'))", (u["id"],))
        self.__db.commit()
        return Actor(u["id"], u["username"], u["display_name"], u["site_role"], u["preferred_lang"], ip, token)

    def register(self, data: dict, ip: str | None) -> dict:
        username = (data.get("username") or "").strip().lower()
        password = data.get("password") or ""
        email = (data.get("email") or "").strip().lower() or None
        if not username.isalnum() or not 3 <= len(username) <= 20:
            raise OmnimicsError("Username: 3–20 letters or numbers.")
        if len(password) < 6:
            raise OmnimicsError("Password must be at least 6 characters.")
        if email and "@" not in email:
            raise OmnimicsError("That email doesn't look right.")
        try:
            uid = self.__db.execute(
                "INSERT INTO users (username, email, password_hash, display_name) VALUES (?,?,?,?)",
                (username, email, generate_password_hash(password), data.get("display_name") or username))
        except ConstraintError:
            raise OmnimicsError("That username or email is taken.")
        self.__log.record("REGISTERED", user_id=uid, ip=ip)
        token = self.__new_session(uid)
        self.__db.commit()
        return {"token": token, "username": username}

    # accepts a username or an email; logging in to a deactivated account reactivates it
    def login(self, data: dict, ip: str | None) -> dict:
        ident = (data.get("username") or "").strip().lower()
        u = self.__db.query_one("SELECT * FROM users WHERE username = ? OR email = ?", (ident, ident))
        if not u or not check_password_hash(u["password_hash"], data.get("password") or ""):
            self.__log.record("LOGIN_FAILED", ident[:60], user_id=u["id"] if u else None, ip=ip)
            self.__db.commit()
            raise OmnimicsError("Wrong username/email or password.", 401)
        if u["account_status"] in ("suspended", "banned"):
            self.__log.record("LOGIN_FAILED", f"account {u['account_status']}", user_id=u["id"], ip=ip)
            self.__db.commit()
            raise OmnimicsError(f"This account is {u['account_status']}. Contact a moderator.", 403)
        if u["account_status"] == "deactivated":
            self.__db.execute("UPDATE users SET account_status = 'active', deactivated_at = NULL WHERE id = ?",
                              (u["id"],))
            self.__log.record("ACCOUNT_REACTIVATED", user_id=u["id"], ip=ip)
        self.__log.record("LOGIN_SUCCESS", user_id=u["id"], ip=ip)
        token = self.__new_session(u["id"])
        self.__db.commit()
        return {"token": token, "username": u["username"]}

    def logout(self, actor: Actor) -> dict:
        self.__db.execute("DELETE FROM sessions WHERE token = ?", (actor.token,))
        self.__log.record("LOGOUT", actor=actor)
        self.__db.commit()
        return {"ok": True}

    # ---------------------------------------------------------- the "Me" screen
    def dashboard(self, actor: Actor | None) -> dict:
        if not actor:
            return {"user": None}
        uid = actor.id
        q = self.__db.query_all
        return {
            "user": self.__db.query_one(f"SELECT {PROFILE_COLS} FROM users WHERE id = ?", (uid,)),
            "my_series": q(SERIES_LIST_SQL + " WHERE s.creator_id = ? OR s.id IN "
                           "(SELECT series_id FROM series_credits WHERE user_id = ?) "
                           "ORDER BY s.created_at DESC, s.id DESC", (uid, uid)),
            "my_tasks": q(
                "SELECT t.id, t.lang, t.stage, t.status, e.number, s.title AS series_title "
                "FROM translation_tasks k JOIN translations t ON t.id = k.translation_id "
                "JOIN episodes e ON e.id = t.episode_id JOIN series s ON s.id = e.series_id "
                "WHERE k.assignee_id = ? AND k.stage = t.stage AND t.status IN ('draft','rejected')", (uid,)),
            "my_translations": q(
                "SELECT t.*, e.title AS episode_title, e.number, s.title AS series_title, "
                "tm.name AS team_name FROM translations t JOIN episodes e ON e.id = t.episode_id "
                "JOIN series s ON s.id = e.series_id LEFT JOIN teams tm ON tm.id = t.team_id "
                "WHERE t.translator_id = ? OR t.team_id IN "
                "(SELECT team_id FROM team_members WHERE user_id = ?) ORDER BY t.created_at DESC, t.id DESC",
                (uid, uid)),
            "to_review": q(
                "SELECT t.*, e.title AS episode_title, e.number, s.title AS series_title, "
                "u.display_name AS translator FROM translations t "
                "JOIN episodes e ON e.id = t.episode_id JOIN series s ON s.id = e.series_id "
                "JOIN users u ON u.id = t.translator_id "
                "WHERE s.creator_id = ? AND t.status = 'submitted' AND t.is_sample = 0", (uid,)),
            "my_claims": q(
                "SELECT DISTINCT c.*, s.title AS series_title FROM claims c JOIN claim_members m "
                "ON m.claim_id = c.id JOIN series s ON s.id = c.series_id WHERE m.user_id = ? "
                "ORDER BY c.created_at DESC, c.id DESC", (uid,)),
            "my_bids": q(
                "SELECT b.id, b.status, b.roles, b.call_id, c.lang, s.title AS series_title FROM bids b "
                "JOIN recruitment_calls c ON c.id = b.call_id JOIN series s ON s.id = c.series_id "
                "WHERE b.bidder_id = ? ORDER BY b.created_at DESC, b.id DESC", (uid,)),
            "following": q(SERIES_LIST_SQL + " WHERE s.id IN (SELECT series_id FROM follows "
                           "WHERE user_id = ?) AND s.status != 'removed'", (uid,)),
            "teams": q("SELECT tm.*, m.role FROM team_members m JOIN teams tm ON tm.id = m.team_id "
                       "WHERE m.user_id = ?", (uid,)),
        }

    # ---------------------------------------------------------- settings
    def update_settings(self, actor: Actor, data: dict) -> dict:
        old = self.__db.query_one(f"SELECT {PROFILE_COLS} FROM users WHERE id = ?", (actor.id,))
        d = {**old, **data}   # fields left out keep their current value
        email = (d.get("email") or "").strip().lower() or None
        if email and "@" not in email:
            raise OmnimicsError("That email doesn't look right.")
        lang = d.get("preferred_lang") or None
        if lang and not self.__db.query_scalar("SELECT 1 FROM languages WHERE code = ?", (lang,)):
            raise OmnimicsError("Unknown language.")
        try:
            self.__db.execute(
                "UPDATE users SET display_name = ?, bio = ?, email = ?, phone = ?, country_code = ?, "
                "preferred_lang = ?, is_private = ?, timezone = ? WHERE id = ?",
                ((d.get("display_name") or actor.username).strip()[:50], (d.get("bio") or "")[:300], email,
                 (d.get("phone") or "").strip() or None, (d.get("country_code") or "").strip() or None, lang,
                 int(bool(d.get("is_private"))), d.get("timezone") or "Asia/Singapore", actor.id))
        except ConstraintError:
            raise OmnimicsError("That email is already used by another account.")
        self.__log.record("PROFILE_UPDATED", actor=actor)
        if email != old["email"]:
            self.__log.record("EMAIL_UPDATED", actor=actor)
        self.__db.commit()
        return {"ok": True}

    # logs out every other device
    def change_password(self, actor: Actor, data: dict) -> dict:
        h = self.__db.query_scalar("SELECT password_hash FROM users WHERE id = ?", (actor.id,))
        if not check_password_hash(h, data.get("current") or ""):
            raise OmnimicsError("Current password is wrong.", 403)
        if len(data.get("new") or "") < 6:
            raise OmnimicsError("New password must be at least 6 characters.")
        self.__db.execute("UPDATE users SET password_hash = ? WHERE id = ?",
                          (generate_password_hash(data["new"]), actor.id))
        self.__db.execute("DELETE FROM sessions WHERE user_id = ? AND token != ?", (actor.id, actor.token))
        self.__log.record("PASSWORD_CHANGED", actor=actor)
        self.__db.commit()
        return {"ok": True}

    def deactivate(self, actor: Actor) -> dict:
        self.__db.execute("UPDATE users SET account_status = 'deactivated', deactivated_at = datetime('now') "
                          "WHERE id = ?", (actor.id,))
        self.__db.execute("DELETE FROM sessions WHERE user_id = ?", (actor.id,))
        self.__log.record("ACCOUNT_DEACTIVATED", actor=actor)
        self.__db.commit()
        return {"ok": True}

    # private profiles show only the name, except to the owner and moderators
    def public_profile(self, viewer: Actor | None, username: str) -> dict:
        u = self.__db.query_one("SELECT id, username, display_name, bio, avatar_url, is_private, account_status, "
                                "created_at FROM users WHERE username = ?", (username.lower(),))
        if not u or u["account_status"] != "active":
            raise OmnimicsError("User not found.", 404)
        if u["is_private"] and not (viewer and (viewer.id == u["id"] or is_mod(viewer))):
            return {"username": u["username"], "display_name": u["display_name"], "private": True}
        u["credits"] = self.__db.query_all(
            "SELECT s.id, s.title, s.cover_url, c.role FROM series_credits c "
            "JOIN series s ON s.id = c.series_id WHERE c.user_id = ? AND s.status != 'removed'", (u["id"],))
        u["teams"] = self.__db.query_all("SELECT t.id, t.name, m.role FROM team_members m JOIN teams t "
                                         "ON t.id = m.team_id WHERE m.user_id = ?", (u["id"],))
        u["translations_approved"] = self.__db.query_scalar(
            "SELECT COUNT(*) FROM translations WHERE translator_id = ? AND status = 'approved'", (u["id"],))
        u["private"] = False
        return u
