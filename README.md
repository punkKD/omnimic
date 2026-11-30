# Omnimics

A phone-friendly web app for reading webtoons and comics in any language. The community translates them, and Omnimics sits in the middle.

## The idea (what's been decided)

- **Webtoon/Tapas-style reader**: vertical-scroll episodes, follows, likes, comments. Runs in the browser and can be installed to a phone home screen (it's a PWA).
- **Translation middleman**: creators upload once. Translators (people now, a translator app later) place text over the speech bubbles. The creator approves a translation before readers can see it, and readers switch language from a dropdown.
- **Fan works**: anyone can make a fan comic linked to an original, as long as its creator has allowed fan works.
- **Shop**: planned for later, like the Webtoon shop. The schema already has a commented placeholder for it.
- **Look**: stone and lavender, inspired by stonescape.xyz.
- **Leaks**: deterrence is light and doesn't get in readers' way. Each reader sees a faint watermark with their username, and right-click/drag is disabled. Leaks can bring in readers, so nothing stronger is planned.
- **Budget**: about zero. Flask plus SQLite costs nothing, and free hosting is enough at first.

## Run it

```bash
pip install -r requirements.txt
python main.py --seed   # creates omnimics.db with demo comics and logins
python main.py          # open http://localhost:5000
```

Or with Docker (the database and uploads go on the `omnimics-data` volume):

```bash
cp .env.example .env     # OMNIMICS_SEED_DEMO=1 fills an empty database with the demo
docker compose up --build
```

Run the tests (each test uses its own temporary copy of the demo data):

```bash
python -m unittest discover -s tests
```

Demo logins (password `omnimics`, or log in with `<name>@example.com`):

| Login | Shows you |
|---|---|
| `aria` | Creator: two translations waiting for review, Manage series (status, credits) |
| `kai` | Owner of team "Lavender Scans": assigns pipeline stages, adds members |
| `mei` | Team member: the Korean translation is at Proofread and assigned to her |
| `demo` | Reader whose preferred language is Chinese, so episodes open in Chinese |
| `admin` | Moderation panel: suspend/ban users, change roles, remove series, translation claims, activity log |
| `yuki` | Freelance Japanese translator with a pending bid on Lavender Hollow → Japanese |
| `hana`, `ren` | Japanese readers: open the Japanese call → Compare to vote blind and earn coins |

**After changing `Data/schema.sql`, rerun `python main.py --seed`.** It deletes and rebuilds `omnimics.db`. There are no migrations yet.

To test on your phone, keep your phone and laptop on the same Wi-Fi and open `http://<your-laptop-ip>:5000`.

## How it's built

The layout follows the same pattern as our Smart Grocer project: one folder per area, a Manager class in each, an abstract storage class with a SQLite implementation, and `main.py` creating every object once and wiring them together.

```
main.py                      creates the managers, the Flask app and its routes; --seed resets the demo data
Core/                        settings (paths from env vars), Actor (who's logged in), OmnimicsError
Data/
  DataStorage.py             abstract storage interface (execute / query_all / query_one / commit ...)
  DBStorage.py               SQLite implementation (one connection per web request)
  schema.sql                 OmnimicsDB tables
  seed_data.py               demo comics, crews, a call with bids, ratings
Accounts/account_manager.py  sign-up, log-in, sessions, settings, profiles, the "Me" dashboard
Teams/team_manager.py        translation teams and members
Comics/
  series_manager.py          series, credits, follows, episode uploads
  reader_manager.py          the reader: pages in your language, likes, comments
  upload_storage.py          saves uploaded images
  series_queries.py          shared series SQL + who can see a removed series
Translation/
  stages.py                  clean -> translate -> typeset -> proofread -> qc
  pipeline_manager.py        starting, editing, assigning, advancing, sending back, creator review
Recruitment/
  claim_manager.py           who holds each language, trials, probation, concerns
  bidding_manager.py         recruitment calls, samples, bids, awarding
  rating_manager.py          end-of-chapter ratings and the Bayesian score
  comparison_manager.py      blind A/B comparisons of bid samples, decoys, voter weight, coins
  bradley_terry.py           ranking from pairwise votes
Quality/
  check.py                   TranslationCheck interface + Finding (evidence, message)
  *_check.py                 overflow, untranslated, glossary, art changed, tiny text, page without text
  quality_manager.py         runs checks, stores flags + verdicts, track record, glossary, QC gate
Moderation/
  activity_log.py            the logs table (every event name listed in one place)
  moderation_manager.py      account status, roles, removing series, claim health
API/                         Flask blueprints: read the request, call a manager, return JSON
Web/static/
  index.html, css/style.css, manifest.json, icon.svg
  js/main.js                 the router
  js/core/                   state, API calls + login, UI helpers, constants
  js/components/             pieces shared by screens (the Translations panel)
  js/pages/                  one file per screen
tests/                       unittest suite
Dockerfile, compose.yaml, .env.example
```

**Rules of thumb:** managers never touch Flask's `request`. They get an `Actor` (or `None` for a guest) plus plain values, and raise `OmnimicsError(message, status)` when something isn't allowed. The API turns that into `{"error": ...}` and rolls back anything half-written. The frontend has no build step: the browser loads the `js/` files directly as ES modules.

**Why translations are stored as text boxes rather than re-drawn images:** a translation is a small set of rows (`x, y, w, h, text`, positioned as % of the page), so storing one costs almost nothing. Fixing a typo doesn't mean re-uploading art, and the creator's original files stay untouched. Machine translation can fill these same boxes later.

### Roles (adapted from the original Express prototype)
| Kind | Where | Values |
|---|---|---|
| Site role | `users.site_role` | reader, moderator, admin |
| Account status | `users.account_status` | active, deactivated (logging in again reactivates), suspended, banned |
| Series credit | `series_credits.role` | author, artist, publisher |
| Pipeline stage | `translation_tasks.stage` | clean, translate, typeset, proofread, qc |

Moderators can suspend users, delete comments and remove or restore series. Only admins can ban users or change roles.

### Translation pipeline
```
clean (optional, skippable) → translate → typeset → proofread → QC → creator review
```
- Each stage has an assignee. Whoever starts a translation is its **lead**. For a team translation, the team owner is a lead too. Leads can assign stages to team members and step in on any stage.
- **Clean**: upload text-free pages. Readers of this translation see those pages.
- **Translate / Typeset / Proofread**: edit the text boxes (draw, type, A−/A+ for font size).
- **QC**: preview it the way a reader would, then pass and submit it, or send it back to an earlier stage.
- **Creator review**: approve it, which makes it live, or send it back to Proofread with a note.

### Claims and bidding
```
Creator opens a call (language, teams/individuals) → crews bid with a sample + rate
→ creator awards (moderators if the creator is inactive 30+ days) → claim on trial
→ 3 approved episodes → active   (probation / release / revoke if quality slips)
```
- One crew per series and language. Nobody else can start that language.
- Samples: made for the call (readers never see them) or past approved work.
- Readers rate each translated chapter at the end (1–5 + tags). Only moderators see the results. Crew votes are recorded but not counted.

### Series status
`ongoing`, `completed`, `hiatus` and `dropped` are set by the creator. `removed` is set by a moderator and hides the series from everyone except its creator and moderators.

## Roadmap

**Phase 1: MVP (this code)**
- [x] Browse, search, genres, originals vs fan works
- [x] Vertical reader, language switch, likes, comments, reading progress
- [x] Translation editor (draw a box, type the text) and creator review
- [x] Creator upload (series, cover, episodes)
- [x] Fan works linked to their originals
- [x] Faint per-reader watermark
- [x] Translation pipeline with stage assignment, teams, series credits
- [x] Moderation (account status, site roles, removed series), activity logs
- [x] Claims, recruitment calls, bids with samples, trial claims, end-of-chapter ratings (moderators only)
- [x] Automatic checks with evidence, verdicts and per-check track records; series glossary
- [x] Blind reader comparisons of bid samples: Bradley–Terry ranking, consented decoys, voter weight, coins, reliability
- [x] Release progress: crew schedules, next episode's stage, expected date
- [x] Project reorganised into per-area managers, with tests and Docker
- [x] Settings: email/phone login, preferred reading language, private profile, password change, deactivate

**Phase 2: Make it real**
- [ ] Deploy for free (Render / PythonAnywhere / Fly.io) and move images to object storage (Cloudflare R2 free tier)
- [ ] Move to Postgres (Supabase/Neon free tier) once there are real users
- [ ] Translator app hook: OCR the bubbles, machine-translate, and let a human fix the result (`source = 'machine+human'`)
- [ ] Notifications for new episodes, translation approvals and rejections
- [ ] Reports from readers, blocking users
- [ ] Moving or resizing text boxes without redrawing
- [ ] Database migrations (so `main.py --seed` isn't the only way to change the schema)
- [ ] Image compression and resizing on upload

**Phase 3: Grow**
- [ ] Shop (products, orders, payments)
- [ ] Revenue share for translators and creators
- [ ] Creator analytics
