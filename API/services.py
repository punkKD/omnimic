from dataclasses import dataclass

from flask import current_app

from Accounts.account_manager import AccountManager
from Comics.reader_manager import ReaderManager
from Comics.series_manager import SeriesManager
from Data.DBStorage import DBStorage
from Moderation.moderation_manager import ModerationManager
from Quality.quality_manager import QualityManager
from Recruitment.bidding_manager import BiddingManager
from Recruitment.claim_manager import ClaimManager
from Recruitment.comparison_manager import ComparisonManager
from Recruitment.rating_manager import RatingManager
from Teams.team_manager import TeamManager
from Translation.pipeline_manager import PipelineManager


# Every manager the routes can use, created once in main.create_app().
@dataclass
class Services:
    storage: DBStorage
    accounts: AccountManager
    teams: TeamManager
    series: SeriesManager
    reader: ReaderManager
    claims: ClaimManager
    pipeline: PipelineManager
    bidding: BiddingManager
    comparisons: ComparisonManager
    ratings: RatingManager
    moderation: ModerationManager
    quality: QualityManager


def services() -> Services:
    return current_app.extensions["omnimics"]
