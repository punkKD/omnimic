from flask import Blueprint, jsonify, request

from API.auth import body, current_actor, login_required, mod_required
from API.services import services

bp = Blueprint("quality", __name__, url_prefix="/api")


# runs every automatic check; the browser sends overflow measurements with it
@bp.post("/translations/<int:tid>/checks")
@login_required
def run_checks(tid):
    data = request.get_json(silent=True) or {}
    return jsonify(services().quality.run(current_actor(), tid, data.get("measurements")))


@bp.get("/translations/<int:tid>/checks")
@login_required
def check_report(tid):
    return jsonify(services().quality.report(current_actor(), tid))


@bp.post("/checks/<int:fid>/verdict")
@login_required
def verdict(fid):
    data = body()
    return jsonify(services().quality.verdict(current_actor(), fid, data.get("verdict"), data.get("note")))


@bp.get("/series/<int:sid>/glossary")
def glossary(sid):
    return jsonify(services().quality.glossary(sid, request.args.get("lang", "")))


@bp.post("/series/<int:sid>/glossary")
@login_required
def add_term(sid):
    return jsonify(services().quality.add_term(current_actor(), sid, body()))


@bp.delete("/glossary/<int:term_id>")
@login_required
def delete_term(term_id):
    return jsonify(services().quality.delete_term(current_actor(), term_id))


@bp.get("/mod/checks")
@mod_required
def check_trust():
    return jsonify(list(services().quality.trust_table().values()))
