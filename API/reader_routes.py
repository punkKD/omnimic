from flask import Blueprint, jsonify, request

from API.auth import body, current_actor, login_required
from API.services import services

bp = Blueprint("reader", __name__, url_prefix="/api")


@bp.get("/episodes/<int:eid>")
def get_episode(eid):
    return jsonify(services().reader.episode(current_actor(), eid, request.args.get("lang")))


@bp.post("/episodes/<int:eid>/like")
@login_required
def toggle_like(eid):
    return jsonify(services().reader.toggle_like(current_actor(), eid))


@bp.get("/episodes/<int:eid>/comments")
def list_comments(eid):
    return jsonify(services().reader.comments(current_actor(), eid))


@bp.post("/episodes/<int:eid>/comments")
@login_required
def add_comment(eid):
    return jsonify(services().reader.add_comment(current_actor(), eid, body().get("body")))


@bp.delete("/comments/<int:cid>")
@login_required
def delete_comment(cid):
    return jsonify(services().reader.delete_comment(current_actor(), cid))
