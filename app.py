import os
import sqlite3
from flask import Flask, jsonify, make_response, render_template_string, request

app = Flask(__name__)

DB_PATH = os.environ.get("ADDFLEX_DB", "addflex_arena.db")
COOKIE_NAME = "addflex_uid"
OWNER_ID = os.environ.get("ADDFLEX_OWNER_ID", "OWNER_01").strip().upper()

ROOMS = ["General", "Flex Zone", "Gaming", "Squad", "Clips"]
SHOP_ITEMS = [
    {"id": "neon_tag", "name": "Neon Tag", "cost": 40, "desc": "Profile ke saath neon flex badge"},
    {"id": "vip_frame", "name": "VIP Frame", "cost": 90, "desc": "Arena posts mein glow border"},
    {"id": "arena_crown", "name": "Arena Crown", "cost": 160, "desc": "Top flex status unlock"},
]


def get_db():
    conn = sqlite3.connect(DB_PATH)
    conn.row_factory = sqlite3.Row
    return conn


def init_db():
    with get_db() as conn:
        conn.execute(
            """
            CREATE TABLE IF NOT EXISTS users (
                user_id TEXT PRIMARY KEY,
                username TEXT NOT NULL DEFAULT 'Player',
                handle TEXT NOT NULL DEFAULT 'player',
                coins INTEGER NOT NULL DEFAULT 100,
                flex_score INTEGER NOT NULL DEFAULT 0,
                equipped_badge TEXT NOT NULL DEFAULT 'Rookie',
                bio TEXT NOT NULL DEFAULT ''
            )
            """
        )
        conn.execute(
            """
            CREATE TABLE IF NOT EXISTS posts (
                id INTEGER PRIMARY KEY AUTOINCREMENT,
                author_id TEXT NOT NULL,
                author_name TEXT NOT NULL,
                author_handle TEXT NOT NULL,
                is_owner INTEGER NOT NULL DEFAULT 0,
                room TEXT NOT NULL DEFAULT 'General',
                content TEXT NOT NULL,
                likes INTEGER NOT NULL DEFAULT 0,
                flexes INTEGER NOT NULL DEFAULT 0,
                created_at TIMESTAMP DEFAULT CURRENT_TIMESTAMP
            )
            """
        )
        conn.execute(
            """
            CREATE TABLE IF NOT EXISTS post_reactions (
                post_id INTEGER NOT NULL,
                user_id TEXT NOT NULL,
                kind TEXT NOT NULL,
                PRIMARY KEY (post_id, user_id, kind)
            )
            """
        )
        conn.execute(
            """
            CREATE TABLE IF NOT EXISTS dms (
                id INTEGER PRIMARY KEY AUTOINCREMENT,
                sender_id TEXT NOT NULL,
                sender_handle TEXT NOT NULL,
                recipient_id TEXT NOT NULL,
                content TEXT NOT NULL,
                created_at TIMESTAMP DEFAULT CURRENT_TIMESTAMP
            )
            """
        )
        conn.execute(
            """
            CREATE TABLE IF NOT EXISTS notifications (
                id INTEGER PRIMARY KEY AUTOINCREMENT,
                user_id TEXT NOT NULL,
                message TEXT NOT NULL,
                created_at TIMESTAMP DEFAULT CURRENT_TIMESTAMP
            )
            """
        )
        conn.execute(
            """
            CREATE TABLE IF NOT EXISTS polls (
                id INTEGER PRIMARY KEY AUTOINCREMENT,
                question TEXT NOT NULL,
                opt_a TEXT NOT NULL,
                opt_b TEXT NOT NULL,
                votes_a INTEGER NOT NULL DEFAULT 0,
                votes_b INTEGER NOT NULL DEFAULT 0
            )
            """
        )
        conn.execute(
            """
            CREATE TABLE IF NOT EXISTS poll_votes (
                poll_id INTEGER NOT NULL,
                user_id TEXT NOT NULL,
                choice TEXT NOT NULL,
                PRIMARY KEY (poll_id, user_id)
            )
            """
        )
        if conn.execute("SELECT COUNT(*) AS c FROM posts").fetchone()["c"] == 0:
            conn.execute(
                """
                INSERT INTO posts (author_id, author_name, author_handle, is_owner, room, content, flexes)
                VALUES (?, ?, ?, 1, ?, ?, ?)
                """,
                (OWNER_ID, "Arena Owner", "owner", "General", "AddFlex Arena Owner Edition live hai — clean social feed, rooms, polls, shop aur BG music.", 12),
            )
        if conn.execute("SELECT COUNT(*) AS c FROM polls").fetchone()["c"] == 0:
            conn.execute(
                "INSERT INTO polls (question, opt_a, opt_b) VALUES (?, ?, ?)",
                ("Arena ka next highlight kya ho?", "Owner Flex Showcase", "Squad Clip Night"),
            )


init_db()


def clean_id(raw):
    uid = "".join(ch for ch in str(raw or "").strip().upper() if ch.isalnum() or ch in "_-")
    return uid if 3 <= len(uid) <= 24 else None


def clean_handle(raw, fallback_id):
    base = "".join(ch for ch in str(raw or "").strip().lower().lstrip("@") if ch.isalnum() or ch in "_")
    if len(base) < 2:
        base = fallback_id.lower().replace("-", "_")
    return base[:20]


def clean_username(raw, fallback_handle):
    name = " ".join(str(raw or "").strip().split())
    return name[:28] if len(name) >= 2 else fallback_handle.replace("_", " ").title()


def get_current_user():
    uid = (request.cookies.get(COOKIE_NAME) or "").strip()
    if not uid:
        return None
    with get_db() as conn:
        row = conn.execute("SELECT * FROM users WHERE user_id = ?", (uid,)).fetchone()
        if not row:
            return None
        user = dict(row)
        user["is_owner"] = user["user_id"] == OWNER_ID
        return user


def push_notif(conn, user_id, message):
    conn.execute("INSERT INTO notifications (user_id, message) VALUES (?, ?)", (user_id, message))


@app.route("/")
def index():
    user = get_current_user()
    with get_db() as conn:
        posts = [dict(r) for r in conn.execute("SELECT * FROM posts ORDER BY id DESC LIMIT 60").fetchall()]
        leaders = [dict(r) for r in conn.execute("SELECT * FROM users ORDER BY flex_score DESC, coins DESC LIMIT 12").fetchall()]
        polls = [dict(r) for r in conn.execute("SELECT * FROM polls ORDER BY id DESC LIMIT 5").fetchall()]
        notifs = []
        if user:
            notifs = [
                dict(r)
                for r in conn.execute(
                    "SELECT * FROM notifications WHERE user_id = ? ORDER BY id DESC LIMIT 20",
                    (user["user_id"],),
                ).fetchall()
            ]
    return render_template_string(
        INDEX_HTML,
        current_user=user,
        posts=posts,
        leaders=leaders,
        polls=polls,
        notifs=notifs,
        rooms=ROOMS,
        shop_items=SHOP_ITEMS,
        owner_id=OWNER_ID,
    )


@app.route("/api/session")
def api_session():
    u = get_current_user()
    return jsonify({"logged_in": bool(u), "user": u})


@app.route("/api/login", methods=["POST"])
def api_login():
    data = request.get_json(silent=True) or {}
    uid = clean_id(data.get("user_id"))
    if not uid:
        return jsonify({"ok": False, "error": "ID 3-24 chars (A-Z, 0-9, _, -) ki honi chahiye."}), 400
    handle = clean_handle(data.get("handle"), uid)
    username = clean_username(data.get("username"), handle)
    with get_db() as conn:
        existing = conn.execute("SELECT * FROM users WHERE user_id = ?", (uid,)).fetchone()
        if existing:
            conn.execute("UPDATE users SET username = ?, handle = ? WHERE user_id = ?", (username, handle, uid))
        else:
            start_coins = 500 if uid == OWNER_ID else 100
            start_badge = "Owner" if uid == OWNER_ID else "Rookie"
            conn.execute(
                "INSERT INTO users (user_id, username, handle, coins, equipped_badge) VALUES (?, ?, ?, ?, ?)",
                (uid, username, handle, start_coins, start_badge),
            )
            push_notif(conn, uid, f"Welcome {username} (@{handle})! Arena ID {uid} ready.")
        user = dict(conn.execute("SELECT * FROM users WHERE user_id = ?", (uid,)).fetchone())
        user["is_owner"] = user["user_id"] == OWNER_ID
    resp = make_response(jsonify({"ok": True, "user": user}))
    is_https = request.is_secure or request.headers.get("X-Forwarded-Proto", "").lower() == "https"
    resp.set_cookie(COOKIE_NAME, uid, httponly=True, samesite="Lax", secure=is_https, max_age=60 * 60 * 24 * 30)
    return resp


@app.route("/api/profile", methods=["POST"])
def api_profile():
    user = get_current_user()
    if not user:
        return jsonify({"ok": False, "error": "Login required."}), 401
    data = request.get_json(silent=True) or {}
    handle = clean_handle(data.get("handle", user["handle"]), user["user_id"])
    username = clean_username(data.get("username", user["username"]), handle)
    bio = str(data.get("bio", user["bio"])).strip()[:140]
    with get_db() as conn:
        conn.execute(
            "UPDATE users SET username = ?, handle = ?, bio = ? WHERE user_id = ?",
            (username, handle, bio, user["user_id"]),
        )
        updated = dict(conn.execute("SELECT * FROM users WHERE user_id = ?", (user["user_id"],)).fetchone())
        updated["is_owner"] = updated["user_id"] == OWNER_ID
    return jsonify({"ok": True, "user": updated})


@app.route("/api/posts", methods=["POST"])
def api_create_post():
    user = get_current_user()
    if not user:
        return jsonify({"ok": False, "error": "Login required."}), 401
    data = request.get_json(silent=True) or {}
    room = data.get("room") if data.get("room") in ROOMS else "General"
    content = str(data.get("content", "")).strip()
    if not content or len(content) > 320:
        return jsonify({"ok": False, "error": "Post 1-320 chars ki honi chahiye."}), 400
    is_owner = 1 if user["user_id"] == OWNER_ID else 0
    with get_db() as conn:
        conn.execute(
            """
            INSERT INTO posts (author_id, author_name, author_handle, is_owner, room, content)
            VALUES (?, ?, ?, ?, ?, ?)
            """,
            (user["user_id"], user["username"], user["handle"], is_owner, room, content),
        )
        conn.execute("UPDATE users SET flex_score = flex_score + 5 WHERE user_id = ?", (user["user_id"],))
    return jsonify({"ok": True})


@app.route("/api/posts/<int:post_id>", methods=["DELETE"])
def api_delete_post(post_id):
    user = get_current_user()
    if not user:
        return jsonify({"ok": False, "error": "Login required."}), 401
    with get_db() as conn:
        post = conn.execute("SELECT id, author_id FROM posts WHERE id = ?", (post_id,)).fetchone()
        if not post:
            return jsonify({"ok": False, "error": "Not found."}), 404
        if post["author_id"] != user["user_id"] and user["user_id"] != OWNER_ID:
            return jsonify({"ok": False, "error": "Sirf author ya Owner delete kar sakta hai."}), 403
        conn.execute("DELETE FROM post_reactions WHERE post_id = ?", (post_id,))
        conn.execute("DELETE FROM posts WHERE id = ?", (post_id,))
    return jsonify({"ok": True})


@app.route("/api/posts/<int:post_id>/react", methods=["POST"])
def api_react_post(post_id):
    user = get_current_user()
    if not user:
        return jsonify({"ok": False, "error": "Login required."}), 401
    kind = (request.get_json(silent=True) or {}).get("kind")
    if kind not in ("like", "flex"):
        return jsonify({"ok": False, "error": "Invalid reaction."}), 400
    with get_db() as conn:
        post = conn.execute("SELECT id, author_id FROM posts WHERE id = ?", (post_id,)).fetchone()
        if not post:
            return jsonify({"ok": False, "error": "Not found."}), 404
        if conn.execute(
            "SELECT 1 FROM post_reactions WHERE post_id=? AND user_id=? AND kind=?",
            (post_id, user["user_id"], kind),
        ).fetchone():
            return jsonify({"ok": False, "error": "Already reacted."}), 409
        conn.execute("INSERT INTO post_reactions VALUES (?, ?, ?)", (post_id, user["user_id"], kind))
        col = "likes" if kind == "like" else "flexes"
        conn.execute(f"UPDATE posts SET {col} = {col} + 1 WHERE id = ?", (post_id,))
        conn.execute(
            "UPDATE users SET flex_score = flex_score + ? WHERE user_id = ?",
            (2 if kind == "like" else 10, post["author_id"]),
        )
        if post["author_id"] != user["user_id"]:
            push_notif(conn, post["author_id"], f"@{user['handle']} ne tumhari post par {kind} kiya.")
        updated = dict(conn.execute("SELECT id, likes, flexes FROM posts WHERE id = ?", (post_id,)).fetchone())
    return jsonify({"ok": True, "post": updated})


@app.route("/api/polls", methods=["POST"])
def api_create_poll():
    user = get_current_user()
    if not user or user["user_id"] != OWNER_ID:
        return jsonify({"ok": False, "error": "Owner permission required."}), 403
    data = request.get_json(silent=True) or {}
    q = str(data.get("question", "")).strip()[:120]
    a = str(data.get("opt_a", "")).strip()[:40]
    b = str(data.get("opt_b", "")).strip()[:40]
    if not q or not a or not b:
        return jsonify({"ok": False, "error": "Question aur dono options bharo."}), 400
    with get_db() as conn:
        conn.execute("INSERT INTO polls (question, opt_a, opt_b) VALUES (?, ?, ?)", (q, a, b))
    return jsonify({"ok": True})


@app.route("/api/polls/<int:poll_id>/vote", methods=["POST"])
def api_vote_poll(poll_id):
    user = get_current_user()
    if not user:
        return jsonify({"ok": False, "error": "Login required."}), 401
    choice = (request.get_json(silent=True) or {}).get("choice")
    if choice not in ("a", "b"):
        return jsonify({"ok": False, "error": "Invalid choice."}), 400
    with get_db() as conn:
        if conn.execute("SELECT 1 FROM poll_votes WHERE poll_id=? AND user_id=?", (poll_id, user["user_id"])).fetchone():
            return jsonify({"ok": False, "error": "Already voted."}), 409
        conn.execute("INSERT INTO poll_votes VALUES (?, ?, ?)", (poll_id, user["user_id"], choice))
        col = "votes_a" if choice == "a" else "votes_b"
        conn.execute(f"UPDATE polls SET {col} = {col} + 1 WHERE id = ?", (poll_id,))
        updated = dict(conn.execute("SELECT * FROM polls WHERE id = ?", (poll_id,)).fetchone())
    return jsonify({"ok": True, "poll": updated})


@app.route("/api/shop/buy", methods=["POST"])
def api_shop_buy():
    user = get_current_user()
    if not user:
        return jsonify({"ok": False, "error": "Login required."}), 401
    item_id = (request.get_json(silent=True) or {}).get("item_id")
    item = next((x for x in SHOP_ITEMS if x["id"] == item_id), None)
    if not item:
        return jsonify({"ok": False, "error": "Item not found."}), 404
    if user["coins"] < item["cost"]:
        return jsonify({"ok": False, "error": "Coins kam hain."}), 400
    with get_db() as conn:
        conn.execute(
            "UPDATE users SET coins = coins - ?, equipped_badge = ?, flex_score = flex_score + 25 WHERE user_id = ?",
            (item["cost"], item["name"], user["user_id"]),
        )
        push_notif(conn, user["user_id"], f"{item['name']} unlock aur equip ho gaya!")
        updated = dict(conn.execute("SELECT * FROM users WHERE user_id = ?", (user["user_id"],)).fetchone())
        updated["is_owner"] = updated["user_id"] == OWNER_ID
    return jsonify({"ok": True, "user": updated})


@app.route("/api/dms", methods=["GET", "POST"])
def api_dms():
    user = get_current_user()
    if not user:
        return jsonify({"ok": False, "error": "Login required."}), 401
    if request.method == "GET":
        with get_db() as conn:
            rows = conn.execute(
                "SELECT * FROM dms WHERE sender_id=? OR recipient_id=? ORDER BY id DESC LIMIT 40",
                (user["user_id"], user["user_id"]),
            ).fetchall()
        return jsonify({"ok": True, "messages": [dict(r) for r in rows]})
    data = request.get_json(silent=True) or {}
    recipient = clean_id(data.get("recipient_id"))
    content = str(data.get("content", "")).strip()
    if not recipient or not content or len(content) > 300:
        return jsonify({"ok": False, "error": "Valid recipient ID aur message do."}), 400
    with get_db() as conn:
        conn.execute(
            "INSERT INTO dms (sender_id, sender_handle, recipient_id, content) VALUES (?, ?, ?, ?)",
            (user["user_id"], user["handle"], recipient, content),
        )
        push_notif(conn, recipient, f"@{user['handle']} ka naya DM aaya.")
    return jsonify({"ok": True})


INDEX_HTML = r"""<!doctype html>
<html lang="en">
<head>
  <meta charset="utf-8" />
  <meta name="viewport" content="width=device-width, initial-scale=1" />
  <title>AddFlex Arena · Owner Edition</title>
  <style>
    :root { --bg:#050914; --panel:#0c152b; --panel2:#122042; --line:rgba(255,255,255,.1); --text:#eef4ff; --muted:#93a4c3; --accent:#38bdf8; --accent2:#a855f7; --gold:#f59e0b; --ok:#22c55e; --err:#f87171; }
    * { box-sizing:border-box; }
    body { margin:0; font-family:system-ui,-apple-system,Segoe UI,Roboto,sans-serif; background:radial-gradient(circle at top,#112046 0%,var(--bg) 55%); color:var(--text); min-height:100vh; }
    header { position:sticky; top:0; z-index:30; display:flex; flex-wrap:wrap; gap:8px; align-items:center; justify-content:space-between; padding:12px 16px; background:rgba(12,21,43,.95); backdrop-filter:blur(10px); border-bottom:1px solid var(--line); }
    .brand { display:flex; align-items:center; gap:10px; font-weight:900; font-size:17px; }
    .owner-tag { padding:2px 8px; border-radius:999px; font-size:11px; font-weight:800; background:rgba(245,158,11,.18); color:#fcd34d; border:1px solid rgba(245,158,11,.45); }
    .controls { display:flex; flex-wrap:wrap; gap:8px; align-items:center; }
    .pill { padding:6px 10px; border-radius:999px; background:rgba(255,255,255,.07); border:1px solid var(--line); font-size:12px; font-weight:700; }
    button { cursor:pointer; border:0; border-radius:10px; padding:8px 12px; font-weight:700; font-size:13px; background:var(--accent); color:#04101f; }
    button.secondary { background:rgba(255,255,255,.1); color:var(--text); border:1px solid var(--line); }
    button.flex-btn { background:linear-gradient(135deg,var(--accent),var(--accent2)); color:#fff; }
    button.danger { background:rgba(248,113,113,.16); color:#fca5a5; border:1px solid rgba(248,113,113,.35); }
    .layout { max-width:1160px; margin:18px auto; padding:0 14px; display:grid; grid-template-columns:210px 1fr 300px; gap:16px; }
    @media (max-width:980px) { .layout { grid-template-columns:1fr; } }
    .card { background:var(--panel); border:1px solid var(--line); border-radius:16px; padding:14px; margin-bottom:14px; }
    .sticky { position:sticky; top:74px; }
    .nav-btn { width:100%; text-align:left; margin-bottom:6px; background:transparent; color:var(--muted); border:1px solid transparent; }
    .nav-btn.active { background:var(--panel2); color:var(--text); border-color:var(--line); }
    textarea,input,select { width:100%; border-radius:10px; border:1px solid var(--line); background:#070d1d; color:var(--text); padding:10px; font-size:14px; }
    .row { display:flex; gap:8px; align-items:center; flex-wrap:wrap; }
    .post,.shop-item,.poll-box { padding:12px; border-radius:12px; background:rgba(255,255,255,.03); border:1px solid var(--line); margin-bottom:10px; }
    .post.owner-post { border-color:rgba(245,158,11,.42); box-shadow:0 0 0 1px rgba(245,158,11,.12) inset; }
    .meta { font-size:12px; color:var(--muted); margin-bottom:4px; }
    .hidden { display:none !important; }
    .modal { position:fixed; inset:0; z-index:70; display:none; align-items:center; justify-content:center; padding:16px; background:rgba(2,6,15,.88); }
    .modal.open { display:flex; }
    .box { position:relative; width:100%; max-width:410px; background:var(--panel); border:1px solid var(--line); border-radius:18px; padding:20px; }
    .close-x { position:absolute; top:12px; right:12px; width:34px; height:34px; padding:0; border-radius:999px; font-size:20px; background:rgba(255,255,255,.12); color:var(--text); }
    .msg { font-size:13px; color:var(--ok); }
    .err { color:var(--err); }
    #toast { position:fixed; bottom:18px; right:18px; z-index:90; background:var(--panel2); border:1px solid var(--accent); padding:10px 14px; border-radius:12px; font-size:13px; display:none; }
  </style>
</head>
<body>
  <header>
    <div class="brand">
      <svg width="28" height="28" viewBox="0 0 32 32" aria-hidden="true">
        <defs><linearGradient id="afg" x1="0" y1="0" x2="1" y2="1"><stop offset="0%" stop-color="#38bdf8"/><stop offset="100%" stop-color="#a855f7"/></linearGradient></defs>
        <rect width="32" height="32" rx="9" fill="url(#afg)"/>
        <path d="M16 6L25 25h-4.4l-1.6-3.7h-6L11.4 25H7L16 6zm0 8.3l-1.6 3.8h3.2L16 14.3z" fill="#060d1f"/>
      </svg>
      <span>AddFlex Arena</span>
      <span class="owner-tag">OWNER MODE</span>
    </div>
    <div class="controls">
      <span class="pill" id="userBadge">Not Logged In</span>
      <span class="pill" id="coinsBadge">Coins: 0</span>
      <span class="pill" id="flexBadge">Flex: 0</span>
      <button type="button" class="secondary" id="musicBtn" onclick="toggleMusic()">Music: OFF</button>
      <button type="button" class="secondary hidden" id="switchIdBtn" onclick="openAuthModal(true)">Switch ID</button>
    </div>
  </header>

  <main class="layout">
    <aside>
      <div class="card sticky">
        <div class="meta" style="text-align:center;text-transform:uppercase;">Rooms</div>
        <button class="nav-btn active" data-room="ALL" onclick="selectRoom('ALL', this)">All Rooms</button>
        {% for r in rooms %}<button class="nav-btn" data-room="{{ r }}" onclick="selectRoom('{{ r }}', this)">{{ r }}</button>{% endfor %}
        <hr style="border:0;border-top:1px solid var(--line);margin:10px 0;" />
        <button class="nav-btn" onclick="switchView('feed')">Arena Feed</button>
        <button class="nav-btn" onclick="switchView('dm')">Direct Messages</button>
        <button class="nav-btn" onclick="switchView('shop')">Coin Shop</button>
        <button class="nav-btn" onclick="switchView('polls')">Polls</button>
        <button class="nav-btn" onclick="switchView('profile')">Profile & Alerts</button>
      </div>
    </aside>

    <section>
      <div id="feedView">
        <div class="card">
          <div class="row" style="margin-bottom:8px;">
            <select id="postRoom" style="max-width:165px;">{% for r in rooms %}<option value="{{ r }}">{{ r }}</option>{% endfor %}</select>
            <input id="feedSearch" type="text" placeholder="Search feed..." oninput="filterFeed()" style="max-width:220px;" />
            <span class="msg" id="postMsg"></span>
          </div>
          <textarea id="postInput" rows="3" placeholder="Apna flex, clip ya update likho..."></textarea>
          <div style="margin-top:10px;display:flex;justify-content:flex-end;"><button type="button" onclick="createPost()">Publish (+5 Flex)</button></div>
        </div>
        <div class="card" id="feedList">
          {% for p in posts %}
          <div class="post {% if p.is_owner %}owner-post{% endif %}" data-room="{{ p.room }}" data-text="{{ (p.author_id ~ ' ' ~ p.author_name ~ ' ' ~ p.author_handle ~ ' ' ~ p.content)|lower }}">
            <div class="meta">
              <strong>{{ p.author_name }}</strong> @{{ p.author_handle }} · {{ p.author_id }}
              {% if p.is_owner %}<span class="owner-tag">OWNER</span>{% endif %}
              · #{{ p.room }} · {{ p.created_at }}
            </div>
            <div class="body"></div>
            <div class="row" style="margin-top:8px;">
              <button type="button" class="secondary" onclick="reactPost({{ p.id }}, 'like', this)">Like (<span class="c">{{ p.likes }}</span>)</button>
              <button type="button" class="flex-btn" onclick="reactPost({{ p.id }}, 'flex', this)">Flex (<span class="c">{{ p.flexes }}</span>)</button>
              {% if current_user and (current_user.is_owner or current_user.user_id == p.author_id) %}
              <button type="button" class="danger" onclick="deletePost({{ p.id }})">Delete</button>
              {% endif %}
            </div>
          </div>
          {% endfor %}
        </div>
      </div>

      <div id="dmView" class="card hidden">
        <h3 style="margin-top:0;">Direct Messages</h3>
        <div class="row" style="margin-bottom:8px;">
          <input id="dmPeer" type="text" placeholder="Recipient ID (e.g. {{ owner_id }})" style="max-width:220px;" />
          <input id="dmText" type="text" placeholder="Message..." />
          <button type="button" onclick="sendDm()">Send</button>
        </div>
        <div id="dmList"></div>
      </div>

      <div id="shopView" class="card hidden">
        <h3 style="margin-top:0;">Coin Shop</h3>
        {% for s in shop_items %}
        <div class="shop-item row" style="justify-content:space-between;">
          <div><strong>{{ s.name }}</strong> <span class="meta">({{ s.cost }} coins)</span><div class="meta">{{ s.desc }}</div></div>
          <button type="button" onclick="buyItem('{{ s.id }}')">Unlock</button>
        </div>
        {% endfor %}
        <div id="shopMsg" class="msg"></div>
      </div>

      <div id="pollsView" class="card hidden">
        <h3 style="margin-top:0;">Arena Polls</h3>
        <div id="ownerPollBox" class="poll-box hidden">
          <div class="row" style="margin-bottom:6px;">
            <input id="pollQ" type="text" placeholder="Owner Poll Question..." />
          </div>
          <div class="row">
            <input id="pollA" type="text" placeholder="Option A" style="max-width:190px;" />
            <input id="pollB" type="text" placeholder="Option B" style="max-width:190px;" />
            <button type="button" onclick="createPoll()">Create Poll</button>
          </div>
        </div>
        {% for pl in polls %}
        <div class="poll-box" data-poll-id="{{ pl.id }}">
          <strong>{{ pl.question }}</strong>
          <div class="row" style="margin-top:10px;">
            <button type="button" class="secondary" onclick="votePoll({{ pl.id }}, 'a', this)">{{ pl.opt_a }} (<span class="va">{{ pl.votes_a }}</span>)</button>
            <button type="button" class="secondary" onclick="votePoll({{ pl.id }}, 'b', this)">{{ pl.opt_b }} (<span class="vb">{{ pl.votes_b }}</span>)</button>
          </div>
        </div>
        {% endfor %}
      </div>

      <div id="profileView" class="card hidden">
        <h3 style="margin-top:0;">Profile & Alerts</h3>
        <div class="row" style="margin-bottom:8px;">
          <input id="profName" type="text" placeholder="Username" value="{{ current_user.username if current_user else '' }}" />
          <input id="profHandle" type="text" placeholder="@handle" value="{{ current_user.handle if current_user else '' }}" />
        </div>
        <textarea id="bioInput" rows="2" placeholder="Apna bio likho...">{{ current_user.bio if current_user else '' }}</textarea>
        <div style="margin-top:8px;"><button type="button" onclick="saveProfile()">Save Profile</button> <span id="bioMsg" class="msg"></span></div>
        <h4>Notifications</h4>
        <div id="notifList">{% for n in notifs %}<div class="post"><div class="meta">{{ n.created_at }}</div><div>{{ n.message }}</div></div>{% endfor %}</div>
      </div>
    </section>

    <aside>
      <div class="card sticky">
        <h4 style="margin-top:0;">Top Flex Leaderboard</h4>
        {% for l in leaders %}
        <div class="row" style="justify-content:space-between;padding:6px 0;border-bottom:1px solid rgba(255,255,255,.06);">
          <span>#{{ loop.index }} <strong>{{ l.username }}</strong> @{{ l.handle }}</span>
          <span>{{ l.flex_score }} flex · {{ l.coins }}c</span>
        </div>
        {% endfor %}
      </div>
    </aside>
  </main>

  <div id="authModal" class="modal">
    <div class="box">
      <button id="authCloseBtn" class="close-x hidden" type="button" onclick="closeAuthModal()">×</button>
      <div class="brand" style="margin-bottom:10px;">
        <svg width="24" height="24" viewBox="0 0 32 32" aria-hidden="true">
          <rect width="32" height="32" rx="9" fill="#38bdf8"/>
          <path d="M16 6L25 25h-4.4l-1.6-3.7h-6L11.4 25H7L16 6z" fill="#060d1f"/>
        </svg>
        <span id="authTitle">Enter Arena ID</span>
      </div>
      <div style="display:flex;flex-direction:column;gap:8px;">
        <input id="loginIdInput" type="text" maxlength="24" placeholder="Arena ID (Owner: {{ owner_id }})" />
        <input id="loginNameInput" type="text" maxlength="28" placeholder="Username (e.g. Amit)" />
        <input id="loginHandleInput" type="text" maxlength="20" placeholder="Handle (e.g. straiky96)" />
      </div>
      <div style="margin-top:10px;"><button type="button" style="width:100%;" onclick="submitLogin()">Continue</button></div>
      <div id="authErr" class="msg err" style="margin-top:8px;"></div>
    </div>
  </div>

  <div id="toast"></div>

  <script>
    const OWNER_ID = {{ owner_id|tojson }};
    const POSTS = {{ posts|tojson }};
    let currentUser = {{ current_user|tojson }};
    let isSwitchingId = false, locked = true, activeRoom = "ALL";
    let audioCtx = null, masterGain = null, musicTimer = null, musicOn = false;

    function toast(msg) {
      const el = document.getElementById("toast");
      el.textContent = msg;
      el.style.display = "block";
      clearTimeout(toast._t);
      toast._t = setTimeout(() => { el.style.display = "none"; }, 2600);
    }

    function ensureAudio() {
      const Ctx = window.AudioContext || window.webkitAudioContext;
      if (!Ctx) return null;
      if (!audioCtx) {
        audioCtx = new Ctx();
        masterGain = audioCtx.createGain();
        masterGain.gain.value = 0.22;
        masterGain.connect(audioCtx.destination);
      }
      if (audioCtx.state === "suspended") audioCtx.resume().catch(() => {});
      return audioCtx;
    }

    function playSfx(freq = 540, dur = 0.09) {
      const ctx = ensureAudio();
      if (!ctx || !masterGain) return;
      const now = ctx.currentTime;
      const osc = ctx.createOscillator();
      const g = ctx.createGain();
      osc.type = "sine";
      osc.frequency.setValueAtTime(freq, now);
      osc.frequency.exponentialRampToValueAtTime(freq * 1.15, now + dur);
      g.gain.setValueAtTime(0.001, now);
      g.gain.linearRampToValueAtTime(0.16, now + 0.015);
      g.gain.exponentialRampToValueAtTime(0.0008, now + dur);
      osc.connect(g);
      g.connect(masterGain);
      osc.start(now);
      osc.stop(now + dur + 0.02);
    }

    const CHORDS = [
      [130.81, 196.0, 246.94, 293.66],
      [110.0,  164.81, 220.0, 261.63],
      [87.31,  130.81, 196.0, 220.0],
      [98.0,   146.83, 196.0, 246.94],
    ];

    function playPadChord(freqs, dur = 2.35) {
      const ctx = ensureAudio();
      if (!ctx || !masterGain) return;
      const now = ctx.currentTime;
      const filter = ctx.createBiquadFilter();
      filter.type = "lowpass";
      filter.frequency.setValueAtTime(900, now);
      filter.connect(masterGain);

      freqs.forEach((f, idx) => {
        const osc = ctx.createOscillator();
        const g = ctx.createGain();
        osc.type = idx === 0 ? "sine" : "triangle";
        osc.frequency.value = f;
        g.gain.setValueAtTime(0.0008, now);
        g.gain.linearRampToValueAtTime(0.055 / (idx * 0.4 + 1), now + 0.35);
        g.gain.exponentialRampToValueAtTime(0.0008, now + dur);
        osc.connect(g);
        g.connect(filter);
        osc.start(now);
        osc.stop(now + dur + 0.05);
      });
    }

    function toggleMusic() {
      musicOn = !musicOn;
      document.getElementById("musicBtn").textContent = musicOn ? "Music: ON" : "Music: OFF";
      clearInterval(musicTimer);
      musicTimer = null;
      if (!musicOn) return;
      playSfx(620, 0.08);
      let step = 0;
      playPadChord(CHORDS[0], 2.4);
      step = 1;
      musicTimer = setInterval(() => {
        if (!musicOn) return;
        playPadChord(CHORDS[step % CHORDS.length], 2.4);
        step++;
      }, 2500);
    }

    function renderUser() {
      const sw = document.getElementById("switchIdBtn");
      const pollBox = document.getElementById("ownerPollBox");
      if (currentUser) {
        const role = currentUser.is_owner ? " [OWNER]" : "";
        const badge = currentUser.equipped_badge && currentUser.equipped_badge !== "Rookie"
          ? ` · ${currentUser.equipped_badge}` : "";
        document.getElementById("userBadge").textContent =
          `${currentUser.username} @${currentUser.handle} · ${currentUser.user_id}${role}${badge}`;
        document.getElementById("coinsBadge").textContent = `Coins: ${currentUser.coins}`;
        document.getElementById("flexBadge").textContent = `Flex: ${currentUser.flex_score}`;
        sw.classList.remove("hidden");
        pollBox.classList.toggle("hidden", !currentUser.is_owner);
      } else {
        document.getElementById("userBadge").textContent = "Not Logged In";
        document.getElementById("coinsBadge").textContent = "Coins: 0";
        document.getElementById("flexBadge").textContent = "Flex: 0";
        sw.classList.add("hidden");
        pollBox.classList.add("hidden");
      }
    }

    // Strict rule:
    // - First login / logged out => NO X, NO backdrop close, NO Escape close
    // - Logged in + Switch ID => X visible, cancel keeps old session safe
    function openAuthModal(switching = false) {
      if (switching && !currentUser) return;
      isSwitchingId = Boolean(switching);
      locked = !(currentUser && isSwitchingId);
      document.getElementById("authCloseBtn").classList.toggle("hidden", locked);
      document.getElementById("authTitle").textContent = locked ? "Enter Arena ID" : "Switch Arena ID";
      document.getElementById("authErr").textContent = "";
      document.getElementById("loginIdInput").value = currentUser ? currentUser.user_id : "";
      document.getElementById("loginNameInput").value = currentUser ? currentUser.username : "";
      document.getElementById("loginHandleInput").value = currentUser ? currentUser.handle : "";
      document.getElementById("authModal").classList.add("open");
      setTimeout(() => document.getElementById("loginIdInput").focus(), 40);
    }

    function closeAuthModal() {
      if (locked) return;
      isSwitchingId = false;
      document.getElementById("authModal").classList.remove("open");
    }

    document.getElementById("authModal").addEventListener("click", (e) => {
      if (e.target.id === "authModal" && !locked) closeAuthModal();
    });
    document.addEventListener("keydown", (e) => {
      if (e.key === "Escape" && !locked) closeAuthModal();
    });

    async function submitLogin() {
      const res = await fetch("/api/login", {
        method: "POST",
        headers: { "Content-Type": "application/json" },
        body: JSON.stringify({
          user_id: document.getElementById("loginIdInput").value,
          username: document.getElementById("loginNameInput").value,
          handle: document.getElementById("loginHandleInput").value,
        }),
      });
      const data = await res.json();
      if (!res.ok || !data.ok) {
        document.getElementById("authErr").textContent = data.error || "Login failed";
        return;
      }
      currentUser = data.user;
      isSwitchingId = false;
      renderUser();
      playSfx(740, 0.12);
      document.getElementById("authModal").classList.remove("open");
      toast(`Active: ${currentUser.username} (@${currentUser.handle})`);
    }

    function switchView(view) {
      ["feed", "dm", "shop", "polls", "profile"].forEach((v) => {
        document.getElementById(v + "View").classList.toggle("hidden", v !== view);
      });
      if ((view === "dm" || view === "profile") && !currentUser) {
        openAuthModal(false);
        return;
      }
      if (view === "dm") loadDms();
    }

    function selectRoom(room, btn) {
      activeRoom = room;
      document.querySelectorAll(".nav-btn[data-room]").forEach((b) => b.classList.remove("active"));
      if (btn) btn.classList.add("active");
      switchView("feed");
      filterFeed();
    }

    function filterFeed() {
      const q = (document.getElementById("feedSearch").value || "").trim().toLowerCase();
      document.querySelectorAll("#feedList .post").forEach((el) => {
        const roomOk = activeRoom === "ALL" || el.dataset.room === activeRoom;
        const textOk = !q || (el.dataset.text || "").includes(q);
        el.classList.toggle("hidden", !(roomOk && textOk));
      });
    }

    async function createPost() {
      if (!currentUser) return openAuthModal(false);
      const res = await fetch("/api/posts", {
        method: "POST",
        headers: { "Content-Type": "application/json" },
        body: JSON.stringify({
          room: document.getElementById("postRoom").value,
          content: document.getElementById("postInput").value,
        }),
      });
      const data = await res.json();
      const msg = document.getElementById("postMsg");
      if (!res.ok || !data.ok) {
        msg.className = "msg err";
        msg.textContent = data.error || "Error";
        return;
      }
      playSfx(640, 0.09);
      location.reload();
    }

    async function deletePost(id) {
      if (!currentUser) return openAuthModal(false);
      const res = await fetch(`/api/posts/${id}`, { method: "DELETE" });
      const data = await res.json();
      if (res.ok && data.ok) {
        playSfx(360, 0.1);
        location.reload();
      } else {
        toast(data.error || "Delete failed");
      }
    }

    async function reactPost(id, kind, btn) {
      if (!currentUser) return openAuthModal(false);
      const res = await fetch(`/api/posts/${id}/react`, {
        method: "POST",
        headers: { "Content-Type": "application/json" },
        body: JSON.stringify({ kind }),
      });
      const data = await res.json();
      if (res.ok && data.ok) {
        const card = btn.closest(".post");
        card.querySelectorAll(".c")[0].textContent = data.post.likes;
        card.querySelectorAll(".c")[1].textContent = data.post.flexes;
        playSfx(kind === "flex" ? 880 : 540, 0.08);
        toast(kind === "flex" ? "Flex sent!" : "Liked!");
      } else {
        toast(data.error || "Already reacted");
      }
    }

    async function loadDms() {
      if (!currentUser) return;
      const res = await fetch("/api/dms");
      const data = await res.json();
      const box = document.getElementById("dmList");
      box.innerHTML = "";
      (data.messages || []).forEach((m) => {
        const div = document.createElement("div");
        div.className = "post";
        div.textContent = `@${m.sender_handle} (${m.sender_id}) → ${m.recipient_id}: ${m.content}`;
        box.appendChild(div);
      });
    }

    async function sendDm() {
      if (!currentUser) return openAuthModal(false);
      const res = await fetch("/api/dms", {
        method: "POST",
        headers: { "Content-Type": "application/json" },
        body: JSON.stringify({
          recipient_id: document.getElementById("dmPeer").value,
          content: document.getElementById("dmText").value,
        }),
      });
      const data = await res.json();
      if (res.ok && data.ok) {
        document.getElementById("dmText").value = "";
        playSfx(590, 0.08);
        loadDms();
        toast("DM sent");
      } else {
        toast(data.error || "DM failed");
      }
    }

    async function buyItem(itemId) {
      if (!currentUser) return openAuthModal(false);
      const res = await fetch("/api/shop/buy", {
        method: "POST",
        headers: { "Content-Type": "application/json" },
        body: JSON.stringify({ item_id: itemId }),
      });
      const data = await res.json();
      const msg = document.getElementById("shopMsg");
      if (!res.ok || !data.ok) {
        msg.className = "msg err";
        msg.textContent = data.error || "Unlock failed";
        return;
      }
      currentUser = data.user;
      renderUser();
      msg.className = "msg";
      msg.textContent = `Equipped: ${currentUser.equipped_badge}`;
      playSfx(820, 0.12);
    }

    async function createPoll() {
      if (!currentUser || !currentUser.is_owner) return toast("Owner only");
      const res = await fetch("/api/polls", {
        method: "POST",
        headers: { "Content-Type": "application/json" },
        body: JSON.stringify({
          question: document.getElementById("pollQ").value,
          opt_a: document.getElementById("pollA").value,
          opt_b: document.getElementById("pollB").value,
        }),
      });
      const data = await res.json();
      if (res.ok && data.ok) {
        playSfx(720, 0.1);
        location.reload();
      } else {
        toast(data.error || "Poll failed");
      }
    }

    async function votePoll(pollId, choice, btn) {
      if (!currentUser) return openAuthModal(false);
      const res = await fetch(`/api/polls/${pollId}/vote`, {
        method: "POST",
        headers: { "Content-Type": "application/json" },
        body: JSON.stringify({ choice }),
      });
      const data = await res.json();
      if (res.ok && data.ok) {
        const box = btn.closest(".poll-box");
        box.querySelector(".va").textContent = data.poll.votes_a;
        box.querySelector(".vb").textContent = data.poll.votes_b;
        playSfx(700, 0.08);
        toast("Vote recorded");
      } else {
        toast(data.error || "Already voted");
      }
    }

    async function saveProfile() {
      if (!currentUser) return openAuthModal(false);
      const res = await fetch("/api/profile", {
        method: "POST",
        headers: { "Content-Type": "application/json" },
        body: JSON.stringify({
          username: document.getElementById("profName").value,
          handle: document.getElementById("profHandle").value,
          bio: document.getElementById("bioInput").value,
        }),
      });
      const data = await res.json();
      const msg = document.getElementById("bioMsg");
      if (res.ok && data.ok) {
        currentUser = data.user;
        renderUser();
        msg.className = "msg";
        msg.textContent = "Profile saved!";
      } else {
        msg.className = "msg err";
        msg.textContent = data.error || "Failed";
      }
    }

    document.addEventListener("DOMContentLoaded", () => {
      document.querySelectorAll("#feedList .post").forEach((el, i) => {
        if (POSTS[i]) el.querySelector(".body").textContent = POSTS[i].content;
      });
      renderUser();
      if (currentUser) loadDms();
      if (!currentUser) openAuthModal(false);
    });
  </script>
</body>
</html>
"""

if __name__ == "__main__":
    app.run(host="0.0.0.0", port=int(os.environ.get("PORT", 5000)), debug=True)
