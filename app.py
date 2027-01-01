import datetime
import hashlib
import hmac
import os
import sqlite3
import time

from flask import Flask, jsonify, make_response, render_template_string, request

app = Flask(__name__, static_folder="static", static_url_path="/static")
DB_PATH = os.path.join(os.path.dirname(__file__), "addflex.db")

SEASON_NAME = "Season 1"
OWNER_HANDLE = "qazwsx6x6"
OWNER_SECRET = os.environ.get("OWNER_SECRET", "change-this-owner-secret")
COOKIE_NAME = "addflex_session"
RESERVED_WORDS = {"admin", "mod", "moderator", "staff", "official", "support", "king"}

CATALOG_TAGS = [
    ("proman", "ProMan", 2000, 10),
    ("ultrafast", "UltraFast", 2200, 10),
    ("superman", "SuperMan", 2500, 10),
    ("ironman", "IronMan", 2800, 10),
    ("spiderman", "SpiderMan", 3000, 10),
    ("legend", "Legend", 3500, 10),
    ("addgod", "AddGod", 4200, 10),
    ("ultrapro", "UltraPro", 5000, 10),
    ("millionear", "Millionear", 6500, 10),
    ("richpro", "RichPro", 8500, 1),
]


def get_db():
    conn = sqlite3.connect(DB_PATH)
    conn.row_factory = sqlite3.Row
    return conn


def sign_token(user_id: str, is_owner: bool) -> str:
    payload = f"{user_id}|{1 if is_owner else 0}"
    sig = hmac.new(OWNER_SECRET.encode("utf-8"), payload.encode("utf-8"), hashlib.sha256).hexdigest()
    return f"{payload}|{sig}"


def verify_token(token: str):
    if not token or token.count("|") != 2:
        return None
    user_id, owner_flag, sig = token.split("|")
    payload = f"{user_id}|{owner_flag}"
    expected = hmac.new(OWNER_SECRET.encode("utf-8"), payload.encode("utf-8"), hashlib.sha256).hexdigest()
    if not hmac.compare_digest(sig, expected):
        return None
    return user_id, owner_flag == "1"


def ensure_column(conn, table: str, col: str, definition: str):
    cols = [r[1] for r in conn.execute(f"PRAGMA table_info({table})").fetchall()]
    if col not in cols:
        conn.execute(f"ALTER TABLE {table} ADD COLUMN {col} {definition}")


def init_db():
    conn = get_db()
    cur = conn.cursor()
    cur.execute(
        """
        CREATE TABLE IF NOT EXISTS users (
            user_id TEXT PRIMARY KEY,
            display_name TEXT NOT NULL,
            handle TEXT NOT NULL UNIQUE,
            logo_url TEXT DEFAULT '/static/logo.png',
            active_tag TEXT DEFAULT 'Rookie',
            balance INTEGER NOT NULL DEFAULT 100,
            escrow INTEGER NOT NULL DEFAULT 0,
            burned INTEGER NOT NULL DEFAULT 0,
            score INTEGER NOT NULL DEFAULT 0,
            room TEXT DEFAULT '',
            last_daily_day TEXT DEFAULT '',
            last_ad_ts INTEGER NOT NULL DEFAULT 0,
            created_ts INTEGER NOT NULL
        )
        """
    )
    ensure_column(conn, "users", "logo_url", "TEXT DEFAULT '/static/logo.png'")
    ensure_column(conn, "users", "active_tag", "TEXT DEFAULT 'Rookie'")

    cur.execute(
        """
        CREATE TABLE IF NOT EXISTS ledger (
            id INTEGER PRIMARY KEY AUTOINCREMENT,
            user_id TEXT NOT NULL,
            kind TEXT NOT NULL,
            delta INTEGER NOT NULL,
            balance_after INTEGER NOT NULL,
            escrow_after INTEGER NOT NULL DEFAULT 0,
            burned_after INTEGER NOT NULL DEFAULT 0,
            note TEXT NOT NULL,
            created_ts INTEGER NOT NULL
        )
        """
    )
    cur.execute(
        """
        CREATE TABLE IF NOT EXISTS titles (
            tag_key TEXT PRIMARY KEY,
            tag_name TEXT NOT NULL,
            price INTEGER NOT NULL,
            max_copies INTEGER NOT NULL DEFAULT 10,
            copies_sold INTEGER NOT NULL DEFAULT 0,
            owner_user_id TEXT DEFAULT ''
        )
        """
    )
    cur.execute(
        """
        CREATE TABLE IF NOT EXISTS auctions (
            id INTEGER PRIMARY KEY AUTOINCREMENT,
            title_name TEXT NOT NULL,
            seller_user_id TEXT NOT NULL,
            highest_bid INTEGER NOT NULL,
            highest_bidder_id TEXT DEFAULT '',
            status TEXT NOT NULL DEFAULT 'open',
            created_ts INTEGER NOT NULL
        )
        """
    )
    cur.execute(
        """
        CREATE TABLE IF NOT EXISTS photos (
            id INTEGER PRIMARY KEY AUTOINCREMENT,
            user_id TEXT NOT NULL,
            caption TEXT NOT NULL,
            size_kb INTEGER NOT NULL,
            boosted_until INTEGER NOT NULL DEFAULT 0,
            created_ts INTEGER NOT NULL
        )
        """
    )
    cur.execute(
        """
        CREATE TABLE IF NOT EXISTS posts (
            id INTEGER PRIMARY KEY AUTOINCREMENT,
            author_user_id TEXT NOT NULL,
            content TEXT NOT NULL,
            created_ts INTEGER NOT NULL,
            updated_ts INTEGER NOT NULL
        )
        """
    )
    cur.execute(
        """
        CREATE TABLE IF NOT EXISTS comments (
            id INTEGER PRIMARY KEY AUTOINCREMENT,
            post_id INTEGER NOT NULL,
            parent_comment_id INTEGER,
            author_user_id TEXT NOT NULL,
            content TEXT NOT NULL,
            created_ts INTEGER NOT NULL,
            updated_ts INTEGER NOT NULL
        )
        """
    )
    cur.execute(
        """
        CREATE TABLE IF NOT EXISTS reactions (
            id INTEGER PRIMARY KEY AUTOINCREMENT,
            target_type TEXT NOT NULL,
            target_id INTEGER NOT NULL,
            user_id TEXT NOT NULL,
            kind TEXT NOT NULL,
            UNIQUE(target_type, target_id, user_id)
        )
        """
    )

    for key, name, price, max_copies in CATALOG_TAGS:
        cur.execute(
            """
            INSERT OR IGNORE INTO titles (tag_key, tag_name, price, max_copies, copies_sold, owner_user_id)
            VALUES (?, ?, ?, ?, 0, '')
            """,
            (key, name, price, max_copies),
        )
        cur.execute("UPDATE titles SET price = ? WHERE tag_key = ? AND price < ?", (price, key, price))

    if cur.execute("SELECT COUNT(*) FROM auctions").fetchone()[0] == 0:
        cur.execute(
            """
            INSERT INTO auctions (title_name, seller_user_id, highest_bid, highest_bidder_id, status, created_ts)
            VALUES ('AddKing #1 Crown', 'system', 2500, '', 'open', ?)
            """,
            (int(time.time()),),
        )
    conn.commit()
    conn.close()


init_db()


def add_ledger(conn, user_id: str, kind: str, delta: int, bal: int, escrow: int, burned: int, note: str):
    conn.execute(
        """
        INSERT INTO ledger (user_id, kind, delta, balance_after, escrow_after, burned_after, note, created_ts)
        VALUES (?, ?, ?, ?, ?, ?, ?, ?)
        """,
        (user_id, kind, delta, bal, escrow, burned, note, int(time.time())),
    )


def is_owner_handle_str(h: str) -> bool:
    return (h or "").strip().lower() == OWNER_HANDLE.lower()


def sanitize_logo(url: str) -> str:
    val = (url or "").strip()
    if not val:
        return "/static/logo.png"
    if val.startswith("/static/") or val.startswith("https://") or val.startswith("http://"):
        return val[:300]
    if val.startswith("data:image/") and len(val) <= 350_000:
        return val
    return "/static/logo.png"


def serialize_user(row, is_verified_owner: bool):
    if not row:
        return None
    owner_h = is_owner_handle_str(row["handle"])
    return {
        "user_id": row["user_id"],
        "display_name": "" if owner_h else row["display_name"],
        "handle": row["handle"],
        "logo_url": sanitize_logo(row["logo_url"] if "logo_url" in row.keys() else "/static/logo.png"),
        "active_tag": row["active_tag"] if "active_tag" in row.keys() else "Rookie",
        "balance": row["balance"],
        "escrow": row["escrow"],
        "burned": row["burned"],
        "score": row["score"],
        "room": row["room"] or "",
        "is_owner_handle": owner_h,
        "is_verified_owner": owner_h and is_verified_owner,
    }


def get_session():
    return verify_token(request.cookies.get(COOKIE_NAME, ""))


def json_with_cookie(payload, user_id=None, is_owner=False, clear=False):
    resp = make_response(jsonify(payload))
    if clear:
        resp.delete_cookie(COOKIE_NAME, path="/")
    elif user_id:
        resp.set_cookie(
            COOKIE_NAME,
            sign_token(user_id, is_owner),
            httponly=True,
            samesite="Lax",
            path="/",
            max_age=60 * 60 * 24 * 30,
        )
    return resp


def reaction_counts(conn, target_type: str, target_id: int, current_user_id: str):
    rows = conn.execute(
        "SELECT user_id, kind FROM reactions WHERE target_type = ? AND target_id = ?",
        (target_type, target_id),
    ).fetchall()
    likes = sum(1 for r in rows if r["kind"] == "like")
    dislikes = sum(1 for r in rows if r["kind"] == "dislike")
    mine = next((r["kind"] for r in rows if r["user_id"] == current_user_id), "")
    return likes, dislikes, mine


def build_state_payload(session_info):
    conn = get_db()
    user_row = None
    is_verified_owner = False
    current_uid = ""
    if session_info:
        user_id, is_verified_owner = session_info
        row = conn.execute("SELECT * FROM users WHERE user_id = ?", (user_id,)).fetchone()
        if row:
            user_row = row
            current_uid = row["user_id"]
            if not is_owner_handle_str(row["handle"]):
                is_verified_owner = False

    user_map = {r["user_id"]: dict(r) for r in conn.execute("SELECT * FROM users").fetchall()}

    titles = []
    for r in conn.execute("SELECT * FROM titles ORDER BY price ASC").fetchall():
        owner_u = user_map.get(r["owner_user_id"])
        titles.append(
            {
                "tag_key": r["tag_key"],
                "tag_name": r["tag_name"],
                "price": r["price"],
                "max_copies": r["max_copies"],
                "copies_sold": r["copies_sold"],
                "owner_handle": owner_u["handle"] if owner_u else "",
            }
        )

    auctions = []
    for a in conn.execute("SELECT * FROM auctions ORDER BY id DESC LIMIT 12").fetchall():
        bidder = user_map.get(a["highest_bidder_id"])
        auctions.append(
            {
                "id": a["id"],
                "title_name": a["title_name"],
                "highest_bid": a["highest_bid"],
                "highest_bidder_handle": bidder["handle"] if bidder else "",
                "status": a["status"],
            }
        )

    non_owner_rows = [
        r for r in conn.execute("SELECT * FROM users ORDER BY score DESC, balance DESC LIMIT 30").fetchall()
        if not is_owner_handle_str(r["handle"])
    ]
    leaderboard = [
        {
            "display_name": r["display_name"] or r["user_id"],
            "logo_url": sanitize_logo(r["logo_url"] if "logo_url" in r.keys() else "/static/logo.png"),
            "active_tag": r["active_tag"] if "active_tag" in r.keys() else "Rookie",
            "score": r["score"],
            "balance": r["balance"],
            "escrow": r["escrow"],
        }
        for r in non_owner_rows[:20]
    ]
    king_name = leaderboard[0]["display_name"] if leaderboard else ""

    now = int(time.time())
    photos = []
    for p in conn.execute(
        "SELECT * FROM photos ORDER BY CASE WHEN boosted_until > ? THEN 1 ELSE 0 END DESC, id DESC LIMIT 25",
        (now,),
    ).fetchall():
        u = user_map.get(p["user_id"])
        photos.append(
            {
                "id": p["id"],
                "handle": u["handle"] if u else "unknown",
                "display_name": "" if (u and is_owner_handle_str(u["handle"])) else (u["display_name"] if u else "unknown"),
                "is_owner": bool(u and is_owner_handle_str(u["handle"])),
                "caption": p["caption"],
                "size_kb": p["size_kb"],
                "boosted": p["boosted_until"] > now,
            }
        )

    posts = []
    for po in conn.execute("SELECT * FROM posts ORDER BY id DESC LIMIT 30").fetchall():
        au = user_map.get(po["author_user_id"])
        p_likes, p_dislikes, p_mine = reaction_counts(conn, "post", po["id"], current_uid)

        raw_comments = conn.execute(
            "SELECT * FROM comments WHERE post_id = ? ORDER BY id ASC",
            (po["id"],),
        ).fetchall()
        replies_by_parent = {}
        top_comments = []
        for c in raw_comments:
            cu = user_map.get(c["author_user_id"])
            c_likes, c_dislikes, c_mine = reaction_counts(conn, "comment", c["id"], current_uid)
            item = {
                "id": c["id"],
                "post_id": c["post_id"],
                "parent_comment_id": c["parent_comment_id"],
                "author_user_id": c["author_user_id"],
                "author_name": "OWNER" if (cu and is_owner_handle_str(cu["handle"])) else (cu["display_name"] if cu else "Member"),
                "author_logo": sanitize_logo(cu["logo_url"] if cu else "/static/logo.png"),
                "is_owner": bool(cu and is_owner_handle_str(cu["handle"])),
                "content": c["content"],
                "edited": c["updated_ts"] > c["created_ts"],
                "can_edit": current_uid == c["author_user_id"],
                "likes": c_likes,
                "dislikes": c_dislikes,
                "my_reaction": c_mine,
                "replies": [],
            }
            if c["parent_comment_id"]:
                replies_by_parent.setdefault(c["parent_comment_id"], []).append(item)
            else:
                top_comments.append(item)

        for tc in top_comments:
            tc["replies"] = replies_by_parent.get(tc["id"], [])

        posts.append(
            {
                "id": po["id"],
                "author_user_id": po["author_user_id"],
                "author_name": "OWNER" if (au and is_owner_handle_str(au["handle"])) else (au["display_name"] if au else "Member"),
                "author_logo": sanitize_logo(au["logo_url"] if au else "/static/logo.png"),
                "author_tag": au["active_tag"] if au else "Rookie",
                "is_owner": bool(au and is_owner_handle_str(au["handle"])),
                "content": po["content"],
                "edited": po["updated_ts"] > po["created_ts"],
                "can_edit": current_uid == po["author_user_id"],
                "likes": p_likes,
                "dislikes": p_dislikes,
                "my_reaction": p_mine,
                "comments": top_comments,
            }
        )

    ledger = (
        [dict(r) for r in conn.execute("SELECT * FROM ledger WHERE user_id = ? ORDER BY id DESC LIMIT 40", (user_row["user_id"],)).fetchall()]
        if user_row
        else []
    )
    conn.close()

    return {
        "ok": True,
        "season": SEASON_NAME,
        "king_name": king_name,
        "user": serialize_user(user_row, is_verified_owner),
        "titles": titles,
        "auctions": auctions,
        "leaderboard": leaderboard,
        "photos": photos,
        "posts": posts,
        "ledger": ledger,
    }


HTML_PAGE = """<!doctype html>
<html lang="en">
<head>
  <meta charset="utf-8" />
  <meta name="viewport" content="width=device-width, initial-scale=1, maximum-scale=1" />
  <title>AddFlex Arena</title>
  <link rel="icon" href="/static/logo.png" />
  <style>
    :root {
      --bg: #070b16;
      --card: rgba(17, 26, 51, 0.9);
      --card2: rgba(25, 39, 75, 0.92);
      --text: #f1f5ff;
      --muted: #98a8cc;
      --accent: #2563eb;
      --green: #16a34a;
      --orange: #ea580c;
      --red: #dc2626;
      --gold: #eab308;
      --border: rgba(255,255,255,0.13);
    }
    * { box-sizing: border-box; -webkit-tap-highlight-color: transparent; }
    body {
      margin: 0;
      font-family: Inter, system-ui, -apple-system, Segoe UI, Roboto, sans-serif;
      background: radial-gradient(circle at 15% 0%, #1d4ed8 0%, #0d152b 38%, var(--bg) 78%);
      background-attachment: fixed;
      color: var(--text);
      font-size: 15px;
      line-height: 1.45;
      padding-bottom: 88px;
    }
    @keyframes floatGlow {
      0%, 100% { transform: translateY(0); box-shadow: 0 8px 24px rgba(37,99,235,0.32); }
      50% { transform: translateY(-2px); box-shadow: 0 14px 32px rgba(234,88,12,0.38); }
    }
    @keyframes popIn {
      from { opacity: 0; transform: translateY(10px) scale(0.985); }
      to { opacity: 1; transform: translateY(0) scale(1); }
    }
    @keyframes pulseRing {
      0% { box-shadow: 0 0 0 0 rgba(59,130,246,0.65); }
      100% { box-shadow: 0 0 0 14px rgba(59,130,246,0); }
    }
    .wrap { max-width: 1220px; margin: 0 auto; padding: 14px; }
    header {
      display: flex; flex-wrap: wrap; align-items: center; justify-content: space-between;
      gap: 12px; background: var(--card); backdrop-filter: blur(12px);
      border: 1px solid var(--border); border-radius: 18px; padding: 12px 16px;
      margin-bottom: 14px; animation: popIn 0.35s ease;
    }
    .brand { display: flex; align-items: center; gap: 12px; }
    .logo-pill {
      background: #ffffff; padding: 6px 12px; border-radius: 12px;
      display: inline-flex; align-items: center; animation: floatGlow 4s ease-in-out infinite;
    }
    .logo-pill img { height: 38px; width: auto; object-fit: contain; display: block; }
    .avatar {
      width: 36px; height: 36px; border-radius: 10px; object-fit: cover;
      border: 1px solid rgba(255,255,255,0.28); background: #fff; flex-shrink: 0;
    }
    .avatar-sm { width: 26px; height: 26px; border-radius: 8px; object-fit: cover; background: #fff; flex-shrink: 0; }
    .brand h1 { margin: 0; font-size: 21px; }
    .brand small { color: var(--muted); display: block; font-size: 12px; }
    .badge-owner-3d {
      display: inline-block; padding: 4px 12px; border-radius: 999px;
      font-weight: 900; font-size: 12px; letter-spacing: 0.09em; color: #fff;
      background: linear-gradient(180deg, #fb923c 0%, #ea580c 58%, #9a3412 100%);
      box-shadow: 0 4px 0 #7c2d12, 0 8px 18px rgba(234,88,12,0.5);
      text-transform: uppercase;
    }
    .badge-king {
      display: inline-block; padding: 2px 8px; border-radius: 999px; font-size: 11px;
      font-weight: 800; background: rgba(234,179,8,0.2); color: #fde047; border: 1px solid rgba(234,179,8,0.5);
    }
    .badge-tag {
      display: inline-block; padding: 2px 8px; border-radius: 999px; font-size: 11px;
      font-weight: 700; background: rgba(59,130,246,0.22); color: #93c5fd; border: 1px solid rgba(59,130,246,0.45);
    }
    .btn {
      position: relative; overflow: hidden;
      border: 0; border-radius: 12px; padding: 10px 15px; font-weight: 800;
      font-size: 14px; cursor: pointer; color: #fff;
      background: linear-gradient(180deg, #3b82f6 0%, #1d4ed8 100%);
      box-shadow: 0 4px 0 #1e3a8a, 0 8px 18px rgba(37,99,235,0.35);
      transition: transform 0.12s cubic-bezier(.2,.8,.2,1), filter 0.15s ease;
    }
    .btn::after {
      content: ""; position: absolute; inset: 0;
      background: linear-gradient(120deg, transparent 20%, rgba(255,255,255,0.28) 50%, transparent 80%);
      transform: translateX(-140%); transition: transform 0.45s ease;
    }
    .btn:hover::after { transform: translateX(140%); }
    .btn:hover { filter: brightness(1.08); transform: translateY(-1px); }
    .btn:active { transform: translateY(3px) scale(0.96); box-shadow: 0 1px 0 #0f172a; }
    .btn-green { background: linear-gradient(180deg, #22c55e 0%, #15803d 100%); box-shadow: 0 4px 0 #14532d, 0 8px 18px rgba(22,163,74,0.35); }
    .btn-orange { background: linear-gradient(180deg, #fb923c 0%, #c2410c 100%); box-shadow: 0 4px 0 #7c2d12, 0 8px 18px rgba(234,88,12,0.35); }
    .btn-red { background: linear-gradient(180deg, #ef4444 0%, #b91c1c 100%); box-shadow: 0 4px 0 #7f1d1d, 0 8px 18px rgba(220,38,38,0.35); }
    .btn-ghost { background: var(--card2); border: 1px solid var(--border); box-shadow: 0 3px 0 rgba(0,0,0,0.45); }
    .btn-sm { padding: 6px 10px; font-size: 12px; border-radius: 9px; }
    .btn-8-3d {
      background: linear-gradient(180deg, #60a5fa 0%, #2563eb 60%, #1e3a8a 100%);
      box-shadow: 0 4px 0 #172554, 0 8px 22px rgba(37,99,235,0.65);
      min-width: 56px; font-size: 16px; animation: pulseRing 2.2s infinite;
    }
    .card {
      background: var(--card); backdrop-filter: blur(10px);
      border: 1px solid var(--border); border-radius: 18px; padding: 16px;
      margin-bottom: 14px; animation: popIn 0.3s ease;
    }
    .card h2 { margin: 0 0 12px; font-size: 18px; }
    .grid { display: grid; grid-template-columns: repeat(2, minmax(0, 1fr)); gap: 14px; }
    .row { display: flex; flex-wrap: wrap; gap: 10px; align-items: center; }
    input, textarea {
      background: var(--card2); color: var(--text); border: 1px solid var(--border);
      border-radius: 11px; padding: 10px 12px; font-size: 14px; outline: none; font-family: inherit;
    }
    .stats { display: grid; grid-template-columns: repeat(4, 1fr); gap: 10px; margin-top: 12px; }
    .stat { background: var(--card2); border-radius: 12px; padding: 11px 12px; border: 1px solid var(--border); }
    .stat .k { color: var(--muted); font-size: 12px; }
    .stat .v { font-size: 20px; font-weight: 800; margin-top: 2px; }
    .table-wrap { overflow-x: auto; }
    table { width: 100%; border-collapse: collapse; font-size: 14px; }
    th, td { text-align: left; padding: 8px 6px; border-bottom: 1px solid var(--border); white-space: nowrap; }
    th { color: var(--muted); font-size: 12px; }
    .post-box { background: var(--card2); border: 1px solid var(--border); border-radius: 14px; padding: 12px; margin-bottom: 12px; }
    .comment-box { margin-top: 8px; padding: 8px 10px; border-left: 2px solid #3b82f6; background: rgba(15,23,42,0.55); border-radius: 8px; }
    .reply-box { margin-top: 6px; margin-left: 18px; padding: 6px 9px; border-left: 2px solid #fb923c; background: rgba(30,41,59,0.55); border-radius: 8px; }
    .ad-overlay, .modal-backdrop {
      position: fixed; inset: 0; background: rgba(2,6,23,0.88);
      display: none; align-items: center; justify-content: center; padding: 16px; z-index: 60;
    }
    .ad-box, .modal {
      width: 100%; max-width: 460px; background: var(--card); border: 1px solid var(--border);
      border-radius: 20px; padding: 22px;
    }
    .modal label { display: block; font-size: 13px; color: var(--muted); margin: 10px 0 4px; }
    .modal input { width: 100%; }
    #toast {
      position: fixed; right: 16px; bottom: 78px; max-width: 350px;
      background: #0f172a; border: 1px solid rgba(255,255,255,0.25);
      padding: 12px 16px; border-radius: 12px; display: none; z-index: 70;
    }
    .mobile-nav {
      display: none; position: fixed; left: 0; right: 0; bottom: 0;
      background: rgba(10,16,34,0.96); backdrop-filter: blur(14px);
      border-top: 1px solid var(--border); padding: 8px 6px; z-index: 45;
      justify-content: space-around; gap: 4px;
    }
    .mobile-nav button {
      flex: 1; background: transparent; color: var(--muted); border: 0;
      font-size: 12px; font-weight: 700; padding: 8px 4px; border-radius: 10px;
    }
    .mobile-nav button.active { background: var(--card2); color: #fff; }
    @media (max-width: 820px) {
      .grid { grid-template-columns: 1fr; }
      .stats { grid-template-columns: repeat(2, 1fr); }
      .mobile-nav { display: flex; }
      .tab-panel.hidden-mobile { display: none; }
    }
  </style>
</head>
<body>
  <div class="wrap">
    <header>
      <div class="brand">
        <div class="logo-pill"><img src="/static/logo.png" alt="AddFlex Logo" /></div>
        <div>
          <h1>AddFlex Arena</h1>
          <small>ADCON &bull; 1s = 1 ADCON &bull; Min Tag 2000 &bull; {{ season }}</small>
        </div>
      </div>
      <div class="row" id="headerActions"></div>
    </header>

    <section class="card tab-panel" data-tab="arena" id="profileCard">
      <div class="row" style="justify-content:space-between;">
        <div class="row">
          <img id="userLogoImg" class="avatar" src="/static/logo.png" alt="ID Logo" />
          <div id="identityDisplay" style="font-size:18px;font-weight:800;">Not signed in</div>
          <span id="ownerBadgeSlot"></span>
          <span id="kingBadgeSlot"></span>
          <span id="tagBadgeSlot"></span>
        </div>
        <div class="row">
          <button class="btn btn-green" onclick="claimDaily()">Daily (+250)</button>
          <button class="btn btn-orange" onclick="startAdFlow()">Watch Ad (1s=1)</button>
          <button class="btn" onclick="setRoom('room_1')">Join room_1</button>
          <button class="btn btn-red" onclick="setRoom('')">Leave Room</button>
        </div>
      </div>

      <div class="row" style="margin-top:12px;">
        <input id="logoUrlInp" placeholder="Logo URL ya image file upload..." style="flex:1;min-width:190px;" />
        <input id="logoFileInp" type="file" accept="image/*" style="max-width:210px;" />
        <button class="btn btn-ghost btn-sm" onclick="saveLogo()">Save Logo</button>
      </div>

      <div class="stats">
        <div class="stat"><div class="k">Balance</div><div class="v" id="stBalance">0</div></div>
        <div class="stat"><div class="k">Escrow</div><div class="v" id="stEscrow">0</div></div>
        <div class="stat"><div class="k">Burned</div><div class="v" id="stBurned">0</div></div>
        <div class="stat"><div class="k">Score / Room</div><div class="v" id="stScoreRoom">0 / -</div></div>
      </div>
    </section>

    <div class="grid">
      <section class="card tab-panel" data-tab="market">
        <h2>Title Market (Min 2000 ADCON)</h2>
        <div class="table-wrap">
          <table>
            <thead><tr><th>Tag</th><th>Price</th><th>Sold</th><th>Owner</th><th>Action</th></tr></thead>
            <tbody id="titlesBody"><tr><td colspan="5">Loading...</td></tr></tbody>
          </table>
        </div>
      </section>

      <section class="card tab-panel" data-tab="arena">
        <h2>Leaderboard (Owner Hidden)</h2>
        <div class="table-wrap">
          <table>
            <thead><tr><th>#</th><th>Player</th><th>Tag</th><th>ADCON</th></tr></thead>
            <tbody id="leaderBody"><tr><td colspan="4">Loading...</td></tr></tbody>
          </table>
        </div>
      </section>
    </div>

    <section class="card tab-panel" data-tab="market">
      <h2>Live Auctions</h2>
      <div class="row" style="margin-bottom:10px;">
        <input id="auctionTitle" placeholder="New auction title..." style="flex:1;min-width:160px;" />
        <input id="auctionStart" type="number" value="2000" min="2000" style="width:120px;" />
        <button class="btn" onclick="createAuction()">Create Auction</button>
      </div>
      <div class="table-wrap">
        <table>
          <thead><tr><th>Item</th><th>Highest Bid</th><th>Bidder</th><th>Action</th></tr></thead>
          <tbody id="auctionsBody"><tr><td colspan="4">Loading...</td></tr></tbody>
        </table>
      </div>
    </section>

    <section class="card tab-panel" data-tab="feed">
      <h2>Social Arena (Edit / Delete / Like / Dislike / Reply)</h2>
      <div class="row" style="margin-bottom:12px;">
        <input id="postInput" placeholder="Kuch flex ya comment likho..." style="flex:1;min-width:200px;" />
        <button class="btn btn-green" onclick="createPost()">Post</button>
      </div>
      <div id="postsList">Loading...</div>
    </section>

    <div class="grid">
      <section class="card tab-panel" data-tab="feed">
        <h2>Photo Upload &amp; Feed (&le;400 KB)</h2>
        <div class="row" style="margin-bottom:12px;">
          <input id="photoCaption" placeholder="Caption..." style="flex:1;min-width:150px;" />
          <input id="photoKb" type="number" value="220" min="10" max="400" style="width:90px;" />
          <button class="btn btn-green" onclick="uploadPhoto()">Upload</button>
        </div>
        <div id="photosList">Loading...</div>
      </section>

      <section class="card tab-panel" data-tab="ledger">
        <div class="row" style="justify-content:space-between;margin-bottom:10px;">
          <h2 style="margin:0;">Ledger</h2>
          <button class="btn btn-ghost btn-sm" id="ledgerToggleBtn" onclick="toggleLedger()">Open Ledger</button>
        </div>
        <div id="ledgerContainer" style="display:none;">
          <div class="table-wrap">
            <table>
              <thead><tr><th>Kind</th><th>Delta</th><th>Bal</th><th>Note</th></tr></thead>
              <tbody id="ledgerBody"><tr><td colspan="4">Closed</td></tr></tbody>
            </table>
          </div>
        </div>
      </section>
    </div>
  </div>

  <nav class="mobile-nav" aria-label="Mobile Navigation">
    <button class="active" data-nav="arena" onclick="switchMobileTab('arena')">Arena</button>
    <button data-nav="market" onclick="switchMobileTab('market')">Market</button>
    <button data-nav="feed" onclick="switchMobileTab('feed')">Feed</button>
    <button data-nav="ledger" onclick="switchMobileTab('ledger')">Ledger</button>
  </nav>

  <div class="ad-overlay" id="adOverlay">
    <div class="ad-box">
      <h2 style="margin-top:0;">Sponsor Ad Playing...</h2>
      <p style="color:var(--muted);">BG sound paused. Jitni der dekhoge utni ADCON (1s = 1).</p>
      <div style="font-size:44px;font-weight:900;margin:12px 0;" id="adElapsed">0s</div>
      <div class="row" style="justify-content:center;">
        <button class="btn btn-green" id="adClaimBtn" disabled onclick="finishAdClaim()">Claim ADCON</button>
        <button class="btn btn-red" onclick="cancelAdFlow()">Close</button>
      </div>
    </div>
  </div>

  <div class="modal-backdrop" id="createIdModal">
    <div class="modal">
      <h2 style="margin-top:0;">Create / Rejoin ID</h2>
      <p style="color:var(--muted);font-size:13px;">Ek handle ka doosra account nahi ban sakta. Same User ID + Name + Handle daalne par usi device/ID mein join ho jaoge.</p>
      <label>User ID</label>
      <input id="inpUserId" placeholder="e.g. straiky_player" />
      <label>Display Name (owner handle par hide hoga)</label>
      <input id="inpName" placeholder="Your Name" />
      <label>Handle</label>
      <input id="inpHandle" placeholder="your_handle" />
      <label>Logo URL (optional)</label>
      <input id="inpLogo" placeholder="/static/logo.png" />
      <label id="ownerPassLabel" style="display:none;">Owner Secret Key (required for qazwsx6x6)</label>
      <input id="inpOwnerSecret" type="password" placeholder="Enter OWNER_SECRET" style="display:none;" />
      <div class="row" style="margin-top:16px;justify-content:flex-end;">
        <button class="btn btn-green" onclick="createId()">Enter Arena</button>
      </div>
    </div>
  </div>

  <div id="toast"></div>

  <script>
    const OWNER_HANDLE = "{{ owner_handle }}";
    let audioCtx = null, bgTimer = null, bgEnabled = false, adPausedBg = false;
    let adInterval = null, adSeconds = 0, ledgerOpen = false;

    function playClickSfx(kind = "tap") {
      try {
        audioCtx = audioCtx || new (window.AudioContext || window.webkitAudioContext)();
        if (audioCtx.state === "suspended") audioCtx.resume();
        const osc = audioCtx.createOscillator();
        const gain = audioCtx.createGain();
        osc.type = kind === "coin" ? "sine" : "triangle";
        const f0 = kind === "coin" ? 660 : 340;
        const f1 = kind === "coin" ? 990 : 520;
        osc.frequency.setValueAtTime(f0, audioCtx.currentTime);
        osc.frequency.exponentialRampToValueAtTime(f1, audioCtx.currentTime + 0.08);
        gain.gain.setValueAtTime(0.06, audioCtx.currentTime);
        gain.gain.exponentialRampToValueAtTime(0.0001, audioCtx.currentTime + 0.11);
        osc.connect(gain); gain.connect(audioCtx.destination);
        osc.start(); osc.stop(audioCtx.currentTime + 0.12);
      } catch {}
    }

    document.addEventListener("click", (e) => {
      if (e.target.closest("button")) playClickSfx("tap");
    });

    function startBgSound() {
      if (bgTimer) return;
      try {
        audioCtx = audioCtx || new (window.AudioContext || window.webkitAudioContext)();
        const notes = [220, 277.18, 329.63, 277.18];
        let idx = 0;
        bgTimer = setInterval(() => {
          if (!bgEnabled || adPausedBg || !audioCtx) return;
          if (audioCtx.state === "suspended") audioCtx.resume();
          const osc = audioCtx.createOscillator();
          const gain = audioCtx.createGain();
          osc.type = "triangle";
          osc.frequency.value = notes[idx++ % notes.length];
          gain.gain.setValueAtTime(0.022, audioCtx.currentTime);
          gain.gain.exponentialRampToValueAtTime(0.0001, audioCtx.currentTime + 0.45);
          osc.connect(gain); gain.connect(audioCtx.destination);
          osc.start(); osc.stop(audioCtx.currentTime + 0.48);
        }, 550);
      } catch {}
    }

    function toggleBgSound() {
      bgEnabled = !bgEnabled;
      if (bgEnabled) startBgSound();
      renderHeaderActions(window._lastState?.user);
      toast(bgEnabled ? "BG Sound ON" : "BG Sound OFF");
    }

    function toggleLedger() {
      ledgerOpen = !ledgerOpen;
      document.getElementById("ledgerContainer").style.display = ledgerOpen ? "block" : "none";
      document.getElementById("ledgerToggleBtn").textContent = ledgerOpen ? "Hide Ledger" : "Open Ledger";
    }

    function switchMobileTab(tab) {
      document.querySelectorAll(".mobile-nav button").forEach(b => b.classList.toggle("active", b.dataset.nav === tab));
      document.querySelectorAll(".tab-panel").forEach(p => {
        p.classList.toggle("hidden-mobile", tab !== "arena" && p.dataset.tab !== tab);
      });
    }

    function toast(msg, isErr = false) {
      const el = document.getElementById("toast");
      el.textContent = msg;
      el.style.borderColor = isErr ? "#ef4444" : "#22c55e";
      el.style.display = "block";
      clearTimeout(window._t);
      window._t = setTimeout(() => { el.style.display = "none"; }, 3200);
    }

    async function api(url, opts = {}) {
      const res = await fetch(url, {
        headers: { "Content-Type": "application/json" },
        credentials: "same-origin",
        ...opts,
      });
      const text = await res.text();
      let data;
      try { data = JSON.parse(text); } catch { throw new Error("Non-JSON response from server"); }
      if (!res.ok || data.ok === false) throw new Error(data.error || "Request failed");
      return data;
    }

    function isOwnerH(h) { return (h || "").toLowerCase() === OWNER_HANDLE.toLowerCase(); }
    function esc(s) { return String(s || "").replace(/[&<>"']/g, m => ({ "&":"&amp;","<":"&lt;",">":"&gt;",'"':"&quot;","'":"&#39;" }[m])); }

    function renderHeaderActions(u) {
      const soundBtn = `<button class="btn btn-ghost" onclick="toggleBgSound()">${bgEnabled ? "Sound: ON" : "Sound: OFF"}</button>`;
      if (!u) {
        document.getElementById("headerActions").innerHTML = soundBtn + `<button class="btn" onclick="modalShow()">Create ID</button>`;
        return;
      }
      const owner8 = u.is_verified_owner ? `<button class="btn btn-8-3d" title="Owner Secret +500 ADCON" onclick="claimOwner8()">8</button>` : "";
      const switchBtn = `<button class="btn btn-ghost" onclick="logout()">Switch ID</button>`;
      document.getElementById("headerActions").innerHTML = soundBtn + owner8 + switchBtn;
    }

    function renderState(s) {
      window._lastState = s;
      const u = s.user;
      const modal = document.getElementById("createIdModal");
      if (!u) {
        modal.style.display = "flex";
        document.getElementById("identityDisplay").textContent = "Not signed in";
        document.getElementById("ownerBadgeSlot").innerHTML = "";
        document.getElementById("kingBadgeSlot").innerHTML = "";
        document.getElementById("tagBadgeSlot").innerHTML = "";
      } else {
        modal.style.display = "none";
        document.getElementById("userLogoImg").src = u.logo_url || "/static/logo.png";
        document.getElementById("identityDisplay").textContent = isOwnerH(u.handle) ? ("@" + u.handle) : `${u.display_name || u.user_id} (@${u.handle})`;
        document.getElementById("ownerBadgeSlot").innerHTML = u.is_owner_handle ? `<span class="badge-owner-3d">OWNER</span>` : "";
        document.getElementById("kingBadgeSlot").innerHTML = (!u.is_owner_handle && s.king_name && s.king_name === u.display_name) ? `<span class="badge-king">KING #1</span>` : "";
        document.getElementById("tagBadgeSlot").innerHTML = `<span class="badge-tag">${esc(u.active_tag || "Rookie")}</span>`;
        document.getElementById("stBalance").textContent = u.balance;
        document.getElementById("stEscrow").textContent = u.escrow;
        document.getElementById("stBurned").textContent = u.burned;
        document.getElementById("stScoreRoom").textContent = `${u.score} / ${u.room || "-"}`;
      }
      renderHeaderActions(u);

      document.getElementById("titlesBody").innerHTML = s.titles.map(t => `
        <tr>
          <td><b>${esc(t.tag_name)}</b></td>
          <td>${t.price}</td>
          <td>${t.copies_sold}/${t.max_copies}</td>
          <td>${t.owner_handle ? (isOwnerH(t.owner_handle) ? '<span class="badge-owner-3d">OWNER</span>' : '@' + esc(t.owner_handle)) : '-'}</td>
          <td><button class="btn btn-sm" ${t.copies_sold >= t.max_copies ? 'disabled' : ''} onclick="buyTitle('${t.tag_key}')">Buy</button></td>
        </tr>
      `).join("") || `<tr><td colspan="5">No titles</td></tr>`;

      document.getElementById("auctionsBody").innerHTML = s.auctions.map(a => `
        <tr>
          <td><b>${esc(a.title_name)}</b></td>
          <td>${a.highest_bid}</td>
          <td>${a.highest_bidder_handle ? (isOwnerH(a.highest_bidder_handle) ? '<span class="badge-owner-3d">OWNER</span>' : '@' + esc(a.highest_bidder_handle)) : '-'}</td>
          <td><button class="btn btn-orange btn-sm" onclick="bidAuction(${a.id}, ${a.highest_bid + 250})">+250 Bid</button></td>
        </tr>
      `).join("") || `<tr><td colspan="4">No auctions</td></tr>`;

      document.getElementById("leaderBody").innerHTML = s.leaderboard.map((p, i) => `
        <tr>
          <td>${i === 0 ? '<span class="badge-king">KING #1</span>' : '#' + (i + 1)}</td>
          <td><div class="row" style="gap:7px;"><img class="avatar-sm" src="${esc(p.logo_url)}" alt="" /><b>${esc(p.display_name)}</b></div></td>
          <td><span class="badge-tag">${esc(p.active_tag)}</span></td>
          <td>${p.balance}</td>
        </tr>
      `).join("") || `<tr><td colspan="4">No players</td></tr>`;

      document.getElementById("postsList").innerHTML = (s.posts || []).map(po => `
        <div class="post-box">
          <div class="row" style="justify-content:space-between;">
            <div class="row" style="gap:8px;">
              <img class="avatar-sm" src="${esc(po.author_logo)}" alt="" />
              ${po.is_owner ? '<span class="badge-owner-3d">OWNER</span>' : `<b>${esc(po.author_name)}</b>`}
              <span class="badge-tag">${esc(po.author_tag)}</span>
              ${po.edited ? '<small style="color:var(--muted);">(edited)</small>' : ''}
            </div>
            ${po.can_edit ? `<div class="row" style="gap:6px;">
              <button class="btn btn-ghost btn-sm" onclick="editItem('post', ${po.id})">Edit</button>
              <button class="btn btn-red btn-sm" onclick="deleteItem('post', ${po.id})">Delete</button>
            </div>` : ''}
          </div>
          <div style="margin:8px 0;" id="post-text-${po.id}">${esc(po.content)}</div>
          <div class="row" style="gap:6px;">
            <button class="btn btn-ghost btn-sm" onclick="reactItem('post', ${po.id}, 'like')">Like (${po.likes})</button>
            <button class="btn btn-ghost btn-sm" onclick="reactItem('post', ${po.id}, 'dislike')">Dislike (${po.dislikes})</button>
            <input id="c-inp-${po.id}" placeholder="Write comment..." style="flex:1;min-width:140px;padding:6px 10px;" />
            <button class="btn btn-sm" onclick="addComment(${po.id}, null)">Comment</button>
          </div>
          ${(po.comments || []).map(c => `
            <div class="comment-box">
              <div class="row" style="justify-content:space-between;">
                <div class="row" style="gap:6px;">
                  <img class="avatar-sm" src="${esc(c.author_logo)}" alt="" />
                  ${c.is_owner ? '<span class="badge-owner-3d">OWNER</span>' : `<b>${esc(c.author_name)}</b>`}
                  ${c.edited ? '<small style="color:var(--muted);">(edited)</small>' : ''}
                </div>
                ${c.can_edit ? `<div class="row" style="gap:5px;">
                  <button class="btn btn-ghost btn-sm" onclick="editItem('comment', ${c.id})">Edit</button>
                  <button class="btn btn-red btn-sm" onclick="deleteItem('comment', ${c.id})">Delete</button>
                </div>` : ''}
              </div>
              <div style="margin:5px 0;">${esc(c.content)}</div>
              <div class="row" style="gap:5px;">
                <button class="btn btn-ghost btn-sm" onclick="reactItem('comment', ${c.id}, 'like')">Like (${c.likes})</button>
                <button class="btn btn-ghost btn-sm" onclick="reactItem('comment', ${c.id}, 'dislike')">Dislike (${c.dislikes})</button>
                <input id="r-inp-${c.id}" placeholder="Reply..." style="width:140px;padding:5px 8px;font-size:12px;" />
                <button class="btn btn-ghost btn-sm" onclick="addComment(${po.id}, ${c.id})">Reply</button>
              </div>
              ${(c.replies || []).map(r => `
                <div class="reply-box">
                  <div class="row" style="justify-content:space-between;">
                    <div class="row" style="gap:6px;">
                      <img class="avatar-sm" src="${esc(r.author_logo)}" alt="" />
                      ${r.is_owner ? '<span class="badge-owner-3d">OWNER</span>' : `<b>${esc(r.author_name)}</b>`}
                      ${r.edited ? '<small style="color:var(--muted);">(edited)</small>' : ''}
                    </div>
                    ${r.can_edit ? `<div class="row" style="gap:5px;">
                      <button class="btn btn-ghost btn-sm" onclick="editItem('comment', ${r.id})">Edit</button>
                      <button class="btn btn-red btn-sm" onclick="deleteItem('comment', ${r.id})">Delete</button>
                    </div>` : ''}
                  </div>
                  <div style="margin:4px 0;">${esc(r.content)}</div>
                  <div class="row" style="gap:5px;">
                    <button class="btn btn-ghost btn-sm" onclick="reactItem('comment', ${r.id}, 'like')">Like (${r.likes})</button>
                    <button class="btn btn-ghost btn-sm" onclick="reactItem('comment', ${r.id}, 'dislike')">Dislike (${r.dislikes})</button>
                  </div>
                </div>
              `).join("")}
            </div>
          `).join("")}
        </div>
      `).join("") || `<div style="color:var(--muted);">No posts yet.</div>`;

      document.getElementById("photosList").innerHTML = s.photos.map(p => `
        <div style="padding:10px 0;border-bottom:1px solid var(--border);display:flex;justify-content:space-between;gap:10px;align-items:center;">
          <div>
            ${p.boosted ? '<span class="badge-king">BOOSTED</span> ' : ''}
            <b>${p.is_owner ? '<span class="badge-owner-3d">OWNER</span>' : esc(p.display_name || p.handle)}</b>: ${esc(p.caption)}
            <small style="color:var(--muted);">(${p.size_kb} KB)</small>
          </div>
          <button class="btn btn-ghost btn-sm" onclick="boostPhoto(${p.id})">Boost (50)</button>
        </div>
      `).join("") || `<div style="color:var(--muted);">No photos</div>`;

      document.getElementById("ledgerBody").innerHTML = s.ledger.map(l => `
        <tr>
          <td>${esc(l.kind)}</td>
          <td>${l.delta >= 0 ? "+" + l.delta : l.delta}</td>
          <td>${l.balance_after}</td>
          <td>${esc(l.note)}</td>
        </tr>
      `).join("") || `<tr><td colspan="4">No entries</td></tr>`;
    }

    function modalShow() { document.getElementById("createIdModal").style.display = "flex"; }

    document.getElementById("inpHandle").addEventListener("input", (e) => {
      const owner = isOwnerH(e.target.value.trim());
      document.getElementById("ownerPassLabel").style.display = owner ? "block" : "none";
      document.getElementById("inpOwnerSecret").style.display = owner ? "block" : "none";
    });

    function startAdFlow() {
      adPausedBg = true;
      adSeconds = 0;
      const overlay = document.getElementById("adOverlay");
      const elapsedEl = document.getElementById("adElapsed");
      const btn = document.getElementById("adClaimBtn");
      btn.disabled = true;
      btn.textContent = "Claim 0 ADCON";
      elapsedEl.textContent = "0s";
      overlay.style.display = "flex";
      clearInterval(adInterval);
      adInterval = setInterval(() => {
        adSeconds += 1;
        elapsedEl.textContent = adSeconds + "s";
        btn.disabled = adSeconds < 3;
        btn.textContent = `Claim +${adSeconds} ADCON`;
      }, 1000);
    }

    function cancelAdFlow() {
      clearInterval(adInterval);
      adPausedBg = false;
      document.getElementById("adOverlay").style.display = "none";
    }

    async function finishAdClaim() {
      clearInterval(adInterval);
      const sec = Math.max(1, Math.min(60, adSeconds));
      document.getElementById("adOverlay").style.display = "none";
      adPausedBg = false;
      try {
        const data = await api("/api/ad", { method: "POST", body: JSON.stringify({ seconds: sec }) });
        playClickSfx("coin");
        renderState(data);
        toast(`+${sec} ADCON credited!`);
      } catch (err) { toast(err.message, true); }
    }

    async function loadState() {
      try { renderState(await api("/api/state")); } catch (err) { toast(err.message, true); }
    }

    async function createId() {
      try {
        const body = {
          user_id: document.getElementById("inpUserId").value.trim(),
          display_name: document.getElementById("inpName").value.trim(),
          handle: document.getElementById("inpHandle").value.trim(),
          logo_url: document.getElementById("inpLogo").value.trim() || "/static/logo.png",
          owner_secret: document.getElementById("inpOwnerSecret").value,
        };
        playClickSfx("coin");
        renderState(await api("/api/create-id", { method: "POST", body: JSON.stringify(body) }));
        toast("Arena ready!");
      } catch (err) { toast(err.message, true); }
    }

    async function saveLogo() {
      try {
        let logo_url = document.getElementById("logoUrlInp").value.trim();
        const file = document.getElementById("logoFileInp").files[0];
        if (file) {
          if (file.size > 250 * 1024) return toast("Logo file <= 250 KB rakho.", true);
          logo_url = await new Promise((resolve, reject) => {
            const reader = new FileReader();
            reader.onload = () => resolve(reader.result);
            reader.onerror = reject;
            reader.readAsDataURL(file);
          });
        }
        renderState(await api("/api/profile/logo", { method: "POST", body: JSON.stringify({ logo_url }) }));
        toast("ID Logo updated!");
      } catch (err) { toast(err.message, true); }
    }

    async function createPost() {
      try {
        const content = document.getElementById("postInput").value.trim();
        if (!content) return;
        renderState(await api("/api/posts", { method: "POST", body: JSON.stringify({ content }) }));
        document.getElementById("postInput").value = "";
        toast("Posted!");
      } catch (err) { toast(err.message, true); }
    }

    async function addComment(post_id, parent_comment_id) {
      try {
        const inp = document.getElementById(parent_comment_id ? `r-inp-${parent_comment_id}` : `c-inp-${post_id}`);
        const content = (inp?.value || "").trim();
        if (!content) return;
        renderState(await api("/api/comments", { method: "POST", body: JSON.stringify({ post_id, parent_comment_id, content }) }));
        toast(parent_comment_id ? "Reply added!" : "Comment added!");
      } catch (err) { toast(err.message, true); }
    }

    async function editItem(kind, id) {
      const content = prompt("Naya text likho:");
      if (!content || !content.trim()) return;
      try {
        renderState(await api("/api/social/edit", { method: "POST", body: JSON.stringify({ kind, id, content: content.trim() }) }));
        toast("Updated!");
      } catch (err) { toast(err.message, true); }
    }

    async function deleteItem(kind, id) {
      if (!confirm("Delete karna hai?")) return;
      try {
        renderState(await api("/api/social/delete", { method: "POST", body: JSON.stringify({ kind, id }) }));
        toast("Deleted!");
      } catch (err) { toast(err.message, true); }
    }

    async function reactItem(target_type, target_id, kind) {
      try {
        renderState(await api("/api/social/react", { method: "POST", body: JSON.stringify({ target_type, target_id, kind }) }));
      } catch (err) { toast(err.message, true); }
    }

    async function logout() { await api("/api/logout", { method: "POST" }); loadState(); }
    async function claimOwner8() { try { playClickSfx("coin"); renderState(await api("/api/owner/claim-8", { method: "POST" })); toast("Owner +500 ADCON!"); } catch (e) { toast(e.message, true); } }
    async function claimDaily() { try { playClickSfx("coin"); renderState(await api("/api/daily", { method: "POST" })); toast("Daily +250 ADCON!"); } catch (e) { toast(e.message, true); } }
    async function setRoom(room) { try { renderState(await api("/api/room", { method: "POST", body: JSON.stringify({ room }) })); } catch (e) { toast(e.message, true); } }
    async function buyTitle(tag_key) { try { playClickSfx("coin"); renderState(await api("/api/titles/buy", { method: "POST", body: JSON.stringify({ tag_key }) })); toast("Title bought!"); } catch (e) { toast(e.message, true); } }
    async function createAuction() {
      try {
        const title_name = document.getElementById("auctionTitle").value.trim();
        const start_bid = Math.max(2000, Number(document.getElementById("auctionStart").value || 2000));
        renderState(await api("/api/auctions/create", { method: "POST", body: JSON.stringify({ title_name, start_bid }) }));
        document.getElementById("auctionTitle").value = "";
        toast("Auction created!");
      } catch (e) { toast(e.message, true); }
    }
    async function bidAuction(auction_id, bid) { try { renderState(await api("/api/auctions/bid", { method: "POST", body: JSON.stringify({ auction_id, bid }) })); toast("Bid placed!"); } catch (e) { toast(e.message, true); } }
    async function uploadPhoto() {
      try {
        const caption = document.getElementById("photoCaption").value.trim() || "Flex";
        const size_kb = Number(document.getElementById("photoKb").value || 200);
        renderState(await api("/api/photos", { method: "POST", body: JSON.stringify({ caption, size_kb }) }));
        document.getElementById("photoCaption").value = "";
        toast("Uploaded!");
      } catch (e) { toast(e.message, true); }
    }
    async function boostPhoto(photo_id) { try { renderState(await api("/api/photos/boost", { method: "POST", body: JSON.stringify({ photo_id }) })); toast("Photo boosted!"); } catch (e) { toast(e.message, true); } }

    loadState();
  </script>
</body>
</html>
"""


@app.route("/")
def index():
    return render_template_string(HTML_PAGE, season=SEASON_NAME, owner_handle=OWNER_HANDLE)


@app.route("/api/state")
def api_state():
    return jsonify(build_state_payload(get_session()))


@app.route("/api/create-id", methods=["POST"])
def api_create_id():
    data = request.get_json(silent=True) or {}
    user_id = (data.get("user_id") or "").strip()
    handle = (data.get("handle") or "").strip().lstrip("@")
    display_name = (data.get("display_name") or "").strip() or handle
    logo_url = sanitize_logo(data.get("logo_url") or "/static/logo.png")
    owner_secret = data.get("owner_secret") or ""

    if not user_id or not handle:
        return jsonify({"ok": False, "error": "User ID aur Handle zaroori hai."}), 400
    if handle.lower() in RESERVED_WORDS and not is_owner_handle_str(handle):
        return jsonify({"ok": False, "error": "Reserved handle allowed nahi hai."}), 400

    owner_h = is_owner_handle_str(handle)
    verified_owner = False
    if owner_h:
        if not hmac.compare_digest(owner_secret, OWNER_SECRET):
            return jsonify({"ok": False, "error": "Owner handle ke liye valid OWNER_SECRET zaroori hai."}), 403
        verified_owner = True

    conn = get_db()
    existing_h = conn.execute("SELECT * FROM users WHERE lower(handle) = lower(?)", (handle,)).fetchone()
    existing_id = conn.execute("SELECT * FROM users WHERE user_id = ?", (user_id,)).fetchone()

    if existing_h:
        if verified_owner:
            conn.execute(
                "UPDATE users SET user_id = ?, display_name = ?, logo_url = ? WHERE id_rowid IS NULL AND handle = handle",
            ) if False else None
            conn.execute("UPDATE users SET display_name = ?, logo_url = ? WHERE user_id = ?", (display_name, logo_url, existing_h["user_id"]))
            user_id = existing_h["user_id"]
        else:
            if existing_h["user_id"] == user_id and existing_h["display_name"].strip().lower() == display_name.strip().lower():
                conn.execute("UPDATE users SET logo_url = ? WHERE user_id = ?", (logo_url, user_id))
            else:
                conn.close()
                return jsonify({"ok": False, "error": "Ye handle pehle se registered hai. Apni same ID + Name + Handle se rejoin karo."}), 409
    elif existing_id:
        conn.close()
        return jsonify({"ok": False, "error": "Ye User ID kisi aur handle se registered hai."}), 409
    else:
        conn.execute(
            """
            INSERT INTO users (user_id, display_name, handle, logo_url, active_tag, balance, escrow, burned, score, room, created_ts)
            VALUES (?, ?, ?, ?, 'Rookie', 100, 0, 0, 0, '', ?)
            """,
            (user_id, display_name, handle, logo_url, int(time.time())),
        )
        add_ledger(conn, user_id, "welcome", 100, 100, 0, 0, "Starter ADCON")

    conn.commit()
    conn.close()
    return json_with_cookie(build_state_payload((user_id, verified_owner)), user_id=user_id, is_owner=verified_owner)


@app.route("/api/profile/logo", methods=["POST"])
def api_profile_logo():
    sess = get_session()
    if not sess:
        return jsonify({"ok": False, "error": "Create ID first."}), 401
    user_id, _ = sess
    logo_url = sanitize_logo((request.get_json(silent=True) or {}).get("logo_url") or "")
    conn = get_db()
    conn.execute("UPDATE users SET logo_url = ? WHERE user_id = ?", (logo_url, user_id))
    conn.commit()
    conn.close()
    return jsonify(build_state_payload(sess))


@app.route("/api/logout", methods=["POST"])
def api_logout():
    return json_with_cookie(build_state_payload(None), clear=True)


@app.route("/api/owner/claim-8", methods=["POST"])
def api_owner_claim_8():
    sess = get_session()
    if not sess:
        return jsonify({"ok": False, "error": "Sign in required."}), 401
    user_id, verified_owner = sess
    conn = get_db()
    row = conn.execute("SELECT * FROM users WHERE user_id = ?", (user_id,)).fetchone()
    if not row or not is_owner_handle_str(row["handle"]) or not verified_owner:
        conn.close()
        return jsonify({"ok": False, "error": "Only verified owner allowed."}), 403
    new_bal = row["balance"] + 500
    new_score = row["score"] + 50
    conn.execute("UPDATE users SET balance = ?, score = ? WHERE user_id = ?", (new_bal, new_score, user_id))
    add_ledger(conn, user_id, "owner_8", 500, new_bal, row["escrow"], row["burned"], "Secret button 8 bonus")
    conn.commit()
    conn.close()
    return jsonify(build_state_payload(sess))


@app.route("/api/daily", methods=["POST"])
def api_daily():
    sess = get_session()
    if not sess:
        return jsonify({"ok": False, "error": "Create ID first."}), 401
    user_id, _ = sess
    today = datetime.date.today().isoformat()
    conn = get_db()
    row = conn.execute("SELECT * FROM users WHERE user_id = ?", (user_id,)).fetchone()
    if row["last_daily_day"] == today:
        conn.close()
        return jsonify({"ok": False, "error": "Daily bonus already claimed today."}), 400
    new_bal = row["balance"] + 250
    conn.execute("UPDATE users SET balance = ?, last_daily_day = ? WHERE user_id = ?", (new_bal, today, user_id))
    add_ledger(conn, user_id, "daily", 250, new_bal, row["escrow"], row["burned"], f"Daily bonus ({today})")
    conn.commit()
    conn.close()
    return jsonify(build_state_payload(sess))


@app.route("/api/ad", methods=["POST"])
def api_ad():
    sess = get_session()
    if not sess:
        return jsonify({"ok": False, "error": "Create ID first."}), 401
    user_id, _ = sess
    seconds = max(1, min(60, int((request.get_json(silent=True) or {}).get("seconds") or 5)))
    now = int(time.time())
    conn = get_db()
    row = conn.execute("SELECT * FROM users WHERE user_id = ?", (user_id,)).fetchone()
    if now - row["last_ad_ts"] < 3:
        conn.close()
        return jsonify({"ok": False, "error": "Wait a moment before next ad."}), 429
    new_bal = row["balance"] + seconds
    new_score = row["score"] + seconds
    conn.execute("UPDATE users SET balance = ?, score = ?, last_ad_ts = ? WHERE user_id = ?", (new_bal, new_score, now, user_id))
    add_ledger(conn, user_id, "ad", seconds, new_bal, row["escrow"], row["burned"], f"Ad watched ({seconds}s)")
    conn.commit()
    conn.close()
    return jsonify(build_state_payload(sess))


@app.route("/api/room", methods=["POST"])
def api_room():
    sess = get_session()
    if not sess:
        return jsonify({"ok": False, "error": "Create ID first."}), 401
    user_id, _ = sess
    room = ((request.get_json(silent=True) or {}).get("room") or "").strip()[:32]
    conn = get_db()
    conn.execute("UPDATE users SET room = ? WHERE user_id = ?", (room, user_id))
    conn.commit()
    conn.close()
    return jsonify(build_state_payload(sess))


@app.route("/api/titles/buy", methods=["POST"])
def api_buy_title():
    sess = get_session()
    if not sess:
        return jsonify({"ok": False, "error": "Create ID first."}), 401
    user_id, _ = sess
    tag_key = ((request.get_json(silent=True) or {}).get("tag_key") or "").strip()
    conn = get_db()
    user = conn.execute("SELECT * FROM users WHERE user_id = ?", (user_id,)).fetchone()
    title = conn.execute("SELECT * FROM titles WHERE tag_key = ?", (tag_key,)).fetchone()
    if not title:
        conn.close()
        return jsonify({"ok": False, "error": "Title not found."}), 404
    price = max(2000, int(title["price"]))
    if title["copies_sold"] >= title["max_copies"]:
        conn.close()
        return jsonify({"ok": False, "error": "Sold out."}), 400
    if user["balance"] < price:
        conn.close()
        return jsonify({"ok": False, "error": "Balance kam hai (min 2000+ ADCON)."}), 400
    new_bal = user["balance"] - price
    new_burned = user["burned"] + (price // 10)
    new_score = user["score"] + (price // 10)
    conn.execute(
        "UPDATE users SET balance = ?, burned = ?, score = ?, active_tag = ? WHERE user_id = ?",
        (new_bal, new_burned, new_score, title["tag_name"], user_id),
    )
    conn.execute("UPDATE titles SET copies_sold = copies_sold + 1, owner_user_id = ? WHERE tag_key = ?", (user_id, tag_key))
    add_ledger(conn, user_id, "title_buy", -price, new_bal, user["escrow"], new_burned, f"Bought {title['tag_name']}")
    conn.commit()
    conn.close()
    return jsonify(build_state_payload(sess))


@app.route("/api/auctions/create", methods=["POST"])
def api_auction_create():
    sess = get_session()
    if not sess:
        return jsonify({"ok": False, "error": "Create ID first."}), 401
    user_id, _ = sess
    data = request.get_json(silent=True) or {}
    title_name = (data.get("title_name") or "").strip()[:60]
    start_bid = max(2000, int(data.get("start_bid") or 2000))
    if not title_name:
        return jsonify({"ok": False, "error": "Auction title required."}), 400
    conn = get_db()
    conn.execute(
        "INSERT INTO auctions (title_name, seller_user_id, highest_bid, highest_bidder_id, status, created_ts) VALUES (?, ?, ?, '', 'open', ?)",
        (title_name, user_id, start_bid, int(time.time())),
    )
    conn.commit()
    conn.close()
    return jsonify(build_state_payload(sess))


@app.route("/api/auctions/bid", methods=["POST"])
def api_auction_bid():
    sess = get_session()
    if not sess:
        return jsonify({"ok": False, "error": "Create ID first."}), 401
    user_id, _ = sess
    data = request.get_json(silent=True) or {}
    auction_id = int(data.get("auction_id") or 0)
    bid = int(data.get("bid") or 0)
    conn = get_db()
    au = conn.execute("SELECT * FROM auctions WHERE id = ?", (auction_id,)).fetchone()
    user = conn.execute("SELECT * FROM users WHERE user_id = ?", (user_id,)).fetchone()
    if not au or au["status"] != "open":
        conn.close()
        return jsonify({"ok": False, "error": "Auction closed."}), 404
    if bid <= au["highest_bid"]:
        conn.close()
        return jsonify({"ok": False, "error": "Bid higher hona chahiye."}), 400
    if user["balance"] < bid:
        conn.close()
        return jsonify({"ok": False, "error": "Balance kam hai."}), 400

    if au["highest_bidder_id"] and au["highest_bidder_id"] != "system":
        prev = conn.execute("SELECT * FROM users WHERE user_id = ?", (au["highest_bidder_id"],)).fetchone()
        if prev:
            prev_bal = prev["balance"] + au["highest_bid"]
            prev_esc = max(0, prev["escrow"] - au["highest_bid"])
            conn.execute("UPDATE users SET balance = ?, escrow = ? WHERE user_id = ?", (prev_bal, prev_esc, prev["user_id"]))
            add_ledger(conn, prev["user_id"], "bid_refund", au["highest_bid"], prev_bal, prev_esc, prev["burned"], f"Refund #{auction_id}")

    new_bal = user["balance"] - bid
    new_esc = user["escrow"] + bid
    conn.execute("UPDATE users SET balance = ?, escrow = ? WHERE user_id = ?", (new_bal, new_esc, user_id))
    conn.execute("UPDATE auctions SET highest_bid = ?, highest_bidder_id = ? WHERE id = ?", (bid, user_id, auction_id))
    add_ledger(conn, user_id, "bid_escrow", -bid, new_bal, new_esc, user["burned"], f"Bid #{auction_id}")
    conn.commit()
    conn.close()
    return jsonify(build_state_payload(sess))


@app.route("/api/posts", methods=["POST"])
def api_create_post():
    sess = get_session()
    if not sess:
        return jsonify({"ok": False, "error": "Create ID first."}), 401
    user_id, _ = sess
    content = ((request.get_json(silent=True) or {}).get("content") or "").strip()[:500]
    if not content:
        return jsonify({"ok": False, "error": "Post empty nahi ho sakta."}), 400
    now = int(time.time())
    conn = get_db()
    conn.execute("INSERT INTO posts (author_user_id, content, created_ts, updated_ts) VALUES (?, ?, ?, ?)", (user_id, content, now, now))
    conn.commit()
    conn.close()
    return jsonify(build_state_payload(sess))


@app.route("/api/comments", methods=["POST"])
def api_create_comment():
    sess = get_session()
    if not sess:
        return jsonify({"ok": False, "error": "Create ID first."}), 401
    user_id, _ = sess
    data = request.get_json(silent=True) or {}
    post_id = int(data.get("post_id") or 0)
    parent_id = data.get("parent_comment_id")
    parent_id = int(parent_id) if parent_id else None
    content = (data.get("content") or "").strip()[:400]
    if not content:
        return jsonify({"ok": False, "error": "Comment empty nahi ho sakta."}), 400
    now = int(time.time())
    conn = get_db()
    conn.execute(
        "INSERT INTO comments (post_id, parent_comment_id, author_user_id, content, created_ts, updated_ts) VALUES (?, ?, ?, ?, ?, ?)",
        (post_id, parent_id, user_id, content, now, now),
    )
    conn.commit()
    conn.close()
    return jsonify(build_state_payload(sess))


@app.route("/api/social/edit", methods=["POST"])
def api_social_edit():
    sess = get_session()
    if not sess:
        return jsonify({"ok": False, "error": "Create ID first."}), 401
    user_id, _ = sess
    data = request.get_json(silent=True) or {}
    kind = data.get("kind")
    item_id = int(data.get("id") or 0)
    content = (data.get("content") or "").strip()[:500]
    if not content:
        return jsonify({"ok": False, "error": "Text required."}), 400
    table = "posts" if kind == "post" else "comments"
    conn = get_db()
    row = conn.execute(f"SELECT * FROM {table} WHERE id = ?", (item_id,)).fetchone()
    if not row or row["author_user_id"] != user_id:
        conn.close()
        return jsonify({"ok": False, "error": "Sirf apna post/comment edit kar sakte ho."}), 403
    conn.execute(f"UPDATE {table} SET content = ?, updated_ts = ? WHERE id = ?", (content, int(time.time()), item_id))
    conn.commit()
    conn.close()
    return jsonify(build_state_payload(sess))


@app.route("/api/social/delete", methods=["POST"])
def api_social_delete():
    sess = get_session()
    if not sess:
        return jsonify({"ok": False, "error": "Create ID first."}), 401
    user_id, _ = sess
    data = request.get_json(silent=True) or {}
    kind = data.get("kind")
    item_id = int(data.get("id") or 0)
    conn = get_db()
    if kind == "post":
        row = conn.execute("SELECT * FROM posts WHERE id = ?", (item_id,)).fetchone()
        if not row or row["author_user_id"] != user_id:
            conn.close()
            return jsonify({"ok": False, "error": "Sirf apna post delete kar sakte ho."}), 403
        conn.execute("DELETE FROM comments WHERE post_id = ?", (item_id,))
        conn.execute("DELETE FROM posts WHERE id = ?", (item_id,))
    else:
        row = conn.execute("SELECT * FROM comments WHERE id = ?", (item_id,)).fetchone()
        if not row or row["author_user_id"] != user_id:
            conn.close()
            return jsonify({"ok": False, "error": "Sirf apna comment/reply delete kar sakte ho."}), 403
        conn.execute("DELETE FROM comments WHERE parent_comment_id = ?", (item_id,))
        conn.execute("DELETE FROM comments WHERE id = ?", (item_id,))
    conn.commit()
    conn.close()
    return jsonify(build_state_payload(sess))


@app.route("/api/social/react", methods=["POST"])
def api_social_react():
    sess = get_session()
    if not sess:
        return jsonify({"ok": False, "error": "Create ID first."}), 401
    user_id, _ = sess
    data = request.get_json(silent=True) or {}
    target_type = "post" if data.get("target_type") == "post" else "comment"
    target_id = int(data.get("target_id") or 0)
    kind = "like" if data.get("kind") == "like" else "dislike"
    conn = get_db()
    existing = conn.execute(
        "SELECT * FROM reactions WHERE target_type = ? AND target_id = ? AND user_id = ?",
        (target_type, target_id, user_id),
    ).fetchone()
    if existing and existing["kind"] == kind:
        conn.execute("DELETE FROM reactions WHERE id = ?", (existing["id"],))
    else:
        conn.execute(
            """
            INSERT INTO reactions (target_type, target_id, user_id, kind)
            VALUES (?, ?, ?, ?)
            ON CONFLICT(target_type, target_id, user_id) DO UPDATE SET kind = excluded.kind
            """,
            (target_type, target_id, user_id, kind),
        )
    conn.commit()
    conn.close()
    return jsonify(build_state_payload(sess))


@app.route("/api/photos", methods=["POST"])
def api_photos():
    sess = get_session()
    if not sess:
        return jsonify({"ok": False, "error": "Create ID first."}), 401
    user_id, _ = sess
    data = request.get_json(silent=True) or {}
    caption = (data.get("caption") or "Flex").strip()[:120]
    size_kb = max(10, min(400, int(data.get("size_kb") or 200)))
    conn = get_db()
    conn.execute("INSERT INTO photos (user_id, caption, size_kb, boosted_until, created_ts) VALUES (?, ?, ?, 0, ?)", (user_id, caption, size_kb, int(time.time())))
    conn.commit()
    conn.close()
    return jsonify(build_state_payload(sess))


@app.route("/api/photos/boost", methods=["POST"])
def api_photo_boost():
    sess = get_session()
    if not sess:
        return jsonify({"ok": False, "error": "Create ID first."}), 401
    user_id, _ = sess
    photo_id = int((request.get_json(silent=True) or {}).get("photo_id") or 0)
    conn = get_db()
    user = conn.execute("SELECT * FROM users WHERE user_id = ?", (user_id,)).fetchone()
    photo = conn.execute("SELECT * FROM photos WHERE id = ?", (photo_id,)).fetchone()
    if not photo:
        conn.close()
        return jsonify({"ok": False, "error": "Photo not found."}), 404
    if user["balance"] < 50:
        conn.close()
        return jsonify({"ok": False, "error": "50 ADCON required."}), 400
    new_bal = user["balance"] - 50
    until = int(time.time()) + 3600
    conn.execute("UPDATE users SET balance = ? WHERE user_id = ?", (new_bal, user_id))
    conn.execute("UPDATE photos SET boosted_until = ? WHERE id = ?", (until, photo_id))
    add_ledger(conn, user_id, "photo_boost", -50, new_bal, user["escrow"], user["burned"], f"Boosted photo #{photo_id}")
    conn.commit()
    conn.close()
    return jsonify(build_state_payload(sess))


@app.errorhandler(404)
def handle_404(e):
    if request.path.startswith("/api/"):
        return jsonify({"ok": False, "error": "Endpoint not found"}), 404
    return render_template_string(HTML_PAGE, season=SEASON_NAME, owner_handle=OWNER_HANDLE), 404


if __name__ == "__main__":
    app.run(host="0.0.0.0", port=int(os.environ.get("PORT", 5000)), debug=False)
