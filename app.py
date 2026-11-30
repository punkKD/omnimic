"""Omnimics — Flask API + static web app.

Run:  python seed.py   (once, creates omnimics.db with demo data)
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

app = Flask(__name__, static_folder="static", static_url_path="/static")
app.config["MAX_CONTENT_LENGTH"] = 40 * 1024 * 1024  # 40 MB per upload request


# ---------------------------------------------------------------- database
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


def rows(cur):
    return [dict(r) for r in cur.fetchall()]


def one(cur):
    r = cur.fetchone()
    return dict(r) if r else None


def err(msg, code=400):
    return jsonify({"error": msg}), code


# ---------------------------------------------------------------- auth
def current_user():
    if "user" in g:
        return g.user
    auth = request.headers.get("Authorization", "")
    token = auth.removeprefix("Bearer ").strip()
    g.user = None
    if token:
        g.user = one(db().execute(
            "SELECT u.id, u.username, u.display_name FROM sessions s "
            "JOIN users u ON u.id = s.user_id WHERE s.token = ?", (token,)))
    return g.user


def login_required(fn):
    @wraps(fn)
    def wrapper(*a, **kw):
        if not current_user():
            return err("Please log in first.", 401)
        return fn(*a, **kw)
    return wrapper


def new_session(user_id):
    token = secrets.token_urlsafe(32)
    db().execute("INSERT INTO sessions (token, user_id) VALUES (?, ?)", (token, user_id))
    db().commit()
    return token


@app.post("/api/register")
def register():
    d = request.get_json(force=True)
    username = (d.get("username") or "").strip().lower()
    password = d.get("password") or ""
    if not username.isalnum() or not 3 <= len(username) <= 20:
        return err("Username: 3–20 letters or numbers.")
    if len(password) < 6:
        return err("Password must be at least 6 characters.")
    try:
        cur = db().execute(
            "INSERT INTO users (username, password_hash, display_name) VALUES (?, ?, ?)",
            (username, generate_password_hash(password), d.get("display_name") or username))
    except sqlite3.IntegrityError:
        return err("That username is taken.")
    return jsonify({"token": new_session(cur.lastrowid), "username": username})


@app.post("/api/login")
def login():
    d = request.get_json(force=True)
    u = one(db().execute("SELECT * FROM users WHERE username = ?",
                         ((d.get("username") or "").strip().lower(),)))
    if not u or not check_password_hash(u["password_hash"], d.get("password") or ""):
        return err("Wrong username or password.", 401)
    return jsonify({"token": new_session(u["id"]), "username": u["username"]})


@app.post("/api/logout")
@login_required
def logout():
    token = request.headers["Authorization"].removeprefix("Bearer ").strip()
    db().execute("DELETE FROM sessions WHERE token = ?", (token,))
    db().commit()
    return jsonify({"ok": True})


@app.get("/api/me")
def me():
    u = current_user()
    if not u:
        return jsonify({"user": None})
    uid = u["id"]
    return jsonify({
        "user": u,
        "my_series": rows(db().execute(
            "SELECT * FROM series WHERE creator_id = ? ORDER BY created_at DESC", (uid,))),
        "my_translations": rows(db().execute(
            "SELECT t.*, e.title AS episode_title, e.number, s.title AS series_title "
            "FROM translations t JOIN episodes e ON e.id = t.episode_id "
            "JOIN series s ON s.id = e.series_id WHERE t.translator_id = ? "
            "ORDER BY t.created_at DESC", (uid,))),
        "to_review": rows(db().execute(
            "SELECT t.*, e.title AS episode_title, e.number, s.title AS series_title, "
            "u.display_name AS translator FROM translations t "
            "JOIN episodes e ON e.id = t.episode_id JOIN series s ON s.id = e.series_id "
            "JOIN users u ON u.id = t.translator_id "
            "WHERE s.creator_id = ? AND t.status = 'submitted'", (uid,))),
        "following": rows(db().execute(
            "SELECT s.* FROM follows f JOIN series s ON s.id = f.series_id "
            "WHERE f.user_id = ?", (uid,))),
    })


# ---------------------------------------------------------------- catalogue
@app.get("/api/languages")
def languages():
    return jsonify(rows(db().execute("SELECT * FROM languages ORDER BY name")))


SERIES_LIST_SQL = """
SELECT s.*, u.display_name AS creator,
       (SELECT COUNT(*) FROM episodes e WHERE e.series_id = s.id) AS episode_count,
       (SELECT COUNT(*) FROM follows f WHERE f.series_id = s.id) AS followers,
       (SELECT GROUP_CONCAT(DISTINCT t.lang) FROM translations t
          JOIN episodes e ON e.id = t.episode_id
         WHERE e.series_id = s.id AND t.status = 'approved') AS translated_langs
FROM series s JOIN users u ON u.id = s.creator_id
"""


@app.get("/api/series")
def list_series():
    q = f"%{request.args.get('q', '').strip()}%"
    genre = request.args.get("genre")
    kind = request.args.get("kind", "original")  # original | fan | all
    where, params = ["(s.title LIKE ? OR s.synopsis LIKE ?)"], [q, q]
    if genre:
        where.append("s.genre = ?")
        params.append(genre)
    if kind == "original":
        where.append("s.parent_series_id IS NULL")
    elif kind == "fan":
        where.append("s.parent_series_id IS NOT NULL")
    sql = SERIES_LIST_SQL + " WHERE " + " AND ".join(where) + " ORDER BY followers DESC, s.created_at DESC"
    return jsonify(rows(db().execute(sql, params)))


@app.get("/api/series/<int:sid>")
def get_series(sid):
    s = one(db().execute(SERIES_LIST_SQL + " WHERE s.id = ?", (sid,)))
    if not s:
        return err("Series not found.", 404)
    s["episodes"] = rows(db().execute(
        "SELECT e.*, (SELECT COUNT(*) FROM likes l WHERE l.episode_id = e.id) AS likes, "
        "(SELECT GROUP_CONCAT(t.lang) FROM translations t WHERE t.episode_id = e.id "
        " AND t.status = 'approved') AS langs "
        "FROM episodes e WHERE e.series_id = ? ORDER BY e.number", (sid,)))
    s["fan_works"] = rows(db().execute(
        SERIES_LIST_SQL + " WHERE s.parent_series_id = ?", (sid,)))
    s["parent"] = one(db().execute(
        "SELECT id, title FROM series WHERE id = ?", (s["parent_series_id"],))) \
        if s["parent_series_id"] else None
    u = current_user()
    s["following"] = bool(u and one(db().execute(
        "SELECT 1 AS x FROM follows WHERE user_id = ? AND series_id = ?", (u["id"], sid))))
    s["is_mine"] = bool(u and u["id"] == s["creator_id"])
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
        p = one(db().execute("SELECT allow_fan_works FROM series WHERE id = ?", (parent,)))
        if not p:
            return err("Original series not found.", 404)
        if not p["allow_fan_works"]:
            return err("The creator of that series hasn't opened it to fan works.", 403)
    cur = db().execute(
        "INSERT INTO series (creator_id, title, synopsis, genre, original_lang, cover_url, "
        "parent_series_id, allow_fan_works, accept_translations) VALUES (?,?,?,?,?,?,?,?,?)",
        (current_user()["id"], title, d.get("synopsis", ""), d.get("genre", "other"),
         d.get("original_lang", "en"), d.get("cover_url"), parent,
         int(d.get("allow_fan_works", 1)), int(d.get("accept_translations", 1))))
    db().commit()
    return jsonify({"id": cur.lastrowid})


@app.post("/api/series/<int:sid>/follow")
@login_required
def toggle_follow(sid):
    uid = current_user()["id"]
    exists = one(db().execute(
        "SELECT 1 AS x FROM follows WHERE user_id = ? AND series_id = ?", (uid, sid)))
    if exists:
        db().execute("DELETE FROM follows WHERE user_id = ? AND series_id = ?", (uid, sid))
    else:
        db().execute("INSERT INTO follows (user_id, series_id) VALUES (?, ?)", (uid, sid))
    db().commit()
    return jsonify({"following": not exists})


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
    s = one(db().execute("SELECT creator_id FROM series WHERE id = ?", (sid,)))
    if not s:
        return err("Series not found.", 404)
    if s["creator_id"] != current_user()["id"]:
        return err("Only the creator can add episodes.", 403)
    files = request.files.getlist("pages")
    if not files:
        return err("Add at least one page image.")
    try:
        urls = [save_upload(f) for f in files]
    except ValueError as e:
        return err(str(e))
    nxt = db().execute("SELECT COALESCE(MAX(number), 0) + 1 FROM episodes WHERE series_id = ?",
                       (sid,)).fetchone()[0]
    title = request.form.get("title") or f"Episode {nxt}"
    cur = db().execute("INSERT INTO episodes (series_id, number, title) VALUES (?, ?, ?)",
                       (sid, nxt, title))
    eid = cur.lastrowid
    db().executemany("INSERT INTO pages (episode_id, position, image_url) VALUES (?, ?, ?)",
                     [(eid, i, u) for i, u in enumerate(urls)])
    db().commit()
    return jsonify({"id": eid, "number": nxt})


# ---------------------------------------------------------------- reading
@app.get("/api/episodes/<int:eid>")
def get_episode(eid):
    e = one(db().execute(
        "SELECT e.*, s.title AS series_title, s.original_lang, s.creator_id, "
        "s.accept_translations FROM episodes e JOIN series s ON s.id = e.series_id "
        "WHERE e.id = ?", (eid,)))
    if not e:
        return err("Episode not found.", 404)
    e["pages"] = rows(db().execute(
        "SELECT id, position, image_url FROM pages WHERE episode_id = ? ORDER BY position", (eid,)))
    e["available_langs"] = [e["original_lang"]] + [r["lang"] for r in db().execute(
        "SELECT DISTINCT lang FROM translations WHERE episode_id = ? AND status = 'approved'",
        (eid,))]
    lang = request.args.get("lang")
    e["blocks"], e["translator"] = [], None
    if lang and lang != e["original_lang"]:
        t = one(db().execute(
            "SELECT t.id, u.display_name FROM translations t JOIN users u ON u.id = t.translator_id "
            "WHERE t.episode_id = ? AND t.lang = ? AND t.status = 'approved' "
            "ORDER BY t.reviewed_at DESC LIMIT 1", (eid, lang)))
        if t:
            e["translator"] = t["display_name"]
            e["blocks"] = rows(db().execute(
                "SELECT * FROM translation_blocks WHERE translation_id = ?", (t["id"],)))
    nav = db().execute
    e["prev_id"] = (nav("SELECT id FROM episodes WHERE series_id = ? AND number < ? "
                        "ORDER BY number DESC LIMIT 1", (e["series_id"], e["number"])).fetchone() or [None])[0]
    e["next_id"] = (nav("SELECT id FROM episodes WHERE series_id = ? AND number > ? "
                        "ORDER BY number LIMIT 1", (e["series_id"], e["number"])).fetchone() or [None])[0]
    e["likes"] = nav("SELECT COUNT(*) FROM likes WHERE episode_id = ?", (eid,)).fetchone()[0]
    u = current_user()
    e["liked"] = bool(u and nav("SELECT 1 FROM likes WHERE user_id = ? AND episode_id = ?",
                                (u["id"], eid)).fetchone())
    if u:  # remember where the reader is
        nav("INSERT INTO reading_progress (user_id, series_id, episode_id) VALUES (?, ?, ?) "
            "ON CONFLICT(user_id, series_id) DO UPDATE SET episode_id = excluded.episode_id, "
            "updated_at = datetime('now')", (u["id"], e["series_id"], eid))
        db().commit()
    return jsonify(e)


@app.post("/api/episodes/<int:eid>/like")
@login_required
def toggle_like(eid):
    uid = current_user()["id"]
    if db().execute("SELECT 1 FROM likes WHERE user_id = ? AND episode_id = ?", (uid, eid)).fetchone():
        db().execute("DELETE FROM likes WHERE user_id = ? AND episode_id = ?", (uid, eid))
        liked = False
    else:
        db().execute("INSERT INTO likes (user_id, episode_id) VALUES (?, ?)", (uid, eid))
        liked = True
    db().commit()
    return jsonify({"liked": liked})


@app.get("/api/episodes/<int:eid>/comments")
def list_comments(eid):
    return jsonify(rows(db().execute(
        "SELECT c.*, u.display_name FROM comments c JOIN users u ON u.id = c.user_id "
        "WHERE c.episode_id = ? ORDER BY c.created_at DESC", (eid,))))


@app.post("/api/episodes/<int:eid>/comments")
@login_required
def add_comment(eid):
    body = (request.get_json(force=True).get("body") or "").strip()
    if not body:
        return err("Comment is empty.")
    db().execute("INSERT INTO comments (episode_id, user_id, body) VALUES (?, ?, ?)",
                 (eid, current_user()["id"], body[:2000]))
    db().commit()
    return jsonify({"ok": True})


# ---------------------------------------------------------------- translation workflow
@app.post("/api/episodes/<int:eid>/translations")
@login_required
def start_translation(eid):
    lang = request.get_json(force=True).get("lang")
    e = one(db().execute("SELECT s.original_lang, s.accept_translations FROM episodes e "
                         "JOIN series s ON s.id = e.series_id WHERE e.id = ?", (eid,)))
    if not e:
        return err("Episode not found.", 404)
    if not e["accept_translations"]:
        return err("This creator isn't accepting translations.", 403)
    if not lang or lang == e["original_lang"]:
        return err("Pick a language different from the original.")
    uid = current_user()["id"]
    existing = one(db().execute("SELECT id FROM translations WHERE episode_id = ? AND lang = ? "
                                "AND translator_id = ?", (eid, lang, uid)))
    if existing:
        return jsonify(existing)
    cur = db().execute("INSERT INTO translations (episode_id, lang, translator_id) VALUES (?, ?, ?)",
                       (eid, lang, uid))
    db().commit()
    return jsonify({"id": cur.lastrowid})


def load_translation(tid):
    return one(db().execute(
        "SELECT t.*, e.series_id, s.creator_id, s.title AS series_title, e.title AS episode_title "
        "FROM translations t JOIN episodes e ON e.id = t.episode_id "
        "JOIN series s ON s.id = e.series_id WHERE t.id = ?", (tid,)))


@app.get("/api/translations/<int:tid>")
@login_required
def get_translation(tid):
    t = load_translation(tid)
    uid = current_user()["id"]
    if not t or uid not in (t["translator_id"], t["creator_id"]):
        return err("Translation not found.", 404)
    t["pages"] = rows(db().execute(
        "SELECT id, position, image_url FROM pages WHERE episode_id = ? ORDER BY position",
        (t["episode_id"],)))
    t["blocks"] = rows(db().execute(
        "SELECT * FROM translation_blocks WHERE translation_id = ?", (tid,)))
    t["can_edit"] = uid == t["translator_id"] and t["status"] in ("draft", "rejected")
    t["can_review"] = uid == t["creator_id"] and t["status"] == "submitted"
    return jsonify(t)


@app.put("/api/translations/<int:tid>/blocks")
@login_required
def save_blocks(tid):
    t = load_translation(tid)
    if not t or t["translator_id"] != current_user()["id"]:
        return err("Not your translation.", 403)
    if t["status"] not in ("draft", "rejected"):
        return err("Already submitted — wait for the creator's review.")
    page_ids = {r[0] for r in db().execute("SELECT id FROM pages WHERE episode_id = ?",
                                           (t["episode_id"],))}
    blocks = request.get_json(force=True).get("blocks", [])
    clean = []
    for b in blocks:
        if b.get("page_id") not in page_ids or not str(b.get("text", "")).strip():
            continue
        clamp = lambda v: max(0.0, min(100.0, float(v)))
        clean.append((tid, b["page_id"], clamp(b["x"]), clamp(b["y"]), clamp(b["w"]),
                      clamp(b["h"]), str(b["text"])[:500], float(b.get("font_size", 14))))
    db().execute("DELETE FROM translation_blocks WHERE translation_id = ?", (tid,))
    db().executemany("INSERT INTO translation_blocks (translation_id, page_id, x, y, w, h, text, "
                     "font_size) VALUES (?,?,?,?,?,?,?,?)", clean)
    db().execute("UPDATE translations SET status = 'draft' WHERE id = ?", (tid,))
    db().commit()
    return jsonify({"saved": len(clean)})


@app.post("/api/translations/<int:tid>/submit")
@login_required
def submit_translation(tid):
    t = load_translation(tid)
    if not t or t["translator_id"] != current_user()["id"]:
        return err("Not your translation.", 403)
    n = db().execute("SELECT COUNT(*) FROM translation_blocks WHERE translation_id = ?",
                     (tid,)).fetchone()[0]
    if n == 0:
        return err("Add at least one text block before submitting.")
    db().execute("UPDATE translations SET status = 'submitted' WHERE id = ?", (tid,))
    db().commit()
    return jsonify({"status": "submitted"})


@app.post("/api/translations/<int:tid>/review")
@login_required
def review_translation(tid):
    t = load_translation(tid)
    if not t or t["creator_id"] != current_user()["id"]:
        return err("Only the series creator can review.", 403)
    if t["status"] != "submitted":
        return err("Nothing to review.")
    d = request.get_json(force=True)
    status = "approved" if d.get("approve") else "rejected"
    db().execute("UPDATE translations SET status = ?, review_note = ?, reviewed_at = datetime('now') "
                 "WHERE id = ?", (status, d.get("note", ""), tid))
    db().commit()
    return jsonify({"status": status})


# ---------------------------------------------------------------- web app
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
