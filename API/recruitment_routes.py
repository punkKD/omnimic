from flask import Blueprint, jsonify

from API.auth import body, current_actor, login_required
from API.services import services

bp = Blueprint("recruitment", __name__, url_prefix="/api")


@bp.get("/series/<int:sid>/translations")
def series_translations(sid):
    return jsonify(services().claims.series_translations(current_actor(), sid))


@bp.post("/series/<int:sid>/calls")
@login_required
def open_call(sid):
    return jsonify(services().bidding.open_call(current_actor(), sid, body()))


@bp.get("/calls")
def list_calls():
    return jsonify(services().bidding.list_open_calls())


@bp.get("/calls/<int:cid>")
def get_call(cid):
    return jsonify(services().bidding.get_call(current_actor(), cid))


@bp.post("/calls/<int:cid>/cancel")
@login_required
def cancel_call(cid):
    return jsonify(services().bidding.cancel_call(current_actor(), cid))


@bp.post("/calls/<int:cid>/samples")
@login_required
def start_sample(cid):
    return jsonify(services().bidding.start_sample(current_actor(), cid, body()))


@bp.post("/calls/<int:cid>/bids")
@login_required
def submit_bid(cid):
    return jsonify(services().bidding.submit_bid(current_actor(), cid, body()))


@bp.post("/bids/<int:bid>/withdraw")
@login_required
def withdraw_bid(bid):
    return jsonify(services().bidding.withdraw_bid(current_actor(), bid))


@bp.post("/calls/<int:cid>/award")
@login_required
def award(cid):
    return jsonify(services().bidding.award(current_actor(), cid, body().get("bid_ids")))


@bp.post("/claims/<int:clid>/status")
@login_required
def set_claim_status(clid):
    data = body()
    return jsonify(services().claims.set_status(current_actor(), clid, data.get("status"), data.get("note")))


@bp.post("/claims/<int:clid>/reports")
@login_required
def report_claim(clid):
    return jsonify(services().claims.report(current_actor(), clid, body().get("body")))


@bp.post("/claims/<int:clid>/schedule")
@login_required
def set_schedule(clid):
    return jsonify(services().claims.set_schedule(current_actor(), clid, body().get("every_days")))


# blind comparisons: the next pair for this reader, and their answer
@bp.get("/calls/<int:cid>/compare")
def next_comparison(cid):
    return jsonify(services().comparisons.next_prompt(current_actor(), cid))


@bp.post("/compare/<int:pid>")
@login_required
def answer_comparison(pid):
    return jsonify(services().comparisons.answer(current_actor(), pid, body().get("choice")))
