from Comics.series_queries import SERIES_LIST_SQL, can_see_series
from Comics.upload_storage import UploadStorage
from Core.actor import Actor, is_mod
from Core.omnimics_error import OmnimicsError
from Data.DataStorage import DataStorage
from Moderation.activity_log import ActivityLog


# Series, their credits, follows and episode uploads.
class SeriesManager:
    CREATOR_STATUSES = {"ongoing", "completed", "hiatus", "dropped"}  # 'removed' is moderators only
    CREDIT_ROLES = {"author", "artist", "publisher"}

    def __init__(self, storage: DataStorage, log: ActivityLog, uploads: UploadStorage) -> None:
        self.__db = storage
        self.__log = log
        self.__uploads = uploads

    def languages(self) -> list[dict]:
        return self.__db.query_all("SELECT * FROM languages ORDER BY name")

    # kind: original | fan | all
    def list_series(self, query: str = "", genre: str | None = None, kind: str = "original") -> list[dict]:
        like = f"%{query.strip()}%"
        where, params = ["(s.title LIKE ? OR s.synopsis LIKE ?)", "s.status != 'removed'"], [like, like]
        if genre:
            where.append("s.genre = ?")
            params.append(genre)
        if kind == "original":
            where.append("s.parent_series_id IS NULL")
        elif kind == "fan":
            where.append("s.parent_series_id IS NOT NULL")
        sql = SERIES_LIST_SQL + " WHERE " + " AND ".join(where) + " ORDER BY followers DESC, s.created_at DESC, s.id DESC"
        return self.__db.query_all(sql, tuple(params))

    def get(self, actor: Actor | None, sid: int) -> dict:
        s = self.__db.query_one(SERIES_LIST_SQL + " WHERE s.id = ?", (sid,))
        if not s or not can_see_series(s, actor):
            raise OmnimicsError("Series not found.", 404)
        q = self.__db.query_all
        s["credits"] = q("SELECT c.role, u.id AS user_id, u.username, u.display_name FROM series_credits c "
                         "JOIN users u ON u.id = c.user_id WHERE c.series_id = ? "
                         "ORDER BY CASE c.role WHEN 'author' THEN 0 WHEN 'artist' THEN 1 ELSE 2 END", (sid,))
        s["episodes"] = q(
            "SELECT e.*, (SELECT COUNT(*) FROM likes l WHERE l.episode_id = e.id) AS likes, "
            "(SELECT GROUP_CONCAT(t.lang) FROM translations t WHERE t.episode_id = e.id "
            " AND t.status = 'approved') AS langs FROM episodes e WHERE e.series_id = ? ORDER BY e.number", (sid,))
        s["fan_works"] = q(SERIES_LIST_SQL + " WHERE s.parent_series_id = ? AND s.status != 'removed'", (sid,))
        s["parent"] = self.__db.query_one("SELECT id, title FROM series WHERE id = ?", (s["parent_series_id"],)) \
            if s["parent_series_id"] else None
        s["following"] = bool(actor and self.__db.query_scalar(
            "SELECT 1 FROM follows WHERE user_id = ? AND series_id = ?", (actor.id, sid)))
        s["is_mine"] = bool(actor and actor.id == s["creator_id"])
        s["can_moderate"] = is_mod(actor)
        return s

    # a series with parent_series_id is a fan work; the creator is credited as author
    def create(self, actor: Actor, data: dict) -> dict:
        title = (data.get("title") or "").strip()
        if not title:
            raise OmnimicsError("Give your series a title.")
        parent = data.get("parent_series_id")
        if parent:
            p = self.__db.query_one("SELECT allow_fan_works, status FROM series WHERE id = ?", (parent,))
            if not p or p["status"] == "removed":
                raise OmnimicsError("Original series not found.", 404)
            if not p["allow_fan_works"]:
                raise OmnimicsError("The creator of that series hasn't opened it to fan works.", 403)
        sid = self.__db.execute(
            "INSERT INTO series (creator_id, title, synopsis, genre, original_lang, cover_url, "
            "parent_series_id, allow_fan_works, accept_translations) VALUES (?,?,?,?,?,?,?,?,?)",
            (actor.id, title, data.get("synopsis", ""), data.get("genre", "other"), data.get("original_lang", "en"),
             data.get("cover_url"), parent, int(data.get("allow_fan_works", 1)),
             int(data.get("accept_translations", 1))))
        self.__db.execute("INSERT INTO series_credits (series_id, user_id, role) VALUES (?, ?, 'author')",
                          (sid, actor.id))
        self.__log.record("SERIES_CREATED", title, actor=actor)
        self.__db.commit()
        return {"id": sid}

    def update(self, actor: Actor, sid: int, data: dict) -> dict:
        s = self.__db.query_one("SELECT * FROM series WHERE id = ?", (sid,))
        if not s or s["creator_id"] != actor.id:
            raise OmnimicsError("Only the creator can edit this series.", 403)
        status = data.get("status", s["status"])
        if status != s["status"] and (status not in self.CREATOR_STATUSES or s["status"] == "removed"):
            raise OmnimicsError("You can't set that status.", 403)
        self.__db.execute(
            "UPDATE series SET title = ?, synopsis = ?, genre = ?, status = ?, allow_fan_works = ?, "
            "accept_translations = ? WHERE id = ?",
            ((data.get("title") or s["title"]).strip(), data.get("synopsis", s["synopsis"]),
             data.get("genre", s["genre"]), status, int(data.get("allow_fan_works", s["allow_fan_works"])),
             int(data.get("accept_translations", s["accept_translations"])), sid))
        self.__log.record("SERIES_UPDATED", f"series {sid} status={status}", actor=actor)
        self.__db.commit()
        return {"ok": True}

    def __require_creator(self, actor: Actor, sid: int) -> None:
        if self.__db.query_scalar("SELECT creator_id FROM series WHERE id = ?", (sid,)) != actor.id:
            raise OmnimicsError("Only the creator can edit credits.", 403)

    def add_credit(self, actor: Actor, sid: int, data: dict) -> dict:
        self.__require_creator(actor, sid)
        if data.get("role") not in self.CREDIT_ROLES:
            raise OmnimicsError("Role must be author, artist or publisher.")
        uid = self.__db.query_scalar("SELECT id FROM users WHERE username = ?",
                                     ((data.get("username") or "").strip().lower(),))
        if not uid:
            raise OmnimicsError("No user with that username.", 404)
        self.__db.execute("INSERT OR IGNORE INTO series_credits (series_id, user_id, role) VALUES (?,?,?)",
                          (sid, uid, data["role"]))
        self.__db.commit()
        return {"ok": True}

    def remove_credit(self, actor: Actor, sid: int, data: dict) -> dict:
        self.__require_creator(actor, sid)
        self.__db.execute("DELETE FROM series_credits WHERE series_id = ? AND user_id = ? AND role = ?",
                          (sid, data.get("user_id"), data.get("role")))
        self.__db.commit()
        return {"ok": True}

    def toggle_follow(self, actor: Actor, sid: int) -> dict:
        if self.__db.query_scalar("SELECT 1 FROM follows WHERE user_id = ? AND series_id = ?", (actor.id, sid)):
            self.__db.execute("DELETE FROM follows WHERE user_id = ? AND series_id = ?", (actor.id, sid))
            following = False
        else:
            self.__db.execute("INSERT INTO follows (user_id, series_id) VALUES (?, ?)", (actor.id, sid))
            following = True
        self.__db.commit()
        return {"following": following}

    def upload_image(self, file) -> dict:
        return {"url": self.__uploads.save(file)}

    # files: page images in reading order
    def create_episode(self, actor: Actor, sid: int, title: str | None, files: list) -> dict:
        s = self.__db.query_one("SELECT creator_id, status FROM series WHERE id = ?", (sid,))
        if not s:
            raise OmnimicsError("Series not found.", 404)
        if s["creator_id"] != actor.id:
            raise OmnimicsError("Only the creator can add episodes.", 403)
        if s["status"] == "removed":
            raise OmnimicsError("This series was removed by a moderator.", 403)
        if not files:
            raise OmnimicsError("Add at least one page image.")
        urls = [self.__uploads.save(f) for f in files]
        nxt = self.__db.query_scalar("SELECT COALESCE(MAX(number), 0) + 1 FROM episodes WHERE series_id = ?", (sid,))
        eid = self.__db.execute("INSERT INTO episodes (series_id, number, title) VALUES (?, ?, ?)",
                                (sid, nxt, title or f"Episode {nxt}"))
        self.__db.execute_many("INSERT INTO pages (episode_id, position, image_url) VALUES (?, ?, ?)",
                               [(eid, i, u) for i, u in enumerate(urls)])
        self.__log.record("EPISODE_CREATED", f"series {sid} #{nxt}", actor=actor)
        self.__db.commit()
        return {"id": eid, "number": nxt}
