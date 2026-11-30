import os
from dataclasses import dataclass
from pathlib import Path

BASE_DIR = Path(__file__).resolve().parent.parent

# load a local .env if there is one (optional: python-dotenv may not be installed)
try:
    from dotenv import load_dotenv
    load_dotenv(BASE_DIR / ".env")
except ImportError:
    pass


# Where Omnimics keeps its files. Every path can be moved with an environment variable,
# so Docker can put the database and uploads on a volume that survives restarts.
@dataclass(frozen=True)
class Settings:
    db_path: str
    upload_dir: str
    static_dir: str
    schema_path: str
    port: int = 5000
    max_upload_mb: int = 40
    seed_demo: bool = False   # fill an empty database with the demo comics on start-up

    @classmethod
    def from_env(cls) -> "Settings":
        data_dir = Path(os.getenv("OMNIMICS_DATA_DIR") or BASE_DIR)
        static_dir = BASE_DIR / "Web" / "static"
        return cls(
            db_path=os.getenv("OMNIMICS_DB") or str(data_dir / "omnimics.db"),
            upload_dir=os.getenv("OMNIMICS_UPLOAD_DIR") or str(static_dir / "uploads"),
            static_dir=str(static_dir),
            schema_path=str(BASE_DIR / "Data" / "schema.sql"),
            port=int(os.getenv("PORT", 5000)),
            seed_demo=os.getenv("OMNIMICS_SEED_DEMO", "").lower() in ("1", "true", "yes"),
        )
