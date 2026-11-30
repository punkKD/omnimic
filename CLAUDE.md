# Omnimics

A phone-friendly webtoon/comics reader built around community translation. Omnimics is the middleman between creators and translators. See README.md for the product idea and roadmap.

## Stack and layout
- **Backend:** Flask + SQLite (`app.py`). A JSON API under `/api/*`, token auth through the `Authorization: Bearer` header.
- **Database (OmnimicsDB):** `schema.sql`. No migrations yet. `python seed.py` deletes and rebuilds `omnimics.db` with demo data.
- **Frontend:** plain JavaScript single-page app in `static/` (`app.js`, `style.css`). No build step, no npm, no framework. Hash routing (`#/series/1`, `#/translate/4`…); each screen is a function in the `views` object.
- **Uploads:** saved to `static/uploads/` (gitignored). `seed.py` generates SVG demo pages there.

## Run
```bash
pip install -r requirements.txt
python seed.py     # rerun after ANY change to schema.sql
python app.py      # http://localhost:5000
```
Demo logins, all with password `omnimics`: `aria` (creator), `kai` (team owner), `mei` (team member, proofread assigned), `demo` (reader, prefers Chinese), `admin`, `yuki` (freelancer with a pending Japanese bid).

## Domain rules (don't break these)
- Translations are **text boxes over the original pages** (`translation_blocks`, positions in % of the page). Art is never re-uploaded for text. The optional clean stage can upload text-free pages (`translation_pages`).
- Pipeline: `clean → translate → typeset → proofread → qc → creator review`. Only the current stage's assignee or a lead (the person who started it, or the team owner) can work on it. Text boxes can only be edited in the translate/typeset/proofread stages.
- Readers only ever see **approved**, non-sample translations.
- **Claims:** one live claim (`trial`/`active`/`probation`) per series + language (unique index). Only the claim's crew (`claim_members`) can start real translations. Everyone else gets in by bidding.
- **Bidding:** the creator opens a `recruitment_call` (team / individuals / either). Bids attach a sample: a sample translation made for the call (`is_sample = 1`, never shown to readers or sent for review), or the bidder's own approved past work. The creator awards one team bid, or individual bids that together cover translate, typeset, proofread and qc (clean is optional, and no stage is covered twice). Moderators may award only if the creator has been inactive 30+ days.
- **Trial:** a new claim needs 3 approved episodes to become `active`. The creator can put a claim on probation or release it. Only moderators can revoke it. Anyone can raise a concern (`claim_reports`).
- **Ratings:** end-of-chapter 1–5 stars + tags. Hidden from the public; moderators see a Bayesian average (needs 20 votes). Votes from the crew are stored with `is_crew = 1` and excluded from the score.
- A fan work is a series with `parent_series_id`. It's only allowed if the original has `allow_fan_works = 1`.
- Series status `removed` is set by moderators only, and hides the series from everyone except its creator and moderators.
- Roles: `users.site_role` is reader/moderator/admin. Only admins can ban users or change roles.
- Leak deterrence is deliberately light (a faint per-reader watermark, no right-click). Don't add DRM or anything aggressive.
- Log notable actions with `log(EVENT, details)`. The event name must be in `LOG_EVENTS`.

## Conventions
- SQL goes through the `q / rows / one / scalar` helpers in app.py, always with `?` parameters, never string formatting.
- Escape every piece of user text in the frontend with `esc()`.
- Wrap click handlers with `act()` / `on()` so errors show up as a toast.
- Mobile-first: check new screens at about 390px wide.
- The design (stone + lavender) will be redone later. Keep styling in `style.css` using the existing CSS variables.
- Work on a `feature/*` branch and merge into `main` when it runs.

## Known gaps / next up
- No migrations (consider Alembic, or simple versioned SQL files, before real users join)
- Times are stored and shown in UTC; `users.timezone` isn't applied yet
- Restoring a removed series always sets it back to `ongoing`
- Text boxes can't be moved or resized after they're drawn (delete and redraw)
- Deployment (free host + Postgres + object storage) is Phase 2 in README.md
