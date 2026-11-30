# Omnimics

A phone-friendly webtoon/comics reader built around community translation. Omnimics is the middleman between creators and translators. See README.md for the product idea and roadmap.

## Stack and layout
Same pattern as the team's Smart Grocer project: one folder per area, each with a Manager class; `main.py` wires them together.
- **Backend:** Flask + SQLite. Managers hold all the logic:
  `Accounts/account_manager.py`, `Teams/team_manager.py`, `Comics/series_manager.py`, `Comics/reader_manager.py`,
  `Translation/pipeline_manager.py`, `Recruitment/{claim,bidding,comparison,rating}_manager.py`, `Quality/quality_manager.py`,
  `Moderation/moderation_manager.py`.
  `API/*_routes.py` are thin Flask blueprints: parse the request, call one manager method, return JSON.
- **Storage:** `Data/DataStorage.py` (abstract) and `Data/DBStorage.py` (SQLite). Managers only use `execute / execute_many / query_all / query_one / query_scalar / commit`.
- **Database (OmnimicsDB):** `Data/schema.sql`. No migrations yet. `python main.py --seed` deletes and rebuilds `omnimics.db` with demo data (`Data/seed_data.py`).
- **Frontend:** plain JavaScript ES modules in `Web/static/js/`. No build step, no npm, no framework. `main.js` is the hash router (`#/series/1`, `#/translate/4`…). There's one file per screen in `pages/`, shared helpers in `core/` (`ui.js`, `api.js`, `state.js`, `constants.js`), and shared pieces in `components/`. CSS: `Web/static/css/style.css`.
- **Uploads:** `Web/static/uploads/` by default (gitignored), or `OMNIMICS_UPLOAD_DIR`. Always served at `/static/uploads/...`.
- **Settings:** `Core/settings.py` reads env vars (`OMNIMICS_DB`, `OMNIMICS_DATA_DIR`, `OMNIMICS_UPLOAD_DIR`, `OMNIMICS_SEED_DEMO`, `PORT`), and a local `.env` if present.

## Run
```bash
pip install -r requirements.txt
python main.py --seed                       # rerun after ANY change to Data/schema.sql
python main.py                              # http://localhost:5000
python -m unittest discover -s tests        # run before every commit
docker compose up --build                   # optional; data on the omnimics-data volume
```
Demo logins, all with password `omnimics`: `aria` (creator), `kai` (team owner), `mei` (team member, proofread assigned), `demo` (reader, prefers Chinese), `admin`, `yuki` (freelancer with a pending Japanese bid), `hana` / `ren` (Japanese readers who can do blind comparisons), `sora` / `kenji` (already voted).

## Domain rules (don't break these)
- Translations are **text boxes over the original pages** (`translation_blocks`, positions in % of the page). Art is never re-uploaded for text. The optional clean stage can upload text-free pages (`translation_pages`).
- Pipeline: `clean → translate → typeset → proofread → qc → creator review`. Only the current stage's assignee or a lead (the person who started it, or the team owner) can work on it. Text boxes can only be edited in the translate/typeset/proofread stages.
- Readers only ever see **approved**, non-sample translations.
- **Claims:** one live claim (`trial`/`active`/`probation`) per series + language (unique index). Only the claim's crew (`claim_members`) can start real translations. Everyone else gets in by bidding.
- **Bidding:** the creator opens a `recruitment_call` (team / individuals / either). Bids attach a sample: a sample translation made for the call (`is_sample = 1`, never shown to readers or sent for review), or the bidder's own approved past work. The creator awards one team bid, or individual bids that together cover translate, typeset, proofread and qc (clean is optional, and no stage is covered twice). Moderators may award only if the creator has been inactive 30+ days.
- **Trial:** a new claim needs 3 approved episodes to become `active`. The creator can put a claim on probation or release it. Only moderators can revoke it. Anyone can raise a concern (`claim_reports`).
- **Ratings:** end-of-chapter 1–5 stars + tags. Hidden from the public; moderators see a Bayesian average (needs 20 votes). Votes from the crew are stored with `is_crew = 1` and excluded from the score.
- **Automatic checks (evidence first):** each check in `Quality/` is a `TranslationCheck` subclass (like Smart Grocer's meal rules) returning `Finding`s with an `evidence` dict and a plain message. Flags persist in `check_flags`, keyed by a fingerprint so a dismissed false alarm doesn't come back. People mark each flag "confirmed" or "false_alarm" (a reason is required for false alarms). QC can't submit while the checks are stale (text edited since the last run) or any error-level flag is open or confirmed. A check with ≥30% false alarms over ≥10 verdicts is demoted to a warning. Overflow is measured in the browser (`components/check_panel.js`), at 720px page width; without measurements its flags are left alone.
- **Blind comparisons:** readers of the call's language (accounts 7+ days old, not the creator) compare two bid samples labelled A/B, with no names. Some prompts are decoys: a sample next to a ruined copy of itself (`ruin()`), only for bids with `allow_decoys = 1`. Picking the ruined copy earns no coin and halves `vote_weight`; spotting it restores 0.1. Decoys only appear while real pairs remain. Unanswered prompts are re-served (no skipping past decoys). Votes from a bid's own crew are stored with `self_vote = 1`, excluded from the ranking, and shown as "reliability". The ranking is Bradley–Terry (`Recruitment/bradley_terry.py`), weighted by voter weight, with a phantom average sample anchoring the scale. Only the decider and moderators see the results. 1 coin per counted vote, 5 per day.
- **Release progress:** crews promise a pace (`claims.release_every_days`). Readers see the next episode's stage and the expected date, or "running late".
- A fan work is a series with `parent_series_id`. It's only allowed if the original has `allow_fan_works = 1`.
- Series status `removed` is set by moderators only, and hides the series from everyone except its creator and moderators.
- Roles: `users.site_role` is reader/moderator/admin. Only admins can ban users or change roles.
- Leak deterrence is deliberately light (a faint per-reader watermark, no right-click). Don't add DRM or anything aggressive.
- Log notable actions with `ActivityLog.record(EVENT, details, actor=actor)`. The event name must be in `ActivityLog.EVENTS`.

## Conventions
- Managers never import Flask's `request`. They take an `Actor` (or `None` for a guest) and plain values, and raise `OmnimicsError(message, status)` to refuse. The error handler returns `{"error": message}` and rolls back the request's uncommitted writes. Commit only when an action fully succeeds.
- Dependencies go one way: `ClaimManager` → `PipelineManager` → `ComparisonManager` → `BiddingManager`; `PipelineManager` → `RatingManager` / `QualityManager` → `ModerationManager`. `QualityManager` plugs into the pipeline with `PipelineManager.add_submit_gate`. Wire new managers in `main.build_services` and add them to `API/services.Services`.
- SQL always uses `?` parameters, never string formatting of values.
- New behaviour needs a test in `tests/` (`OmnimicsTestCase` gives a fresh demo database and `self.call(method, path, user, json=...)`).
- New screens: add `Web/static/js/pages/<name>.js` exporting `async function <name>(params, id)`, and register it in `js/main.js`. Call `refresh()` (from `core/ui.js`) to re-render after saving.
- Escape every piece of user text in the frontend with `esc()`.
- Wrap click handlers with `act()` / `on()` so errors show up as a toast.
- Mobile-first: check new screens at about 390px wide.
- The design (stone + lavender) will be redone later. Keep styling in `style.css` using the existing CSS variables.
- Work on a `feature/*` branch and merge into `main` when the tests pass.

## Known gaps / next up
- No migrations (consider Alembic, or simple versioned SQL files, before real users join)
- Times are stored and shown in UTC; `users.timezone` isn't applied yet
- Restoring a removed series always sets it back to `ongoing`
- Text boxes can't be moved or resized after they're drawn (delete and redraw)
- Deployment (free host + Postgres + object storage) is Phase 2 in README.md
