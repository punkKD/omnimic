from Core.actor import Actor
from Core.omnimics_error import OmnimicsError
from Data.DataStorage import DataStorage
from Data.storage_errors import ConstraintError
from Moderation.activity_log import ActivityLog


# Translation teams (groups that clean, translate, typeset, proofread and QC together).
class TeamManager:
    def __init__(self, storage: DataStorage, log: ActivityLog) -> None:
        self.__db = storage
        self.__log = log

    # 'owner', 'member', or None if the user isn't in the team
    def role_of(self, team_id: int | None, user_id: int) -> str | None:
        return self.__db.query_scalar("SELECT role FROM team_members WHERE team_id = ? AND user_id = ?",
                                      (team_id, user_id))

    def list_teams(self) -> list[dict]:
        return self.__db.query_all(
            "SELECT t.*, (SELECT COUNT(*) FROM team_members m WHERE m.team_id = t.id) AS members, "
            "(SELECT COUNT(*) FROM translations x WHERE x.team_id = t.id AND x.status = 'approved') "
            "AS approved FROM teams t WHERE t.status = 'active' ORDER BY approved DESC, t.name")

    def create(self, actor: Actor, data: dict) -> dict:
        name = (data.get("name") or "").strip()
        if not 2 <= len(name) <= 40:
            raise OmnimicsError("Team name: 2–40 characters.")
        try:
            tid = self.__db.execute("INSERT INTO teams (name, description, website, owner_id) VALUES (?,?,?,?)",
                                    (name, data.get("description", "")[:300], data.get("website") or None, actor.id))
        except ConstraintError:
            raise OmnimicsError("A team with that name exists.")
        self.__db.execute("INSERT INTO team_members (team_id, user_id, role) VALUES (?, ?, 'owner')", (tid, actor.id))
        self.__log.record("TEAM_CREATED", name, actor=actor, team_id=tid)
        self.__db.commit()
        return {"id": tid}

    def get(self, actor: Actor | None, tid: int) -> dict:
        t = self.__db.query_one("SELECT * FROM teams WHERE id = ?", (tid,))
        if not t:
            raise OmnimicsError("Team not found.", 404)
        t["members"] = self.__db.query_all(
            "SELECT u.id, u.username, u.display_name, m.role FROM team_members m "
            "JOIN users u ON u.id = m.user_id WHERE m.team_id = ? ORDER BY m.role DESC, u.display_name", (tid,))
        t["translations"] = self.__db.query_all(
            "SELECT x.id, x.lang, x.stage, x.status, e.number, e.id AS episode_id, s.title AS series_title "
            "FROM translations x JOIN episodes e ON e.id = x.episode_id JOIN series s ON s.id = e.series_id "
            "WHERE x.team_id = ? ORDER BY x.created_at DESC, x.id DESC", (tid,))
        t["my_role"] = self.role_of(tid, actor.id) if actor else None
        return t

    def add_member(self, actor: Actor, tid: int, username: str) -> dict:
        if self.role_of(tid, actor.id) != "owner":
            raise OmnimicsError("Only the team owner can add members.", 403)
        username = (username or "").strip().lower()
        uid = self.__db.query_scalar("SELECT id FROM users WHERE username = ? AND account_status = 'active'",
                                     (username,))
        if not uid:
            raise OmnimicsError("No active user with that username.", 404)
        try:
            self.__db.execute("INSERT INTO team_members (team_id, user_id) VALUES (?, ?)", (tid, uid))
        except ConstraintError:
            raise OmnimicsError("Already in the team.")
        self.__log.record("TEAM_MEMBER_ADDED", username, actor=actor, team_id=tid)
        self.__db.commit()
        return {"ok": True}

    # owners can remove anyone but themselves; members can remove themselves (leave)
    def remove_member(self, actor: Actor, tid: int, uid: int) -> dict:
        if self.role_of(tid, uid) == "owner":
            raise OmnimicsError("The owner can't be removed.")
        if actor.id != uid and self.role_of(tid, actor.id) != "owner":
            raise OmnimicsError("Only the owner can remove other members.", 403)
        self.__db.execute("DELETE FROM team_members WHERE team_id = ? AND user_id = ?", (tid, uid))
        # unassign them from this team's unfinished stages
        self.__db.execute("UPDATE translation_tasks SET assignee_id = NULL WHERE assignee_id = ? AND done_at IS NULL "
                          "AND translation_id IN (SELECT id FROM translations WHERE team_id = ?)", (uid, tid))
        self.__log.record("TEAM_MEMBER_REMOVED", str(uid), actor=actor, team_id=tid)
        self.__db.commit()
        return {"ok": True}
