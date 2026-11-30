from Core.actor import Actor
from Data.DataStorage import DataStorage


# Records notable actions in the logs table, for moderators and later for analytics.
# Every event name must be listed in EVENTS so typos can't create new event types.
class ActivityLog:
    EVENTS = {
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

    def __init__(self, storage: DataStorage) -> None:
        self.__storage = storage

    # actor fills in user_id and ip when they aren't given (e.g. a guest logging in passes them)
    def record(self, event: str, details: str = "", actor: Actor | None = None,
               user_id: int | None = None, team_id: int | None = None, ip: str | None = None) -> None:
        if event not in self.EVENTS:
            raise ValueError(f"Unknown log event: {event}")
        if user_id is None and actor:
            user_id = actor.id
        if ip is None and actor:
            ip = actor.ip
        self.__storage.execute(
            "INSERT INTO logs (user_id, team_id, event_type, details, ip_address) VALUES (?,?,?,?,?)",
            (user_id, team_id, event, details, ip))
