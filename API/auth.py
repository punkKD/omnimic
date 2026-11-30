from functools import wraps

from flask import g, request

from API.services import services
from Core.actor import Actor
from Core.omnimics_error import OmnimicsError


# The logged-in person for this request (from the "Authorization: Bearer <token>" header), or None.
def current_actor() -> Actor | None:
    if "actor" not in g:
        token = request.headers.get("Authorization", "").removeprefix("Bearer ").strip()
        g.actor = services().accounts.actor_from_token(token, request.remote_addr) if token else None
    return g.actor


def login_required(fn):
    @wraps(fn)
    def wrapper(*args, **kwargs):
        if not current_actor():
            raise OmnimicsError("Please log in first.", 401)
        return fn(*args, **kwargs)
    return wrapper


def mod_required(fn):
    @wraps(fn)
    def wrapper(*args, **kwargs):
        actor = current_actor()
        if not actor:
            raise OmnimicsError("Please log in first.", 401)
        if not actor.is_mod:
            raise OmnimicsError("Moderators only.", 403)
        return fn(*args, **kwargs)
    return wrapper


# the JSON body of the request (an empty dict if there isn't one)
def body() -> dict:
    return request.get_json(force=True)
