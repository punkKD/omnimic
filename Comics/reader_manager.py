from Comics.series_queries import can_see_series
from Core.actor import Actor, is_mod
from Core.omnimics_error import OmnimicsError
from Data.DataStorage import DataStorage
from Moderation.activity_log import ActivityLog


# What a reader sees and does on an episode: pages in their language, likes and comments.
class ReaderManager:
    def __init__(self, storage: DataStorage, log: ActivityLog) -> None:
        self.__db = storage
        self.__log = log

    # lang: what the reader picked. With none, their preferred language is used when available.
    # Only approved, non-sample translations are ever shown.
    def episode(self, actor: Actor | None, eid: int, lang: str | None) -> dict:
        db = self.__db
        e = db.query_one("SELECT e.*, s.title AS series_title, s.original_lang, s.creator_id, "
                         "s.status AS series_status, s.accept_translations FROM episodes e "
                         "JOIN series s ON s.id = e.series_id WHERE e.id = ?", (eid,))
        if not e or not can_see_series({"status": e["series_status"], "creator_id": e["creator_id"]}, actor):
            raise OmnimicsError("Episode not found.", 404)
        e["pages"] = db.query_all("SELECT id, position, image_url FROM pages WHERE episode_id = ? ORDER BY position",
                                  (eid,))
        e["available_langs"] = [e["original_lang"]] + [r["lang"] for r in db.query_all(
            "SELECT DISTINCT lang FROM translations WHERE episode_id = ? AND status = 'approved' AND is_sample = 0",
            (eid,))]
        if not lang and actor and actor.preferred_lang in e["available_langs"]:
            lang = actor.preferred_lang
        e["lang"] = lang if lang in e["available_langs"] else e["original_lang"]
        e["blocks"], e["translator"], e["team"], e["translation_id"], e["my_rating"] = [], None, None, None, None
        if e["lang"] != e["original_lang"]:
            self.__attach_translation(actor, e, eid)
        e["prev_id"] = db.query_scalar("SELECT id FROM episodes WHERE series_id = ? AND number < ? "
                                       "ORDER BY number DESC LIMIT 1", (e["series_id"], e["number"]))
        e["next_id"] = db.query_scalar("SELECT id FROM episodes WHERE series_id = ? AND number > ? "
                                       "ORDER BY number LIMIT 1", (e["series_id"], e["number"]))
        e["likes"] = db.query_scalar("SELECT COUNT(*) FROM likes WHERE episode_id = ?", (eid,))
        e["liked"] = bool(actor and db.query_scalar("SELECT 1 FROM likes WHERE user_id = ? AND episode_id = ?",
                                                    (actor.id, eid)))
        e["my_teams"] = db.query_all("SELECT t.id, t.name FROM team_members m JOIN teams t ON t.id = m.team_id "
                                     "WHERE m.user_id = ?", (actor.id,)) if actor else []
        if actor:  # remember where the reader is
            db.execute("INSERT INTO reading_progress (user_id, series_id, episode_id) VALUES (?, ?, ?) "
                       "ON CONFLICT(user_id, series_id) DO UPDATE SET episode_id = excluded.episode_id, "
                       "updated_at = datetime('now')", (actor.id, e["series_id"], eid))
            db.commit()
        return e

    # adds the newest approved translation's text boxes and any cleaned pages
    def __attach_translation(self, actor: Actor | None, e: dict, eid: int) -> None:
        db = self.__db
        t = db.query_one("SELECT t.id, u.display_name, tm.name AS team FROM translations t "
                         "JOIN users u ON u.id = t.translator_id LEFT JOIN teams tm ON tm.id = t.team_id "
                         "WHERE t.episode_id = ? AND t.lang = ? AND t.status = 'approved' AND t.is_sample = 0 "
                         "ORDER BY t.reviewed_at DESC LIMIT 1", (eid, e["lang"]))
        if not t:
            return
        e["translation_id"] = t["id"]
        e["my_rating"] = db.query_one("SELECT stars, tags FROM translation_ratings WHERE translation_id = ? "
                                      "AND user_id = ?", (t["id"], actor.id)) if actor else None
        e["translator"], e["team"] = t["display_name"], t["team"]
        e["blocks"] = db.query_all("SELECT * FROM translation_blocks WHERE translation_id = ?", (t["id"],))
        cleaned = {r["page_id"]: r["image_url"] for r in db.query_all(
            "SELECT page_id, image_url FROM translation_pages WHERE translation_id = ?", (t["id"],))}
        for p in e["pages"]:
            p["image_url"] = cleaned.get(p["id"], p["image_url"])

    def toggle_like(self, actor: Actor, eid: int) -> dict:
        if self.__db.query_scalar("SELECT 1 FROM likes WHERE user_id = ? AND episode_id = ?", (actor.id, eid)):
            self.__db.execute("DELETE FROM likes WHERE user_id = ? AND episode_id = ?", (actor.id, eid))
            liked = False
        else:
            self.__db.execute("INSERT INTO likes (user_id, episode_id) VALUES (?, ?)", (actor.id, eid))
            liked = True
        self.__db.commit()
        return {"liked": liked}

    def comments(self, actor: Actor | None, eid: int) -> list[dict]:
        cs = self.__db.query_all(
            "SELECT c.*, u.display_name, u.username FROM comments c JOIN users u ON u.id = c.user_id "
            "WHERE c.episode_id = ? AND u.account_status = 'active' ORDER BY c.created_at DESC, c.id DESC", (eid,))
        for c in cs:
            c["can_delete"] = bool(actor and (actor.id == c["user_id"] or is_mod(actor)))
        return cs

    def add_comment(self, actor: Actor, eid: int, body: str) -> dict:
        body = (body or "").strip()
        if not body:
            raise OmnimicsError("Comment is empty.")
        self.__db.execute("INSERT INTO comments (episode_id, user_id, body) VALUES (?, ?, ?)",
                          (eid, actor.id, body[:2000]))
        self.__log.record("COMMENT_CREATED", f"episode {eid}", actor=actor)
        self.__db.commit()
        return {"ok": True}

    # authors can delete their own comments; moderators can delete any
    def delete_comment(self, actor: Actor, cid: int) -> dict:
        c = self.__db.query_one("SELECT * FROM comments WHERE id = ?", (cid,))
        if not c:
            raise OmnimicsError("Comment not found.", 404)
        if c["user_id"] != actor.id and not is_mod(actor):
            raise OmnimicsError("You can only delete your own comments.", 403)
        self.__db.execute("DELETE FROM comments WHERE id = ?", (cid,))
        self.__log.record("COMMENT_DELETED", f"comment {cid} by user {c['user_id']}: {c['body'][:80]}", actor=actor)
        self.__db.commit()
        return {"ok": True}
