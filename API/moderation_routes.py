from flask import Blueprint, jsonify, request

from API.auth import body, current_actor, mod_required
from API.services import services

bp = Blueprint("moderation", __name__, url_prefix="/api/mod")


@bp.get("/users")
@mod_required
def find_users():
    return jsonify(services().moderation.find_users(request.args.get("q", "")))


@bp.post("/users/<int:uid>")
@mod_required
def set_user(uid):
    return jsonify(services().moderation.set_user(current_actor(), uid, body()))


@bp.post("/series/<int:sid>")
@mod_required
def set_series_removed(sid):
    return jsonify(services().moderation.set_series_removed(current_actor(), sid, bool(body().get("remove"))))


@bp.get("/logs")
@mod_required
def logs():
    return jsonify(services().moderation.recent_activity(request.args.get("event")))


@bp.get("/claims")
@mod_required
def claims():
    return jsonify(services().moderation.claims_overview())


@bp.post("/reports/<int:rid>/resolve")
@mod_required
def resolve_report(rid):
    return jsonify(services().moderation.resolve_report(rid))
