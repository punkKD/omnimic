"""Reset omnimics.db and fill it with demo data.

Demo logins (password for all: omnimics)
  aria  - creator of "Lavender Hollow"
  kai   - translator (has an approved Chinese translation + a pending Malay one)
  demo  - plain reader
"""
import os
import random

from werkzeug.security import generate_password_hash

import app as omni

UP = omni.UPLOADS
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


def write(name, svg):
    os.makedirs(UP, exist_ok=True)
    with open(os.path.join(UP, name), "w", encoding="utf-8") as f:
        f.write(svg)
    return f"/static/uploads/{name}"


def main():
    if os.path.exists(omni.DB_PATH):
        os.remove(omni.DB_PATH)
    conn = omni.init_db()
    conn.execute("PRAGMA foreign_keys = ON")
    c = conn.cursor()
    c.executemany("INSERT INTO languages VALUES (?, ?)", [
        ("en", "English"), ("zh", "中文 Chinese"), ("ms", "Bahasa Melayu"), ("ta", "தமிழ் Tamil"),
        ("ko", "한국어 Korean"), ("ja", "日本語 Japanese"), ("id", "Bahasa Indonesia"),
        ("es", "Español")])
    pw = generate_password_hash("omnimics")
    ids = {}
    for u, name in [("aria", "Aria Stone"), ("kai", "Kai (translator)"), ("demo", "Demo Reader")]:
        ids[u] = c.execute("INSERT INTO users (username, password_hash, display_name) VALUES (?,?,?)",
                           (u, pw, name)).lastrowid

    sid = c.execute(
        "INSERT INTO series (creator_id, title, synopsis, genre, original_lang, cover_url) "
        "VALUES (?,?,?,?,?,?)",
        (ids["aria"], "Lavender Hollow",
         "A girl finds a humming stone in an abandoned quarry, and it starts leading her somewhere.",
         "fantasy", "en", write("cover_lavender.svg", cover_svg("Lavender Hollow", 265)))).lastrowid
    c.execute("INSERT INTO series (creator_id, title, synopsis, genre, original_lang, cover_url, status) "
              "VALUES (?,?,?,?,?,?,?)",
              (ids["aria"], "Granite Hearts", "Two rival stonemasons, one cathedral. Slow-burn romance.",
               "romance", "en", write("cover_granite.svg", cover_svg("Granite Hearts", 330)), "hiatus"))

    for n, (ep_title, panels) in enumerate(STORY, 1):
        eid = c.execute("INSERT INTO episodes (series_id, number, title) VALUES (?,?,?)",
                        (sid, n, ep_title)).lastrowid
        page_ids = []
        for i, (cap, bub, *_rest) in enumerate(panels):
            url = write(f"lh_e{n}_p{i}.svg", panel_svg(cap, bub, 250 + i * 15))
            page_ids.append(c.execute("INSERT INTO pages (episode_id, position, image_url) VALUES (?,?,?)",
                                      (eid, i, url)).lastrowid)
        # Chinese: approved for every episode. Malay: submitted (pending) for episode 1.
        for lang, col, status in [("zh", 2, "approved"), ("ms", 3, "submitted" if n == 1 else None)]:
            if not status:
                continue
            tid = c.execute("INSERT INTO translations (episode_id, lang, translator_id, status, reviewed_at) "
                            "VALUES (?,?,?,?, CASE WHEN ?='approved' THEN datetime('now') END)",
                            (eid, lang, ids["kai"], status, status)).lastrowid
            c.executemany("INSERT INTO translation_blocks (translation_id, page_id, x, y, w, h, text, font_size) "
                          "VALUES (?,?,?,?,?,?,?,?)",
                          [(tid, pid, BUBBLE["x"] + 1, BUBBLE["y"] + 1, BUBBLE["w"] - 2, BUBBLE["h"] - 2,
                            panels[i][col], 18) for i, pid in enumerate(page_ids)])

    fan = c.execute("INSERT INTO series (creator_id, title, synopsis, genre, original_lang, cover_url, "
                    "parent_series_id) VALUES (?,?,?,?,?,?,?)",
                    (ids["kai"], "Hollow Whispers (fan comic)", "A what-if side story set in Lavender Hollow.",
                     "fantasy", "en", write("cover_fan.svg", cover_svg("Hollow Whispers", 285)), sid)).lastrowid
    feid = c.execute("INSERT INTO episodes (series_id, number, title) VALUES (?,1,'What if?')", (fan,)).lastrowid
    for i, (cap, bub, *_r) in enumerate(FAN):
        c.execute("INSERT INTO pages (episode_id, position, image_url) VALUES (?,?,?)",
                  (feid, i, write(f"fan_p{i}.svg", panel_svg(cap, bub, 290))))

    c.execute("INSERT INTO follows VALUES (?, ?)", (ids["demo"], sid))
    c.execute("INSERT INTO comments (episode_id, user_id, body) VALUES (1, ?, 'That glow!! Need ep 2 now')",
              (ids["demo"],))
    conn.commit()
    conn.close()
    print(f"Seeded {omni.DB_PATH}. Logins: aria / kai / demo, password: omnimics")


if __name__ == "__main__":
    main()
