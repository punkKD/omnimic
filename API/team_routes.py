from flask import Blueprint, jsonify

from API.auth import body, current_actor, login_required
from API.services import services

bp = Blueprint("teams", __name__, url_prefix="/api/teams")


@bp.get("")
def list_teams():
    return jsonify(services().teams.list_teams())


@bp.post("")
@login_required
def create_team():
    return jsonify(services().teams.create(current_actor(), body()))


@bp.get("/<int:tid>")
def get_team(tid):
    return jsonify(services().teams.get(current_actor(), tid))


@bp.post("/<int:tid>/members")
@login_required
def add_member(tid):
    return jsonify(services().teams.add_member(current_actor(), tid, body().get("username")))


@bp.delete("/<int:tid>/members/<int:uid>")
@login_required
def remove_member(tid, uid):
    return jsonify(services().teams.remove_member(current_actor(), tid, uid))
