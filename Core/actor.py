from dataclasses import dataclass


# The logged-in person making a request. Managers receive an Actor (or None for a guest)
# instead of reading Flask's request, so they can be tested without a web server.
@dataclass(frozen=True)
class Actor:
    id: int
    username: str
    display_name: str
    site_role: str
    preferred_lang: str | None = None
    ip: str | None = None
    token: str | None = None

    @property
    def is_mod(self) -> bool:
        return self.site_role in ("moderator", "admin")

    @property
    def is_admin(self) -> bool:
        return self.site_role == "admin"


def actor_id(actor: Actor | None) -> int | None:
    return actor.id if actor else None


def is_mod(actor: Actor | None) -> bool:
    return bool(actor and actor.is_mod)
