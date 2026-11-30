"""Omnimics: a phone-friendly comics reader built around community translation.

    python main.py            start the app on http://localhost:5000
    python main.py --seed     reset the database with the demo comics and logins, then exit
"""
import argparse
import os

from flask import Flask, jsonify

from Accounts.account_manager import AccountManager
from API import (account_routes, moderation_routes, quality_routes, reader_routes, recruitment_routes,
                 series_routes, team_routes, translation_routes, web_routes)
from API.services import Services
from Comics.reader_manager import ReaderManager
from Comics.series_manager import SeriesManager
from Comics.upload_storage import UploadStorage
from Core.omnimics_error import OmnimicsError
from Core.settings import Settings
from Data.DBStorage import DBStorage
from Moderation.activity_log import ActivityLog
from Moderation.moderation_manager import ModerationManager
from Quality.quality_manager import QualityManager
from Recruitment.bidding_manager import BiddingManager
from Recruitment.claim_manager import ClaimManager
from Recruitment.comparison_manager import ComparisonManager
from Recruitment.rating_manager import RatingManager
from Teams.team_manager import TeamManager
from Translation.pipeline_manager import PipelineManager

BLUEPRINTS = [account_routes, team_routes, series_routes, reader_routes, translation_routes,
              recruitment_routes, quality_routes, moderation_routes, web_routes]


# creates every manager once and wires them together
def build_services(settings: Settings) -> Services:
    storage = DBStorage(settings.db_path, settings.schema_path)
    log = ActivityLog(storage)
    uploads = UploadStorage(settings.upload_dir)
    teams = TeamManager(storage, log)
    claims = ClaimManager(storage, log)
    pipeline = PipelineManager(storage, log, uploads, claims, teams)
    ratings = RatingManager(storage, pipeline)
    comparisons = ComparisonManager(storage, teams)
    return Services(
        storage=storage,
        accounts=AccountManager(storage, log),
        teams=teams,
        series=SeriesManager(storage, log, uploads),
        reader=ReaderManager(storage, log),
        claims=claims,
        pipeline=pipeline,
        bidding=BiddingManager(storage, log, claims, pipeline, teams, comparisons),
        comparisons=comparisons,
        ratings=ratings,
        moderation=ModerationManager(storage, log, claims, ratings),
        quality=QualityManager(storage, log, pipeline, settings.upload_dir),
    )


def create_app(settings: Settings | None = None) -> Flask:
    settings = settings or Settings.from_env()
    if not os.path.exists(settings.db_path):
        if settings.seed_demo:
            from Data.seed_data import seed_database
            seed_database(settings)
        else:
            DBStorage(settings.db_path, settings.schema_path).create_schema()

    app = Flask(__name__, static_folder=settings.static_dir, static_url_path="/static")
    app.config["MAX_CONTENT_LENGTH"] = settings.max_upload_mb * 1024 * 1024
    app.config["UPLOAD_DIR"] = settings.upload_dir
    services = build_services(settings)
    app.extensions["omnimics"] = services
    app.teardown_appcontext(services.storage.close)

    # a manager said no: undo anything half-written and tell the user why
    @app.errorhandler(OmnimicsError)
    def handle_error(error: OmnimicsError):
        services.storage.rollback()
        return jsonify({"error": error.message}), error.status

    for module in BLUEPRINTS:
        app.register_blueprint(module.bp)
    return app


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description="Run Omnimics")
    parser.add_argument("--seed", action="store_true", help="reset the database with demo data and exit")
    args = parser.parse_args()
    settings = Settings.from_env()
    if args.seed:
        from Data.seed_data import seed_database
        seed_database(settings)
    else:
        create_app(settings).run(host="0.0.0.0", port=settings.port, debug=os.getenv("FLASK_DEBUG") == "1")
