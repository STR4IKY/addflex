import os
import sqlite3
from flask import Flask, jsonify, make_response, render_template_string, request

app = Flask(__name__)

DB_PATH = os.environ.get("ADDFLEX_DB", "addflex.db")
COOKIE_NAME = "addflex_uid"

ADSTERRA_KEY = "ef4e571dc070cd45e21024024e9113df"
ADSTERRA_SRC = "https://bauval.org/22/ef4e571dc070cd45e21024024e9113df"

ROOMS = ["General", "Flex Zone", "Gaming", "Squad", "Clips"]
SHOP_ITEMS = [
    {"id": "neon_tag", "name": "Neon Tag", "cost": 50, "desc": "Profile ke saath neon flex badge"},
    {"id": "vip_frame", "name": "VIP Frame", "cost": 120, "desc": "Posts mein glow border"},
    {"id": "boost_x2", "name": "Flex Boost", "cost": 200, "desc": "Extra flex status unlock"},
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
                coins INTEGER NOT NULL DEFAULT 50,
                ads_watched INTEGER NOT NULL DEFAULT 0,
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
                is_read INTEGER NOT NULL DEFAULT 0,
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
                "INSERT INTO posts (author_id, room, content, flexes) VALUES (?, ?, ?, ?)",
                ("ARENA_BOT", "General", "AddFlex Arena Part A live hai — permanent 300x250 banner aur Watch Ad ready.", 5),
            )
        if conn.execute("SELECT COUNT(*) AS c FROM polls").fetchone()["c"] == 0:
            conn.execute(
                "INSERT INTO polls (question, opt_a, opt_b) VALUES (?, ?, ?)",
                ("Next Arena event kaunsa ho?", "1v1 Flex Battle", "Squad Clip Night"),
            )


init_db()


def clean_id(raw):
    uid = "".join(ch for ch in str(raw or "").strip().upper() if ch.isalnum() or ch in "_-")
    return uid if 3 <= len(uid) <= 24 else None


def get_current_user():
    uid = (request.cookies.get(COOKIE_NAME) or "").strip()
    if not uid:
        return None
    with get_db() as conn:
        row = conn.execute(
            "SELECT user_id, coins, ads_watched, flex_score, equipped_badge, bio FROM users WHERE user_id = ?",
            (uid,),
        ).fetchone()
        return dict(row) if row else None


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
        adsterra_key=ADSTERRA_KEY,
        adsterra_src=ADSTERRA_SRC,
    )


@app.route("/api/session")
def api_session():
    u = get_current_user()
    return jsonify({"logged_in": bool(u), "user": u})


@app.route("/api/login", methods=["POST"])
def api_login():
    data = request.get_json(silent=True) or {}
    user_id = clean_id(data.get("user_id"))
    if not user_id:
        return jsonify({"ok": False, "error": "ID 3-24 chars (A-Z, 0-9, _, -) ki honi chahiye."}), 400
    with get_db() as conn:
        conn.execute("INSERT OR IGNORE INTO users (user_id) VALUES (?)", (user_id,))
        push_notif(conn, user_id, f"Welcome @{user_id}! Arena session active.")
        user = dict(conn.execute("SELECT * FROM users WHERE user_id = ?", (user_id,)).fetchone())
    resp = make_response(jsonify({"ok": True, "user": user}))
    is_https = request.is_secure or request.headers.get("X-Forwarded-Proto", "").lower() == "https"
    resp.set_cookie(COOKIE_NAME, user_id, httponly=True, samesite="Lax", secure=is_https, max_age=60 * 60 * 24 * 30)
    return resp


@app.route("/api/profile", methods=["POST"])
def api_profile():
    user = get_current_user()
    if not user:
        return jsonify({"ok": False, "error": "Login required."}), 401
    bio = str((request.get_json(silent=True) or {}).get("bio", "")).strip()[:140]
    with get_db() as conn:
        conn.execute("UPDATE users SET bio = ? WHERE user_id = ?", (bio, user["user_id"]))
        updated = dict(conn.execute("SELECT * FROM users WHERE user_id = ?", (user["user_id"],)).fetchone())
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
    with get_db() as conn:
        conn.execute("INSERT INTO posts (author_id, room, content) VALUES (?, ?, ?)", (user["user_id"], room, content))
        conn.execute("UPDATE users SET flex_score = flex_score + 5 WHERE user_id = ?", (user["user_id"],))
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
            push_notif(conn, post["author_id"], f"@{user['user_id']} ne tumhari post par {kind} kiya.")
        updated = dict(conn.execute("SELECT id, likes, flexes FROM posts WHERE id = ?", (post_id,)).fetchone())
    return jsonify({"ok": True, "post": updated})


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
        return jsonify({"ok": False, "error": "Coins kam hain, Watch Ad se kamao."}), 400
    with get_db() as conn:
        conn.execute(
            "UPDATE users SET coins = coins - ?, equipped_badge = ?, flex_score = flex_score + 25 WHERE user_id = ?",
            (item["cost"], item["name"], user["user_id"]),
        )
        push_notif(conn, user["user_id"], f"{item['name']} unlock aur equip ho gaya!")
        updated = dict(conn.execute("SELECT * FROM users WHERE user_id = ?", (user["user_id"],)).fetchone())
    return jsonify({"ok": True, "user": updated})


@app.route("/api/dms", methods=["GET", "POST"])
def api_dms():
    user = get_current_user()
    if not user:
        return jsonify({"ok": False, "error": "Login required."}), 401
    if request.method == "GET":
        peer = clean_id(request.args.get("peer"))
        with get_db() as conn:
            if peer:
                rows = conn.execute(
                    "SELECT * FROM dms WHERE (sender_id=? AND recipient_id=?) OR (sender_id=? AND recipient_id=?) ORDER BY id DESC LIMIT 40",
                    (user["user_id"], peer, peer, user["user_id"]),
                ).fetchall()
            else:
                rows = conn.execute(
                    "SELECT * FROM dms WHERE sender_id=? OR recipient_id=? ORDER BY id DESC LIMIT 40",
                    (user["user_id"], user["user_id"]),
                ).fetchall()
        return jsonify({"ok": True, "messages": [dict(r) for r in rows]})
    data = request.get_json(silent=True) or {}
    recipient = clean_id(data.get("recipient_id"))
    content = str(data.get("content", "")).strip()
    if not recipient or not content or len(content) > 300:
        return jsonify({"ok": False, "error": "Valid recipient aur message do."}), 400
    with get_db() as conn:
        conn.execute("INSERT INTO dms (sender_id, recipient_id, content) VALUES (?, ?, ?)", (user["user_id"], recipient, content))
        push_notif(conn, recipient, f"@{user['user_id']} ka naya DM aaya.")
    return jsonify({"ok": True})


@app.route("/api/reward-ad", methods=["POST"])
def api_reward_ad():
    user = get_current_user()
    if not user:
        return jsonify({"ok": False, "error": "Login required."}), 401
    reward = 25
    with get_db() as conn:
        conn.execute(
            "UPDATE users SET coins = coins + ?, ads_watched = ads_watched + 1, flex_score = flex_score + 15 WHERE user_id = ?",
            (reward, user["user_id"]),
        )
        push_notif(conn, user["user_id"], f"Watch Ad reward: +{reward} coins mile.")
        updated = dict(conn.execute("SELECT * FROM users WHERE user_id = ?", (user["user_id"],)).fetchone())
    return jsonify({"ok": True, "reward": reward, "user": updated})


INDEX_HTML = r"""<!doctype html>
<html lang="en">
<head>
  <meta charset="utf-8" />
  <meta name="viewport" content="width=device-width, initial-scale=1" />
  <title>AddFlex Arena</title>
  <style>
    :root { --bg:#050914; --panel:#0c152b; --panel2:#122042; --line:rgba(255,255,255,.1); --text:#eef4ff; --muted:#93a4c3; --accent:#38bdf8; --accent2:#a855f7; --ok:#22c55e; --err:#f87171; }
    * { box-sizing:border-box; }
    body { margin:0; font-family:system-ui,-apple-system,Segoe UI,Roboto,sans-serif; background:radial-gradient(circle at top,#112046 0%,var(--bg) 55%); color:var(--text); min-height:100vh; }
    header { position:sticky; top:0; z-index:30; display:flex; flex-wrap:wrap; gap:10px; align-items:center; justify-content:space-between; padding:12px 18px; background:rgba(12,21,43,.94); backdrop-filter:blur(10px); border-bottom:1px solid var(--line); }
    .brand { font-weight:900; font-size:18px; }
    .controls { display:flex; flex-wrap:wrap; gap:8px; align-items:center; }
    .pill { padding:6px 11px; border-radius:999px; font-size:12px; font-weight:700; background:rgba(255,255,255,.06); border:1px solid var(--line); }
    button { cursor:pointer; border:0; border-radius:10px; padding:8px 13px; font-weight:700; font-size:13px; background:var(--accent); color:#04101f; }
    button.secondary { background:rgba(255,255,255,.09); color:var(--text); border:1px solid var(--line); }
    button.flex-btn { background:linear-gradient(135deg,var(--accent),var(--accent2)); color:#fff; }
    button:disabled { opacity:.45; cursor:not-allowed; }
    .layout { max-width:1160px; margin:18px auto; padding:0 14px; display:grid; grid-template-columns:215px 1fr 330px; gap:16px; }
    @media (max-width:980px) { .layout { grid-template-columns:1fr; } }
    .card { background:var(--panel); border:1px solid var(--line); border-radius:16px; padding:14px; margin-bottom:14px; }
    .sticky { position:sticky; top:74px; }
    .nav-btn { width:100%; text-align:left; margin-bottom:6px; background:transparent; color:var(--muted); border:1px solid transparent; }
    .nav-btn.active { background:var(--panel2); color:var(--text); border-color:var(--line); }
    textarea,input,select { width:100%; border-radius:10px; border:1px solid var(--line); background:#070d1d; color:var(--text); padding:10px 12px; font-size:14px; }
    .row { display:flex; gap:8px; align-items:center; flex-wrap:wrap; }
    .post,.shop-item,.poll-box { padding:12px; border-radius:12px; background:rgba(255,255,255,.03); border:1px solid var(--line); margin-bottom:10px; }
    .meta { font-size:12px; color:var(--muted); margin-bottom:5px; }
    .label { font-size:11px; color:var(--muted); text-transform:uppercase; letter-spacing:.8px; text-align:center; margin-bottom:8px; }
    .ad-slot { width:300px; min-height:250px; margin:0 auto; border-radius:12px; overflow:hidden; background:#070d1d; }
    .leader-row { display:flex; justify-content:space-between; padding:7px 0; border-bottom:1px solid rgba(255,255,255,.06); font-size:13px; }
    .msg { font-size:13px; color:var(--ok); min-height:18px; }
    .err { color:var(--err); }
    .hidden { display:none !important; }
    .modal-backdrop,.ad-overlay { position:fixed; inset:0; z-index:70; display:none; align-items:center; justify-content:center; padding:16px; background:rgba(2,6,15,.88); }
    .modal-backdrop.open,.ad-overlay.open { display:flex; }
    .modal-box,.ad-box { position:relative; width:100%; max-width:400px; background:var(--panel); border:1px solid var(--line); border-radius:18px; padding:20px; text-align:center; }
    .modal-box { text-align:left; }
    .close-x { position:absolute; top:12px; right:12px; width:34px; height:34px; padding:0; border-radius:999px; font-size:20px; background:rgba(255,255,255,.12); color:var(--text); }
    #toast { position:fixed; bottom:18px; right:18px; z-index:90; background:var(--panel2); border:1px solid var(--accent); padding:10px 14px; border-radius:12px; font-size:13px; display:none; }
  </style>
</head>
<body>
  <header>
    <div class="brand">AddFlex Arena</div>
    <div class="controls">
      <span class="pill" id="userBadge">ID: Not Logged In</span>
      <span class="pill" id="badgePill">Badge: Rookie</span>
      <span class="pill" id="coinsBadge">Coins: 0</span>
      <span class="pill" id="flexBadge">Flex: 0</span>
      <button type="button" onclick="startWatchAd()">Watch Ad (+25)</button>
      <button type="button" class="secondary" id="musicBtn" onclick="toggleBgMusic()">Music: OFF</button>
      <button type="button" class="secondary hidden" id="switchIdBtn" onclick="openAuthModal({ switching: true })">Switch ID</button>
    </div>
  </header>

  <main class="layout">
    <aside>
      <div class="card sticky">
        <div class="label">Rooms</div>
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
          <h3 style="margin-top:0;">Post to Arena</h3>
          <div class="row" style="margin-bottom:8px;">
            <select id="postRoom" style="max-width:170px;">{% for r in rooms %}<option value="{{ r }}">{{ r }}</option>{% endfor %}</select>
            <input id="feedSearch" type="text" placeholder="Search feed..." oninput="filterFeed()" style="max-width:220px;" />
            <span class="msg" id="postMsg"></span>
          </div>
          <textarea id="postInput" rows="3" placeholder="Apna flex, clip ya update likho..."></textarea>
          <div style="margin-top:10px;display:flex;justify-content:flex-end;"><button type="button" onclick="createPost()">Publish (+5 Flex)</button></div>
        </div>
        <div class="card">
          <h3 style="margin-top:0;">Live Feed</h3>
          <div id="feedList">
            {% for p in posts %}
            <div class="post" data-room="{{ p.room }}" data-text="{{ (p.author_id ~ ' ' ~ p.content)|lower }}">
              <div class="meta">@{{ p.author_id }} · #{{ p.room }} · {{ p.created_at }}</div>
              <div class="post-body"></div>
              <div class="row" style="margin-top:9px;">
                <button type="button" class="secondary" onclick="reactPost({{ p.id }}, 'like', this)">Like (<span class="cnt">{{ p.likes }}</span>)</button>
                <button type="button" class="flex-btn" onclick="reactPost({{ p.id }}, 'flex', this)">Flex (<span class="cnt">{{ p.flexes }}</span>)</button>
              </div>
            </div>
            {% endfor %}
          </div>
        </div>
      </div>

      <div id="dmView" class="card hidden">
        <h3 style="margin-top:0;">Direct Messages</h3>
        <div class="row" style="margin-bottom:10px;">
          <input id="dmPeerInput" type="text" placeholder="Recipient ID (e.g. ARENA_BOT)" style="max-width:240px;" />
          <button type="button" class="secondary" onclick="loadDms()">Load</button>
        </div>
        <div class="row" style="margin-bottom:10px;">
          <input id="dmTextInput" type="text" placeholder="Message likho..." />
          <button type="button" onclick="sendDm()">Send</button>
        </div>
        <div id="dmMsg" class="msg" style="margin-bottom:8px;"></div>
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
        <textarea id="bioInput" rows="2" placeholder="Apna bio likho...">{{ current_user.bio if current_user else '' }}</textarea>
        <div style="margin-top:8px;"><button type="button" onclick="saveBio()">Save Bio</button> <span id="bioMsg" class="msg"></span></div>
        <h4>Notifications</h4>
        <div id="notifList">{% for n in notifs %}<div class="post"><div class="meta">{{ n.created_at }}</div><div>{{ n.message }}</div></div>{% endfor %}</div>
      </div>
    </section>

    <aside>
      <div class="card sticky">
        <div class="label">Permanent Banner · 300×250</div>
        <div id="permanentBannerSlot" class="ad-slot"></div>
        <h4 style="margin:16px 0 8px;">Top Flex Leaderboard</h4>
        {% for l in leaders %}
        <div class="leader-row"><span>#{{ loop.index }} @{{ l.user_id }}</span><span>{{ l.flex_score }} flex · {{ l.coins }}c</span></div>
        {% endfor %}
      </div>
    </aside>
  </main>

  <div id="authModal" class="modal-backdrop" role="dialog" aria-modal="true">
    <div class="modal-box">
      <button id="authCloseBtn" class="close-x hidden" type="button" aria-label="Cancel Switch ID" onclick="closeAuthModal()">×</button>
      <h3 id="authTitle" style="margin-top:0;">Enter Your Arena ID</h3>
      <p id="authSubtitle" class="meta">Pehli baar login ke liye ID zaroori hai.</p>
      <input id="loginIdInput" type="text" maxlength="24" placeholder="e.g. STRAIKY_96" />
      <div style="margin-top:12px;"><button type="button" style="width:100%;" onclick="submitLogin()">Continue</button></div>
      <div id="authMsg" class="msg err" style="margin-top:8px;"></div>
    </div>
  </div>

  <div id="adOverlay" class="ad-overlay" role="dialog" aria-modal="true">
    <div class="ad-box">
      <h3 style="margin:0;">Sponsored Reward Ad</h3>
      <div id="adTimerText" class="meta" style="margin-top:4px;">Please wait 5s...</div>
      <div id="rewardAdSlot" class="ad-slot" style="margin:12px auto;"></div>
      <button id="claimRewardBtn" type="button" disabled onclick="claimReward()">Claim +25 Coins</button>
      <button type="button" class="secondary" style="margin-left:6px;" onclick="closeAdOverlay()">Close</button>
    </div>
  </div>

  <div id="toast"></div>

  <script>
    const ADSTERRA_KEY = {{ adsterra_key|tojson }};
    const ADSTERRA_SRC = {{ adsterra_src|tojson }};
    const RAW_POSTS = {{ posts|tojson }};
    let currentUser = {{ current_user|tojson }};
    let isSwitchingId = false, authModalLocked = true, activeRoom = "ALL";
    let audioCtx = null, musicTimer = null, musicEnabled = false, pausedByAd = false;

    function showToast(text) {
      const el = document.getElementById("toast");
      el.textContent = text;
      el.style.display = "block";
      clearTimeout(showToast._t);
      showToast._t = setTimeout(() => { el.style.display = "none"; }, 2600);
    }

    function ensureAudio() {
      const Ctx = window.AudioContext || window.webkitAudioContext;
      if (!Ctx) return null;
      if (!audioCtx) audioCtx = new Ctx();
      if (audioCtx.state === "suspended") audioCtx.resume();
      return audioCtx;
    }

    function playSfx(freq = 540, duration = 0.08) {
      const ctx = ensureAudio();
      if (!ctx) return;
      const osc = ctx.createOscillator();
      const gain = ctx.createGain();
      osc.type = "sine";
      osc.frequency.value = freq;
      gain.gain.setValueAtTime(0.035, ctx.currentTime);
      gain.gain.exponentialRampToValueAtTime(0.0001, ctx.currentTime + duration);
      osc.connect(gain); gain.connect(ctx.destination);
      osc.start(); osc.stop(ctx.currentTime + duration);
    }

    function startMusic() {
      if (musicTimer) return;
      const notes = [220, 261.63, 293.66, 329.63, 392.0];
      let i = 0;
      musicTimer = setInterval(() => {
        if (!musicEnabled) return;
        const ctx = ensureAudio();
        if (!ctx) return;
        const osc = ctx.createOscillator();
        const gain = ctx.createGain();
        osc.type = "triangle";
        osc.frequency.value = notes[i % notes.length];
        gain.gain.setValueAtTime(0.02, ctx.currentTime);
        gain.gain.exponentialRampToValueAtTime(0.0001, ctx.currentTime + 0.42);
        osc.connect(gain); gain.connect(ctx.destination);
        osc.start(); osc.stop(ctx.currentTime + 0.45);
        i++;
      }, 620);
    }

    function stopMusic() {
      if (musicTimer) { clearInterval(musicTimer); musicTimer = null; }
    }

    function updateMusicBtn() {
      document.getElementById("musicBtn").textContent = musicEnabled ? "Music: ON" : "Music: OFF";
    }

    function toggleBgMusic() {
      musicEnabled = !musicEnabled;
      pausedByAd = false;
      if (musicEnabled) { startMusic(); playSfx(660, 0.08); }
      else { stopMusic(); }
      updateMusicBtn();
    }

    function renderUserUI() {
      const switchBtn = document.getElementById("switchIdBtn");
      if (currentUser) {
        document.getElementById("userBadge").textContent = "ID: @" + currentUser.user_id;
        document.getElementById("badgePill").textContent = "Badge: " + (currentUser.equipped_badge || "Rookie");
        document.getElementById("coinsBadge").textContent = "Coins: " + currentUser.coins;
        document.getElementById("flexBadge").textContent = "Flex: " + currentUser.flex_score;
        switchBtn.classList.remove("hidden");
      } else {
        document.getElementById("userBadge").textContent = "ID: Not Logged In";
        document.getElementById("badgePill").textContent = "Badge: Rookie";
        document.getElementById("coinsBadge").textContent = "Coins: 0";
        document.getElementById("flexBadge").textContent = "Flex: 0";
        switchBtn.classList.add("hidden");
      }
    }

    // Logged out / first login => NO X, NO backdrop, NO Escape.
    // Logged in + Switch ID => X visible; cancel keeps currentUser untouched.
    function syncAuthModalLock() {
      const hasSession = Boolean(currentUser && currentUser.user_id);
      authModalLocked = !(hasSession && isSwitchingId);
      document.getElementById("authCloseBtn").classList.toggle("hidden", authModalLocked);
      document.getElementById("authTitle").textContent =
        hasSession && isSwitchingId ? "Switch Arena ID" : "Enter Your Arena ID";
      document.getElementById("authSubtitle").textContent =
        hasSession && isSwitchingId
          ? "Current ID: @" + currentUser.user_id + " (cancel karne ke liye × dabao)."
          : "Pehli baar login ke liye ID zaroori hai.";
    }

    function openAuthModal({ switching = false } = {}) {
      if (switching && !currentUser) return;
      isSwitchingId = Boolean(switching);
      document.getElementById("authMsg").textContent = "";
      document.getElementById("loginIdInput").value = "";
      syncAuthModalLock();
      document.getElementById("authModal").classList.add("open");
      setTimeout(() => document.getElementById("loginIdInput").focus(), 40);
    }

    function closeAuthModal() {
      if (authModalLocked) return;
      isSwitchingId = false;
      document.getElementById("authModal").classList.remove("open");
    }

    document.getElementById("authModal").addEventListener("click", (e) => {
      if (e.target.id === "authModal" && !authModalLocked) closeAuthModal();
    });
    document.addEventListener("keydown", (e) => {
      if (e.key === "Escape" && !authModalLocked) closeAuthModal();
    });

    async function submitLogin() {
      const val = document.getElementById("loginIdInput").value;
      const res = await fetch("/api/login", {
        method: "POST",
        headers: { "Content-Type": "application/json" },
        body: JSON.stringify({ user_id: val }),
      });
      const data = await res.json();
      if (!res.ok || !data.ok) {
        document.getElementById("authMsg").textContent = data.error || "Login failed.";
        return;
      }
      currentUser = data.user;
      isSwitchingId = false;
      renderUserUI();
      playSfx(740, 0.12);
      document.getElementById("authModal").classList.remove("open");
      showToast("Logged in as @" + currentUser.user_id);
    }

    function hydrateFeedText() {
      const cards = document.querySelectorAll("#feedList .post");
      cards.forEach((card, idx) => {
        const body = card.querySelector(".post-body");
        if (body && RAW_POSTS[idx]) body.textContent = RAW_POSTS[idx].content;
      });
    }

    function switchView(view) {
      ["feed", "dm", "shop", "polls", "profile"].forEach((v) => {
        document.getElementById(v + "View").classList.toggle("hidden", v !== view);
      });
      if (view === "dm" || view === "profile") {
        if (!currentUser) { openAuthModal({ switching: false }); return; }
        if (view === "dm") loadDms();
      }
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
      document.querySelectorAll("#feedList .post").forEach((p) => {
        const roomOk = activeRoom === "ALL" || p.dataset.room === activeRoom;
        const textOk = !q || (p.dataset.text || "").includes(q);
        p.classList.toggle("hidden", !(roomOk && textOk));
      });
    }

    async function createPost() {
      if (!currentUser) { openAuthModal({ switching: false }); return; }
      const content = document.getElementById("postInput").value;
      const room = document.getElementById("postRoom").value;
      const res = await fetch("/api/posts", {
        method: "POST",
        headers: { "Content-Type": "application/json" },
        body: JSON.stringify({ content, room }),
      });
      const data = await res.json();
      const msg = document.getElementById("postMsg");
      if (!res.ok || !data.ok) {
        msg.className = "msg err"; msg.textContent = data.error || "Failed.";
        return;
      }
      playSfx(620, 0.08);
      location.reload();
    }

    async function reactPost(postId, kind, btn) {
      if (!currentUser) { openAuthModal({ switching: false }); return; }
      const res = await fetch(`/api/posts/${postId}/react`, {
        method: "POST",
        headers: { "Content-Type": "application/json" },
        body: JSON.stringify({ kind }),
      });
      const data = await res.json();
      if (res.ok && data.ok) {
        const card = btn.closest(".post");
        card.querySelectorAll(".cnt")[0].textContent = data.post.likes;
        card.querySelectorAll(".cnt")[1].textContent = data.post.flexes;
        playSfx(kind === "flex" ? 880 : 540, 0.08);
        showToast(kind === "flex" ? "Flex sent!" : "Liked!");
      } else {
        showToast(data.error || "Reaction skipped.");
      }
    }

    async function loadDms() {
      const peer = document.getElementById("dmPeerInput").value.trim();
      const q = peer ? `?peer=${encodeURIComponent(peer)}` : "";
      const res = await fetch("/api/dms" + q);
      const data = await res.json();
      const box = document.getElementById("dmList");
      box.innerHTML = "";
      if (!res.ok || !data.ok) return;
      data.messages.forEach((m) => {
        const div = document.createElement("div");
        div.className = "post";
        const meta = document.createElement("div");
        meta.className = "meta";
        meta.textContent = `@${m.sender_id} → @${m.recipient_id} · ${m.created_at}`;
        const body = document.createElement("div");
        body.textContent = m.content;
        div.appendChild(meta); div.appendChild(body);
        box.appendChild(div);
      });
    }

    async function sendDm() {
      if (!currentUser) { openAuthModal({ switching: false }); return; }
      const recipient_id = document.getElementById("dmPeerInput").value;
      const content = document.getElementById("dmTextInput").value;
      const res = await fetch("/api/dms", {
        method: "POST",
        headers: { "Content-Type": "application/json" },
        body: JSON.stringify({ recipient_id, content }),
      });
      const data = await res.json();
      const msg = document.getElementById("dmMsg");
      if (!res.ok || !data.ok) {
        msg.className = "msg err"; msg.textContent = data.error || "DM failed.";
        return;
      }
      msg.className = "msg"; msg.textContent = "Sent!";
      document.getElementById("dmTextInput").value = "";
      playSfx(580, 0.07);
      loadDms();
    }

    async function buyItem(itemId) {
      if (!currentUser) { openAuthModal({ switching: false }); return; }
      const res = await fetch("/api/shop/buy", {
        method: "POST",
        headers: { "Content-Type": "application/json" },
        body: JSON.stringify({ item_id: itemId }),
      });
      const data = await res.json();
      const msg = document.getElementById("shopMsg");
      if (!res.ok || !data.ok) {
        msg.className = "msg err"; msg.textContent = data.error || "Unlock failed.";
        return;
      }
      currentUser = data.user;
      renderUserUI();
      msg.className = "msg"; msg.textContent = "Unlocked: " + currentUser.equipped_badge;
      playSfx(820, 0.12);
    }

    async function votePoll(pollId, choice, btn) {
      if (!currentUser) { openAuthModal({ switching: false }); return; }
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
        showToast("Vote recorded!");
      } else {
        showToast(data.error || "Vote failed.");
      }
    }

    async function saveBio() {
      if (!currentUser) { openAuthModal({ switching: false }); return; }
      const bio = document.getElementById("bioInput").value;
      const res = await fetch("/api/profile", {
        method: "POST",
        headers: { "Content-Type": "application/json" },
        body: JSON.stringify({ bio }),
      });
      const data = await res.json();
      const msg = document.getElementById("bioMsg");
      if (res.ok && data.ok) {
        currentUser = data.user;
        msg.className = "msg"; msg.textContent = "Saved!";
      } else {
        msg.className = "msg err"; msg.textContent = data.error || "Failed.";
      }
    }

    function buildAdsterraIframe() {
      const iframe = document.createElement("iframe");
      iframe.style.width = "300px";
      iframe.style.height = "250px";
      iframe.style.border = "0";
      iframe.setAttribute("sandbox", "allow-scripts allow-same-origin allow-popups");
      iframe.srcdoc = `
        <!doctype html>
        <html><body style="margin:0;display:flex;align-items:center;justify-content:center;background:#070d1d;overflow:hidden;">
          <script>
            atOptions = {
              'key': '${ADSTERRA_KEY}',
              'format': 'iframe',
              'height': 250,
              'width': 300,
              'params': {}
            };
          <\/script>
          <script data-cfasync="false" src="${ADSTERRA_SRC}"><\/script>
        </body></html>
      `;
      return iframe;
    }

    function mountPermanentBanner() {
      const host = document.getElementById("permanentBannerSlot");
      if (!host || host.dataset.mounted === "1") return;
      host.innerHTML = "";
      host.appendChild(buildAdsterraIframe());
      host.dataset.mounted = "1";
    }

    let adTimer = null;
    function startWatchAd() {
      if (!currentUser) { openAuthModal({ switching: false }); return; }
      if (musicEnabled) {
        pausedByAd = true;
        musicEnabled = false;
        stopMusic();
        updateMusicBtn();
      }
      const slot = document.getElementById("rewardAdSlot");
      slot.innerHTML = "";
      slot.appendChild(buildAdsterraIframe());

      const claimBtn = document.getElementById("claimRewardBtn");
      const timerTxt = document.getElementById("adTimerText");
      claimBtn.disabled = true;

      let left = 5;
      timerTxt.textContent = `Please wait ${left}s...`;
      clearInterval(adTimer);
      adTimer = setInterval(() => {
        left -= 1;
        if (left > 0) timerTxt.textContent = `Please wait ${left}s...`;
        else {
          clearInterval(adTimer);
          timerTxt.textContent = "Ad complete! Claim your reward.";
          claimBtn.disabled = false;
        }
      }, 1000);
      document.getElementById("adOverlay").classList.add("open");
    }

    function closeAdOverlay() {
      clearInterval(adTimer);
      document.getElementById("adOverlay").classList.remove("open");
      if (pausedByAd) {
        pausedByAd = false;
        musicEnabled = true;
        startMusic();
        updateMusicBtn();
      }
    }

    async function claimReward() {
      const res = await fetch("/api/reward-ad", { method: "POST" });
      const data = await res.json();
      if (res.ok && data.ok) {
        currentUser = data.user;
        renderUserUI();
        playSfx(920, 0.14);
        showToast("+25 Coins claimed!");
      }
      closeAdOverlay();
    }

    document.addEventListener("DOMContentLoaded", () => {
      renderUserUI();
      hydrateFeedText();
      mountPermanentBanner();
      if (!currentUser) openAuthModal({ switching: false });
    });
  </script>
</body>
</html>
"""

if __name__ == "__main__":
    app.run(host="0.0.0.0", port=int(os.environ.get("PORT", 5000)), debug=True)
