"""Omnimics — Flask API + static web app.

Run:  python seed.py   (resets omnimics.db with demo data)
      python app.py    (http://localhost:5000)
"""
import os
import secrets
import sqlite3
import uuid
from functools import wraps

from flask import Flask, g, jsonify, request, send_from_directory
from werkzeug.security import check_password_hash, generate_password_hash

BASE = os.path.dirname(os.path.abspath(__file__))
DB_PATH = os.environ.get("OMNIMICS_DB", os.path.join(BASE, "omnimics.db"))
UPLOADS = os.path.join(BASE, "static", "uploads")
ALLOWED_IMG = {".png", ".jpg", ".jpeg", ".webp", ".gif", ".svg"}

STAGES = ["clean", "translate", "typeset", "proofread", "qc"]
BLOCK_STAGES = {"translate", "typeset", "proofread"}      # stages that edit text boxes
CREATOR_STATUSES = {"ongoing", "completed", "hiatus", "dropped"}  # 'removed' is mods only
CREDIT_ROLES = {"author", "artist", "publisher"}
LOG_EVENTS = {
    "LOGIN_SUCCESS", "LOGIN_FAILED", "LOGOUT", "REGISTERED",
    "PROFILE_UPDATED", "EMAIL_UPDATED", "PASSWORD_CHANGED",
    "ACCOUNT_DEACTIVATED", "ACCOUNT_REACTIVATED",
    "SERIES_CREATED", "SERIES_UPDATED", "SERIES_REMOVED", "SERIES_RESTORED",
    "EPISODE_CREATED", "COMMENT_CREATED", "COMMENT_DELETED",
    "TRANSLATION_STARTED", "STAGE_DONE", "STAGE_SKIPPED", "STAGE_SENT_BACK",
    "STAGE_ASSIGNED", "TRANSLATION_SUBMITTED", "TRANSLATION_APPROVED", "TRANSLATION_REJECTED",
    "TEAM_CREATED", "TEAM_MEMBER_ADDED", "TEAM_MEMBER_REMOVED",
    "USER_STATUS_CHANGED", "USER_ROLE_CHANGED",
    "CALL_OPENED", "CALL_CANCELLED", "BID_SUBMITTED", "BID_WITHDRAWN", "SAMPLE_STARTED",
    "CLAIM_AWARDED", "CLAIM_STATUS_CHANGED", "CLAIM_TRIAL_PASSED", "CLAIM_REPORTED",
}
LIVE_CLAIM = ("trial", "active", "probation")
REQUIRED_STAGES = ["translate", "typeset", "proofread", "qc"]   # clean is optional
RATING_TAGS = {"confusing", "typos", "unnatural", "hard_to_read", "missing_text"}
INACTIVE_DAYS = 30          # creator silent this long => moderators may decide
RATING_PRIOR_WEIGHT = 10    # Bayesian average: acts like 10 votes at the site-wide mean
RATING_MIN_VOTES = 20       # below this, moderators see "not enough votes yet"

app = Flask(__name__, static_folder="static", static_url_path="/static")
app.config["MAX_CONTENT_LENGTH"] = 40 * 1024 * 1024  # 40 MB per upload request


# ================================================================ database
def db():
    if "db" not in g:
        g.db = sqlite3.connect(DB_PATH)
        g.db.row_factory = sqlite3.Row
        g.db.execute("PRAGMA foreign_keys = ON")
    return g.db


@app.teardown_appcontext
def close_db(_exc):
    conn = g.pop("db", None)
    if conn is not None:
        conn.close()


def init_db(conn=None):
    conn = conn or sqlite3.connect(DB_PATH)
    with open(os.path.join(BASE, "schema.sql"), encoding="utf-8") as f:
        conn.executescript(f.read())
    conn.commit()
    return conn


def q(sql, params=()):
    return db().execute(sql, params)


def rows(sql, params=()):
    return [dict(r) for r in q(sql, params).fetchall()]


def one(sql, params=()):
    r = q(sql, params).fetchone()
    return dict(r) if r else None


def scalar(sql, params=()):
    r = q(sql, params).fetchone()
    return r[0] if r else None


def err(msg, code=400):
    return jsonify({"error": msg}), code


def log(event, details="", user_id=None, team_id=None):
    assert event in LOG_EVENTS, event
    if user_id is None and g.get("user"):
        user_id = g.user["id"]
    q("INSERT INTO logs (user_id, team_id, event_type, details, ip_address) VALUES (?,?,?,?,?)",
      (user_id, team_id, event, details, request.remote_addr))


# ================================================================ auth & roles
def current_user():
    if "user" in g:
        return g.user
    token = request.headers.get("Authorization", "").removeprefix("Bearer ").strip()
    g.user = None
    if token:
        u = one("SELECT u.id, u.username, u.display_name, u.site_role, u.account_status, "
                "u.preferred_lang FROM sessions s JOIN users u ON u.id = s.user_id "
                "WHERE s.token = ?", (token,))
        # Suspended/banned accounts are treated as logged out everywhere.
        if u and u["account_status"] in ("active",):
            g.user = u
    return g.user


def is_mod(u=None):
    u = u or current_user()
    return bool(u and u["site_role"] in ("moderator", "admin"))


def login_required(fn):
    @wraps(fn)
    def wrapper(*a, **kw):
        if not current_user():
            return err("Please log in first.", 401)
        return fn(*a, **kw)
    return wrapper


def mod_required(fn):
    @wraps(fn)
    def wrapper(*a, **kw):
        if not current_user():
            return err("Please log in first.", 401)
        if not is_mod():
            return err("Moderators only.", 403)
        return fn(*a, **kw)
    return wrapper


def new_session(user_id):
    token = secrets.token_urlsafe(32)
    q("INSERT INTO sessions (token, user_id) VALUES (?, ?)", (token, user_id))
    q("UPDATE users SET last_active = datetime('now') WHERE id = ?", (user_id,))
    return token


@app.post("/api/register")
def register():
    d = request.get_json(force=True)
    username = (d.get("username") or "").strip().lower()
    password = d.get("password") or ""
    email = (d.get("email") or "").strip().lower() or None
    if not username.isalnum() or not 3 <= len(username) <= 20:
        return err("Username: 3–20 letters or numbers.")
    if len(password) < 6:
        return err("Password must be at least 6 characters.")
    if email and "@" not in email:
        return err("That email doesn't look right.")
    try:
        cur = q("INSERT INTO users (username, email, password_hash, display_name) VALUES (?,?,?,?)",
                (username, email, generate_password_hash(password), d.get("display_name") or username))
    except sqlite3.IntegrityError:
        return err("That username or email is taken.")
    log("REGISTERED", user_id=cur.lastrowid)
    token = new_session(cur.lastrowid)
    db().commit()
    return jsonify({"token": token, "username": username})


@app.post("/api/login")
def login():
    d = request.get_json(force=True)
    ident = (d.get("username") or "").strip().lower()
    u = one("SELECT * FROM users WHERE username = ? OR email = ?", (ident, ident))
    if not u or not check_password_hash(u["password_hash"], d.get("password") or ""):
        log("LOGIN_FAILED", ident[:60], user_id=u["id"] if u else None)
        db().commit()
        return err("Wrong username/email or password.", 401)
    if u["account_status"] in ("suspended", "banned"):
        log("LOGIN_FAILED", f"account {u['account_status']}", user_id=u["id"])
        db().commit()
        return err(f"This account is {u['account_status']}. Contact a moderator.", 403)
    if u["account_status"] == "deactivated":  # logging back in reactivates
        q("UPDATE users SET account_status = 'active', deactivated_at = NULL WHERE id = ?", (u["id"],))
        log("ACCOUNT_REACTIVATED", user_id=u["id"])
    log("LOGIN_SUCCESS", user_id=u["id"])
    token = new_session(u["id"])
    db().commit()
    return jsonify({"token": token, "username": u["username"]})


@app.post("/api/logout")
@login_required
def logout():
    token = request.headers["Authorization"].removeprefix("Bearer ").strip()
    q("DELETE FROM sessions WHERE token = ?", (token,))
    log("LOGOUT")
    db().commit()
    return jsonify({"ok": True})


# ================================================================ me / settings / profiles
PROFILE_COLS = ("id, username, email, phone, country_code, display_name, bio, avatar_url, "
                "site_role, account_status, is_private, preferred_lang, timezone, created_at")


@app.get("/api/me")
def me():
    u = current_user()
    if not u:
        return jsonify({"user": None})
    uid = u["id"]
    return jsonify({
        "user": one(f"SELECT {PROFILE_COLS} FROM users WHERE id = ?", (uid,)),
        "my_series": rows(SERIES_LIST_SQL + " WHERE s.creator_id = ? OR s.id IN "
                          "(SELECT series_id FROM series_credits WHERE user_id = ?) "
                          "ORDER BY s.created_at DESC, s.id DESC", (uid, uid)),
        "my_tasks": rows(
            "SELECT t.id, t.lang, t.stage, t.status, e.number, s.title AS series_title "
            "FROM translation_tasks k JOIN translations t ON t.id = k.translation_id "
            "JOIN episodes e ON e.id = t.episode_id JOIN series s ON s.id = e.series_id "
            "WHERE k.assignee_id = ? AND k.stage = t.stage AND t.status IN ('draft','rejected')",
            (uid,)),
        "my_translations": rows(
            "SELECT t.*, e.title AS episode_title, e.number, s.title AS series_title, "
            "tm.name AS team_name FROM translations t JOIN episodes e ON e.id = t.episode_id "
            "JOIN series s ON s.id = e.series_id LEFT JOIN teams tm ON tm.id = t.team_id "
            "WHERE t.translator_id = ? OR t.team_id IN "
            "(SELECT team_id FROM team_members WHERE user_id = ?) ORDER BY t.created_at DESC, t.id DESC",
            (uid, uid)),
        "to_review": rows(
            "SELECT t.*, e.title AS episode_title, e.number, s.title AS series_title, "
            "u.display_name AS translator FROM translations t "
            "JOIN episodes e ON e.id = t.episode_id JOIN series s ON s.id = e.series_id "
            "JOIN users u ON u.id = t.translator_id "
            "WHERE s.creator_id = ? AND t.status = 'submitted' AND t.is_sample = 0", (uid,)),
        "my_claims": rows(
            "SELECT DISTINCT c.*, s.title AS series_title FROM claims c JOIN claim_members m ON m.claim_id = c.id "
            "JOIN series s ON s.id = c.series_id WHERE m.user_id = ? ORDER BY c.created_at DESC, c.id DESC", (uid,)),
        "my_bids": rows(
            "SELECT b.id, b.status, b.roles, b.call_id, c.lang, s.title AS series_title FROM bids b "
            "JOIN recruitment_calls c ON c.id = b.call_id JOIN series s ON s.id = c.series_id "
            "WHERE b.bidder_id = ? ORDER BY b.created_at DESC, b.id DESC", (uid,)),
        "following": rows(SERIES_LIST_SQL + " WHERE s.id IN (SELECT series_id FROM follows "
                          "WHERE user_id = ?) AND s.status != 'removed'", (uid,)),
        "teams": rows("SELECT tm.*, m.role FROM team_members m JOIN teams tm ON tm.id = m.team_id "
                      "WHERE m.user_id = ?", (uid,)),
    })


@app.put("/api/me")
@login_required
def update_me():
    uid = current_user()["id"]
    old = one(f"SELECT {PROFILE_COLS} FROM users WHERE id = ?", (uid,))
    d = {**old, **request.get_json(force=True)}   # fields left out keep their current value
    email = (d.get("email") or "").strip().lower() or None
    if email and "@" not in email:
        return err("That email doesn't look right.")
    lang = d.get("preferred_lang") or None
    if lang and not scalar("SELECT 1 FROM languages WHERE code = ?", (lang,)):
        return err("Unknown language.")
    try:
        q("UPDATE users SET display_name = ?, bio = ?, email = ?, phone = ?, country_code = ?, "
          "preferred_lang = ?, is_private = ?, timezone = ? WHERE id = ?",
          ((d.get("display_name") or current_user()["username"]).strip()[:50],
           (d.get("bio") or "")[:300], email, (d.get("phone") or "").strip() or None,
           (d.get("country_code") or "").strip() or None, lang, int(bool(d.get("is_private"))),
           d.get("timezone") or "Asia/Singapore", uid))
    except sqlite3.IntegrityError:
        return err("That email is already used by another account.")
    log("PROFILE_UPDATED")
    if email != old["email"]:
        log("EMAIL_UPDATED")
    db().commit()
    return jsonify({"ok": True})


@app.post("/api/me/password")
@login_required
def change_password():
    d = request.get_json(force=True)
    uid = current_user()["id"]
    h = scalar("SELECT password_hash FROM users WHERE id = ?", (uid,))
    if not check_password_hash(h, d.get("current") or ""):
        return err("Current password is wrong.", 403)
    if len(d.get("new") or "") < 6:
        return err("New password must be at least 6 characters.")
    q("UPDATE users SET password_hash = ? WHERE id = ?", (generate_password_hash(d["new"]), uid))
    q("DELETE FROM sessions WHERE user_id = ? AND token != ?",   # log out other devices
      (uid, request.headers["Authorization"].removeprefix("Bearer ").strip()))
    log("PASSWORD_CHANGED")
    db().commit()
    return jsonify({"ok": True})


@app.post("/api/me/deactivate")
@login_required
def deactivate():
    uid = current_user()["id"]
    q("UPDATE users SET account_status = 'deactivated', deactivated_at = datetime('now') "
      "WHERE id = ?", (uid,))
    q("DELETE FROM sessions WHERE user_id = ?", (uid,))
    log("ACCOUNT_DEACTIVATED")
    db().commit()
    return jsonify({"ok": True})


@app.get("/api/users/<username>")
def user_profile(username):
    u = one("SELECT id, username, display_name, bio, avatar_url, is_private, account_status, "
            "created_at FROM users WHERE username = ?", (username.lower(),))
    if not u or u["account_status"] != "active":
        return err("User not found.", 404)
    viewer = current_user()
    if u["is_private"] and not (viewer and (viewer["id"] == u["id"] or is_mod())):
        return jsonify({"username": u["username"], "display_name": u["display_name"], "private": True})
    u["credits"] = rows(
        "SELECT s.id, s.title, s.cover_url, c.role FROM series_credits c "
        "JOIN series s ON s.id = c.series_id WHERE c.user_id = ? AND s.status != 'removed'", (u["id"],))
    u["teams"] = rows("SELECT t.id, t.name, m.role FROM team_members m JOIN teams t ON t.id = m.team_id "
                      "WHERE m.user_id = ?", (u["id"],))
    u["translations_approved"] = scalar(
        "SELECT COUNT(*) FROM translations WHERE translator_id = ? AND status = 'approved'", (u["id"],))
    u["private"] = False
    return jsonify(u)


# ================================================================ teams
def team_role(team_id, user_id):
    return scalar("SELECT role FROM team_members WHERE team_id = ? AND user_id = ?", (team_id, user_id))


@app.get("/api/teams")
def list_teams():
    return jsonify(rows(
        "SELECT t.*, (SELECT COUNT(*) FROM team_members m WHERE m.team_id = t.id) AS members, "
        "(SELECT COUNT(*) FROM translations x WHERE x.team_id = t.id AND x.status = 'approved') "
        "AS approved FROM teams t WHERE t.status = 'active' ORDER BY approved DESC, t.name"))


@app.post("/api/teams")
@login_required
def create_team():
    d = request.get_json(force=True)
    name = (d.get("name") or "").strip()
    if not 2 <= len(name) <= 40:
        return err("Team name: 2–40 characters.")
    uid = current_user()["id"]
    try:
        tid = q("INSERT INTO teams (name, description, website, owner_id) VALUES (?,?,?,?)",
                (name, d.get("description", "")[:300], d.get("website") or None, uid)).lastrowid
    except sqlite3.IntegrityError:
        return err("A team with that name exists.")
    q("INSERT INTO team_members (team_id, user_id, role) VALUES (?, ?, 'owner')", (tid, uid))
    log("TEAM_CREATED", name, team_id=tid)
    db().commit()
    return jsonify({"id": tid})


@app.get("/api/teams/<int:tid>")
def get_team(tid):
    t = one("SELECT * FROM teams WHERE id = ?", (tid,))
    if not t:
        return err("Team not found.", 404)
    t["members"] = rows("SELECT u.id, u.username, u.display_name, m.role FROM team_members m "
                        "JOIN users u ON u.id = m.user_id WHERE m.team_id = ? "
                        "ORDER BY m.role DESC, u.display_name", (tid,))
    t["translations"] = rows(
        "SELECT x.id, x.lang, x.stage, x.status, e.number, e.id AS episode_id, s.title AS series_title "
        "FROM translations x JOIN episodes e ON e.id = x.episode_id JOIN series s ON s.id = e.series_id "
        "WHERE x.team_id = ? ORDER BY x.created_at DESC, x.id DESC", (tid,))
    u = current_user()
    t["my_role"] = team_role(tid, u["id"]) if u else None
    return jsonify(t)


@app.post("/api/teams/<int:tid>/members")
@login_required
def add_member(tid):
    if team_role(tid, current_user()["id"]) != "owner":
        return err("Only the team owner can add members.", 403)
    username = (request.get_json(force=True).get("username") or "").strip().lower()
    uid = scalar("SELECT id FROM users WHERE username = ? AND account_status = 'active'", (username,))
    if not uid:
        return err("No active user with that username.", 404)
    try:
        q("INSERT INTO team_members (team_id, user_id) VALUES (?, ?)", (tid, uid))
    except sqlite3.IntegrityError:
        return err("Already in the team.")
    log("TEAM_MEMBER_ADDED", username, team_id=tid)
    db().commit()
    return jsonify({"ok": True})


@app.delete("/api/teams/<int:tid>/members/<int:uid>")
@login_required
def remove_member(tid, uid):
    me_id = current_user()["id"]
    if team_role(tid, uid) == "owner":
        return err("The owner can't be removed.")
    if me_id != uid and team_role(tid, me_id) != "owner":
        return err("Only the owner can remove other members.", 403)
    q("DELETE FROM team_members WHERE team_id = ? AND user_id = ?", (tid, uid))
    # Unassign them from this team's open stages.
    q("UPDATE translation_tasks SET assignee_id = NULL WHERE assignee_id = ? AND done_at IS NULL "
      "AND translation_id IN (SELECT id FROM translations WHERE team_id = ?)", (uid, tid))
    log("TEAM_MEMBER_REMOVED", str(uid), team_id=tid)
    db().commit()
    return jsonify({"ok": True})


# ================================================================ catalogue
@app.get("/api/languages")
def languages():
    return jsonify(rows("SELECT * FROM languages ORDER BY name"))


SERIES_LIST_SQL = """
SELECT s.*, u.display_name AS creator, u.username AS creator_username,
       (SELECT COUNT(*) FROM episodes e WHERE e.series_id = s.id) AS episode_count,
       (SELECT COUNT(*) FROM follows f WHERE f.series_id = s.id) AS followers,
       (SELECT GROUP_CONCAT(DISTINCT t.lang) FROM translations t
          JOIN episodes e ON e.id = t.episode_id
         WHERE e.series_id = s.id AND t.status = 'approved') AS translated_langs
FROM series s JOIN users u ON u.id = s.creator_id
"""


def can_see_series(s):
    u = current_user()
    return s["status"] != "removed" or (u and (u["id"] == s["creator_id"] or is_mod()))


@app.get("/api/series")
def list_series():
    like = f"%{request.args.get('q', '').strip()}%"
    genre = request.args.get("genre")
    kind = request.args.get("kind", "original")  # original | fan | all
    where, params = ["(s.title LIKE ? OR s.synopsis LIKE ?)", "s.status != 'removed'"], [like, like]
    if genre:
        where.append("s.genre = ?")
        params.append(genre)
    if kind == "original":
        where.append("s.parent_series_id IS NULL")
    elif kind == "fan":
        where.append("s.parent_series_id IS NOT NULL")
    sql = SERIES_LIST_SQL + " WHERE " + " AND ".join(where) + " ORDER BY followers DESC, s.created_at DESC, s.id DESC"
    return jsonify(rows(sql, params))


@app.get("/api/series/<int:sid>")
def get_series(sid):
    s = one(SERIES_LIST_SQL + " WHERE s.id = ?", (sid,))
    if not s or not can_see_series(s):
        return err("Series not found.", 404)
    s["credits"] = rows("SELECT c.role, u.id AS user_id, u.username, u.display_name FROM series_credits c "
                        "JOIN users u ON u.id = c.user_id WHERE c.series_id = ? "
                        "ORDER BY CASE c.role WHEN 'author' THEN 0 WHEN 'artist' THEN 1 ELSE 2 END", (sid,))
    s["episodes"] = rows(
        "SELECT e.*, (SELECT COUNT(*) FROM likes l WHERE l.episode_id = e.id) AS likes, "
        "(SELECT GROUP_CONCAT(t.lang) FROM translations t WHERE t.episode_id = e.id "
        " AND t.status = 'approved') AS langs FROM episodes e WHERE e.series_id = ? ORDER BY e.number",
        (sid,))
    s["fan_works"] = rows(SERIES_LIST_SQL + " WHERE s.parent_series_id = ? AND s.status != 'removed'", (sid,))
    s["parent"] = one("SELECT id, title FROM series WHERE id = ?", (s["parent_series_id"],)) \
        if s["parent_series_id"] else None
    u = current_user()
    s["following"] = bool(u and scalar("SELECT 1 FROM follows WHERE user_id = ? AND series_id = ?",
                                       (u["id"], sid)))
    s["is_mine"] = bool(u and u["id"] == s["creator_id"])
    s["can_moderate"] = is_mod()
    return jsonify(s)


@app.post("/api/series")
@login_required
def create_series():
    d = request.get_json(force=True)
    title = (d.get("title") or "").strip()
    if not title:
        return err("Give your series a title.")
    parent = d.get("parent_series_id")
    if parent:
        p = one("SELECT allow_fan_works, status FROM series WHERE id = ?", (parent,))
        if not p or p["status"] == "removed":
            return err("Original series not found.", 404)
        if not p["allow_fan_works"]:
            return err("The creator of that series hasn't opened it to fan works.", 403)
    uid = current_user()["id"]
    sid = q("INSERT INTO series (creator_id, title, synopsis, genre, original_lang, cover_url, "
            "parent_series_id, allow_fan_works, accept_translations) VALUES (?,?,?,?,?,?,?,?,?)",
            (uid, title, d.get("synopsis", ""), d.get("genre", "other"), d.get("original_lang", "en"),
             d.get("cover_url"), parent, int(d.get("allow_fan_works", 1)),
             int(d.get("accept_translations", 1)))).lastrowid
    q("INSERT INTO series_credits (series_id, user_id, role) VALUES (?, ?, 'author')", (sid, uid))
    log("SERIES_CREATED", title)
    db().commit()
    return jsonify({"id": sid})


@app.put("/api/series/<int:sid>")
@login_required
def update_series(sid):
    s = one("SELECT * FROM series WHERE id = ?", (sid,))
    if not s or s["creator_id"] != current_user()["id"]:
        return err("Only the creator can edit this series.", 403)
    d = request.get_json(force=True)
    status = d.get("status", s["status"])
    if status != s["status"] and (status not in CREATOR_STATUSES or s["status"] == "removed"):
        return err("You can't set that status.", 403)
    q("UPDATE series SET title = ?, synopsis = ?, genre = ?, status = ?, allow_fan_works = ?, "
      "accept_translations = ? WHERE id = ?",
      ((d.get("title") or s["title"]).strip(), d.get("synopsis", s["synopsis"]), d.get("genre", s["genre"]),
       status, int(d.get("allow_fan_works", s["allow_fan_works"])),
       int(d.get("accept_translations", s["accept_translations"])), sid))
    log("SERIES_UPDATED", f"series {sid} status={status}")
    db().commit()
    return jsonify({"ok": True})


@app.post("/api/series/<int:sid>/credits")
@login_required
def add_credit(sid):
    if scalar("SELECT creator_id FROM series WHERE id = ?", (sid,)) != current_user()["id"]:
        return err("Only the creator can edit credits.", 403)
    d = request.get_json(force=True)
    if d.get("role") not in CREDIT_ROLES:
        return err("Role must be author, artist or publisher.")
    uid = scalar("SELECT id FROM users WHERE username = ?", ((d.get("username") or "").strip().lower(),))
    if not uid:
        return err("No user with that username.", 404)
    q("INSERT OR IGNORE INTO series_credits (series_id, user_id, role) VALUES (?,?,?)", (sid, uid, d["role"]))
    db().commit()
    return jsonify({"ok": True})


@app.delete("/api/series/<int:sid>/credits")
@login_required
def remove_credit(sid):
    if scalar("SELECT creator_id FROM series WHERE id = ?", (sid,)) != current_user()["id"]:
        return err("Only the creator can edit credits.", 403)
    d = request.get_json(force=True)
    q("DELETE FROM series_credits WHERE series_id = ? AND user_id = ? AND role = ?",
      (sid, d.get("user_id"), d.get("role")))
    db().commit()
    return jsonify({"ok": True})


@app.post("/api/series/<int:sid>/follow")
@login_required
def toggle_follow(sid):
    uid = current_user()["id"]
    if scalar("SELECT 1 FROM follows WHERE user_id = ? AND series_id = ?", (uid, sid)):
        q("DELETE FROM follows WHERE user_id = ? AND series_id = ?", (uid, sid))
        following = False
    else:
        q("INSERT INTO follows (user_id, series_id) VALUES (?, ?)", (uid, sid))
        following = True
    db().commit()
    return jsonify({"following": following})


def save_upload(f):
    ext = os.path.splitext(f.filename or "")[1].lower()
    if ext not in ALLOWED_IMG:
        raise ValueError(f"Unsupported file type: {ext or 'none'}")
    os.makedirs(UPLOADS, exist_ok=True)
    name = f"{uuid.uuid4().hex}{ext}"
    f.save(os.path.join(UPLOADS, name))
    return f"/static/uploads/{name}"


@app.post("/api/upload")
@login_required
def upload_single():
    """Single image upload (used for covers)."""
    try:
        return jsonify({"url": save_upload(request.files["file"])})
    except (KeyError, ValueError) as e:
        return err(str(e))


@app.post("/api/series/<int:sid>/episodes")
@login_required
def create_episode(sid):
    s = one("SELECT creator_id, status FROM series WHERE id = ?", (sid,))
    if not s:
        return err("Series not found.", 404)
    if s["creator_id"] != current_user()["id"]:
        return err("Only the creator can add episodes.", 403)
    if s["status"] == "removed":
        return err("This series was removed by a moderator.", 403)
    files = request.files.getlist("pages")
    if not files:
        return err("Add at least one page image.")
    try:
        urls = [save_upload(f) for f in files]
    except ValueError as e:
        return err(str(e))
    nxt = scalar("SELECT COALESCE(MAX(number), 0) + 1 FROM episodes WHERE series_id = ?", (sid,))
    title = request.form.get("title") or f"Episode {nxt}"
    eid = q("INSERT INTO episodes (series_id, number, title) VALUES (?, ?, ?)", (sid, nxt, title)).lastrowid
    db().executemany("INSERT INTO pages (episode_id, position, image_url) VALUES (?, ?, ?)",
                     [(eid, i, u) for i, u in enumerate(urls)])
    log("EPISODE_CREATED", f"series {sid} #{nxt}")
    db().commit()
    return jsonify({"id": eid, "number": nxt})


# ================================================================ reading
@app.get("/api/episodes/<int:eid>")
def get_episode(eid):
    e = one("SELECT e.*, s.title AS series_title, s.original_lang, s.creator_id, s.status AS series_status, "
            "s.accept_translations FROM episodes e JOIN series s ON s.id = e.series_id WHERE e.id = ?", (eid,))
    if not e or not can_see_series({"status": e["series_status"], "creator_id": e["creator_id"]}):
        return err("Episode not found.", 404)
    e["pages"] = rows("SELECT id, position, image_url FROM pages WHERE episode_id = ? ORDER BY position", (eid,))
    e["available_langs"] = [e["original_lang"]] + [r["lang"] for r in rows(
        "SELECT DISTINCT lang FROM translations WHERE episode_id = ? AND status = 'approved' AND is_sample = 0",
        (eid,))]
    u = current_user()
    # No ?lang given -> use the reader's preferred language if this episode has it.
    lang = request.args.get("lang")
    if not lang and u and u["preferred_lang"] in e["available_langs"]:
        lang = u["preferred_lang"]
    e["lang"] = lang if lang in e["available_langs"] else e["original_lang"]
    e["blocks"], e["translator"], e["team"], e["translation_id"], e["my_rating"] = [], None, None, None, None
    if e["lang"] != e["original_lang"]:
        t = one("SELECT t.id, u.display_name, tm.name AS team FROM translations t "
                "JOIN users u ON u.id = t.translator_id LEFT JOIN teams tm ON tm.id = t.team_id "
                "WHERE t.episode_id = ? AND t.lang = ? AND t.status = 'approved' AND t.is_sample = 0 "
                "ORDER BY t.reviewed_at DESC LIMIT 1", (eid, e["lang"]))
        if t:
            e["translation_id"] = t["id"]
            e["my_rating"] = one("SELECT stars, tags FROM translation_ratings WHERE translation_id = ? "
                                 "AND user_id = ?", (t["id"], u["id"])) if u else None
            e["translator"], e["team"] = t["display_name"], t["team"]
            e["blocks"] = rows("SELECT * FROM translation_blocks WHERE translation_id = ?", (t["id"],))
            cleaned = {r["page_id"]: r["image_url"] for r in rows(
                "SELECT page_id, image_url FROM translation_pages WHERE translation_id = ?", (t["id"],))}
            for p in e["pages"]:
                p["image_url"] = cleaned.get(p["id"], p["image_url"])
    e["prev_id"] = scalar("SELECT id FROM episodes WHERE series_id = ? AND number < ? ORDER BY number DESC "
                          "LIMIT 1", (e["series_id"], e["number"]))
    e["next_id"] = scalar("SELECT id FROM episodes WHERE series_id = ? AND number > ? ORDER BY number LIMIT 1",
                          (e["series_id"], e["number"]))
    e["likes"] = scalar("SELECT COUNT(*) FROM likes WHERE episode_id = ?", (eid,))
    e["liked"] = bool(u and scalar("SELECT 1 FROM likes WHERE user_id = ? AND episode_id = ?", (u["id"], eid)))
    e["my_teams"] = rows("SELECT t.id, t.name FROM team_members m JOIN teams t ON t.id = m.team_id "
                         "WHERE m.user_id = ?", (u["id"],)) if u else []
    if u:  # remember where the reader is
        q("INSERT INTO reading_progress (user_id, series_id, episode_id) VALUES (?, ?, ?) "
          "ON CONFLICT(user_id, series_id) DO UPDATE SET episode_id = excluded.episode_id, "
          "updated_at = datetime('now')", (u["id"], e["series_id"], eid))
        db().commit()
    return jsonify(e)


@app.post("/api/episodes/<int:eid>/like")
@login_required
def toggle_like(eid):
    uid = current_user()["id"]
    if scalar("SELECT 1 FROM likes WHERE user_id = ? AND episode_id = ?", (uid, eid)):
        q("DELETE FROM likes WHERE user_id = ? AND episode_id = ?", (uid, eid))
        liked = False
    else:
        q("INSERT INTO likes (user_id, episode_id) VALUES (?, ?)", (uid, eid))
        liked = True
    db().commit()
    return jsonify({"liked": liked})


@app.get("/api/episodes/<int:eid>/comments")
def list_comments(eid):
    u = current_user()
    cs = rows("SELECT c.*, u.display_name, u.username FROM comments c JOIN users u ON u.id = c.user_id "
              "WHERE c.episode_id = ? AND u.account_status = 'active' ORDER BY c.created_at DESC, c.id DESC", (eid,))
    for c in cs:
        c["can_delete"] = bool(u and (u["id"] == c["user_id"] or is_mod()))
    return jsonify(cs)


@app.post("/api/episodes/<int:eid>/comments")
@login_required
def add_comment(eid):
    body = (request.get_json(force=True).get("body") or "").strip()
    if not body:
        return err("Comment is empty.")
    q("INSERT INTO comments (episode_id, user_id, body) VALUES (?, ?, ?)", (eid, current_user()["id"], body[:2000]))
    log("COMMENT_CREATED", f"episode {eid}")
    db().commit()
    return jsonify({"ok": True})


@app.delete("/api/comments/<int:cid>")
@login_required
def delete_comment(cid):
    c = one("SELECT * FROM comments WHERE id = ?", (cid,))
    if not c:
        return err("Comment not found.", 404)
    if c["user_id"] != current_user()["id"] and not is_mod():
        return err("You can only delete your own comments.", 403)
    q("DELETE FROM comments WHERE id = ?", (cid,))
    log("COMMENT_DELETED", f"comment {cid} by user {c['user_id']}: {c['body'][:80]}")
    db().commit()
    return jsonify({"ok": True})


# ================================================================ translation pipeline
def live_claim(series_id, lang):
    return one(f"SELECT * FROM claims WHERE series_id = ? AND lang = ? AND status IN "
               f"({','.join('?' * len(LIVE_CLAIM))})", (series_id, lang, *LIVE_CLAIM))


def claim_members(claim_id):
    return rows("SELECT m.user_id, m.stage, u.username, u.display_name FROM claim_members m "
                "JOIN users u ON u.id = m.user_id WHERE m.claim_id = ? ORDER BY m.stage", (claim_id,))


def create_translation(eid, lang, uid, team_id=None, claim=None, is_sample=False):
    """Insert a translation and its five stage tasks. With a claim, stages go to the crew member
    who was hired for that stage; otherwise to whoever started it."""
    tid = q("INSERT INTO translations (episode_id, lang, translator_id, team_id, claim_id, is_sample) "
            "VALUES (?,?,?,?,?,?)", (eid, lang, uid, team_id, claim["id"] if claim else None,
                                     int(is_sample))).lastrowid
    by_stage = {m["stage"]: m["user_id"] for m in claim_members(claim["id"])} if claim else {}
    db().executemany("INSERT INTO translation_tasks (translation_id, stage, assignee_id) VALUES (?,?,?)",
                     [(tid, st, by_stage.get(st, uid)) for st in STAGES])
    return tid


@app.post("/api/episodes/<int:eid>/translations")
@login_required
def start_translation(eid):
    """Start real translation work. Only the crew holding the live claim for this language may."""
    lang = request.get_json(force=True).get("lang")
    e = one("SELECT e.series_id, s.original_lang, s.accept_translations FROM episodes e "
            "JOIN series s ON s.id = e.series_id WHERE e.id = ?", (eid,))
    if not e:
        return err("Episode not found.", 404)
    if not e["accept_translations"]:
        return err("This creator isn't accepting translations.", 403)
    if not lang or lang == e["original_lang"]:
        return err("Pick a language different from the original.")
    uid = current_user()["id"]
    claim = live_claim(e["series_id"], lang)
    if not claim:
        call = scalar("SELECT id FROM recruitment_calls WHERE series_id = ? AND lang = ? AND status = 'open'",
                      (e["series_id"], lang))
        return err("Nobody holds this language yet. " + ("Bid on the open call to get it."
                   if call else "The creator hasn't opened a call for it."), 403)
    if uid not in {m["user_id"] for m in claim_members(claim["id"])}:
        return err("Another crew holds this language for this series.", 403)
    existing = one("SELECT id FROM translations WHERE episode_id = ? AND lang = ? AND is_sample = 0 "
                   "AND claim_id = ?", (eid, lang, claim["id"]))
    if existing:
        return jsonify(existing)
    tid = create_translation(eid, lang, uid, claim["team_id"], claim)
    log("TRANSLATION_STARTED", f"episode {eid} -> {lang}", team_id=claim["team_id"])
    db().commit()
    return jsonify({"id": tid})


def load_translation(tid):
    return one("SELECT t.*, e.series_id, s.creator_id, s.title AS series_title, e.title AS episode_title, "
               "e.number FROM translations t JOIN episodes e ON e.id = t.episode_id "
               "JOIN series s ON s.id = e.series_id WHERE t.id = ?", (tid,))


def crew(t):
    """Users who may be assigned to stages: the lead, the claim's crew, and team members."""
    ids = {t["translator_id"]}
    if t["claim_id"]:
        ids |= {m["user_id"] for m in claim_members(t["claim_id"])}
    if t["team_id"]:
        ids |= {r["user_id"] for r in rows("SELECT user_id FROM team_members WHERE team_id = ?", (t["team_id"],))}
    return ids


def is_lead(t, uid):
    """Lead = whoever started it, or the owner of its team. Leads can do/assign any stage."""
    return uid == t["translator_id"] or (t["team_id"] and team_role(t["team_id"], uid) == "owner")


def can_work_stage(t, uid):
    if t["status"] not in ("draft", "rejected"):
        return False
    assignee = scalar("SELECT assignee_id FROM translation_tasks WHERE translation_id = ? AND stage = ?",
                      (t["id"], t["stage"]))
    return is_lead(t, uid) or uid == assignee


@app.get("/api/translations/<int:tid>")
@login_required
def get_translation(tid):
    t = load_translation(tid)
    uid = current_user()["id"]
    if not t or not (uid in crew(t) or uid == t["creator_id"] or is_mod()):
        return err("Translation not found.", 404)
    t["pages"] = rows("SELECT id, position, image_url FROM pages WHERE episode_id = ? ORDER BY position",
                      (t["episode_id"],))
    cleaned = {r["page_id"]: r["image_url"] for r in rows(
        "SELECT page_id, image_url FROM translation_pages WHERE translation_id = ?", (tid,))}
    for p in t["pages"]:
        p["original_url"] = p["image_url"]
        p["cleaned_url"] = cleaned.get(p["id"])
        p["image_url"] = cleaned.get(p["id"], p["image_url"])
    t["blocks"] = rows("SELECT * FROM translation_blocks WHERE translation_id = ?", (tid,))
    t["tasks"] = rows("SELECT k.*, a.username AS assignee, a.display_name AS assignee_name, "
                      "d.display_name AS done_by_name FROM translation_tasks k "
                      "LEFT JOIN users a ON a.id = k.assignee_id LEFT JOIN users d ON d.id = k.done_by "
                      "WHERE k.translation_id = ?", (tid,))
    t["tasks"].sort(key=lambda k: STAGES.index(k["stage"]))
    t["team_name"] = scalar("SELECT name FROM teams WHERE id = ?", (t["team_id"],)) if t["team_id"] else None
    t["crew"] = rows(f"SELECT id, username, display_name FROM users WHERE id IN "
                     f"({','.join('?' * len(crew(t)))})", tuple(crew(t)))
    t["can_work"] = can_work_stage(t, uid)
    t["can_assign"] = bool(is_lead(t, uid) and t["status"] in ("draft", "rejected"))
    t["can_review"] = uid == t["creator_id"] and t["status"] == "submitted" and not t["is_sample"]
    t["sample_call_id"] = scalar("SELECT id FROM recruitment_calls WHERE series_id = ? AND lang = ? "
                                 "ORDER BY status = 'open' DESC, id DESC LIMIT 1",
                                 (t["series_id"], t["lang"])) if t["is_sample"] else None
    t["stages"] = STAGES
    return jsonify(t)


@app.put("/api/translations/<int:tid>/tasks/<stage>")
@login_required
def assign_stage(tid, stage):
    t = load_translation(tid)
    if not t or stage not in STAGES:
        return err("Not found.", 404)
    if not is_lead(t, current_user()["id"]):
        return err("Only the lead or team owner can assign stages.", 403)
    uid = request.get_json(force=True).get("user_id")
    if uid not in crew(t):
        return err("Assignees must be in the team.")
    q("UPDATE translation_tasks SET assignee_id = ? WHERE translation_id = ? AND stage = ?", (uid, tid, stage))
    log("STAGE_ASSIGNED", f"translation {tid} {stage} -> user {uid}", team_id=t["team_id"])
    db().commit()
    return jsonify({"ok": True})


@app.put("/api/translations/<int:tid>/blocks")
@login_required
def save_blocks(tid):
    t = load_translation(tid)
    if not t or not can_work_stage(t, current_user()["id"]):
        return err("It's not your turn on this translation.", 403)
    if t["stage"] not in BLOCK_STAGES:
        return err(f"Text boxes can't be edited during the {t['stage']} stage.")
    page_ids = {r["id"] for r in rows("SELECT id FROM pages WHERE episode_id = ?", (t["episode_id"],))}
    clamp = lambda v: max(0.0, min(100.0, float(v)))
    clean = [(tid, b["page_id"], clamp(b["x"]), clamp(b["y"]), clamp(b["w"]), clamp(b["h"]),
              str(b["text"])[:500], max(8.0, min(48.0, float(b.get("font_size", 14)))))
             for b in request.get_json(force=True).get("blocks", [])
             if b.get("page_id") in page_ids and str(b.get("text", "")).strip()]
    q("DELETE FROM translation_blocks WHERE translation_id = ?", (tid,))
    db().executemany("INSERT INTO translation_blocks (translation_id, page_id, x, y, w, h, text, font_size) "
                     "VALUES (?,?,?,?,?,?,?,?)", clean)
    db().commit()
    return jsonify({"saved": len(clean)})


@app.post("/api/translations/<int:tid>/pages/<int:pid>")
@login_required
def upload_cleaned(tid, pid):
    t = load_translation(tid)
    if not t or not can_work_stage(t, current_user()["id"]) or t["stage"] != "clean":
        return err("Cleaned pages can only be uploaded during the clean stage, by its assignee.", 403)
    if not scalar("SELECT 1 FROM pages WHERE id = ? AND episode_id = ?", (pid, t["episode_id"])):
        return err("Page not found.", 404)
    try:
        url = save_upload(request.files["file"])
    except (KeyError, ValueError) as e:
        return err(str(e))
    q("INSERT INTO translation_pages (translation_id, page_id, image_url) VALUES (?,?,?) "
      "ON CONFLICT(translation_id, page_id) DO UPDATE SET image_url = excluded.image_url", (tid, pid, url))
    db().commit()
    return jsonify({"url": url})


@app.post("/api/translations/<int:tid>/advance")
@login_required
def advance(tid):
    """Finish (or skip) the current stage and move to the next. Finishing QC submits to the creator."""
    t = load_translation(tid)
    uid = current_user()["id"]
    if not t or not can_work_stage(t, uid):
        return err("It's not your turn on this translation.", 403)
    skip = bool(request.get_json(silent=True) and request.get_json().get("skip"))
    if skip and t["stage"] != "clean":
        return err("Only the clean stage can be skipped.")
    n_blocks = scalar("SELECT COUNT(*) FROM translation_blocks WHERE translation_id = ?", (tid,))
    if t["stage"] in BLOCK_STAGES and n_blocks == 0:
        return err("Add at least one text box first.")
    q("UPDATE translation_tasks SET done_by = ?, done_at = datetime('now'), skipped = ? "
      "WHERE translation_id = ? AND stage = ?", (uid, int(skip), tid, t["stage"]))
    log("STAGE_SKIPPED" if skip else "STAGE_DONE", f"translation {tid} {t['stage']}", team_id=t["team_id"])
    if t["stage"] == "qc":
        q("UPDATE translations SET status = 'submitted' WHERE id = ?", (tid,))
        log("TRANSLATION_SUBMITTED", f"translation {tid}", team_id=t["team_id"])
        result = {"stage": "qc", "status": "submitted"}
    else:
        nxt = STAGES[STAGES.index(t["stage"]) + 1]
        q("UPDATE translations SET stage = ? WHERE id = ?", (nxt, tid))
        result = {"stage": nxt, "status": t["status"]}
    db().commit()
    return jsonify(result)


@app.post("/api/translations/<int:tid>/send-back")
@login_required
def send_back(tid):
    """QC (or a lead) sends the job back to an earlier stage, e.g. proofread found typos."""
    t = load_translation(tid)
    if not t or not can_work_stage(t, current_user()["id"]):
        return err("It's not your turn on this translation.", 403)
    to = request.get_json(force=True).get("stage")
    if to not in STAGES or STAGES.index(to) >= STAGES.index(t["stage"]):
        return err("Pick an earlier stage.")
    reopen = STAGES[STAGES.index(to):]
    q(f"UPDATE translation_tasks SET done_by = NULL, done_at = NULL, skipped = 0 WHERE translation_id = ? "
      f"AND stage IN ({','.join('?' * len(reopen))})", (tid, *reopen))
    q("UPDATE translations SET stage = ? WHERE id = ?", (to, tid))
    log("STAGE_SENT_BACK", f"translation {tid} {t['stage']} -> {to}", team_id=t["team_id"])
    db().commit()
    return jsonify({"stage": to})


@app.post("/api/translations/<int:tid>/review")
@login_required
def review_translation(tid):
    t = load_translation(tid)
    if not t or t["creator_id"] != current_user()["id"]:
        return err("Only the series creator can review.", 403)
    if t["status"] != "submitted" or t["is_sample"]:
        return err("Nothing to review.")
    d = request.get_json(force=True)
    if d.get("approve"):
        q("UPDATE translations SET status = 'approved', review_note = ?, reviewed_at = datetime('now') "
          "WHERE id = ?", (d.get("note", ""), tid))
        log("TRANSLATION_APPROVED", f"translation {tid}", team_id=t["team_id"])
        status = "approved"
        if t["claim_id"]:  # each approved episode counts toward passing the trial
            c = one("SELECT * FROM claims WHERE id = ?", (t["claim_id"],))
            if c and c["status"] == "trial":
                left = max(0, c["trial_left"] - 1)
                q("UPDATE claims SET trial_left = ?, status = ?, updated_at = datetime('now') WHERE id = ?",
                  (left, "active" if left == 0 else "trial", c["id"]))
                if left == 0:
                    log("CLAIM_TRIAL_PASSED", f"claim {c['id']}", team_id=c["team_id"])
    else:  # back to proofreading with the creator's note
        q("UPDATE translations SET status = 'rejected', stage = 'proofread', review_note = ?, "
          "reviewed_at = datetime('now') WHERE id = ?", (d.get("note", ""), tid))
        q("UPDATE translation_tasks SET done_by = NULL, done_at = NULL WHERE translation_id = ? "
          "AND stage IN ('proofread','qc')", (tid,))
        log("TRANSLATION_REJECTED", f"translation {tid}", team_id=t["team_id"])
        status = "rejected"
    db().commit()
    return jsonify({"status": status})


# ================================================================ claims & bidding
def days_since(ts):
    return scalar("SELECT CAST(julianday('now') - julianday(?) AS INTEGER)", (ts,)) if ts else None


def creator_inactive(series_id):
    last = scalar("SELECT u.last_active FROM series s JOIN users u ON u.id = s.creator_id WHERE s.id = ?",
                  (series_id,))
    d = days_since(last)
    return d is None or d >= INACTIVE_DAYS


def holder_name(c):
    if c["team_id"]:
        return scalar("SELECT name FROM teams WHERE id = ?", (c["team_id"],))
    return ", ".join(sorted({m["display_name"] for m in claim_members(c["id"])}))


def load_call(cid):
    return one("SELECT c.*, s.title AS series_title, s.creator_id, s.original_lang, s.cover_url "
               "FROM recruitment_calls c JOIN series s ON s.id = c.series_id WHERE c.id = ?", (cid,))


def can_decide(call):
    """The creator decides. Moderators step in only once the creator has gone quiet for INACTIVE_DAYS."""
    u = current_user()
    return bool(u and (u["id"] == call["creator_id"] or (is_mod() and creator_inactive(call["series_id"]))))


@app.get("/api/series/<int:sid>/translations")
def series_translations(sid):
    """Per-language status for a series: who holds it, open calls. Creator/mods also see claim health."""
    s = one("SELECT id, creator_id, original_lang, accept_translations, status FROM series WHERE id = ?", (sid,))
    if not s or not can_see_series(s):
        return err("Series not found.", 404)
    u = current_user()
    insider = bool(u and (u["id"] == s["creator_id"] or is_mod()))
    out = []
    for lang in rows("SELECT code, name FROM languages WHERE code != ? ORDER BY name", (s["original_lang"],)):
        c = live_claim(sid, lang["code"])
        call = one("SELECT id, mode, status, created_at FROM recruitment_calls WHERE series_id = ? AND lang = ? "
                   "AND status = 'open'", (sid, lang["code"]))
        if not c and not call and not insider:
            continue
        row = {"lang": lang["code"], "name": lang["name"], "call": call, "claim": None}
        if c:
            members = claim_members(c["id"])
            row["claim"] = {"id": c["id"], "holder": holder_name(c), "team_id": c["team_id"],
                            "is_member": bool(u and u["id"] in {m["user_id"] for m in members})}
            if insider or row["claim"]["is_member"]:
                row["claim"].update(status=c["status"], trial_left=c["trial_left"], members=members)
        row["approved"] = scalar("SELECT COUNT(*) FROM translations t JOIN episodes e ON e.id = t.episode_id "
                                 "WHERE e.series_id = ? AND t.lang = ? AND t.status = 'approved' AND t.is_sample = 0",
                                 (sid, lang["code"]))
        out.append(row)
    return jsonify({"languages": out, "is_creator": bool(u and u["id"] == s["creator_id"]),
                    "accept_translations": s["accept_translations"]})


@app.post("/api/series/<int:sid>/calls")
@login_required
def open_call(sid):
    s = one("SELECT * FROM series WHERE id = ?", (sid,))
    if not s or s["creator_id"] != current_user()["id"]:
        return err("Only the creator can open a call.", 403)
    if not s["accept_translations"] or s["status"] == "removed":
        return err("Turn on 'accept community translations' first.")
    d = request.get_json(force=True)
    lang, mode = d.get("lang"), d.get("mode", "either")
    if not scalar("SELECT 1 FROM languages WHERE code = ?", (lang,)) or lang == s["original_lang"]:
        return err("Pick a language other than the original.")
    if mode not in ("team", "individuals", "either"):
        return err("Mode must be team, individuals or either.")
    if live_claim(sid, lang):
        return err("A crew already holds this language. Release or revoke that claim first.")
    sample_ep = d.get("sample_episode_id") or None
    if sample_ep and not scalar("SELECT 1 FROM episodes WHERE id = ? AND series_id = ?", (sample_ep, sid)):
        return err("Sample episode must be from this series.")
    try:
        cid = q("INSERT INTO recruitment_calls (series_id, lang, mode, sample_episode_id, description, created_by, "
                "closes_at) VALUES (?,?,?,?,?,?,?)", (sid, lang, mode, sample_ep, (d.get("description") or "")[:1000],
                                                       current_user()["id"], d.get("closes_at") or None)).lastrowid
    except sqlite3.IntegrityError:
        return err("There's already an open call for this language.")
    log("CALL_OPENED", f"series {sid} -> {lang} ({mode})")
    db().commit()
    return jsonify({"id": cid})


@app.get("/api/calls")
def list_calls():
    return jsonify(rows(
        "SELECT c.*, s.title AS series_title, s.cover_url, l.name AS lang_name, "
        "(SELECT COUNT(*) FROM bids b WHERE b.call_id = c.id AND b.status = 'pending') AS bid_count "
        "FROM recruitment_calls c JOIN series s ON s.id = c.series_id JOIN languages l ON l.code = c.lang "
        "WHERE c.status = 'open' AND s.status != 'removed' ORDER BY c.created_at DESC, c.id DESC"))


@app.get("/api/calls/<int:cid>")
def get_call(cid):
    c = load_call(cid)
    if not c:
        return err("Call not found.", 404)
    u = current_user()
    c["can_decide"] = can_decide(c)
    c["creator_inactive"] = creator_inactive(c["series_id"])
    c["episodes"] = rows("SELECT id, number, title FROM episodes WHERE series_id = ? ORDER BY number",
                         (c["series_id"],))
    bids = rows("SELECT b.*, u.username, u.display_name, t.name AS team_name FROM bids b "
                "JOIN users u ON u.id = b.bidder_id LEFT JOIN teams t ON t.id = b.team_id "
                "WHERE b.call_id = ? AND b.status != 'withdrawn' ORDER BY b.created_at, b.id", (cid,))
    for b in bids:
        b["sample"] = one("SELECT t.id, t.lang, t.status, t.is_sample, e.number, e.id AS episode_id, s.title AS series_title "
                          "FROM translations t JOIN episodes e ON e.id = t.episode_id "
                          "JOIN series s ON s.id = e.series_id WHERE t.id = ?", (b["sample_translation_id"],)) \
            if b["sample_translation_id"] else None
        b["track_record"] = scalar(
            "SELECT COUNT(*) FROM translations WHERE status = 'approved' AND is_sample = 0 AND "
            + ("team_id = ?" if b["team_id"] else "translator_id = ?"), (b["team_id"] or b["bidder_id"],))
    # Bids (and their rates) are visible to the decider and moderators; others only see their own.
    c["bids"] = bids if (c["can_decide"] or is_mod()) else [b for b in bids if u and b["bidder_id"] == u["id"]]
    c["bid_count"] = len(bids)
    c["my_samples"] = rows("SELECT t.id, e.number, t.stage, t.status FROM translations t JOIN episodes e "
                           "ON e.id = t.episode_id WHERE t.is_sample = 1 AND t.translator_id = ? AND t.lang = ? "
                           "AND e.series_id = ?", (u["id"], c["lang"], c["series_id"])) if u else []
    c["my_portfolio"] = rows("SELECT t.id, t.lang, e.number, s.title AS series_title FROM translations t "
                             "JOIN episodes e ON e.id = t.episode_id JOIN series s ON s.id = e.series_id "
                             "WHERE t.translator_id = ? AND t.status = 'approved' AND t.is_sample = 0",
                             (u["id"],)) if u else []
    c["my_owned_teams"] = rows("SELECT t.id, t.name FROM team_members m JOIN teams t ON t.id = m.team_id "
                               "WHERE m.user_id = ? AND m.role = 'owner'", (u["id"],)) if u else []
    return jsonify(c)


@app.post("/api/calls/<int:cid>/cancel")
@login_required
def cancel_call(cid):
    c = load_call(cid)
    if not c or c["creator_id"] != current_user()["id"] or c["status"] != "open":
        return err("You can't cancel this call.", 403)
    q("UPDATE recruitment_calls SET status = 'cancelled' WHERE id = ?", (cid,))
    q("UPDATE bids SET status = 'lost' WHERE call_id = ? AND status = 'pending'", (cid,))
    log("CALL_CANCELLED", f"call {cid}")
    db().commit()
    return jsonify({"ok": True})


@app.post("/api/calls/<int:cid>/samples")
@login_required
def start_sample(cid):
    """Start a sample translation for a bid. Samples use the normal editor but never reach readers."""
    c = load_call(cid)
    if not c or c["status"] != "open":
        return err("This call isn't open.", 404)
    d = request.get_json(force=True)
    eid = d.get("episode_id") or c["sample_episode_id"]
    if not scalar("SELECT 1 FROM episodes WHERE id = ? AND series_id = ?", (eid, c["series_id"])):
        return err("Pick an episode from this series.")
    uid = current_user()["id"]
    team_id = d.get("team_id") or None
    if team_id and not team_role(team_id, uid):
        return err("You're not in that team.", 403)
    existing = scalar("SELECT id FROM translations WHERE episode_id = ? AND lang = ? AND translator_id = ? "
                      "AND is_sample = 1", (eid, c["lang"], uid))
    if existing:
        return jsonify({"id": existing})
    tid = create_translation(eid, c["lang"], uid, team_id, is_sample=True)
    log("SAMPLE_STARTED", f"call {cid} episode {eid}", team_id=team_id)
    db().commit()
    return jsonify({"id": tid})


@app.post("/api/calls/<int:cid>/bids")
@login_required
def submit_bid(cid):
    c = load_call(cid)
    if not c or c["status"] != "open":
        return err("This call isn't open.", 404)
    uid = current_user()["id"]
    if uid == c["creator_id"]:
        return err("You can't bid on your own call.")
    d = request.get_json(force=True)
    team_id = d.get("team_id") or None
    if team_id:
        if c["mode"] == "individuals":
            return err("This call is for individuals, not teams.")
        if team_role(team_id, uid) != "owner":
            return err("Only the team owner can bid for the team.", 403)
        roles = list(STAGES)
    else:
        if c["mode"] == "team":
            return err("This call is for teams only.")
        roles = [r for r in STAGES if r in (d.get("roles") or [])]
        if not roles:
            return err("Pick at least one role you're bidding for.")
    sample_id = d.get("sample_translation_id")
    sample = one("SELECT t.*, e.series_id FROM translations t JOIN episodes e ON e.id = t.episode_id "
                 "WHERE t.id = ?", (sample_id,)) if sample_id else None
    if not sample:
        return err("Attach a sample: one made for this call, or one of your approved translations.")
    mine = sample["translator_id"] == uid or (team_id and sample["team_id"] == team_id)
    made_for_call = sample["is_sample"] and sample["series_id"] == c["series_id"] and sample["lang"] == c["lang"]
    portfolio = not sample["is_sample"] and sample["status"] == "approved"
    if not mine or not (made_for_call or portfolio):
        return err("That sample isn't yours, or isn't for this call.")
    fields = (team_id, ",".join(roles), (d.get("message") or "")[:1000], (d.get("rate") or "")[:80],
              sample_id, (d.get("sample_note") or "")[:500])
    existing = scalar("SELECT id FROM bids WHERE call_id = ? AND bidder_id = ? AND status = 'pending'", (cid, uid))
    if existing:  # one live bid per person per call: update it
        q("UPDATE bids SET team_id = ?, roles = ?, message = ?, rate = ?, sample_translation_id = ?, "
          "sample_note = ? WHERE id = ?", (*fields, existing))
        bid = existing
    else:
        bid = q("INSERT INTO bids (team_id, roles, message, rate, sample_translation_id, sample_note, call_id, "
                "bidder_id) VALUES (?,?,?,?,?,?,?,?)", (*fields, cid, uid)).lastrowid
    log("BID_SUBMITTED", f"call {cid} bid {bid} roles={','.join(roles)}", team_id=team_id)
    db().commit()
    return jsonify({"id": bid})


@app.post("/api/bids/<int:bid>/withdraw")
@login_required
def withdraw_bid(bid):
    b = one("SELECT * FROM bids WHERE id = ?", (bid,))
    if not b or b["bidder_id"] != current_user()["id"] or b["status"] != "pending":
        return err("You can't withdraw this bid.", 403)
    q("UPDATE bids SET status = 'withdrawn' WHERE id = ?", (bid,))
    log("BID_WITHDRAWN", f"bid {bid}")
    db().commit()
    return jsonify({"ok": True})


@app.post("/api/calls/<int:cid>/award")
@login_required
def award_call(cid):
    """Pick the winning bid(s). One team bid, or individual bids that together cover every required stage."""
    c = load_call(cid)
    if not c or c["status"] != "open":
        return err("This call isn't open.", 404)
    if not can_decide(c):
        return err("Only the creator decides (moderators may, once the creator has been inactive "
                   f"for {INACTIVE_DAYS} days).", 403)
    ids = [int(i) for i in request.get_json(force=True).get("bid_ids") or []]
    chosen = [one("SELECT * FROM bids WHERE id = ? AND call_id = ? AND status = 'pending'", (i, cid)) for i in ids]
    if not ids or None in chosen:
        return err("Pick at least one pending bid.")
    if any(b["team_id"] for b in chosen) and len(chosen) > 1:
        return err("A team bid covers every stage on its own. Pick it alone.")
    members = []  # (user_id, stage)
    if chosen[0]["team_id"]:
        members = [(r["user_id"], "all") for r in rows("SELECT user_id FROM team_members WHERE team_id = ?",
                                                        (chosen[0]["team_id"],))]
    else:
        covered = {}
        for b in chosen:
            for st in b["roles"].split(","):
                if st in covered:
                    return err(f"Two of the bids you picked both cover {st}. Pick one per stage.")
                covered[st] = b["bidder_id"]
        missing = [st for st in REQUIRED_STAGES if st not in covered]
        if missing:
            return err("Still uncovered: " + ", ".join(missing) + ". (Cleaning is optional.)")
        members = [(uid, st) for st, uid in covered.items()]
    try:
        claim = q("INSERT INTO claims (series_id, lang, team_id, call_id) VALUES (?,?,?,?)",
                  (c["series_id"], c["lang"], chosen[0]["team_id"], cid)).lastrowid
    except sqlite3.IntegrityError:
        return err("A crew already holds this language.")
    db().executemany("INSERT OR IGNORE INTO claim_members (claim_id, user_id, stage) VALUES (?,?,?)",
                     [(claim, uid, st) for uid, st in members])
    q(f"UPDATE bids SET status = CASE WHEN id IN ({','.join('?' * len(ids))}) THEN 'won' ELSE 'lost' END "
      f"WHERE call_id = ? AND status = 'pending'", (*ids, cid))
    q("UPDATE recruitment_calls SET status = 'awarded' WHERE id = ?", (cid,))
    log("CLAIM_AWARDED", f"call {cid} -> claim {claim} (bids {ids})", team_id=chosen[0]["team_id"])
    db().commit()
    return jsonify({"claim_id": claim})


@app.post("/api/claims/<int:clid>/status")
@login_required
def set_claim_status(clid):
    """Creator may put a claim on probation or release it; moderators may do anything incl. revoke."""
    c = one("SELECT c.*, s.creator_id FROM claims c JOIN series s ON s.id = c.series_id WHERE c.id = ?", (clid,))
    if not c:
        return err("Claim not found.", 404)
    d = request.get_json(force=True)
    status, uid = d.get("status"), current_user()["id"]
    allowed = {"trial", "active", "probation", "released", "revoked"} if is_mod() else \
        ({"probation", "released", "active"} if uid == c["creator_id"] else set())
    if status not in allowed:
        return err("You can't set that status.", 403)
    if uid == c["creator_id"] and not is_mod() and status == "active" and c["status"] != "probation":
        return err("You can only lift a probation back to active.", 403)
    if c["status"] in ("released", "revoked") and status in LIVE_CLAIM and live_claim(c["series_id"], c["lang"]):
        return err("Another crew already holds this language.")
    q("UPDATE claims SET status = ?, status_note = ?, updated_at = datetime('now') WHERE id = ?",
      (status, (d.get("note") or "")[:500], clid))
    log("CLAIM_STATUS_CHANGED", f"claim {clid}: {c['status']} -> {status}. {d.get('note') or ''}"[:300],
        team_id=c["team_id"])
    db().commit()
    return jsonify({"ok": True})


@app.post("/api/claims/<int:clid>/reports")
@login_required
def report_claim(clid):
    body = (request.get_json(force=True).get("body") or "").strip()
    if not body:
        return err("Say what the problem is.")
    if not scalar("SELECT 1 FROM claims WHERE id = ?", (clid,)):
        return err("Claim not found.", 404)
    q("INSERT INTO claim_reports (claim_id, user_id, body) VALUES (?,?,?)", (clid, current_user()["id"], body[:1000]))
    log("CLAIM_REPORTED", f"claim {clid}")
    db().commit()
    return jsonify({"ok": True})


@app.post("/api/translations/<int:tid>/rate")
@login_required
def rate_translation(tid):
    """End-of-chapter rating. Hidden from the public; crew votes are kept but flagged and left out of scores."""
    t = load_translation(tid)
    if not t or t["status"] != "approved" or t["is_sample"]:
        return err("Only published translations can be rated.", 404)
    d = request.get_json(force=True)
    try:
        stars = int(d.get("stars"))
    except (TypeError, ValueError):
        stars = 0
    if not 1 <= stars <= 5:
        return err("Pick 1 to 5 stars.")
    tags = ",".join(sorted(set(d.get("tags") or []) & RATING_TAGS))
    uid = current_user()["id"]
    q("INSERT INTO translation_ratings (translation_id, user_id, stars, tags, is_crew) VALUES (?,?,?,?,?) "
      "ON CONFLICT(translation_id, user_id) DO UPDATE SET stars = excluded.stars, tags = excluded.tags, "
      "created_at = datetime('now')", (tid, uid, stars, tags, int(uid in crew(t))))
    db().commit()
    return jsonify({"ok": True})


def rating_summary(where, params):
    """Aggregate ratings. Score = Bayesian average so a handful of votes can't swing it."""
    site_mean = scalar("SELECT AVG(stars) FROM translation_ratings WHERE is_crew = 0") or 3.5
    r = one(f"SELECT COUNT(*) AS n, AVG(r.stars) AS raw, SUM(r.stars) AS total FROM translation_ratings r "
            f"JOIN translations t ON t.id = r.translation_id WHERE r.is_crew = 0 AND {where}", params)
    crew_votes = scalar(f"SELECT COUNT(*) FROM translation_ratings r JOIN translations t ON t.id = r.translation_id "
                        f"WHERE r.is_crew = 1 AND {where}", params)
    tags = {}
    for row in rows(f"SELECT r.tags FROM translation_ratings r JOIN translations t ON t.id = r.translation_id "
                    f"WHERE r.is_crew = 0 AND r.tags != '' AND {where}", params):
        for tag in row["tags"].split(","):
            tags[tag] = tags.get(tag, 0) + 1
    n = r["n"] or 0
    score = (RATING_PRIOR_WEIGHT * site_mean + (r["total"] or 0)) / (RATING_PRIOR_WEIGHT + n)
    return {"votes": n, "raw_avg": round(r["raw"], 2) if r["raw"] else None, "score": round(score, 2),
            "enough_votes": n >= RATING_MIN_VOTES, "crew_votes": crew_votes, "tags": tags}


@app.get("/api/mod/claims")
@mod_required
def mod_claims():
    out = rows("SELECT c.*, s.title AS series_title, s.id AS series_id, l.name AS lang_name, "
               "u.username AS creator_username, u.last_active AS creator_last_active FROM claims c "
               "JOIN series s ON s.id = c.series_id JOIN languages l ON l.code = c.lang "
               "JOIN users u ON u.id = s.creator_id ORDER BY CASE c.status WHEN 'probation' THEN 0 "
               "WHEN 'trial' THEN 1 WHEN 'active' THEN 2 ELSE 3 END, c.updated_at DESC, c.id DESC")
    for c in out:
        c["holder"] = holder_name(c)
        c["members"] = claim_members(c["id"])
        c["ratings"] = rating_summary("t.claim_id = ?", (c["id"],))
        last_work = scalar("SELECT MAX(k.done_at) FROM translation_tasks k JOIN translations t "
                           "ON t.id = k.translation_id WHERE t.claim_id = ?", (c["id"],))
        c["days_inactive"] = days_since(last_work or c["created_at"])
        c["creator_days_inactive"] = days_since(c["creator_last_active"])
        c["reports"] = rows("SELECT r.*, u.username FROM claim_reports r JOIN users u ON u.id = r.user_id "
                            "WHERE r.claim_id = ? AND r.resolved = 0 ORDER BY r.created_at DESC, r.id DESC", (c["id"],))
    stale_calls = [c for c in rows("SELECT c.id, c.lang, c.created_at, s.id AS series_id, s.title AS series_title "
                                   "FROM recruitment_calls c JOIN series s ON s.id = c.series_id "
                                   "WHERE c.status = 'open'") if creator_inactive(c["series_id"])]
    return jsonify({"claims": out, "stale_calls": stale_calls, "inactive_days": INACTIVE_DAYS,
                    "min_votes": RATING_MIN_VOTES})


@app.post("/api/mod/reports/<int:rid>/resolve")
@mod_required
def resolve_report(rid):
    q("UPDATE claim_reports SET resolved = 1 WHERE id = ?", (rid,))
    db().commit()
    return jsonify({"ok": True})


# ================================================================ moderation
@app.get("/api/mod/users")
@mod_required
def mod_users():
    like = f"%{request.args.get('q', '').strip().lower()}%"
    return jsonify(rows("SELECT id, username, display_name, email, site_role, account_status, created_at, "
                        "last_active FROM users WHERE username LIKE ? OR email LIKE ? "
                        "ORDER BY created_at DESC, id DESC LIMIT 100", (like, like)))


@app.post("/api/mod/users/<int:uid>")
@mod_required
def mod_set_user(uid):
    me_u = current_user()
    target = one("SELECT * FROM users WHERE id = ?", (uid,))
    if not target:
        return err("User not found.", 404)
    if uid == me_u["id"]:
        return err("You can't moderate yourself.")
    if target["site_role"] == "admin" and me_u["site_role"] != "admin":
        return err("Only admins can act on admins.", 403)
    d = request.get_json(force=True)
    status, role = d.get("account_status"), d.get("site_role")
    if status:
        allowed = {"active", "suspended"} | ({"banned"} if me_u["site_role"] == "admin" else set())
        if status not in allowed:
            return err("You can't set that status." + (" Only admins can ban." if status == "banned" else ""), 403)
        q("UPDATE users SET account_status = ? WHERE id = ?", (status, uid))
        if status != "active":
            q("DELETE FROM sessions WHERE user_id = ?", (uid,))
        log("USER_STATUS_CHANGED", f"{target['username']}: {target['account_status']} -> {status}")
    if role:
        if me_u["site_role"] != "admin":
            return err("Only admins can change roles.", 403)
        if role not in ("reader", "moderator", "admin"):
            return err("Unknown role.")
        q("UPDATE users SET site_role = ? WHERE id = ?", (role, uid))
        log("USER_ROLE_CHANGED", f"{target['username']}: {target['site_role']} -> {role}")
    db().commit()
    return jsonify({"ok": True})


@app.post("/api/mod/series/<int:sid>")
@mod_required
def mod_series(sid):
    s = one("SELECT * FROM series WHERE id = ?", (sid,))
    if not s:
        return err("Series not found.", 404)
    remove = bool(request.get_json(force=True).get("remove"))
    q("UPDATE series SET status = ? WHERE id = ?", ("removed" if remove else "ongoing", sid))
    log("SERIES_REMOVED" if remove else "SERIES_RESTORED", f"series {sid}: {s['title']}")
    db().commit()
    return jsonify({"ok": True})


@app.get("/api/mod/logs")
@mod_required
def mod_logs():
    ev = request.args.get("event")
    sql = ("SELECT l.*, u.username FROM logs l LEFT JOIN users u ON u.id = l.user_id "
           + ("WHERE l.event_type = ? " if ev else "") + "ORDER BY l.id DESC LIMIT 200")
    return jsonify(rows(sql, (ev,) if ev else ()))


# ================================================================ web app
@app.get("/")
def index():
    return send_from_directory(app.static_folder, "index.html")


@app.get("/manifest.json")
def manifest():
    return send_from_directory(app.static_folder, "manifest.json")


if __name__ == "__main__":
    if not os.path.exists(DB_PATH):
        init_db().close()
    app.run(host="0.0.0.0", port=int(os.environ.get("PORT", 5000)), debug=True)
