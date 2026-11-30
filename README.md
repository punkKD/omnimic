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
python seed.py      # creates omnimics.db with demo comics
python app.py       # open http://localhost:5000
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

**After changing `schema.sql`, rerun `python seed.py`.** It deletes and rebuilds `omnimics.db`. There are no migrations yet.

To test on your phone, keep your phone and laptop on the same Wi-Fi and open `http://<your-laptop-ip>:5000`.

## How it's built

| Part | File | Notes |
|---|---|---|
| Database (OmnimicsDB) | `schema.sql` | users, teams, series (+ credits; fan work = `parent_series_id`), episodes, pages, translations (+ tasks, cleaned pages, text blocks), follows, likes, comments, reading_progress, logs |
| API | `app.py` | Flask JSON API under `/api/*`, token auth, image uploads to `static/uploads/` |
| App | `static/` | Plain JS single-page app (`app.js`), `style.css`, `manifest.json` |
| Demo data | `seed.py` | Generates SVG comic pages, an approved Chinese translation and a pending Malay one |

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
- [x] Settings: email/phone login, preferred reading language, private profile, password change, deactivate

**Phase 2: Make it real**
- [ ] Deploy for free (Render / PythonAnywhere / Fly.io) and move images to object storage (Cloudflare R2 free tier)
- [ ] Move to Postgres (Supabase/Neon free tier) once there are real users
- [ ] Translator app hook: OCR the bubbles, machine-translate, and let a human fix the result (`source = 'machine+human'`)
- [ ] Notifications for new episodes, translation approvals and rejections
- [ ] Reports from readers, blocking users
- [ ] Moving or resizing text boxes without redrawing
- [ ] Database migrations (so `seed.py` isn't the only way to change the schema)
- [ ] Image compression and resizing on upload

**Phase 3: Grow**
- [ ] Shop (products, orders, payments)
- [ ] Revenue share for translators and creators
- [ ] Creator analytics
