from Core.actor import Actor, is_mod

# A series row plus what list screens show: creator, counts and published translation languages.
SERIES_LIST_SQL = """
SELECT s.*, u.display_name AS creator, u.username AS creator_username,
       (SELECT COUNT(*) FROM episodes e WHERE e.series_id = s.id) AS episode_count,
       (SELECT COUNT(*) FROM follows f WHERE f.series_id = s.id) AS followers,
       (SELECT GROUP_CONCAT(DISTINCT t.lang) FROM translations t
          JOIN episodes e ON e.id = t.episode_id
         WHERE e.series_id = s.id AND t.status = 'approved') AS translated_langs
FROM series s JOIN users u ON u.id = s.creator_id
"""


# A removed series is hidden from everyone except its creator and moderators.
def can_see_series(series: dict, actor: Actor | None) -> bool:
    return series["status"] != "removed" or bool(actor and (actor.id == series["creator_id"] or is_mod(actor)))
