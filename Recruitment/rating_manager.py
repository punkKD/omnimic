from Core.actor import Actor
from Core.omnimics_error import OmnimicsError
from Data.DataStorage import DataStorage
from Translation.pipeline_manager import PipelineManager


# End-of-chapter translation ratings. Hidden from the public: moderators see the totals.
# Votes from the crew are stored with is_crew = 1 and left out of every score.
class RatingManager:
    TAGS = {"confusing", "typos", "unnatural", "hard_to_read", "missing_text"}
    PRIOR_WEIGHT = 10   # Bayesian average: acts like 10 votes at the site-wide mean
    MIN_VOTES = 20      # below this, moderators see "not enough votes yet"
    DEFAULT_MEAN = 3.5  # used before anyone has voted

    def __init__(self, storage: DataStorage, pipeline: PipelineManager) -> None:
        self.__db = storage
        self.__pipeline = pipeline

    # rating again replaces the earlier rating
    def rate(self, actor: Actor, tid: int, data: dict) -> dict:
        t = self.__pipeline.load(tid)
        if not t or t["status"] != "approved" or t["is_sample"]:
            raise OmnimicsError("Only published translations can be rated.", 404)
        try:
            stars = int(data.get("stars"))
        except (TypeError, ValueError):
            stars = 0
        if not 1 <= stars <= 5:
            raise OmnimicsError("Pick 1 to 5 stars.")
        tags = ",".join(sorted(set(data.get("tags") or []) & self.TAGS))
        self.__db.execute(
            "INSERT INTO translation_ratings (translation_id, user_id, stars, tags, is_crew) VALUES (?,?,?,?,?) "
            "ON CONFLICT(translation_id, user_id) DO UPDATE SET stars = excluded.stars, tags = excluded.tags, "
            "created_at = datetime('now')", (tid, actor.id, stars, tags, int(actor.id in self.__pipeline.crew(t))))
        self.__db.commit()
        return {"ok": True}

    # Totals for the translations matched by `where` (a condition on the translations table, alias t).
    # score = (PRIOR_WEIGHT x site mean + sum of stars) / (PRIOR_WEIGHT + votes), so a handful of
    # votes can't swing it far from the site-wide average.
    def summary(self, where: str, params: tuple) -> dict:
        db = self.__db
        site_mean = db.query_scalar("SELECT AVG(stars) FROM translation_ratings WHERE is_crew = 0") or self.DEFAULT_MEAN
        r = db.query_one(f"SELECT COUNT(*) AS n, AVG(r.stars) AS raw, SUM(r.stars) AS total FROM translation_ratings r "
                         f"JOIN translations t ON t.id = r.translation_id WHERE r.is_crew = 0 AND {where}", params)
        crew_votes = db.query_scalar(f"SELECT COUNT(*) FROM translation_ratings r JOIN translations t "
                                     f"ON t.id = r.translation_id WHERE r.is_crew = 1 AND {where}", params)
        tags = {}
        for row in db.query_all(f"SELECT r.tags FROM translation_ratings r JOIN translations t "
                                f"ON t.id = r.translation_id WHERE r.is_crew = 0 AND r.tags != '' AND {where}", params):
            for tag in row["tags"].split(","):
                tags[tag] = tags.get(tag, 0) + 1
        n = r["n"] or 0
        score = (self.PRIOR_WEIGHT * site_mean + (r["total"] or 0)) / (self.PRIOR_WEIGHT + n)
        return {"votes": n, "raw_avg": round(r["raw"], 2) if r["raw"] else None, "score": round(score, 2),
                "enough_votes": n >= self.MIN_VOTES, "crew_votes": crew_votes, "tags": tags}
