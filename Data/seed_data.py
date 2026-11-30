"""Reset the database and fill it with demo comics, crews, a call with bids, and ratings.

Run with:  python main.py --seed     (or: python -m Data.seed_data)

Demo logins (password for all: omnimics)
  aria   - creator of "Lavender Hollow" (reviews translations)
  kai    - translator, owner of team "Lavender Scans"
  mei    - team member; assigned the proofread stage of a Korean translation
  demo   - reader whose preferred language is Chinese
  admin  - site admin (moderation panel)
  yuki   - freelance Japanese translator with a pending bid on the open Japanese call
  hana, ren - Japanese readers who can do blind comparisons of the bids (and earn coins)
  sora, kenji - Japanese readers who already voted (so the creator sees some results)
"""
import os
import random
import sqlite3

from werkzeug.security import generate_password_hash

from Core.settings import Settings
from Data.DBStorage import DBStorage
from Translation.stages import STAGES
W, H = 800, 1100

STORY = [  # (title, [(panel lines, bubble text, zh, ms), ...])
    ("The Stone That Hums", [
        ("Rain over the old quarry.", "Did you hear that?", "你听到了吗？", "Awak dengar tak?"),
        ("A pebble glows lavender.", "It's... humming.", "它……在嗡嗡作响。", "Ia... berdengung."),
        ("She picks it up.", "Warm. Like it knows me.", "暖暖的。好像认识我。", "Hangat. Macam kenal saya."),
    ]),
    ("Echoes Under Moss", [
        ("The forest path splits.", "Left is home. Right is new.", "左边是家，右边是未知。", "Kiri rumah. Kanan baru."),
        ("The stone pulls right.", "Fine. Just this once.", "好吧，就这一次。", "Baiklah. Sekali ini saja."),
    ]),
]
FAN = [("Kai's sketch", "What if the stone could talk back?", "如果石头会回话呢？", "Kalau batu itu boleh bercakap?")]

# "Fine. Just this once." is deliberately left in English: the automatic checks flag it for mei.
KO = {"Left is home. Right is new.": "왼쪽은 집. 오른쪽은 새로운 곳."}

JA = {"Did you hear that?": "今の、聞こえた？", "It's... humming.": "…ハミングしてる。",
      "Warm. Like it knows me.": "あったかい。私のこと知ってるみたい。"}

BUBBLE = dict(x=12.0, y=8.0, w=58.0, h=16.0)  # % of page — matches the SVG below


def panel_svg(caption, bubble, hue):
    random.seed(caption)
    stones = "".join(
        f'<ellipse cx="{random.randint(40, 760)}" cy="{random.randint(500, 1050)}" '
        f'rx="{random.randint(30, 120)}" ry="{random.randint(20, 70)}" '
        f'fill="hsl({hue},{random.randint(8, 25)}%,{random.randint(22, 40)}%)" opacity=".85"/>'
        for _ in range(9))
    bx, by = W * BUBBLE["x"] / 100, H * BUBBLE["y"] / 100
    bw, bh = W * BUBBLE["w"] / 100, H * BUBBLE["h"] / 100
    return f'''<svg xmlns="http://www.w3.org/2000/svg" viewBox="0 0 {W} {H}" width="{W}" height="{H}">
<defs><linearGradient id="g" x1="0" y1="0" x2="0" y2="1">
<stop offset="0" stop-color="hsl({hue},45%,78%)"/><stop offset="1" stop-color="hsl({hue},20%,18%)"/>
</linearGradient></defs>
<rect width="{W}" height="{H}" fill="url(#g)"/>
<circle cx="560" cy="430" r="70" fill="hsl(270,80%,82%)" opacity=".9"/>
<circle cx="560" cy="430" r="130" fill="hsl(270,80%,82%)" opacity=".15"/>
{stones}
<rect x="{bx}" y="{by}" width="{bw}" height="{bh}" rx="60" fill="#fff" stroke="#222" stroke-width="4"/>
<path d="M{bx + 90} {by + bh - 2} l30 60 l20 -62 z" fill="#fff" stroke="#222" stroke-width="4"/>
<rect x="{bx + 60}" y="{by + bh - 8}" width="100" height="10" fill="#fff"/>
<text x="{bx + bw / 2}" y="{by + bh / 2 + 12}" font-family="Comic Sans MS, Comic Neue, sans-serif"
 font-size="34" text-anchor="middle" fill="#111">{bubble}</text>
<rect x="0" y="{H - 90}" width="{W}" height="90" fill="rgba(20,16,28,.75)"/>
<text x="30" y="{H - 35}" font-family="Georgia, serif" font-size="30" font-style="italic"
 fill="#e9ddff">{caption}</text>
</svg>'''


def cover_svg(title, hue):
    return f'''<svg xmlns="http://www.w3.org/2000/svg" viewBox="0 0 600 800" width="600" height="800">
<defs><radialGradient id="r" cx=".5" cy=".4" r=".8"><stop offset="0" stop-color="hsl({hue},60%,80%)"/>
<stop offset="1" stop-color="hsl({hue},25%,14%)"/></radialGradient></defs>
<rect width="600" height="800" fill="url(#r)"/>
<ellipse cx="300" cy="520" rx="170" ry="110" fill="hsl({hue},15%,30%)"/>
<ellipse cx="300" cy="470" rx="60" ry="45" fill="hsl(270,85%,85%)"/>
<text x="300" y="150" font-family="Georgia, serif" font-size="52" text-anchor="middle" fill="#fff">{title}</text>
</svg>'''


UPLOAD_DIR = None   # set by seed_database()


def write(name, svg):
    os.makedirs(UPLOAD_DIR, exist_ok=True)
    with open(os.path.join(UPLOAD_DIR, name), "w", encoding="utf-8") as f:
        f.write(svg)
    return f"/static/uploads/{name}"


def seed_database(settings: Settings | None = None, verbose: bool = True) -> None:
    global UPLOAD_DIR
    settings = settings or Settings.from_env()
    UPLOAD_DIR = settings.upload_dir
    if os.path.exists(settings.db_path):
        os.remove(settings.db_path)
    DBStorage(settings.db_path, settings.schema_path).create_schema()
    conn = sqlite3.connect(settings.db_path)
    conn.execute("PRAGMA foreign_keys = ON")
    c = conn.cursor()
    c.executemany("INSERT INTO languages VALUES (?, ?)", [
        ("en", "English"), ("zh", "中文 Chinese"), ("ms", "Bahasa Melayu"), ("ta", "தமிழ் Tamil"),
        ("ko", "한국어 Korean"), ("ja", "日本語 Japanese"), ("id", "Bahasa Indonesia"),
        ("es", "Español")])
    pw = generate_password_hash("omnimics")
    ids = {}
    for u, name, role, lang in [("aria", "Aria Stone", "reader", None), ("kai", "Kai", "reader", None),
                                ("mei", "Mei Lin", "reader", None), ("demo", "Demo Reader", "reader", "zh"),
                                ("admin", "Omnimics Admin", "admin", None), ("yuki", "Yuki Tanaka", "reader", "ja"),
                                ("hana", "Hana", "reader", "ja"), ("ren", "Ren", "reader", "ja"),
                                ("sora", "Sora", "reader", "ja"), ("kenji", "Kenji", "reader", "ja")]:
        ids[u] = c.execute("INSERT INTO users (username, email, password_hash, display_name, site_role, preferred_lang, "
                           "last_active) VALUES (?,?,?,?,?,?, datetime('now'))", (u, f"{u}@example.com", pw, name, role, lang)).lastrowid
    # older accounts, so the demo voters can vote (accounts must be 7+ days old)
    c.execute("UPDATE users SET created_at = datetime('now', '-60 days')")
    team = c.execute("INSERT INTO teams (name, description, owner_id) VALUES (?,?,?)",
                     ("Lavender Scans", "We translate cosy fantasy into Chinese and Korean.", ids["kai"])).lastrowid
    c.executemany("INSERT INTO team_members (team_id, user_id, role) VALUES (?,?,?)",
                  [(team, ids["kai"], "owner"), (team, ids["mei"], "member")])

    def add_claim(series_id, lang, status, trial_left, team_id=None, members=()):
        cid = c.execute("INSERT INTO claims (series_id, lang, team_id, status, trial_left) VALUES (?,?,?,?,?)",
                        (series_id, lang, team_id, status, trial_left)).lastrowid
        c.executemany("INSERT INTO claim_members (claim_id, user_id, stage) VALUES (?,?,?)",
                      [(cid, ids[u], st) for u, st in members])
        return cid

    def add_translation(eid, lang, status, stage="qc", team_id=None, assign=None, claim=None,
                        translator="kai", is_sample=0):
        """assign: {stage: username}; stages before `stage` are marked done."""
        tid = c.execute("INSERT INTO translations (episode_id, lang, translator_id, team_id, claim_id, is_sample, "
                        "stage, status, reviewed_at) "
                        "VALUES (?,?,?,?,?,?,?,?, CASE WHEN ?='approved' THEN datetime('now') END)",
                        (eid, lang, ids[translator], team_id, claim, is_sample, stage, status, status)).lastrowid
        finished = status != "draft"
        for st in STAGES:
            done = finished or STAGES.index(st) < STAGES.index(stage)
            who = ids[(assign or {}).get(st, translator)]
            c.execute("INSERT INTO translation_tasks (translation_id, stage, assignee_id, done_by, done_at, skipped) "
                      "VALUES (?,?,?,?,?,?)", (tid, st, who, who if done else None,
                                               "2026-11-30 12:00:00" if done else None, int(done and st == "clean")))
        return tid

    sid = c.execute(
        "INSERT INTO series (creator_id, title, synopsis, genre, original_lang, cover_url) "
        "VALUES (?,?,?,?,?,?)",
        (ids["aria"], "Lavender Hollow",
         "A girl finds a humming stone in an abandoned quarry, and it starts leading her somewhere.",
         "fantasy", "en", write("cover_lavender.svg", cover_svg("Lavender Hollow", 265)))).lastrowid
    gid = c.execute("INSERT INTO series (creator_id, title, synopsis, genre, original_lang, cover_url, status) "
              "VALUES (?,?,?,?,?,?,?)",
              (ids["aria"], "Granite Hearts", "Two rival stonemasons, one cathedral. Slow-burn romance.",
               "romance", "en", write("cover_granite.svg", cover_svg("Granite Hearts", 330)), "hiatus")).lastrowid
    c.executemany("INSERT INTO series_credits VALUES (?,?,?)",
                  [(sid, ids["aria"], "author"), (sid, ids["aria"], "artist"),
                   (gid, ids["aria"], "author"), (gid, ids["mei"], "artist")])

    # Claims: who holds each language of Lavender Hollow.
    crew = [("kai", "all"), ("mei", "all")]
    zh_claim = add_claim(sid, "zh", "active", 0, team, crew)        # passed its trial
    c.execute("UPDATE claims SET release_every_days = 7 WHERE id = ?", (zh_claim,))
    ko_claim = add_claim(sid, "ko", "trial", 3, team, crew)         # just won, on trial
    ms_claim = add_claim(sid, "ms", "trial", 3, None, [("kai", "all")])  # a solo translator
    claim_of = {"zh": zh_claim, "ko": ko_claim, "ms": ms_claim}
    ep_ids = []

    for n, (ep_title, panels) in enumerate(STORY, 1):
        eid = c.execute("INSERT INTO episodes (series_id, number, title) VALUES (?,?,?)",
                        (sid, n, ep_title)).lastrowid
        ep_ids.append(eid)
        page_ids = []
        for i, (cap, bub, *_rest) in enumerate(panels):
            url = write(f"lh_e{n}_p{i}.svg", panel_svg(cap, bub, 250 + i * 15))
            page_ids.append(c.execute("INSERT INTO pages (episode_id, position, image_url) VALUES (?,?,?)",
                                      (eid, i, url)).lastrowid)
        # Chinese: approved (team job). Malay: waiting for review on ep 1.
        # Korean: ep 2 is mid-pipeline at proofread, assigned to mei.
        plan = [("zh", 2, add_translation(eid, "zh", "approved", team_id=team, claim=zh_claim))]
        if n == 1:
            plan.append(("ms", 3, add_translation(eid, "ms", "submitted", claim=ms_claim)))
        else:
            plan.append(("ko", None, add_translation(eid, "ko", "draft", stage="proofread", team_id=team,
                                                     assign={"proofread": "mei", "qc": "mei"}, claim=ko_claim)))
        if n == 1:  # yuki's sample for the open Japanese call (never shown to readers)
            plan.append(("ja", 4, add_translation(eid, "ja", "submitted", translator="yuki", is_sample=1)))
        for lang, col, tid in plan:
            texts = [(p[col] if col < len(p) else JA.get(p[1], p[1])) if col else KO.get(p[1], p[1]) for p in panels]
            c.executemany("INSERT INTO translation_blocks (translation_id, page_id, x, y, w, h, text, font_size) "
                          "VALUES (?,?,?,?,?,?,?,?)",
                          [(tid, pid, BUBBLE["x"] + 1, BUBBLE["y"] + 1, BUBBLE["w"] - 2, BUBBLE["h"] - 2,
                            texts[i], 18) for i, pid in enumerate(page_ids)])

    fan = c.execute("INSERT INTO series (creator_id, title, synopsis, genre, original_lang, cover_url, "
                    "parent_series_id) VALUES (?,?,?,?,?,?,?)",
                    (ids["kai"], "Hollow Whispers (fan comic)", "A what-if side story set in Lavender Hollow.",
                     "fantasy", "en", write("cover_fan.svg", cover_svg("Hollow Whispers", 285)), sid)).lastrowid
    feid = c.execute("INSERT INTO episodes (series_id, number, title) VALUES (?,1,'What if?')", (fan,)).lastrowid
    for i, (cap, bub, *_r) in enumerate(FAN):
        c.execute("INSERT INTO pages (episode_id, position, image_url) VALUES (?,?,?)",
                  (feid, i, write(f"fan_p{i}.svg", panel_svg(cap, bub, 290))))

    c.execute("INSERT INTO series_credits VALUES (?,?,?)", (fan, ids["kai"], "author"))

    # An open call for Japanese, with two bids: yuki (solo, made a sample for this call)
    # and Lavender Scans (team, showing their approved Chinese work as a portfolio sample).
    call = c.execute("INSERT INTO recruitment_calls (series_id, lang, mode, sample_episode_id, description, created_by) "
                     "VALUES (?,?,?,?,?,?)", (sid, "ja", "either", ep_ids[0],
                                              "Looking for a Japanese crew. Please sample episode 1.", ids["aria"])).lastrowid
    ja_sample = c.execute("SELECT id FROM translations WHERE lang = 'ja' AND is_sample = 1").fetchone()[0]
    zh_ep1 = c.execute("SELECT id FROM translations WHERE lang = 'zh' AND claim_id = ? ORDER BY id LIMIT 1",
                       (zh_claim,)).fetchone()[0]
    c.execute("INSERT INTO bids (call_id, bidder_id, roles, message, rate, sample_translation_id, sample_note, allow_decoys) "
              "VALUES (?,?,?,?,?,?,?,1)", (call, ids["yuki"], "translate,typeset,proofread,qc",
                                         "Native Japanese speaker, 3 years of fan translation.", "SGD 20 / episode",
                                         ja_sample, "Episode 1, as requested."))
    c.execute("INSERT INTO bids (call_id, bidder_id, team_id, roles, message, rate, sample_translation_id, sample_note, allow_decoys) "
              "VALUES (?,?,?,?,?,?,?,?,1)", (call, ids["kai"], team, ",".join(STAGES),
                                           "We already do your Chinese edition.", "SGD 45 / episode",
                                           zh_ep1, "Our approved Chinese ep 1 (we're adding a JP member)."))

    # Blind comparisons already answered by two other Japanese readers: 2 to 0 for yuki's sample (bid 1).
    for voter, choice in [("sora", "left"), ("kenji", "left")]:
        c.execute("INSERT INTO comparison_prompts (call_id, voter_id, left_bid_id, right_bid_id, choice, weight, answered_at) "
                  "VALUES (?,?,1,2,?,1.0, datetime('now'))", (call, ids[voter], choice))

    # Glossary: the agreed Chinese name for Aria, and a misspelling to catch.
    c.execute("INSERT INTO glossary_terms (series_id, lang, source_term, translation, wrong_variants, created_by) "
              "VALUES (?,?,?,?,?,?)", (sid, "zh", "Aria", "艾莉亚", "艾丽娅,阿莉娅", ids["kai"]))

    # Hidden end-of-chapter ratings on the Chinese edition (mei's is a crew vote: kept but not counted).
    for u, stars, tags in [("demo", 5, ""), ("yuki", 3, "unnatural"), ("mei", 5, "")]:
        c.execute("INSERT INTO translation_ratings (translation_id, user_id, stars, tags, is_crew) VALUES (?,?,?,?,?)",
                  (zh_ep1, ids[u], stars, tags, int(u in ("kai", "mei"))))
    c.execute("INSERT INTO follows VALUES (?, ?)", (ids["demo"], sid))
    c.execute("INSERT INTO comments (episode_id, user_id, body) VALUES (1, ?, 'That glow!! Need ep 2 now')",
              (ids["demo"],))
    conn.commit()
    conn.close()
    if verbose:
        print(f"Seeded {settings.db_path}. Logins: aria / kai / mei / demo / admin / yuki / hana / ren (+ sora, kenji), password: omnimics")


if __name__ == "__main__":
    seed_database()
