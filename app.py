import datetime
import os
import sqlite3
import time
import uuid
from flask import Flask, jsonify, render_template_string, request

app = Flask(__name__)
DB_PATH = os.path.join(os.path.dirname(__file__), "addflex.db")

SEASON_NAME = "Season 1"
RESERVED_WORDS = {"admin", "mod", "moderator", "staff", "official", "support", "king"}

CATALOG_TAGS = [
    ("proman", "ProMan", 500),
    ("ultrafast", "UltraFast", 600),
    ("superman", "SuperMan", 800),
    ("ironman", "IronMan", 900),
    ("spiderman", "SpiderMan", 900),
    ("legend", "Legend", 1200),
    ("addgod", "Addgod", 1500),
    ("ultrapro", "UltraPro", 2000),
    ("millionear", "Millionear", 2500),
    ("richpro", "RichPro", 3500),
    ("empire", "Empire", 4200),
    ("billonear", "Billonear", 5000),
]

MAX_ROOM_BIDDERS = 25
DAILY_PHOTO_LIMIT = 3
MAX_PHOTO_KB = 400
MAX_PRICE_ADCON = 100_000_000
BURN_RATE = 0.05
BID_INCREMENT = 50
PHOTO_BOOST_COST = 100
DAILY_BONUS_ADCON = 250
DAILY_BONUS_SCORE = 50

AD_VIEW_GATE = 10_000
ADCON_PER_SEC = 1
MAX_AD_CLAIM_SEC = 60
AD_COOLDOWN_SEC = 15

UI_HTML = """<!doctype html>
<html lang="en">
<head>
  <meta charset="utf-8" />
  <meta name="viewport" content="width=device-width, initial-scale=1" />
  <title>AddFlex — Season 1 (ADCON Arena)</title>
  <!-- Live HTTPS domain + AdSense approval milne ke baad neeche uncomment karo -->
  <!-- <script async src="https://pagead2.googlesyndication.com/pagead/js/adsbygoogle.js?client=ca-pub-XXXX" crossorigin="anonymous"></script> -->
  <style>
    :root {
      --bg: #0b0f19;
      --border: #26344f;
      --text: #f1f5ff;
      --muted: #98a8c8;
      --cyan: #06b6d4;
    }
    * { box-sizing: border-box; }
    body {
      font-family: system-ui, -apple-system, sans-serif;
      background:
        radial-gradient(circle at 12% 8%, rgba(99,102,241,0.18), transparent 36%),
        radial-gradient(circle at 88% 12%, rgba(6,182,212,0.15), transparent 34%),
        radial-gradient(circle at 50% 95%, rgba(245,158,11,0.12), transparent 40%),
        var(--bg);
      color: var(--text);
      max-width: 1160px;
      margin: 24px auto;
      padding: 0 16px;
    }
    .topbar {
      display: flex; justify-content: space-between; align-items: center;
      gap: 12px; flex-wrap: wrap; margin-bottom: 10px; padding-bottom: 10px;
      border-bottom: 1px solid rgba(148,163,184,0.18);
    }
    .row { display: flex; gap: 10px; flex-wrap: wrap; margin-bottom: 14px; align-items: center; }
    .card {
      position: relative;
      background: linear-gradient(180deg, rgba(22,30,48,0.96), rgba(14,20,33,0.98));
      border: 1px solid var(--border); border-radius: 12px; padding: 15px;
      flex: 1; min-width: 280px; box-shadow: 0 10px 26px rgba(0,0,0,0.28);
    }
    .card-gold { border-color: rgba(251,191,36,0.48); }
    .lb-header { display: flex; justify-content: space-between; align-items: center; gap: 8px; margin-bottom: 8px; }
    .lb-header h3 { margin: 0; color: #fde68a; }
    .season-gold {
      background: linear-gradient(135deg, #fde047, #f59e0b, #d97706);
      color: #181204; font-weight: 800; font-size: 11px; letter-spacing: 0.6px;
      padding: 4px 10px; border-radius: 999px; box-shadow: 0 0 18px rgba(251,191,36,0.45);
      text-transform: uppercase; white-space: nowrap;
    }
    input, select {
      padding: 8px 11px; border-radius: 8px; border: 1px solid #354769;
      background: #0d1320; color: #fff; transition: border-color 0.2s ease, box-shadow 0.2s ease;
    }
    input:focus, select:focus { outline: none; border-color: var(--cyan); box-shadow: 0 0 0 3px rgba(6,182,212,0.18); }

    @keyframes glowGreen {
      0%, 100% { box-shadow: 0 0 10px rgba(16,185,129,0.55), 0 0 22px rgba(16,185,129,0.25); }
      50% { box-shadow: 0 0 18px rgba(52,211,153,0.9), 0 0 32px rgba(16,185,129,0.45); }
    }
    @keyframes glowRed {
      0%, 100% { box-shadow: 0 0 10px rgba(244,63,94,0.55), 0 0 22px rgba(244,63,94,0.25); }
      50% { box-shadow: 0 0 18px rgba(251,113,133,0.95), 0 0 32px rgba(225,29,72,0.48); }
    }

    button {
      position: relative; overflow: hidden; padding: 8px 13px; border-radius: 8px;
      border: 1px solid rgba(255,255,255,0.2); background: linear-gradient(135deg, #4f46e5, #06b6d4);
      color: #fff; font-weight: 700; cursor: pointer;
      transition: transform 0.16s cubic-bezier(0.22,1,0.36,1), box-shadow 0.2s ease, filter 0.2s ease;
    }
    button::after {
      content: ""; position: absolute; top: 0; left: -120%; width: 70%; height: 100%;
      background: linear-gradient(90deg, transparent, rgba(255,255,255,0.38), transparent);
      transform: skewX(-22deg); transition: left 0.45s ease; pointer-events: none;
    }
    button:hover { transform: translateY(-2px) scale(1.03); filter: brightness(1.08); }
    button:hover::after { left: 140%; }
    button:active { transform: translateY(1px) scale(0.96); }

    button.btn-green-glow {
      background: linear-gradient(135deg, #059669, #10b981, #34d399);
      color: #041b12;
      animation: glowGreen 2.1s infinite ease-in-out;
    }
    button.btn-red-glow {
      background: linear-gradient(135deg, #be123c, #e11d48, #fb7185);
      color: #fff;
      animation: glowRed 2.1s infinite ease-in-out;
    }
    button.btn-amber { background: linear-gradient(135deg, #d97706, #f59e0b); color: #161004; }
    button.secondary { background: linear-gradient(135deg, #24314a, #334669); }

    table { width: 100%; border-collapse: collapse; font-size: 13px; }
    th { color: #7dd3fc; border-bottom: 1px solid #2b3b59; padding: 7px 6px; text-align: left; }
    td { border-bottom: 1px solid #1e293d; padding: 6px; text-align: left; }
    .tag-pill {
      display: inline-block; padding: 2px 7px; border-radius: 6px; font-weight: 700; font-size: 12px;
      background: rgba(99,102,241,0.18); border: 1px solid rgba(129,140,248,0.35); color: #c7d2fe;
    }
    .tag-king {
      background: linear-gradient(135deg, #fde047, #f59e0b);
      color: #181204; border: none; font-weight: 800;
    }
    .muted { color: var(--muted); font-size: 13px; }
    .scroll { max-height: 330px; overflow: auto; }
    .photo-item { border-bottom: 1px solid #1e293d; padding: 7px 0; font-size: 13px; }
    .boost-tag { background: rgba(245,158,11,0.22); border: 1px solid #f59e0b; color: #fde68a; padding: 2px 6px; border-radius: 5px; font-size: 11px; margin-left: 6px; }
    #toast { color: #67e8f9; font-size: 13px; min-height: 20px; margin-bottom: 8px; font-weight: 600; }
    #adModal { display: none; position: fixed; inset: 0; background: rgba(0,0,0,0.78); align-items: center; justify-content: center; z-index: 999; }
    .modal-box { background: #131a2a; border: 1px solid #3b4f78; border-radius: 14px; padding: 18px; width: min(520px, 92vw); }
    #adSlot { background: #0a0f1a; border: 1px dashed #38bdf8; border-radius: 10px; padding: 14px; min-height: 110px; margin: 12px 0; text-align: center; }
  </style>
</head>
<body>
  <div class="topbar">
    <h2 style="margin:0;background:linear-gradient(90deg,#a5b4fc,#22d3ee,#fbbf24);-webkit-background-clip:text;-webkit-text-fill-color:transparent;">
      AddFlex Arena <span style="font-size:13px;font-weight:500;">(ADCON • 1s = 1 ADCON • Zero Cash)</span>
    </h2>
  </div>
  <div id="adGateBar" class="muted" style="margin-bottom:4px"></div>
  <div id="toast">Ready.</div>

  <div class="row">
    <input id="uid" value="STRAIKY_96" placeholder="ID / User Key" style="width:155px" />
    <input id="displayName" value="Amit" placeholder="Public Name" style="width:140px" />
    <input id="handleInput" value="@straiky_private" placeholder="Private Handle" style="width:170px" />
    <button type="button" class="btn-green-glow" onclick="initUser()">Init / Save Profile</button>
    <button type="button" class="btn-green-glow" onclick="claimDaily()">Daily Bonus (+250)</button>
    <button type="button" class="btn-amber" onclick="openAdModal()">Watch Ad (1 ADCON/sec)</button>
    <button type="button" onclick="joinRoom()">Join room_1</button>
    <button type="button" class="btn-red-glow" onclick="leaveRoom()">Leave Room</button>
  </div>

  <div class="row">
    <div class="card" id="meCard">Loading...</div>
    <div class="card" id="auctionCard">Loading...</div>
  </div>

  <div class="row">
    <div class="card" style="flex: 1.7">
      <div style="display:flex;justify-content:space-between;align-items:center;gap:8px;flex-wrap:wrap;margin-bottom:8px">
        <h3 style="margin:0;color:#67e8f9">Title Market (All Tags • 10-Copy &amp; 1/1)</h3>
        <div style="display:flex;gap:6px;flex-wrap:wrap">
          <select id="tagFilter" onchange="refresh()">
            <option value="">All Tags</option>
            <option value="ProMan">ProMan</option>
            <option value="UltraFast">UltraFast</option>
            <option value="SuperMan">SuperMan</option>
            <option value="IronMan">IronMan</option>
            <option value="SpiderMan">SpiderMan</option>
            <option value="Legend">Legend</option>
            <option value="Addgod">Addgod</option>
            <option value="UltraPro">UltraPro</option>
            <option value="Millionear">Millionear</option>
            <option value="RichPro">RichPro</option>
            <option value="Empire">Empire</option>
            <option value="Billonear">Billonear</option>
            <option value="GodOfAds">GodOfAds (1/1)</option>
            <option value="AddKing">AddKing (#1 Only)</option>
          </select>
          <input id="tagSearch" placeholder="Search copy..." oninput="refresh()" style="width:125px" />
        </div>
      </div>
      <div class="scroll">
        <table>
          <thead><tr><th>Copy</th><th>Owner (Public Name)</th><th>Price</th><th>Action</th></tr></thead>
          <tbody id="marketBody"></tbody>
        </table>
      </div>
    </div>

    <div class="card card-gold" style="flex: 1">
      <div class="lb-header">
        <h3>Leaderboard (King = #1)</h3>
        <span class="season-gold">SEASON 1</span>
      </div>
      <div class="scroll">
        <table>
          <thead><tr><th>Name</th><th>Score</th><th>Avail</th><th>Escrow</th></tr></thead>
          <tbody id="lbBody"></tbody>
        </table>
      </div>
    </div>
  </div>

  <div class="row">
    <div class="card">
      <h3 style="color:#6ee7b7">Photo Upload &amp; Feed (Max 3/day, &le;400 KB)</h3>
      <div style="display:flex;gap:8px;flex-wrap:wrap">
        <input id="cap" placeholder="Caption" style="flex:1;min-width:140px" />
        <input id="kb" type="number" value="220" min="1" max="400" style="width:90px" />
        <button type="button" class="btn-green-glow" onclick="uploadPhoto()">Upload</button>
      </div>
      <div id="photoStatus" class="muted" style="margin-top:6px"></div>
      <div id="photoFeed" class="scroll" style="margin-top:8px"></div>
    </div>
    <div class="card">
      <h3 style="color:#fda4af">Ledger</h3>
      <div class="scroll">
        <table>
          <thead><tr><th>Kind</th><th>Bal</th><th>Esc</th><th>Burn</th><th>Note</th></tr></thead>
          <tbody id="ledgerBody"></tbody>
        </table>
      </div>
    </div>
  </div>

  <div id="adModal">
    <div class="modal-box">
      <h3>AddFlex Season 1 Ad Break</h3>
      <div id="adModeText" class="muted"></div>
      <div id="adSlot"></div>
      <div style="display:flex;justify-content:space-between;align-items:center;gap:8px;flex-wrap:wrap">
        <div>Watched: <b id="adSec">0</b>s → <b id="adEarned">0</b> ADCON (max 60s)</div>
        <div style="display:flex;gap:8px">
          <button type="button" class="btn-green-glow" onclick="claimAd()">Claim ADCON</button>
          <button type="button" class="btn-red-glow" onclick="closeAdModal()">Close</button>
        </div>
      </div>
    </div>
  </div>

<script>
const uid = () => (document.getElementById("uid").value || "").trim() || "STRAIKY_96";
const myName = () => (document.getElementById("displayName").value || "").trim() || uid();
const myHandle = () => (document.getElementById("handleInput").value || "").trim();

let bidBoxDirty = false;
let isRefreshing = false;
let adSessionId = null;
let adTick = null;
let adSeconds = 0;
let latestAdStats = { monthly_ad_views: 0, ad_gate: 10000, ads_active: false };

function setToast(msg) {
  const el = document.getElementById("toast");
  if (el) el.textContent = msg || "";
}
function fmtAdcon(n) { return Number(n || 0).toLocaleString("en-IN") + " ADCON"; }
function esc(s) {
  return String(s ?? "").replace(/[&<>"']/g, m => ({ "&":"&amp;","<":"&lt;",">":"&gt;",'"':"&quot;","'":"&#39;" }[m]));
}

async function api(path, body = null) {
  try {
    const headers = { "Content-Type": "application/json", "X-Viewer-Id": uid() };
    if (myHandle()) headers["X-Viewer-Handle"] = myHandle();
    const res = await fetch(path, {
      method: body ? "POST" : "GET",
      headers,
      body: body ? JSON.stringify(body) : null
    });
    const data = await res.json();
    if (!res.ok) {
      setToast("Error: " + (data.error || "Request failed"));
      return { ok: false, ...data };
    }
    return { ok: true, ...data };
  } catch (err) {
    setToast("Network error: " + err.message);
    return { ok: false };
  }
}

function renderAdSlot(adsActive) {
  const slot = document.getElementById("adSlot");
  const modeText = document.getElementById("adModeText");
  slot.innerHTML = "";
  if (adsActive) {
    modeText.textContent = "External Free Ads Active (10k/month gate passed)";
    slot.innerHTML = `<div class="muted">External Ad Slot Ready — paste your approved AdSense/network snippet here.</div>`;
  } else {
    modeText.textContent = "House Ad Fallback (Season 1 • Below 10,000 monthly views)";
    slot.innerHTML = `<b>AddFlex Season 1 House Ad</b><div class="muted">Collect UltraPro, RichPro, Empire &amp; Billonear — reach #1 for 👑 AddKing!</div>`;
  }
}

async function openAdModal() {
  const r = await api("/api/ad/start", { user_id: uid(), handle: myHandle() });
  if (!r.ok) return;
  adSessionId = r.session_id;
  adSeconds = 0;
  document.getElementById("adSec").textContent = "0";
  document.getElementById("adEarned").textContent = "0";
  renderAdSlot(Boolean(r.ads_active));
  document.getElementById("adModal").style.display = "flex";
  clearInterval(adTick);
  adTick = setInterval(() => {
    if (document.hidden) return;
    if (adSeconds < 60) {
      adSeconds += 1;
      document.getElementById("adSec").textContent = String(adSeconds);
      document.getElementById("adEarned").textContent = String(adSeconds);
    }
  }, 1000);
}

async function claimAd() {
  if (!adSessionId) return;
  const r = await api("/api/ad/claim", { user_id: uid(), handle: myHandle(), session_id: adSessionId });
  if (r.ok) {
    setToast(`Claimed +${r.credited_adcon} ADCON (${r.seconds_counted}s)`);
    closeAdModal();
    await refresh();
  }
}

function closeAdModal() {
  clearInterval(adTick);
  adSessionId = null;
  document.getElementById("adModal").style.display = "none";
}

async function initUser() {
  const r = await api("/api/user/init", { user_id: uid(), display_name: myName(), handle: myHandle() });
  if (r.ok) setToast("Profile saved (Handle stays private to your ID)");
  await refresh();
}
async function claimDaily() { const r = await api("/api/daily/claim", { user_id: uid(), handle: myHandle() }); if (r.ok) setToast("Daily bonus claimed: +250 ADCON"); await refresh(); }
async function joinRoom() { const r = await api("/api/auction/join", { auction_id: "room_1", user_id: uid(), handle: myHandle() }); if (r.ok) setToast("Joined room_1"); await refresh(); }
async function leaveRoom() { const r = await api("/api/auction/leave", { auction_id: "room_1", user_id: uid(), handle: myHandle() }); if (r.ok) setToast("Left room_1"); await refresh(); }
async function buyCopy(copy_id) { const r = await api("/api/market/buy", { user_id: uid(), handle: myHandle(), copy_id }); if (r.ok) setToast("Bought " + copy_id); await refresh(); }
async function equipCopy(copy_id) { const r = await api("/api/market/equip", { user_id: uid(), handle: myHandle(), copy_id }); if (r.ok) setToast("Equipped " + copy_id); await refresh(); }
async function listCopy(copy_id) {
  const raw = prompt("Price in ADCON (0 to 100000000):", "1000");
  if (raw === null) return;
  const price = Number(raw);
  if (!Number.isFinite(price)) return setToast("Invalid number");
  const r = await api("/api/market/list", { user_id: uid(), handle: myHandle(), copy_id, price });
  if (r.ok) setToast("Listed " + copy_id);
  await refresh();
}
async function unlistCopy(copy_id) { const r = await api("/api/market/unlist", { user_id: uid(), handle: myHandle(), copy_id }); if (r.ok) setToast("Unlisted " + copy_id); await refresh(); }
async function placeBid(minBid) {
  const el = document.getElementById("bidAmt");
  const amt = Number(el ? el.value : minBid + 50);
  const r = await api("/api/auction/bid", { auction_id: "room_1", user_id: uid(), handle: myHandle(), amount: amt });
  if (r.ok) { bidBoxDirty = false; setToast("Bid placed: " + amt + " ADCON"); }
  await refresh();
}
async function settleRoom() { const r = await api("/api/auction/settle", { auction_id: "room_1" }); if (r.ok) setToast("Auction settled"); await refresh(); }
async function nextRound() { const r = await api("/api/auction/next_round", { auction_id: "room_1" }); if (r.ok) { bidBoxDirty = false; setToast("New 30s round started"); } await refresh(); }
async function uploadPhoto() {
  const r = await api("/api/photos/upload", {
    user_id: uid(),
    handle: myHandle(),
    caption: (document.getElementById("cap").value || "Flex shot").trim(),
    size_kb: Number(document.getElementById("kb").value || 200)
  });
  if (r.ok) {
    document.getElementById("photoStatus").textContent = `Uploaded today: ${r.photos_today}/3`;
    setToast("Photo uploaded");
  }
  await refresh();
}
async function boostPhoto(photo_id) {
  const r = await api("/api/photos/boost", { user_id: uid(), handle: myHandle(), photo_id });
  if (r.ok) setToast("Photo boosted for 1h");
  await refresh();
}

async function refresh() {
  if (isRefreshing) return;
  isRefreshing = true;
  try {
    const st = await api("/api/state?user_id=" + encodeURIComponent(uid()));
    if (!st.ok) return;
    latestAdStats = st.ad_stats || latestAdStats;
    document.getElementById("adGateBar").textContent =
      `${st.season} • Ad Views (${latestAdStats.month_key}): ${latestAdStats.monthly_ad_views} / ${latestAdStats.ad_gate} — ` +
      (latestAdStats.ads_active ? "External Free Ads ON" : "External Free Ads OFF (House Ad Fallback)");

    const me = st.leaderboard.find(u => u.id === uid());
    const isKing = me && st.king_user_id === me.id;
    document.getElementById("meCard").innerHTML = me
      ? `<h3 style="margin-top:0;color:#c4b5fd">${esc(me.display_name)} ${isKing ? "👑 AddKing" : ""}</h3>
         <div class="muted">Private Handle (only you): <b>${esc(me.handle || "Not set")}</b></div>
         <div>Available: <b>${fmtAdcon(me.adcon_balance)}</b> | Escrow: <b>${fmtAdcon(me.escrow_locked)}</b></div>
         <div>Score: <b>${me.score}</b> | Active Title: <b>${esc(me.active_title || "None")}</b></div>`
      : `<h3 style="margin-top:0">${esc(uid())}</h3><div class="muted">Click "Init / Save Profile" to create account.</div>`;

    const a = st.auctions[0];
    const now = Math.floor(Date.now() / 1000);
    const left = a ? Math.max(0, a.end_ts - now) : 0;
    const minNext = a ? (a.highest_bid > 0 ? a.highest_bid + 50 : 100) : 100;

    if (a) {
      const card = document.getElementById("auctionCard");
      if (!document.getElementById("bidAmt")) {
        card.innerHTML = `
          <h3 id="aucTitle" style="margin-top:0;color:#fbbf24"></h3>
          <div id="aucBid"></div>
          <div id="aucMeta"></div>
          <div style="margin-top:8px;display:flex;gap:6px;flex-wrap:wrap">
            <input id="bidAmt" type="number" style="width:120px" />
            <button id="bidBtn" type="button" class="btn-amber">Bid</button>
            <button id="settleBtn" type="button" class="btn-green-glow">Settle</button>
            <button id="nextBtn" type="button" class="secondary">Next 30s Round</button>
          </div>`;
        const input = document.getElementById("bidAmt");
        input.addEventListener("input", () => { bidBoxDirty = true; });
        document.getElementById("bidBtn").onclick = () => placeBid(a.highest_bid);
        document.getElementById("settleBtn").onclick = () => settleRoom();
        document.getElementById("nextBtn").onclick = () => nextRound();
      }
      const status = a.settled ? "Settled" : (left > 0 ? left + "s left" : "Time up — Settle now");
      document.getElementById("aucTitle").textContent = `Auction: ${a.copy_id} (${status})`;
      document.getElementById("aucBid").innerHTML = `Highest Bid: <b>${fmtAdcon(a.highest_bid)}</b> by <b>${esc(a.highest_bidder_name || "No bids yet")}</b>`;
      document.getElementById("aucMeta").innerHTML = `Room Bidders: <b>${a.bidder_count}</b>/25 | Anti-Snipe Used: <b>${a.extensions_used}</b>/30s`;
      const input = document.getElementById("bidAmt");
      if (!bidBoxDirty) input.value = minNext;
    }

    const tagFilter = document.getElementById("tagFilter").value;
    const tagSearch = (document.getElementById("tagSearch").value || "").trim().toLowerCase();
    const filteredCopies = (st.title_copies || []).filter(c => {
      if (tagFilter && c.title_name !== tagFilter) return false;
      if (tagSearch && !`${c.title_name} ${c.serial_label} ${c.owner_name || ""}`.toLowerCase().includes(tagSearch)) return false;
      return true;
    });

    document.getElementById("marketBody").innerHTML = filteredCopies.map(c => {
      const isAddKing = c.copy_id === "addking_01";
      const isOwner = c.owner_id === uid();
      const canBuy = !isAddKing && Boolean(c.is_listed) && !isOwner;
      return `
        <tr>
          <td><span class="tag-pill ${isAddKing ? "tag-king" : ""}">${esc(c.title_name)}</span> ${esc(c.serial_label)}</td>
          <td>${esc(c.owner_name || (isAddKing ? "#1 Rank Only" : "System"))}</td>
          <td>${isAddKing ? "Locked (#1)" : (c.is_listed ? fmtAdcon(c.listed_price) : "-")}</td>
          <td style="display:flex;gap:4px;flex-wrap:wrap">
            ${canBuy ? `<button type="button" class="btn-green-glow" onclick="buyCopy('${esc(c.copy_id)}')">Buy</button>` : ""}
            ${isOwner ? `<button type="button" onclick="equipCopy('${esc(c.copy_id)}')">Equip</button>` : ""}
            ${isOwner && !isAddKing ? `<button type="button" class="btn-amber" onclick="listCopy('${esc(c.copy_id)}')">List</button>` : ""}
            ${isOwner && !isAddKing && c.is_listed ? `<button type="button" class="btn-red-glow" onclick="unlistCopy('${esc(c.copy_id)}')">Unlist</button>` : ""}
          </td>
        </tr>`;
    }).join("");

    document.getElementById("lbBody").innerHTML = st.leaderboard.map(u => `
      <tr>
        <td>${esc(u.display_name)}${st.king_user_id === u.id ? " 👑" : ""}</td>
        <td>${u.score}</td>
        <td>${u.adcon_balance}</td>
        <td>${u.escrow_locked}</td>
      </tr>`).join("");

    document.getElementById("photoFeed").innerHTML = (st.photos || []).map(p => {
      const boosted = Number(p.boosted_until || 0) > now;
      return `
        <div class="photo-item">
          <b>${esc(p.display_name)}</b>: ${esc(p.caption)} <span class="muted">(${p.size_kb} KB)</span>
          ${boosted ? `<span class="boost-tag">BOOSTED</span>` : ""}
          <button type="button" class="btn-amber" style="padding:4px 8px;font-size:11px;margin-left:6px" onclick="boostPhoto(${p.id})">Boost (100)</button>
        </div>`;
    }).join("") || `<div class="muted">No photos yet.</div>`;

    document.getElementById("ledgerBody").innerHTML = st.ledger.map(l => `
      <tr>
        <td>${esc(l.kind)}</td>
        <td>${l.delta_balance}</td>
        <td>${l.delta_escrow}</td>
        <td>${l.burn_amount || 0}</td>
        <td>${esc(l.note)}</td>
      </tr>`).join("");
  } finally {
    isRefreshing = false;
  }
}

refresh();
setInterval(refresh, 3000);
</script>
</body>
</html>
"""


def get_conn():
    conn = sqlite3.connect(DB_PATH, timeout=10, isolation_level=None)
    conn.row_factory = sqlite3.Row
    conn.execute("PRAGMA foreign_keys = ON;")
    return conn


def ensure_columns(conn):
    cols = {r["name"] for r in conn.execute("PRAGMA table_info(users)").fetchall()}
    if "display_name" not in cols:
        conn.execute("ALTER TABLE users ADD COLUMN display_name TEXT NOT NULL DEFAULT '';")
    if "handle" not in cols:
        conn.execute("ALTER TABLE users ADD COLUMN handle TEXT NOT NULL DEFAULT '';")
    if "last_daily_day" not in cols:
        conn.execute("ALTER TABLE users ADD COLUMN last_daily_day TEXT NOT NULL DEFAULT '';")
    conn.execute("UPDATE users SET display_name = id WHERE display_name = '' OR display_name IS NULL;")


def init_db():
    conn = get_conn()
    conn.executescript(
        """
        CREATE TABLE IF NOT EXISTS users (
            id TEXT PRIMARY KEY,
            display_name TEXT NOT NULL DEFAULT '',
            handle TEXT NOT NULL DEFAULT '',
            score INTEGER NOT NULL DEFAULT 0,
            adcon_balance INTEGER NOT NULL DEFAULT 1000,
            escrow_locked INTEGER NOT NULL DEFAULT 0,
            active_title TEXT DEFAULT NULL,
            photos_today INTEGER NOT NULL DEFAULT 0,
            last_photo_day TEXT NOT NULL DEFAULT '',
            last_daily_day TEXT NOT NULL DEFAULT '',
            last_ad_ts INTEGER NOT NULL DEFAULT 0,
            last_seen INTEGER NOT NULL DEFAULT 0
        );

        CREATE TABLE IF NOT EXISTS title_copies (
            copy_id TEXT PRIMARY KEY,
            title_name TEXT NOT NULL,
            serial_label TEXT NOT NULL,
            owner_id TEXT REFERENCES users(id),
            listed_price INTEGER DEFAULT NULL,
            is_listed INTEGER NOT NULL DEFAULT 0
        );

        CREATE TABLE IF NOT EXISTS auctions (
            id TEXT PRIMARY KEY,
            copy_id TEXT NOT NULL REFERENCES title_copies(copy_id),
            seller_id TEXT REFERENCES users(id),
            highest_bid INTEGER NOT NULL DEFAULT 0,
            highest_bidder_id TEXT REFERENCES users(id),
            end_ts INTEGER NOT NULL,
            extensions_used INTEGER NOT NULL DEFAULT 0,
            settled INTEGER NOT NULL DEFAULT 0
        );

        CREATE TABLE IF NOT EXISTS auction_rooms (
            auction_id TEXT NOT NULL REFERENCES auctions(id),
            user_id TEXT NOT NULL REFERENCES users(id),
            joined_ts INTEGER NOT NULL,
            PRIMARY KEY (auction_id, user_id)
        );

        CREATE TABLE IF NOT EXISTS ledger (
            id INTEGER PRIMARY KEY AUTOINCREMENT,
            user_id TEXT NOT NULL,
            kind TEXT NOT NULL,
            delta_balance INTEGER NOT NULL,
            delta_escrow INTEGER NOT NULL,
            burn_amount INTEGER NOT NULL DEFAULT 0,
            note TEXT NOT NULL,
            ts INTEGER NOT NULL
        );

        CREATE TABLE IF NOT EXISTS photos (
            id INTEGER PRIMARY KEY AUTOINCREMENT,
            user_id TEXT NOT NULL REFERENCES users(id),
            caption TEXT NOT NULL,
            size_kb INTEGER NOT NULL,
            boosted_until INTEGER NOT NULL DEFAULT 0,
            created_ts INTEGER NOT NULL
        );

        CREATE TABLE IF NOT EXISTS ad_views (
            id INTEGER PRIMARY KEY AUTOINCREMENT,
            month_key TEXT NOT NULL,
            user_id TEXT NOT NULL,
            source TEXT NOT NULL DEFAULT 'house',
            created_ts INTEGER NOT NULL
        );

        CREATE TABLE IF NOT EXISTS ad_sessions (
            session_id TEXT PRIMARY KEY,
            user_id TEXT NOT NULL REFERENCES users(id),
            started_ts INTEGER NOT NULL,
            claimed INTEGER NOT NULL DEFAULT 0
        );
        """
    )
    ensure_columns(conn)

    for slug, title_name, base_price in CATALOG_TAGS:
        for i in range(1, 11):
            conn.execute(
                "INSERT OR IGNORE INTO title_copies (copy_id, title_name, serial_label, owner_id, listed_price, is_listed) "
                "VALUES (?, ?, ?, NULL, ?, 1)",
                (f"{slug}_{i:02d}", title_name, f"#{i:02d}/10", base_price),
            )
    conn.execute(
        "INSERT OR IGNORE INTO title_copies (copy_id, title_name, serial_label, owner_id, listed_price, is_listed) "
        "VALUES ('godofads_01', 'GodOfAds', '#1/1', NULL, NULL, 0)"
    )
    conn.execute(
        "INSERT OR IGNORE INTO title_copies (copy_id, title_name, serial_label, owner_id, listed_price, is_listed) "
        "VALUES ('addking_01', 'AddKing', '#1 ONLY', NULL, NULL, 0)"
    )
    now = int(time.time())
    conn.execute(
        "INSERT OR IGNORE INTO auctions (id, copy_id, seller_id, highest_bid, highest_bidder_id, end_ts, extensions_used, settled) "
        "VALUES ('room_1', 'godofads_01', NULL, 0, NULL, ?, 0, 0)",
        (now + 30,),
    )
    conn.close()


def sync_addking(conn):
    king_id = get_king_user_id(conn)
    conn.execute(
        "UPDATE title_copies SET owner_id = ?, is_listed = 0, listed_price = NULL WHERE copy_id = 'addking_01'",
        (king_id,),
    )
    return king_id


def log_ledger(conn, user_id, kind, delta_bal, delta_esc, note, burn_amount=0):
    conn.execute(
        "INSERT INTO ledger (user_id, kind, delta_balance, delta_escrow, burn_amount, note, ts) "
        "VALUES (?, ?, ?, ?, ?, ?, ?)",
        (user_id, kind, delta_bal, delta_esc, burn_amount, note, int(time.time())),
    )


def get_king_user_id(conn):
    row = conn.execute("SELECT id FROM users ORDER BY score DESC, id ASC LIMIT 1").fetchone()
    return row["id"] if row else None


def is_reserved_name(name):
    lowered = (name or "").strip().lower()
    return any(word in lowered for word in RESERVED_WORDS)


def verify_handle_if_present(conn, user_id, provided_handle):
    row = conn.execute("SELECT handle FROM users WHERE id = ?", (user_id,)).fetchone()
    if not row:
        return True
    saved = (row["handle"] or "").strip()
    if saved and provided_handle and provided_handle.strip() != saved:
        return False
    return True


def get_month_ad_stats(conn):
    month_key = datetime.datetime.now(datetime.timezone.utc).strftime("%Y-%m")
    views = conn.execute(
        "SELECT COUNT(*) AS c FROM ad_views WHERE month_key = ?", (month_key,)
    ).fetchone()["c"]
    return {
        "month_key": month_key,
        "monthly_ad_views": int(views),
        "ad_gate": AD_VIEW_GATE,
        "ads_active": bool(views >= AD_VIEW_GATE),
    }


@app.get("/")
def index():
    return render_template_string(UI_HTML)


@app.get("/ads.txt")
def ads_txt():
    return "google.com, pub-0000000000000000, DIRECT, f08c47fec0942fa0\n", 200, {"Content-Type": "text/plain"}


@app.post("/api/user/init")
def init_user():
    data = request.get_json(silent=True) or {}
    user_id = (data.get("user_id") or "").strip()
    display_name = (data.get("display_name") or user_id).strip()[:32]
    handle = (data.get("handle") or "").strip()[:32]
    if not user_id or len(user_id) > 24 or is_reserved_name(user_id) or is_reserved_name(display_name):
        return jsonify({"error": "Invalid or reserved ID/name"}), 400
    now = int(time.time())
    conn = get_conn()
    conn.execute("BEGIN IMMEDIATE;")
    try:
        existing = conn.execute("SELECT * FROM users WHERE id = ?", (user_id,)).fetchone()
        if existing:
            saved_handle = (existing["handle"] or "").strip()
            if saved_handle and handle and handle != saved_handle:
                conn.execute("ROLLBACK;")
                return jsonify({"error": "Handle mismatch for this ID"}), 403
            final_handle = saved_handle or handle
            conn.execute(
                "UPDATE users SET display_name = ?, handle = ?, last_seen = ? WHERE id = ?",
                (display_name, final_handle, now, user_id),
            )
        else:
            conn.execute(
                "INSERT INTO users (id, display_name, handle, score, adcon_balance, escrow_locked, last_seen) "
                "VALUES (?, ?, ?, 0, 1000, 0, ?)",
                (user_id, display_name, handle, now),
            )
        king_id = sync_addking(conn)
        user = dict(conn.execute("SELECT * FROM users WHERE id = ?", (user_id,)).fetchone())
        conn.execute("COMMIT;")
        return jsonify({"user": user, "king_user_id": king_id})
    finally:
        conn.close()


@app.post("/api/daily/claim")
def claim_daily():
    data = request.get_json(silent=True) or {}
    user_id = (data.get("user_id") or "").strip()
    handle = (data.get("handle") or request.headers.get("X-Viewer-Handle", "")).strip()
    day = time.strftime("%Y-%m-%d", time.gmtime())
    conn = get_conn()
    conn.execute("BEGIN IMMEDIATE;")
    try:
        u = conn.execute("SELECT * FROM users WHERE id = ?", (user_id,)).fetchone()
        if not u:
            conn.execute("ROLLBACK;")
            return jsonify({"error": "Init profile first"}), 404
        if not verify_handle_if_present(conn, user_id, handle):
            conn.execute("ROLLBACK;")
            return jsonify({"error": "Private handle does not match"}), 403
        if u["last_daily_day"] == day:
            conn.execute("ROLLBACK;")
            return jsonify({"error": "Daily bonus already claimed today"}), 429
        conn.execute(
            "UPDATE users SET adcon_balance = adcon_balance + ?, score = score + ?, last_daily_day = ? WHERE id = ?",
            (DAILY_BONUS_ADCON, DAILY_BONUS_SCORE, day, user_id),
        )
        sync_addking(conn)
        log_ledger(conn, user_id, "DAILY_BONUS", DAILY_BONUS_ADCON, 0, f"{SEASON_NAME} daily claim")
        conn.execute("COMMIT;")
        return jsonify({"ok": True, "bonus": DAILY_BONUS_ADCON})
    finally:
        conn.close()


@app.post("/api/ad/start")
def start_ad_session():
    data = request.get_json(silent=True) or {}
    user_id = (data.get("user_id") or "").strip()
    handle = (data.get("handle") or request.headers.get("X-Viewer-Handle", "")).strip()
    now = int(time.time())
    month_key = datetime.datetime.now(datetime.timezone.utc).strftime("%Y-%m")
    conn = get_conn()
    conn.execute("BEGIN IMMEDIATE;")
    try:
        u = conn.execute("SELECT * FROM users WHERE id = ?", (user_id,)).fetchone()
        if not u:
            conn.execute("ROLLBACK;")
            return jsonify({"error": "Init profile first"}), 404
        if not verify_handle_if_present(conn, user_id, handle):
            conn.execute("ROLLBACK;")
            return jsonify({"error": "Private handle does not match"}), 403
        if now - int(u["last_ad_ts"]) < AD_COOLDOWN_SEC:
            wait = AD_COOLDOWN_SEC - (now - int(u["last_ad_ts"]))
            conn.execute("ROLLBACK;")
            return jsonify({"error": f"Ad cooldown: wait {wait}s"}), 429
        stats = get_month_ad_stats(conn)
        source = "network" if stats["ads_active"] else "house"
        conn.execute(
            "INSERT INTO ad_views (month_key, user_id, source, created_ts) VALUES (?, ?, ?, ?)",
            (month_key, user_id, source, now),
        )
        sid = uuid.uuid4().hex
        conn.execute(
            "INSERT INTO ad_sessions (session_id, user_id, started_ts, claimed) VALUES (?, ?, ?, 0)",
            (sid, user_id, now),
        )
        stats = get_month_ad_stats(conn)
        conn.execute("COMMIT;")
        return jsonify({"ok": True, "session_id": sid, "ads_active": stats["ads_active"]})
    finally:
        conn.close()


@app.post("/api/ad/claim")
def claim_ad_session():
    data = request.get_json(silent=True) or {}
    user_id = (data.get("user_id") or "").strip()
    handle = (data.get("handle") or request.headers.get("X-Viewer-Handle", "")).strip()
    sid = (data.get("session_id") or "").strip()
    now = int(time.time())
    conn = get_conn()
    conn.execute("BEGIN IMMEDIATE;")
    try:
        if not verify_handle_if_present(conn, user_id, handle):
            conn.execute("ROLLBACK;")
            return jsonify({"error": "Private handle does not match"}), 403
        sess = conn.execute(
            "SELECT * FROM ad_sessions WHERE session_id = ? AND user_id = ?", (sid, user_id)
        ).fetchone()
        if not sess or sess["claimed"]:
            conn.execute("ROLLBACK;")
            return jsonify({"error": "Invalid or already claimed ad session"}), 400
        elapsed = max(1, min(MAX_AD_CLAIM_SEC, now - int(sess["started_ts"])))
        credited = elapsed * ADCON_PER_SEC
        conn.execute("UPDATE ad_sessions SET claimed = 1 WHERE session_id = ?", (sid,))
        conn.execute(
            "UPDATE users SET adcon_balance = adcon_balance + ?, score = score + ?, last_ad_ts = ? WHERE id = ?",
            (credited, elapsed * 2, now, user_id),
        )
        sync_addking(conn)
        log_ledger(conn, user_id, "AD_SEC_REWARD", credited, 0, f"{elapsed}s ad watch (1 ADCON/s)")
        conn.execute("COMMIT;")
        return jsonify({"ok": True, "seconds_counted": elapsed, "credited_adcon": credited})
    finally:
        conn.close()


@app.post("/api/market/buy")
def buy_listing():
    data = request.get_json(silent=True) or {}
    buyer_id = (data.get("user_id") or "").strip()
    handle = (data.get("handle") or request.headers.get("X-Viewer-Handle", "")).strip()
    copy_id = (data.get("copy_id") or "").strip()
    if copy_id == "addking_01":
        return jsonify({"error": "AddKing is locked to #1 leaderboard rank only"}), 403
    conn = get_conn()
    conn.execute("BEGIN IMMEDIATE;")
    try:
        buyer = conn.execute("SELECT * FROM users WHERE id = ?", (buyer_id,)).fetchone()
        copy_row = conn.execute("SELECT * FROM title_copies WHERE copy_id = ?", (copy_id,)).fetchone()
        if not buyer or not copy_row:
            conn.execute("ROLLBACK;")
            return jsonify({"error": "User or copy not found"}), 404
        if not verify_handle_if_present(conn, buyer_id, handle):
            conn.execute("ROLLBACK;")
            return jsonify({"error": "Private handle does not match"}), 403
        if not copy_row["is_listed"] or copy_row["listed_price"] is None:
            conn.execute("ROLLBACK;")
            return jsonify({"error": "Copy is not listed"}), 400
        if copy_row["owner_id"] == buyer_id:
            conn.execute("ROLLBACK;")
            return jsonify({"error": "Cannot buy your own listed copy"}), 400
        price = int(copy_row["listed_price"])
        if buyer["adcon_balance"] < price:
            conn.execute("ROLLBACK;")
            return jsonify({"error": "Insufficient ADCON balance"}), 400
        seller_id = copy_row["owner_id"]
        burn = int(price * BURN_RATE)
        payout = price - burn
        conn.execute(
            "UPDATE users SET adcon_balance = adcon_balance - ?, active_title = ? WHERE id = ?",
            (price, f"{copy_row['title_name']} {copy_row['serial_label']}", buyer_id),
        )
        log_ledger(conn, buyer_id, "MARKET_BUY", -price, 0, f"Bought {copy_id}", burn_amount=burn)
        if seller_id and payout > 0:
            conn.execute("UPDATE users SET adcon_balance = adcon_balance + ? WHERE id = ?", (payout, seller_id))
            log_ledger(conn, seller_id, "MARKET_SALE", payout, 0, f"Sold {copy_id} (burn {burn})")
        conn.execute("UPDATE title_copies SET owner_id = ?, is_listed = 0, listed_price = NULL WHERE copy_id = ?", (buyer_id, copy_id))
        conn.execute("COMMIT;")
        return jsonify({"ok": True, "paid": price, "burned": burn})
    finally:
        conn.close()


@app.post("/api/market/equip")
def equip_copy():
    data = request.get_json(silent=True) or {}
    user_id = (data.get("user_id") or "").strip()
    handle = (data.get("handle") or request.headers.get("X-Viewer-Handle", "")).strip()
    copy_id = (data.get("copy_id") or "").strip()
    conn = get_conn()
    conn.execute("BEGIN IMMEDIATE;")
    try:
        if not verify_handle_if_present(conn, user_id, handle):
            conn.execute("ROLLBACK;")
            return jsonify({"error": "Private handle does not match"}), 403
        copy_row = conn.execute("SELECT * FROM title_copies WHERE copy_id = ?", (copy_id,)).fetchone()
        if not copy_row or copy_row["owner_id"] != user_id:
            conn.execute("ROLLBACK;")
            return jsonify({"error": "Not the owner"}), 403
        label = f"{copy_row['title_name']} {copy_row['serial_label']}"
        conn.execute("UPDATE users SET active_title = ? WHERE id = ?", (label, user_id))
        conn.execute("COMMIT;")
        return jsonify({"ok": True, "active_title": label})
    finally:
        conn.close()


@app.post("/api/market/list")
def list_copy():
    data = request.get_json(silent=True) or {}
    user_id = (data.get("user_id") or "").strip()
    handle = (data.get("handle") or request.headers.get("X-Viewer-Handle", "")).strip()
    copy_id = (data.get("copy_id") or "").strip()
    if copy_id == "addking_01":
        return jsonify({"error": "AddKing cannot be listed"}), 403
    price = int(data.get("price", 0))
    if price < 0 or price > MAX_PRICE_ADCON:
        return jsonify({"error": "Price must be between 0 and 100000000 ADCON"}), 400
    conn = get_conn()
    conn.execute("BEGIN IMMEDIATE;")
    try:
        if not verify_handle_if_present(conn, user_id, handle):
            conn.execute("ROLLBACK;")
            return jsonify({"error": "Private handle does not match"}), 403
        copy_row = conn.execute("SELECT * FROM title_copies WHERE copy_id = ?", (copy_id,)).fetchone()
        if not copy_row or copy_row["owner_id"] != user_id:
            conn.execute("ROLLBACK;")
            return jsonify({"error": "Not the owner"}), 403
        conn.execute("UPDATE title_copies SET is_listed = 1, listed_price = ? WHERE copy_id = ?", (price, copy_id))
        conn.execute("COMMIT;")
        return jsonify({"ok": True})
    finally:
        conn.close()


@app.post("/api/market/unlist")
def unlist_copy():
    data = request.get_json(silent=True) or {}
    user_id = (data.get("user_id") or "").strip()
    handle = (data.get("handle") or request.headers.get("X-Viewer-Handle", "")).strip()
    copy_id = (data.get("copy_id") or "").strip()
    conn = get_conn()
    conn.execute("BEGIN IMMEDIATE;")
    try:
        if not verify_handle_if_present(conn, user_id, handle):
            conn.execute("ROLLBACK;")
            return jsonify({"error": "Private handle does not match"}), 403
        copy_row = conn.execute("SELECT * FROM title_copies WHERE copy_id = ?", (copy_id,)).fetchone()
        if not copy_row or copy_row["owner_id"] != user_id:
            conn.execute("ROLLBACK;")
            return jsonify({"error": "Not the owner"}), 403
        conn.execute("UPDATE title_copies SET is_listed = 0, listed_price = NULL WHERE copy_id = ?", (copy_id,))
        conn.execute("COMMIT;")
        return jsonify({"ok": True})
    finally:
        conn.close()


@app.post("/api/auction/join")
def join_auction():
    data = request.get_json(silent=True) or {}
    auction_id = data.get("auction_id", "room_1")
    user_id = (data.get("user_id") or "").strip()
    handle = (data.get("handle") or request.headers.get("X-Viewer-Handle", "")).strip()
    now = int(time.time())
    conn = get_conn()
    conn.execute("BEGIN IMMEDIATE;")
    try:
        if not conn.execute("SELECT id FROM users WHERE id = ?", (user_id,)).fetchone():
            conn.execute("ROLLBACK;")
            return jsonify({"error": "Init profile first"}), 404
        if not verify_handle_if_present(conn, user_id, handle):
            conn.execute("ROLLBACK;")
            return jsonify({"error": "Private handle does not match"}), 403
        exists = conn.execute("SELECT 1 FROM auction_rooms WHERE auction_id = ? AND user_id = ?", (auction_id, user_id)).fetchone()
        if not exists:
            count = conn.execute("SELECT COUNT(*) AS c FROM auction_rooms WHERE auction_id = ?", (auction_id,)).fetchone()["c"]
            if count >= MAX_ROOM_BIDDERS:
                conn.execute("ROLLBACK;")
                return jsonify({"error": "Room full"}), 409
            conn.execute("INSERT INTO auction_rooms (auction_id, user_id, joined_ts) VALUES (?, ?, ?)", (auction_id, user_id, now))
        conn.execute("COMMIT;")
        return jsonify({"ok": True})
    finally:
        conn.close()


@app.post("/api/auction/leave")
def leave_auction():
    data = request.get_json(silent=True) or {}
    auction_id = data.get("auction_id", "room_1")
    user_id = (data.get("user_id") or "").strip()
    handle = (data.get("handle") or request.headers.get("X-Viewer-Handle", "")).strip()
    conn = get_conn()
    conn.execute("BEGIN IMMEDIATE;")
    try:
        if not verify_handle_if_present(conn, user_id, handle):
            conn.execute("ROLLBACK;")
            return jsonify({"error": "Private handle does not match"}), 403
        conn.execute("DELETE FROM auction_rooms WHERE auction_id = ? AND user_id = ?", (auction_id, user_id))
        conn.execute("COMMIT;")
        return jsonify({"ok": True})
    finally:
        conn.close()


@app.post("/api/auction/bid")
def place_bid():
    data = request.get_json(silent=True) or {}
    auction_id = data.get("auction_id", "room_1")
    user_id = (data.get("user_id") or "").strip()
    handle = (data.get("handle") or request.headers.get("X-Viewer-Handle", "")).strip()
    amount = int(data.get("amount", 0))
    now = int(time.time())
    conn = get_conn()
    conn.execute("BEGIN IMMEDIATE;")
    try:
        auc = conn.execute("SELECT * FROM auctions WHERE id = ?", (auction_id,)).fetchone()
        bidder = conn.execute("SELECT * FROM users WHERE id = ?", (user_id,)).fetchone()
        if not auc or not bidder or auc["settled"] or now >= auc["end_ts"]:
            conn.execute("ROLLBACK;")
            return jsonify({"error": "Auction inactive"}), 400
        if not verify_handle_if_present(conn, user_id, handle):
            conn.execute("ROLLBACK;")
            return jsonify({"error": "Private handle does not match"}), 403
        if auc["highest_bidder_id"] == user_id:
            conn.execute("ROLLBACK;")
            return jsonify({"error": "Already highest bidder"}), 400
        min_req = auc["highest_bid"] + BID_INCREMENT if auc["highest_bid"] > 0 else 100
        if amount < min_req or bidder["adcon_balance"] < amount:
            conn.execute("ROLLBACK;")
            return jsonify({"error": f"Min bid {min_req} ADCON or insufficient balance"}), 400
        prev_id, prev_bid = auc["highest_bidder_id"], int(auc["highest_bid"])
        if prev_id and prev_bid > 0:
            conn.execute("UPDATE users SET adcon_balance = adcon_balance + ?, escrow_locked = escrow_locked - ? WHERE id = ?", (prev_bid, prev_bid, prev_id))
            log_ledger(conn, prev_id, "ESCROW_REFUND", prev_bid, -prev_bid, f"Outbid on {auction_id}")
        conn.execute("UPDATE users SET adcon_balance = adcon_balance - ?, escrow_locked = escrow_locked + ? WHERE id = ?", (amount, amount, user_id))
        log_ledger(conn, user_id, "ESCROW_LOCK", -amount, amount, f"Bid on {auction_id}")
        new_end, ext = auc["end_ts"], auc["extensions_used"]
        if (auc["end_ts"] - now) <= 5 and ext < 30:
            add_sec = min(8, 30 - ext)
            new_end += add_sec
            ext += add_sec
        conn.execute("UPDATE auctions SET highest_bid = ?, highest_bidder_id = ?, end_ts = ?, extensions_used = ? WHERE id = ?", (amount, user_id, new_end, ext, auction_id))
        conn.execute("COMMIT;")
        return jsonify({"ok": True})
    finally:
        conn.close()


@app.post("/api/auction/settle")
def settle_auction():
    data = request.get_json(silent=True) or {}
    auction_id = data.get("auction_id", "room_1")
    now = int(time.time())
    conn = get_conn()
    conn.execute("BEGIN IMMEDIATE;")
    try:
        auc = conn.execute("SELECT * FROM auctions WHERE id = ?", (auction_id,)).fetchone()
        if not auc or auc["settled"] or now < auc["end_ts"]:
            conn.execute("ROLLBACK;")
            return jsonify({"error": "Cannot settle yet"}), 400
        winner_id, winning_bid = auc["highest_bidder_id"], int(auc["highest_bid"])
        copy_row = conn.execute("SELECT * FROM title_copies WHERE copy_id = ?", (auc["copy_id"],)).fetchone()
        if winner_id and winning_bid > 0:
            burn = int(winning_bid * BURN_RATE)
            payout = winning_bid - burn
            conn.execute("UPDATE users SET escrow_locked = escrow_locked - ?, active_title = ? WHERE id = ?", (winning_bid, f"{copy_row['title_name']} {copy_row['serial_label']}", winner_id))
            log_ledger(conn, winner_id, "AUCTION_WIN", 0, -winning_bid, f"Won {auc['copy_id']}", burn_amount=burn)
            if auc["seller_id"] and payout > 0:
                conn.execute("UPDATE users SET adcon_balance = adcon_balance + ? WHERE id = ?", (payout, auc["seller_id"]))
                log_ledger(conn, auc["seller_id"], "AUCTION_PAYOUT", payout, 0, f"Sold {auc['copy_id']}")
            conn.execute("UPDATE title_copies SET owner_id = ?, is_listed = 0, listed_price = NULL WHERE copy_id = ?", (winner_id, auc["copy_id"]))
        conn.execute("UPDATE auctions SET settled = 1 WHERE id = ?", (auction_id,))
        conn.execute("COMMIT;")
        return jsonify({"ok": True})
    finally:
        conn.close()


@app.post("/api/auction/next_round")
def next_round():
    data = request.get_json(silent=True) or {}
    auction_id = data.get("auction_id", "room_1")
    now = int(time.time())
    conn = get_conn()
    conn.execute("BEGIN IMMEDIATE;")
    try:
        auc = conn.execute("SELECT * FROM auctions WHERE id = ?", (auction_id,)).fetchone()
        if not auc or (not auc["settled"] and now < auc["end_ts"]):
            conn.execute("ROLLBACK;")
            return jsonify({"error": "Settle current round first"}), 400
        copy_row = conn.execute("SELECT owner_id FROM title_copies WHERE copy_id = ?", (auc["copy_id"],)).fetchone()
        seller_id = copy_row["owner_id"] if copy_row else None
        conn.execute("UPDATE auctions SET seller_id = ?, highest_bid = 0, highest_bidder_id = NULL, end_ts = ?, extensions_used = 0, settled = 0 WHERE id = ?", (seller_id, now + 30, auction_id))
        conn.execute("COMMIT;")
        return jsonify({"ok": True})
    finally:
        conn.close()


@app.post("/api/photos/upload")
def upload_photo():
    data = request.get_json(silent=True) or {}
    user_id = (data.get("user_id") or "").strip()
    handle = (data.get("handle") or request.headers.get("X-Viewer-Handle", "")).strip()
    caption = (data.get("caption") or "").strip()[:120]
    size_kb = int(data.get("size_kb", 0))
    if size_kb <= 0 or size_kb > MAX_PHOTO_KB:
        return jsonify({"error": "Photo must be <= 400 KB"}), 400
    day = time.strftime("%Y-%m-%d", time.gmtime())
    now = int(time.time())
    conn = get_conn()
    conn.execute("BEGIN IMMEDIATE;")
    try:
        u = conn.execute("SELECT * FROM users WHERE id = ?", (user_id,)).fetchone()
        if not u:
            conn.execute("ROLLBACK;")
            return jsonify({"error": "User not found"}), 404
        if not verify_handle_if_present(conn, user_id, handle):
            conn.execute("ROLLBACK;")
            return jsonify({"error": "Private handle does not match"}), 403
        count = u["photos_today"] if u["last_photo_day"] == day else 0
        if count >= DAILY_PHOTO_LIMIT:
            conn.execute("ROLLBACK;")
            return jsonify({"error": "Daily photo limit reached"}), 429
        conn.execute("UPDATE users SET photos_today = ?, last_photo_day = ? WHERE id = ?", (count + 1, day, user_id))
        conn.execute("INSERT INTO photos (user_id, caption, size_kb, created_ts) VALUES (?, ?, ?, ?)", (user_id, caption, size_kb, now))
        conn.execute("COMMIT;")
        return jsonify({"ok": True, "photos_today": count + 1})
    finally:
        conn.close()


@app.post("/api/photos/boost")
def boost_photo():
    data = request.get_json(silent=True) or {}
    user_id = (data.get("user_id") or "").strip()
    handle = (data.get("handle") or request.headers.get("X-Viewer-Handle", "")).strip()
    photo_id = int(data.get("photo_id", 0))
    now = int(time.time())
    conn = get_conn()
    conn.execute("BEGIN IMMEDIATE;")
    try:
        u = conn.execute("SELECT * FROM users WHERE id = ?", (user_id,)).fetchone()
        p = conn.execute("SELECT * FROM photos WHERE id = ?", (photo_id,)).fetchone()
        if not u or not p:
            conn.execute("ROLLBACK;")
            return jsonify({"error": "User or photo not found"}), 404
        if not verify_handle_if_present(conn, user_id, handle):
            conn.execute("ROLLBACK;")
            return jsonify({"error": "Private handle does not match"}), 403
        if u["adcon_balance"] < PHOTO_BOOST_COST:
            conn.execute("ROLLBACK;")
            return jsonify({"error": "Need 100 ADCON to boost"}), 400
        conn.execute("UPDATE users SET adcon_balance = adcon_balance - ? WHERE id = ?", (PHOTO_BOOST_COST, user_id))
        conn.execute("UPDATE photos SET boosted_until = ? WHERE id = ?", (now + 3600, photo_id))
        log_ledger(conn, user_id, "PHOTO_BOOST", -PHOTO_BOOST_COST, 0, f"Boosted photo #{photo_id}", burn_amount=PHOTO_BOOST_COST)
        conn.execute("COMMIT;")
        return jsonify({"ok": True})
    finally:
        conn.close()


@app.get("/api/state")
def get_state():
    viewer_id = request.args.get("user_id", "").strip()
    viewer_handle = request.headers.get("X-Viewer-Handle", "").strip()
    now = int(time.time())
    cutoff = now - (7 * 86400)
    conn = get_conn()
    king_id = sync_addking(conn)
    rows = conn.execute(
        "SELECT id, display_name, handle, score, adcon_balance, escrow_locked, active_title "
        "FROM users ORDER BY score DESC LIMIT 20"
    ).fetchall()

    leaderboard = []
    name_map = {}
    for r in rows:
        d = dict(r)
        name_map[d["id"]] = d["display_name"] or d["id"]
        is_self = (d["id"] == viewer_id) and (not d["handle"] or d["handle"] == viewer_handle)
        d["handle"] = d["handle"] if is_self else None
        leaderboard.append(d)

    copies = []
    for r in conn.execute("SELECT * FROM title_copies ORDER BY title_name ASC, serial_label ASC").fetchall():
        d = dict(r)
        d["owner_name"] = name_map.get(d["owner_id"]) if d["owner_id"] else None
        copies.append(d)

    auctions = []
    for r in conn.execute("SELECT * FROM auctions").fetchall():
        d = dict(r)
        d["highest_bidder_name"] = name_map.get(d["highest_bidder_id"]) if d["highest_bidder_id"] else None
        d["bidder_count"] = conn.execute("SELECT COUNT(*) AS c FROM auction_rooms WHERE auction_id = ?", (d["id"],)).fetchone()["c"]
        auctions.append(d)

    photos = []
    for r in conn.execute(
        "SELECT id, user_id, caption, size_kb, boosted_until, created_ts FROM photos "
        "WHERE created_ts >= ? ORDER BY CASE WHEN boosted_until > ? THEN 1 ELSE 0 END DESC, id DESC LIMIT 25",
        (cutoff, now),
    ).fetchall():
        d = dict(r)
        d["display_name"] = name_map.get(d["user_id"], d["user_id"])
        photos.append(d)

    ledger = [dict(r) for r in conn.execute("SELECT * FROM ledger WHERE user_id = ? ORDER BY id DESC LIMIT 50", (viewer_id,)).fetchall()] if viewer_id else []
    ad_stats = get_month_ad_stats(conn)
    conn.close()
    return jsonify({
        "season": SEASON_NAME,
        "king_user_id": king_id,
        "leaderboard": leaderboard,
        "title_copies": copies,
        "auctions": auctions,
        "photos": photos,
        "ledger": ledger,
        "ad_stats": ad_stats,
    })


if __name__ == "__main__":
    init_db()
    app.run(host="0.0.0.0", port=5000, debug=True)