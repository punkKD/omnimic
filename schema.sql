-- OmnimicsDB
-- SQLite for now (zero cost, one file). The same design moves to Postgres later
-- (e.g. a free Supabase/Neon tier) with only small type changes.

PRAGMA foreign_keys = ON;

-- ---------- People ----------
CREATE TABLE IF NOT EXISTS users (
    id            INTEGER PRIMARY KEY,
    username      TEXT    NOT NULL UNIQUE,
    password_hash TEXT    NOT NULL,
    display_name  TEXT    NOT NULL,
    bio           TEXT    DEFAULT '',
    created_at    TEXT    NOT NULL DEFAULT (datetime('now'))
);

CREATE TABLE IF NOT EXISTS sessions (
    token      TEXT PRIMARY KEY,
    user_id    INTEGER NOT NULL REFERENCES users(id) ON DELETE CASCADE,
    created_at TEXT    NOT NULL DEFAULT (datetime('now'))
);

CREATE TABLE IF NOT EXISTS languages (
    code TEXT PRIMARY KEY,          -- 'en', 'zh', 'ms', 'ta', 'ko', 'ja' ...
    name TEXT NOT NULL
);

-- ---------- Comics ----------
-- A fan work is just a series with parent_series_id set.
CREATE TABLE IF NOT EXISTS series (
    id                  INTEGER PRIMARY KEY,
    creator_id          INTEGER NOT NULL REFERENCES users(id),
    title               TEXT    NOT NULL,
    synopsis            TEXT    DEFAULT '',
    genre               TEXT    DEFAULT 'other',
    original_lang       TEXT    NOT NULL REFERENCES languages(code),
    cover_url           TEXT,
    status              TEXT    NOT NULL DEFAULT 'ongoing'
                        CHECK (status IN ('ongoing','completed','hiatus')),
    parent_series_id    INTEGER REFERENCES series(id),   -- set => fan work
    allow_fan_works     INTEGER NOT NULL DEFAULT 1,      -- creator opt-in
    accept_translations INTEGER NOT NULL DEFAULT 1,      -- creator opt-in
    created_at          TEXT    NOT NULL DEFAULT (datetime('now'))
);

CREATE TABLE IF NOT EXISTS episodes (
    id           INTEGER PRIMARY KEY,
    series_id    INTEGER NOT NULL REFERENCES series(id) ON DELETE CASCADE,
    number       INTEGER NOT NULL,
    title        TEXT    NOT NULL,
    published_at TEXT    NOT NULL DEFAULT (datetime('now')),
    UNIQUE (series_id, number)
);

-- Vertical-scroll panels, in order.
CREATE TABLE IF NOT EXISTS pages (
    id         INTEGER PRIMARY KEY,
    episode_id INTEGER NOT NULL REFERENCES episodes(id) ON DELETE CASCADE,
    position   INTEGER NOT NULL,
    image_url  TEXT    NOT NULL,
    UNIQUE (episode_id, position)
);

-- ---------- Translation (the middleman model) ----------
-- Translators never re-upload art. They place text blocks over the
-- original panels. The series creator approves before readers see it.
CREATE TABLE IF NOT EXISTS translations (
    id            INTEGER PRIMARY KEY,
    episode_id    INTEGER NOT NULL REFERENCES episodes(id) ON DELETE CASCADE,
    lang          TEXT    NOT NULL REFERENCES languages(code),
    translator_id INTEGER NOT NULL REFERENCES users(id),
    source        TEXT    NOT NULL DEFAULT 'human'
                  CHECK (source IN ('human','machine','machine+human')),
    status        TEXT    NOT NULL DEFAULT 'draft'
                  CHECK (status IN ('draft','submitted','approved','rejected')),
    review_note   TEXT    DEFAULT '',
    created_at    TEXT    NOT NULL DEFAULT (datetime('now')),
    reviewed_at   TEXT,
    UNIQUE (episode_id, lang, translator_id)
);

-- Box positions are percentages of the page image, so they survive resizing.
CREATE TABLE IF NOT EXISTS translation_blocks (
    id             INTEGER PRIMARY KEY,
    translation_id INTEGER NOT NULL REFERENCES translations(id) ON DELETE CASCADE,
    page_id        INTEGER NOT NULL REFERENCES pages(id) ON DELETE CASCADE,
    x REAL NOT NULL, y REAL NOT NULL, w REAL NOT NULL, h REAL NOT NULL,
    text           TEXT    NOT NULL,
    font_size      REAL    NOT NULL DEFAULT 14
);

-- ---------- Reader activity ----------
CREATE TABLE IF NOT EXISTS follows (
    user_id   INTEGER NOT NULL REFERENCES users(id) ON DELETE CASCADE,
    series_id INTEGER NOT NULL REFERENCES series(id) ON DELETE CASCADE,
    PRIMARY KEY (user_id, series_id)
);

CREATE TABLE IF NOT EXISTS likes (
    user_id    INTEGER NOT NULL REFERENCES users(id) ON DELETE CASCADE,
    episode_id INTEGER NOT NULL REFERENCES episodes(id) ON DELETE CASCADE,
    PRIMARY KEY (user_id, episode_id)
);

CREATE TABLE IF NOT EXISTS comments (
    id         INTEGER PRIMARY KEY,
    episode_id INTEGER NOT NULL REFERENCES episodes(id) ON DELETE CASCADE,
    user_id    INTEGER NOT NULL REFERENCES users(id) ON DELETE CASCADE,
    body       TEXT    NOT NULL,
    created_at TEXT    NOT NULL DEFAULT (datetime('now'))
);

CREATE TABLE IF NOT EXISTS reading_progress (
    user_id    INTEGER NOT NULL REFERENCES users(id) ON DELETE CASCADE,
    series_id  INTEGER NOT NULL REFERENCES series(id) ON DELETE CASCADE,
    episode_id INTEGER NOT NULL REFERENCES episodes(id) ON DELETE CASCADE,
    updated_at TEXT    NOT NULL DEFAULT (datetime('now')),
    PRIMARY KEY (user_id, series_id)
);

-- ---------- Later: shop (Phase 3, not used yet) ----------
-- products(id, series_id, creator_id, name, price_cents, stock, image_url)
-- orders(id, user_id, status, total_cents, created_at)
-- order_items(order_id, product_id, qty, price_cents)

CREATE INDEX IF NOT EXISTS idx_episodes_series ON episodes(series_id, number);
CREATE INDEX IF NOT EXISTS idx_pages_episode   ON pages(episode_id, position);
CREATE INDEX IF NOT EXISTS idx_tr_episode_lang ON translations(episode_id, lang, status);
CREATE INDEX IF NOT EXISTS idx_blocks_tr       ON translation_blocks(translation_id);
CREATE INDEX IF NOT EXISTS idx_series_parent   ON series(parent_series_id);
