-- OmnimicsDB
-- SQLite for now (zero cost, one file). The same design moves to Postgres later
-- (e.g. a free Supabase/Neon tier) with only small type changes.
--
-- Role model (from the original Express prototype's roles list):
--   site roles      -> users.site_role        : reader, moderator, admin
--   series credits  -> series_credits.role    : author, artist, publisher
--   pipeline stages -> translation_tasks.stage: clean, translate, typeset, proofread, qc

PRAGMA foreign_keys = ON;

CREATE TABLE IF NOT EXISTS languages (
    code TEXT PRIMARY KEY,          -- 'en', 'zh', 'ms', 'ta', 'ko', 'ja' ...
    name TEXT NOT NULL
);

-- ---------- People ----------
CREATE TABLE IF NOT EXISTS users (
    id             INTEGER PRIMARY KEY,
    username       TEXT    NOT NULL UNIQUE,
    email          TEXT    UNIQUE,                 -- optional; can log in with it
    phone          TEXT,                           -- TEXT, not INT: keeps leading 0s / '+'
    country_code   TEXT,                           -- e.g. '+65'
    password_hash  TEXT    NOT NULL,
    display_name   TEXT    NOT NULL,
    bio            TEXT    DEFAULT '',
    avatar_url     TEXT,
    site_role      TEXT    NOT NULL DEFAULT 'reader'
                   CHECK (site_role IN ('reader','moderator','admin')),
    account_status TEXT    NOT NULL DEFAULT 'active'
                   CHECK (account_status IN ('active','deactivated','suspended','banned')),
    is_private     INTEGER NOT NULL DEFAULT 0,
    preferred_lang TEXT    REFERENCES languages(code),   -- reader opens comics in this
    vote_weight    REAL    NOT NULL DEFAULT 1.0,         -- drops when a voter picks an obviously fake sample
    coins          INTEGER NOT NULL DEFAULT 0,           -- earned by voting (see coin_ledger)
    timezone       TEXT    NOT NULL DEFAULT 'Asia/Singapore',
    last_active    TEXT,
    created_at     TEXT    NOT NULL DEFAULT (datetime('now')),
    deactivated_at TEXT
);

CREATE TABLE IF NOT EXISTS sessions (
    token      TEXT PRIMARY KEY,
    user_id    INTEGER NOT NULL REFERENCES users(id) ON DELETE CASCADE,
    created_at TEXT    NOT NULL DEFAULT (datetime('now'))
);

-- Translation groups / studios.
CREATE TABLE IF NOT EXISTS teams (
    id          INTEGER PRIMARY KEY,
    name        TEXT    NOT NULL UNIQUE,
    description TEXT    DEFAULT '',
    website     TEXT,
    owner_id    INTEGER NOT NULL REFERENCES users(id),
    status      TEXT    NOT NULL DEFAULT 'active'
                CHECK (status IN ('active','deactivated','suspended')),
    created_at  TEXT    NOT NULL DEFAULT (datetime('now'))
);

CREATE TABLE IF NOT EXISTS team_members (
    team_id   INTEGER NOT NULL REFERENCES teams(id) ON DELETE CASCADE,
    user_id   INTEGER NOT NULL REFERENCES users(id) ON DELETE CASCADE,
    role      TEXT    NOT NULL DEFAULT 'member' CHECK (role IN ('owner','member')),
    joined_at TEXT    NOT NULL DEFAULT (datetime('now')),
    PRIMARY KEY (team_id, user_id)
);

-- ---------- Comics ----------
-- A fan work is just a series with parent_series_id set.
CREATE TABLE IF NOT EXISTS series (
    id                  INTEGER PRIMARY KEY,
    creator_id          INTEGER NOT NULL REFERENCES users(id),   -- owner of the page
    title               TEXT    NOT NULL,
    synopsis            TEXT    DEFAULT '',
    genre               TEXT    DEFAULT 'other',
    original_lang       TEXT    NOT NULL REFERENCES languages(code),
    cover_url           TEXT,
    status              TEXT    NOT NULL DEFAULT 'ongoing'
                        CHECK (status IN ('ongoing','completed','hiatus','dropped','removed')),
    parent_series_id    INTEGER REFERENCES series(id),   -- set => fan work
    allow_fan_works     INTEGER NOT NULL DEFAULT 1,      -- creator opt-in
    accept_translations INTEGER NOT NULL DEFAULT 1,      -- creator opt-in
    created_at          TEXT    NOT NULL DEFAULT (datetime('now'))
);

-- Who made it: lets one series credit a writer, an artist and a publisher.
CREATE TABLE IF NOT EXISTS series_credits (
    series_id INTEGER NOT NULL REFERENCES series(id) ON DELETE CASCADE,
    user_id   INTEGER NOT NULL REFERENCES users(id) ON DELETE CASCADE,
    role      TEXT    NOT NULL CHECK (role IN ('author','artist','publisher')),
    PRIMARY KEY (series_id, user_id, role)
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

-- ---------- Translation pipeline (the middleman model) ----------
-- clean -> translate -> typeset -> proofread -> qc -> creator review
-- Translators never re-upload art for text: they place text blocks over the
-- panels. Cleaners MAY upload text-free versions of pages (optional stage).
CREATE TABLE IF NOT EXISTS translations (
    id            INTEGER PRIMARY KEY,
    episode_id    INTEGER NOT NULL REFERENCES episodes(id) ON DELETE CASCADE,
    lang          TEXT    NOT NULL REFERENCES languages(code),
    translator_id INTEGER NOT NULL REFERENCES users(id),   -- whoever started it (lead)
    team_id       INTEGER REFERENCES teams(id),            -- optional group credit
    claim_id      INTEGER REFERENCES claims(id),           -- set for real (non-sample) work
    is_sample     INTEGER NOT NULL DEFAULT 0,              -- bid sample: never shown to readers
    source        TEXT    NOT NULL DEFAULT 'human'
                  CHECK (source IN ('human','machine','machine+human')),
    stage         TEXT    NOT NULL DEFAULT 'clean'
                  CHECK (stage IN ('clean','translate','typeset','proofread','qc')),
    status        TEXT    NOT NULL DEFAULT 'draft'
                  CHECK (status IN ('draft','submitted','approved','rejected')),
    review_note   TEXT    DEFAULT '',
    created_at    TEXT    NOT NULL DEFAULT (datetime('now')),
    reviewed_at   TEXT,
    blocks_saved_at TEXT,                                   -- last edit of the text boxes
    checks_run_at   TEXT,                                   -- last automatic check run
    UNIQUE (episode_id, lang, translator_id)
);

-- One row per stage: who is assigned, who finished it, when.
CREATE TABLE IF NOT EXISTS translation_tasks (
    translation_id INTEGER NOT NULL REFERENCES translations(id) ON DELETE CASCADE,
    stage          TEXT    NOT NULL
                   CHECK (stage IN ('clean','translate','typeset','proofread','qc')),
    assignee_id    INTEGER REFERENCES users(id),
    done_by        INTEGER REFERENCES users(id),
    done_at        TEXT,
    skipped        INTEGER NOT NULL DEFAULT 0,
    PRIMARY KEY (translation_id, stage)
);

-- ---------- Claims & bidding ----------
-- A claim gives one crew the exclusive right to translate a series into one language.
-- Claims are won through bidding: the creator opens a recruitment call, crews bid with samples,
-- the creator awards it. Winners start on a trial (3 approved episodes), then become active.
CREATE TABLE IF NOT EXISTS recruitment_calls (
    id                INTEGER PRIMARY KEY,
    series_id         INTEGER NOT NULL REFERENCES series(id) ON DELETE CASCADE,
    lang              TEXT    NOT NULL REFERENCES languages(code),
    mode              TEXT    NOT NULL DEFAULT 'either'
                      CHECK (mode IN ('team','individuals','either')),
    sample_episode_id INTEGER REFERENCES episodes(id),   -- suggested shared sample (optional)
    description       TEXT    DEFAULT '',
    status            TEXT    NOT NULL DEFAULT 'open'
                      CHECK (status IN ('open','awarded','cancelled')),
    created_by        INTEGER NOT NULL REFERENCES users(id),
    created_at        TEXT    NOT NULL DEFAULT (datetime('now')),
    closes_at         TEXT
);
CREATE UNIQUE INDEX IF NOT EXISTS one_open_call ON recruitment_calls(series_id, lang) WHERE status = 'open';

CREATE TABLE IF NOT EXISTS bids (
    id                    INTEGER PRIMARY KEY,
    call_id               INTEGER NOT NULL REFERENCES recruitment_calls(id) ON DELETE CASCADE,
    bidder_id             INTEGER NOT NULL REFERENCES users(id),
    team_id               INTEGER REFERENCES teams(id),   -- set => team bid (covers every stage)
    roles                 TEXT    NOT NULL,                -- comma list of stages offered
    message               TEXT    DEFAULT '',
    rate                  TEXT    DEFAULT '',              -- free text, e.g. 'SGD 25 / episode'
    sample_translation_id INTEGER REFERENCES translations(id),
    sample_note           TEXT    DEFAULT '',              -- what the sample is / why it was chosen
    allow_decoys          INTEGER NOT NULL DEFAULT 0,      -- consent to make obviously-bad copies of the sample
    status                TEXT    NOT NULL DEFAULT 'pending'
                          CHECK (status IN ('pending','won','lost','withdrawn')),
    created_at            TEXT    NOT NULL DEFAULT (datetime('now'))
);

CREATE TABLE IF NOT EXISTS claims (
    id          INTEGER PRIMARY KEY,
    series_id   INTEGER NOT NULL REFERENCES series(id) ON DELETE CASCADE,
    lang        TEXT    NOT NULL REFERENCES languages(code),
    team_id     INTEGER REFERENCES teams(id),       -- NULL => crew of individuals
    call_id     INTEGER REFERENCES recruitment_calls(id),
    status      TEXT    NOT NULL DEFAULT 'trial'
                CHECK (status IN ('trial','active','probation','released','revoked')),
    trial_left  INTEGER NOT NULL DEFAULT 3,         -- approved episodes needed to leave trial
    release_every_days INTEGER,                    -- the crew's promised pace (NULL = no promise)
    status_note TEXT    DEFAULT '',
    created_at  TEXT    NOT NULL DEFAULT (datetime('now')),
    updated_at  TEXT    NOT NULL DEFAULT (datetime('now'))
);
-- At most one live claim per series + language.
CREATE UNIQUE INDEX IF NOT EXISTS one_live_claim ON claims(series_id, lang)
    WHERE status IN ('trial','active','probation');

-- Who is on the crew, and for which stage ('all' = any stage).
CREATE TABLE IF NOT EXISTS claim_members (
    claim_id INTEGER NOT NULL REFERENCES claims(id) ON DELETE CASCADE,
    user_id  INTEGER NOT NULL REFERENCES users(id) ON DELETE CASCADE,
    stage    TEXT    NOT NULL DEFAULT 'all'
             CHECK (stage IN ('all','clean','translate','typeset','proofread','qc')),
    PRIMARY KEY (claim_id, user_id, stage)
);

-- Blind reader comparisons between bid samples. Each prompt shows a voter two samples labelled
-- A and B. Some prompts are decoys: one real sample next to a deliberately ruined copy of itself
-- (only for bids that consented). Picking the ruined copy earns no coin and lowers vote_weight.
-- Votes from the bidder's own crew are kept (self_vote = 1) but left out of the ranking.
CREATE TABLE IF NOT EXISTS comparison_prompts (
    id           INTEGER PRIMARY KEY,
    call_id      INTEGER NOT NULL REFERENCES recruitment_calls(id) ON DELETE CASCADE,
    voter_id     INTEGER NOT NULL REFERENCES users(id) ON DELETE CASCADE,
    left_bid_id  INTEGER NOT NULL REFERENCES bids(id) ON DELETE CASCADE,
    right_bid_id INTEGER NOT NULL REFERENCES bids(id) ON DELETE CASCADE,
    decoy_side   TEXT    CHECK (decoy_side IN ('left','right')),   -- NULL = a real comparison
    choice       TEXT    CHECK (choice IN ('left','right')),       -- NULL = not answered yet
    weight       REAL,                                             -- voter's weight when they answered
    self_vote    INTEGER NOT NULL DEFAULT 0,
    coin_awarded INTEGER NOT NULL DEFAULT 0,
    created_at   TEXT    NOT NULL DEFAULT (datetime('now')),
    answered_at  TEXT
);
CREATE INDEX IF NOT EXISTS idx_prompts_call ON comparison_prompts(call_id, voter_id);

CREATE TABLE IF NOT EXISTS coin_ledger (
    id         INTEGER PRIMARY KEY,
    user_id    INTEGER NOT NULL REFERENCES users(id) ON DELETE CASCADE,
    amount     INTEGER NOT NULL,
    reason     TEXT    NOT NULL,
    created_at TEXT    NOT NULL DEFAULT (datetime('now'))
);

-- Anyone can raise a concern about a claim; moderators act on it.
CREATE TABLE IF NOT EXISTS claim_reports (
    id         INTEGER PRIMARY KEY,
    claim_id   INTEGER NOT NULL REFERENCES claims(id) ON DELETE CASCADE,
    user_id    INTEGER NOT NULL REFERENCES users(id) ON DELETE CASCADE,
    body       TEXT    NOT NULL,
    resolved   INTEGER NOT NULL DEFAULT 0,
    created_at TEXT    NOT NULL DEFAULT (datetime('now'))
);

-- End-of-chapter translation ratings. Hidden from the public: moderators see aggregates.
-- is_crew marks votes from people who worked on it; they are recorded but excluded from scores.
CREATE TABLE IF NOT EXISTS translation_ratings (
    translation_id INTEGER NOT NULL REFERENCES translations(id) ON DELETE CASCADE,
    user_id        INTEGER NOT NULL REFERENCES users(id) ON DELETE CASCADE,
    stars          INTEGER NOT NULL CHECK (stars BETWEEN 1 AND 5),
    tags           TEXT    DEFAULT '',   -- comma list: confusing,typos,unnatural,hard_to_read
    is_crew        INTEGER NOT NULL DEFAULT 0,
    created_at     TEXT    NOT NULL DEFAULT (datetime('now')),
    PRIMARY KEY (translation_id, user_id)
);

-- Cleaned (text-removed) version of a page, used only with this translation.
CREATE TABLE IF NOT EXISTS translation_pages (
    translation_id INTEGER NOT NULL REFERENCES translations(id) ON DELETE CASCADE,
    page_id        INTEGER NOT NULL REFERENCES pages(id) ON DELETE CASCADE,
    image_url      TEXT    NOT NULL,
    PRIMARY KEY (translation_id, page_id)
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

-- ---------- Automatic checks (evidence first) ----------
-- Each finding keeps its evidence (measurements, the box, what matched) so a person can
-- confirm it or mark it a false alarm. fingerprint identifies "the same problem" across re-runs,
-- so a dismissed false alarm doesn't come back.
CREATE TABLE IF NOT EXISTS check_flags (
    id             INTEGER PRIMARY KEY,
    translation_id INTEGER NOT NULL REFERENCES translations(id) ON DELETE CASCADE,
    check_code     TEXT    NOT NULL,
    fingerprint    TEXT    NOT NULL,
    severity       TEXT    NOT NULL CHECK (severity IN ('error','warning')),
    page_id        INTEGER REFERENCES pages(id) ON DELETE CASCADE,
    message        TEXT    NOT NULL,
    evidence       TEXT    NOT NULL DEFAULT '{}',   -- JSON
    status         TEXT    NOT NULL DEFAULT 'open'
                   CHECK (status IN ('open','confirmed','false_alarm','fixed')),
    verdict_by     INTEGER REFERENCES users(id),
    verdict_note   TEXT    DEFAULT '',
    created_at     TEXT    NOT NULL DEFAULT (datetime('now')),
    resolved_at    TEXT,
    UNIQUE (translation_id, fingerprint)
);

-- Agreed names and terms per series + language, e.g. Aria -> 艾莉亚 (not 艾丽娅).
CREATE TABLE IF NOT EXISTS glossary_terms (
    id             INTEGER PRIMARY KEY,
    series_id      INTEGER NOT NULL REFERENCES series(id) ON DELETE CASCADE,
    lang           TEXT    NOT NULL REFERENCES languages(code),
    source_term    TEXT    NOT NULL,
    translation    TEXT    NOT NULL,
    wrong_variants TEXT    NOT NULL DEFAULT '',   -- comma list of spellings to flag
    created_by     INTEGER REFERENCES users(id),
    created_at     TEXT    NOT NULL DEFAULT (datetime('now')),
    UNIQUE (series_id, lang, source_term)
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

-- ---------- Activity log (audit trail for moderation + analytics) ----------
CREATE TABLE IF NOT EXISTS logs (
    id         INTEGER PRIMARY KEY,
    user_id    INTEGER REFERENCES users(id) ON DELETE SET NULL,
    team_id    INTEGER REFERENCES teams(id) ON DELETE SET NULL,
    event_type TEXT    NOT NULL,      -- see LOG_EVENTS in app.py
    details    TEXT    DEFAULT '',
    ip_address TEXT,
    created_at TEXT    NOT NULL DEFAULT (datetime('now'))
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
CREATE INDEX IF NOT EXISTS idx_logs_created    ON logs(created_at);
CREATE INDEX IF NOT EXISTS idx_users_email     ON users(email);
