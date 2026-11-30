from flask import Blueprint, current_app, send_from_directory

# The web app itself: the single page, its manifest, and uploaded images.
bp = Blueprint("web", __name__)


@bp.get("/")
def index():
    return send_from_directory(current_app.static_folder, "index.html")


@bp.get("/manifest.json")
def manifest():
    return send_from_directory(current_app.static_folder, "manifest.json")


# Uploads can live outside the code folder (e.g. a Docker volume) but keep their /static/uploads URLs.
@bp.get("/static/uploads/<path:name>")
def uploaded_file(name):
    return send_from_directory(current_app.config["UPLOAD_DIR"], name)
