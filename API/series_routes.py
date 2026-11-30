from flask import Blueprint, jsonify, request

from API.auth import body, current_actor, login_required
from API.services import services

bp = Blueprint("series", __name__, url_prefix="/api")


@bp.get("/languages")
def languages():
    return jsonify(services().series.languages())


@bp.get("/series")
def list_series():
    a = request.args
    return jsonify(services().series.list_series(a.get("q", ""), a.get("genre"), a.get("kind", "original")))


@bp.get("/series/<int:sid>")
def get_series(sid):
    return jsonify(services().series.get(current_actor(), sid))


@bp.post("/series")
@login_required
def create_series():
    return jsonify(services().series.create(current_actor(), body()))


@bp.put("/series/<int:sid>")
@login_required
def update_series(sid):
    return jsonify(services().series.update(current_actor(), sid, body()))


@bp.post("/series/<int:sid>/credits")
@login_required
def add_credit(sid):
    return jsonify(services().series.add_credit(current_actor(), sid, body()))


@bp.delete("/series/<int:sid>/credits")
@login_required
def remove_credit(sid):
    return jsonify(services().series.remove_credit(current_actor(), sid, body()))


@bp.post("/series/<int:sid>/follow")
@login_required
def toggle_follow(sid):
    return jsonify(services().series.toggle_follow(current_actor(), sid))


# single image upload (covers)
@bp.post("/upload")
@login_required
def upload_image():
    return jsonify(services().series.upload_image(request.files.get("file")))


@bp.post("/series/<int:sid>/episodes")
@login_required
def create_episode(sid):
    return jsonify(services().series.create_episode(current_actor(), sid, request.form.get("title"),
                                                    request.files.getlist("pages")))
