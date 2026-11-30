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

Demo logins (password `omnimics`): `aria` (creator), `kai` (translator), `demo` (reader).

To test on your phone, keep your phone and laptop on the same Wi-Fi and open `http://<your-laptop-ip>:5000`.

## How it's built

| Part | File | Notes |
|---|---|---|
| Database (OmnimicsDB) | `schema.sql` | users, series (fan work = `parent_series_id`), episodes, pages, translations, translation_blocks, follows, likes, comments, reading_progress |
| API | `app.py` | Flask JSON API under `/api/*`, token auth, image uploads to `static/uploads/` |
| App | `static/` | Plain JS single-page app (`app.js`), `style.css`, `manifest.json` |
| Demo data | `seed.py` | Generates SVG comic pages, an approved Chinese translation and a pending Malay one |

**Why translations are stored as text boxes rather than re-drawn images:** a translation is a small set of rows (`x, y, w, h, text`, positioned as % of the page), so storing one costs almost nothing. Fixing a typo doesn't mean re-uploading art, and the creator's original files stay untouched. Machine translation can fill these same boxes later.

### Translation flow
`draft` → (translator submits) → `submitted` → (creator reviews) → `approved` / `rejected` (a rejected one can be edited and resubmitted)

## Roadmap

**Phase 1: MVP (this code)**
- [x] Browse, search, genres, originals vs fan works
- [x] Vertical reader, language switch, likes, comments, reading progress
- [x] Translation editor (draw a box, type the text) and creator review
- [x] Creator upload (series, cover, episodes)
- [x] Fan works linked to their originals
- [x] Faint per-reader watermark

**Phase 2: Make it real**
- [ ] Deploy for free (Render / PythonAnywhere / Fly.io) and move images to object storage (Cloudflare R2 free tier)
- [ ] Move to Postgres (Supabase/Neon free tier) once there are real users
- [ ] Translator app hook: OCR the bubbles, machine-translate, and let a human fix the result (`source = 'machine+human'`)
- [ ] Notifications for new episodes, translation approvals and rejections
- [ ] Moderation: reports, blocking
- [ ] Image compression and resizing on upload

**Phase 3: Grow**
- [ ] Shop (products, orders, payments)
- [ ] Revenue share for translators and creators
- [ ] Creator analytics
