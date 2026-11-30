from flask import Blueprint, jsonify, request

from API.auth import body, current_actor, login_required
from API.services import services

bp = Blueprint("accounts", __name__, url_prefix="/api")


@bp.post("/register")
def register():
    return jsonify(services().accounts.register(body(), request.remote_addr))


@bp.post("/login")
def login():
    return jsonify(services().accounts.login(body(), request.remote_addr))


@bp.post("/logout")
@login_required
def logout():
    return jsonify(services().accounts.logout(current_actor()))


@bp.get("/me")
def me():
    return jsonify(services().accounts.dashboard(current_actor()))


@bp.put("/me")
@login_required
def update_me():
    return jsonify(services().accounts.update_settings(current_actor(), body()))


@bp.post("/me/password")
@login_required
def change_password():
    return jsonify(services().accounts.change_password(current_actor(), body()))


@bp.post("/me/deactivate")
@login_required
def deactivate():
    return jsonify(services().accounts.deactivate(current_actor()))


@bp.get("/users/<username>")
def user_profile(username):
    return jsonify(services().accounts.public_profile(current_actor(), username))
