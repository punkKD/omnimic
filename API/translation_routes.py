from flask import Blueprint, jsonify, request

from API.auth import body, current_actor, login_required
from API.services import services

bp = Blueprint("translation", __name__, url_prefix="/api")


@bp.post("/episodes/<int:eid>/translations")
@login_required
def start_translation(eid):
    return jsonify(services().pipeline.start(current_actor(), eid, body().get("lang")))


@bp.get("/translations/<int:tid>")
@login_required
def get_translation(tid):
    return jsonify(services().pipeline.get(current_actor(), tid))


@bp.put("/translations/<int:tid>/tasks/<stage>")
@login_required
def assign_stage(tid, stage):
    return jsonify(services().pipeline.assign(current_actor(), tid, stage, body().get("user_id")))


@bp.put("/translations/<int:tid>/blocks")
@login_required
def save_blocks(tid):
    return jsonify(services().pipeline.save_blocks(current_actor(), tid, body().get("blocks", [])))


@bp.post("/translations/<int:tid>/pages/<int:pid>")
@login_required
def upload_cleaned(tid, pid):
    return jsonify(services().pipeline.upload_cleaned_page(current_actor(), tid, pid, request.files.get("file")))


@bp.post("/translations/<int:tid>/advance")
@login_required
def advance(tid):
    data = request.get_json(silent=True)
    return jsonify(services().pipeline.advance(current_actor(), tid, bool(data and data.get("skip"))))


@bp.post("/translations/<int:tid>/send-back")
@login_required
def send_back(tid):
    return jsonify(services().pipeline.send_back(current_actor(), tid, body().get("stage")))


@bp.post("/translations/<int:tid>/review")
@login_required
def review(tid):
    data = body()
    return jsonify(services().pipeline.review(current_actor(), tid, bool(data.get("approve")), data.get("note", "")))


@bp.post("/translations/<int:tid>/rate")
@login_required
def rate(tid):
    return jsonify(services().ratings.rate(current_actor(), tid, body()))
