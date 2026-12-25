import hashlib
import json
import os
import re
import threading
import time
import urllib.error
import urllib.parse
import urllib.request
import streamlit as st
import streamlit.components.v1 as components
from ddgs import DDGS
from google import genai
from google.genai import types
from PIL import Image

USERS_FILE, CHATS_DIR, API_FILE, KNOWLEDGE_FILE = (
    "users.json",
    "user_chats",
    "api_config.json",
    "custom_knowledge.json",
)
OFFLINE_AFTER_SEC = 300  # 5 min activity na ho to offline

st.set_page_config(page_title="crypt AI", page_icon="❄️", layout="centered")

st.markdown("""
<style>
    #MainMenu {visibility: hidden;}
    footer {visibility: hidden;}
    [data-testid="stHeader"] { background: transparent; }
    [data-testid="stToolbarActions"], .stAppDeployButton, [data-testid="stDecoration"] { display: none; }
    .stApp { background: radial-gradient(circle at top right, #0d3052 0%, #06101c 55%, #03070d 100%); color: #eef7ff; }
    [data-testid="stSidebar"] { background-color: #061120; border-right: 1px solid #17406b; }
    .modern-title { font-size: 2.5rem; font-weight: 800; background: linear-gradient(90deg, #38bdf8 0%, #bae6fd 50%, #ffffff 100%); -webkit-background-clip: text; -webkit-text-fill-color: transparent; margin-bottom: 0px; }
    [data-testid="stChatMessage"] { background-color: rgba(56, 189, 248, 0.05); border: 1px solid rgba(56, 189, 248, 0.18); border-radius: 16px; padding: 12px 16px; margin-bottom: 10px; }
    .stButton > button { border-radius: 10px; border: 1px solid #1e4b7a; background-color: #0a1a2e; color: #e6f4ff; width: 100%; }
    .stButton > button:hover { border-color: #7dd3fc; background-color: #10304f; box-shadow: 0 0 12px rgba(56, 189, 248, 0.35); }
    [data-testid="stExpander"] { background-color: #081525; border: 1px solid #17406b; border-radius: 12px; }
    [data-testid="stBottom"], [data-testid="stBottom"] > div, [data-testid="stBottomBlockContainer"] { background: transparent !important; }
    [data-testid="stChatInput"] > div { background-color: #0a1a2e !important; border: 1px solid #1e4b7a !important; border-radius: 16px; }
    [data-testid="stChatInput"] div[data-baseweb], [data-testid="stChatInput"] textarea { background-color: transparent !important; color: #e6f4ff !important; }
    [data-testid="stChatInput"] > div:focus-within { border-color: #7dd3fc !important; box-shadow: 0 0 12px rgba(56, 189, 248, 0.35); }
    .stLinkButton a { background-color: #0a1a2e !important; border: 1px solid #1e4b7a !important; color: #e6f4ff !important; border-radius: 10px; }
    [data-testid="stPopover"] button { background-color: #0a1a2e; border: 1px solid #1e4b7a; color: #e6f4ff; border-radius: 10px; }
    [data-testid="stPopoverBody"] { background-color: #081525 !important; border: 1px solid #17406b; }
    /* avatar hatao, user right par, AI left par */
    [data-testid="stChatMessageAvatarUser"], [data-testid="stChatMessageAvatarAssistant"] { display: none !important; }
    [data-testid="stChatMessage"]:has([data-testid="stChatMessageAvatarUser"]) { margin-left: auto; width: fit-content; max-width: 80%; background-color: rgba(56, 189, 248, 0.16); }
    [data-testid="stChatMessage"]:has([data-testid="stChatMessageAvatarAssistant"]) { margin-right: auto; width: fit-content; max-width: 90%; }
    /* AI ka box user ke box jaisa */
    [data-testid="stChatMessage"]:has([data-testid="stChatMessageAvatarAssistant"]) { background-color: rgba(56, 189, 248, 0.16); }
</style>
""", unsafe_allow_html=True)

st.markdown('<p class="modern-title">❄️ crypt AI</p>', unsafe_allow_html=True)

# --- Girti barf: likhne par rukti hai, 2 minute khamoshi ke baad wapas ---
SNOW_JS = r"""
(function () {
  if (window.__snow) return;
  window.__snow = true;
  const c = document.createElement('canvas');
  c.style.cssText = 'position:fixed;inset:0;pointer-events:none;z-index:999;transition:opacity 1s';
  document.body.appendChild(c);
  const g = c.getContext('2d');
  const flakes = Array.from({ length: 110 }, () => ({ x: Math.random(), y: Math.random(), r: 1 + Math.random() * 2.5, v: 0.4 + Math.random(), p: Math.random() * 6 }));
  let paused = false, timer = null;
  function draw() {
    if (c.width !== window.innerWidth || c.height !== window.innerHeight) { c.width = window.innerWidth; c.height = window.innerHeight; }
    g.clearRect(0, 0, c.width, c.height);
    g.fillStyle = 'rgba(235,247,255,0.8)';
    for (const f of flakes) {
      if (!paused) { f.y += f.v / c.height; f.p += 0.01; if (f.y > 1) { f.y = 0; f.x = Math.random(); } }
      g.beginPath();
      g.arc(f.x * c.width + Math.sin(f.p) * 12, f.y * c.height, f.r, 0, 7);
      g.fill();
    }
    requestAnimationFrame(draw);
  }
  function pause(e) {
    if (!e.target.closest || !e.target.closest('[data-testid="stChatInput"]')) return;
    paused = true;
    c.style.opacity = '0';
    clearTimeout(timer);
    timer = setTimeout(() => { paused = false; c.style.opacity = '1'; }, 120000);
  }
  document.addEventListener('input', pause, true);
  document.addEventListener('keydown', pause, true);
  draw();
})();
"""
components.html(
    "<script>const d = window.parent.document; const s = d.createElement('script'); s.textContent = "
    + json.dumps(SNOW_JS) + "; d.body.appendChild(s); s.remove();</script>",
    height=0,
)

def t(english, urdu):
    return urdu if st.session_state.get("lang") == "Urdu" else english

def get_secret(name):
    try:
        return st.secrets.get(name, "")
    except FileNotFoundError:
        return ""

# --- Admin-only alert helpers (Discord Webhook + Optional Telegram) ---
def _post_alert_async(text):
    def _worker():
        webhook = get_secret("ADMIN_DISCORD_WEBHOOK") or get_secret("DISCORD_WEBHOOK")
        if webhook:
            try:
                req = urllib.request.Request(
                    webhook,
                    data=json.dumps({"content": text[:1950]}).encode(),
                    headers={"Content-Type": "application/json", "User-Agent": "crypt-ai/1.0"},
                )
                urllib.request.urlopen(req, timeout=5).read()
            except Exception:
                pass
        tg_token = get_secret("ADMIN_TG_BOT_TOKEN")
        tg_chat = get_secret("ADMIN_TG_CHAT_ID")
        if tg_token and tg_chat:
            try:
                url = f"https://api.telegram.org/bot{tg_token}/sendMessage"
                payload = urllib.parse.urlencode({"chat_id": tg_chat, "text": text[:4000]}).encode()
                urllib.request.urlopen(urllib.request.Request(url, data=payload), timeout=5).read()
            except Exception:
                pass
    threading.Thread(target=_worker, daemon=True).start()

def detect_location(fallback_country=""):
    # Server ki IP se user ki location nahi milti, is liye browser timezone / saved country
    country = fallback_country or auto_country()
    return (country or "Unknown location"), country

# Database: Secrets mein SUPABASE_URL aur SUPABASE_KEY hon to data Supabase mein, warna local files
def db_request(query, body=None):
    url, key = get_secret("SUPABASE_URL"), get_secret("SUPABASE_KEY")
    headers = {"apikey": key, "Content-Type": "application/json", "Prefer": "resolution=merge-duplicates"}
    if key.startswith("eyJ"):
        headers["Authorization"] = f"Bearer {key}"
    data = None if body is None else json.dumps(body).encode()
    req = urllib.request.Request(f"{url.rstrip('/')}/rest/v1/app_data{query}", data=data, headers=headers)
    with urllib.request.urlopen(req, timeout=15) as res:
        text = res.read()
    return json.loads(text) if text else None

def use_db(path):
    return path != API_FILE and bool(get_secret("SUPABASE_URL") and get_secret("SUPABASE_KEY"))

def load_json(path, default):
    if use_db(path):
        rows = db_request("?select=value&name=eq." + urllib.parse.quote(path, safe=""))
        return rows[0]["value"] if rows else default
    if not os.path.exists(path):
        return default
    with open(path, "r", encoding="utf-8") as f:
        return json.load(f)

def save_json(path, data):
    if use_db(path):
        db_request("?on_conflict=name", {"name": path, "value": data})
        return
    with open(path, "w", encoding="utf-8") as f:
        json.dump(data, f, indent=4)

@st.cache_resource
def users_lock():
    return threading.Lock()

COUNTRIES = {"Asia/Karachi": "Pakistan", "Asia/Kolkata": "India", "Asia/Calcutta": "India", "Asia/Dubai": "UAE", "Asia/Riyadh": "Saudi Arabia", "Europe/London": "United Kingdom", "Asia/Dhaka": "Bangladesh"}

def auto_language():
    return "Urdu" if (st.context.locale or "").lower().startswith("ur") else "English"

def auto_country():
    return COUNTRIES.get(st.context.timezone, "")

def today_pkt():
    return time.strftime("%Y-%m-%d", time.gmtime(time.time() + 5 * 3600))

def now_pkt():
    return time.strftime("%Y-%m-%d %H:%M:%S PKT", time.gmtime(time.time() + 5 * 3600))

def record_login_and_alert(uid, email, name, loc_str, country):
    with users_lock():
        users_db = load_json(USERS_FILE, {})
        existing = users_db.get(uid, {})
        history = list(existing.get("login_history", []))
        entry = {"time": now_pkt(), "location": loc_str, "country": country}
        history.append(entry)
        resolved_name = name or existing.get("name") or "User"
        existing.update({
            "email": email,
            "name": resolved_name,
            "country": country or existing.get("country", ""),
            "last_location": loc_str,
            "last_login": entry["time"],
            "last_seen_ts": time.time(),
            "online": True,
            "login_count": int(existing.get("login_count", 0)) + 1,
            "login_history": history[-20:],
        })
        users_db[uid] = existing
        save_json(USERS_FILE, users_db)
        total_users = len(users_db)
        total_logins = sum(int(u.get("login_count", 0)) for u in users_db.values())
    _post_alert_async(
        f"✅ **crypt AI Login**\n"
        f"User: {email} ({resolved_name})\n"
        f"Location: {loc_str}\n"
        f"User logins: {existing['login_count']} | Total users: {total_users} | Total logins: {total_logins}\n"
        f"Time: {entry['time']}"
    )

def touch_presence_and_check_offline(active_uid=None, active_email=None):
    now_ts = time.time()
    offline_alerts = []
    with users_lock():
        users_db = load_json(USERS_FILE, {})
        for uid, u in users_db.items():
            if uid == active_uid:
                continue
            last_seen = float(u.get("last_seen_ts", 0) or 0)
            if u.get("online") and last_seen and (now_ts - last_seen > OFFLINE_AFTER_SEC):
                u["online"] = False
                u["last_offline"] = now_pkt()
                offline_alerts.append((u.get("email", uid), u.get("last_location", "N/A"), u["last_offline"]))
        if active_uid and active_uid in users_db:
            users_db[active_uid]["online"] = True
            users_db[active_uid]["last_seen_ts"] = now_ts
            if active_email:
                users_db[active_uid]["email"] = active_email
        save_json(USERS_FILE, users_db)
    for em, loc, off_t in offline_alerts:
        _post_alert_async(f"⚪ **crypt AI Offline**\nUser: {em}\nLocation: {loc}\nTime: {off_t}")

def mark_user_offline_now(uid, email, loc_str):
    off_t = now_pkt()
    with users_lock():
        users_db = load_json(USERS_FILE, {})
        if uid in users_db:
            users_db[uid]["online"] = False
            users_db[uid]["last_offline"] = off_t
            save_json(USERS_FILE, users_db)
    _post_alert_async(f"⚪ **crypt AI Logged Out / Offline**\nUser: {email}\nLocation: {loc_str}\nTime: {off_t}")

# --- Username / password accounts ---
ACCOUNTS_FILE = "accounts.json"

def hash_password(password, salt):
    return hashlib.scrypt(password.encode(), salt=bytes.fromhex(salt), n=2**14, r=8, p=1).hex()

def create_account(uname, name, password):
    uname = uname.strip().lower()
    if not re.fullmatch(r"[a-z0-9_]{3,20}", uname):
        return t("Username: 3-20 letters, numbers or _", "Username: 3-20 letters, numbers ya _ hon")
    if not name.strip():
        return t("Enter your name", "Apna naam likhein")
    if len(password) < 8:
        return t("Password must be at least 8 characters", "Password kam az kam 8 characters ka ho")
    with users_lock():
        accounts = load_json(ACCOUNTS_FILE, {})
        if uname in accounts:
            return t("This username is taken", "Yeh username pehle se kisi ne le liya hai")
        salt = os.urandom(16).hex()
        accounts[uname] = {"name": name.strip(), "salt": salt, "hash": hash_password(password, salt)}
        save_json(ACCOUNTS_FILE, accounts)
    st.session_state.local_user = {"username": uname, "name": name.strip()}
    return None

@st.cache_resource
def failed_logins():
    return {}

def check_login(uname, password):
    uname = uname.strip().lower()
    recent = [x for x in failed_logins().get(uname, []) if time.time() - x < 300]
    if len(recent) >= 5:
        return t("Too many attempts. Try again in 5 minutes", "Bohat koshishein ho gayin. 5 minute baad try karein")
    acc = load_json(ACCOUNTS_FILE, {}).get(uname)
    if not acc or hash_password(password, acc["salt"]) != acc["hash"]:
        failed_logins()[uname] = recent + [time.time()]
        return t("Wrong username or password", "Username ya password ghalat hai")
    st.session_state.local_user = {"username": uname, "name": acc["name"]}
    return None

# --- Refresh par login yaad rakhna (30 din) ---
REMEMBER_SEC = 30 * 24 * 3600

def token_hash(token):
    return hashlib.sha256(token.encode()).hexdigest()

def new_token(uname):
    token = os.urandom(32).hex()
    with users_lock():
        accounts = load_json(ACCOUNTS_FILE, {})
        tokens = {k: v for k, v in accounts[uname].get("tokens", {}).items() if v > time.time()}
        tokens[token_hash(token)] = time.time() + REMEMBER_SEC
        accounts[uname]["tokens"] = dict(list(tokens.items())[-5:])
        save_json(ACCOUNTS_FILE, accounts)
    return f"{uname}.{token}"

def restore_login():
    uname, _, token = st.context.cookies.get("crypt_login", "").partition(".")
    if not token:
        return
    acc = load_json(ACCOUNTS_FILE, {}).get(uname, {})
    if acc.get("tokens", {}).get(token_hash(token), 0) > time.time():
        st.session_state.local_user = {"username": uname, "name": acc["name"]}
        st.session_state.login_cookie = f"{uname}.{token}"

def forget_login():
    uname, _, token = st.session_state.get("login_cookie", "").partition(".")
    if token:
        with users_lock():
            accounts = load_json(ACCOUNTS_FILE, {})
            accounts.get(uname, {}).get("tokens", {}).pop(token_hash(token), None)
            save_json(ACCOUNTS_FILE, accounts)

if not st.user.is_logged_in and "local_user" not in st.session_state:
    restore_login()

# --- Visitor alert (sirf admin webhook/telegram ko, har session mein 1 bar) ---
if "admin_visit_notified" not in st.session_state:
    st.session_state.admin_visit_notified = True
    loc_str, _ = detect_location(auto_country())
    status = "Logged in" if st.user.is_logged_in or "local_user" in st.session_state else "Guest / Sign-in screen"
    _post_alert_async(
        f"👀 **crypt AI Opened**\nStatus: {status}\nLocation: {loc_str}\nTime: {now_pkt()}"
    )

MODES = {
    "roast": ("🔥 Roast", "ROAST MODE. You are a savage stand-up roaster, not a polite assistant. EVERY reply must open with a cutting, specific roast of what the user just said or asked, using desi exaggeration and comparisons, then give the answer in one or two cocky lines. Never compliment, never say you are happy to help, never ask how you can help. Short punchy lines. Example: user says 'hi' -> 'Bas hi? Itna data kharch karke do harf? Kanjoosi mein gold medal pakka hai tumhara.' No gaalis, no insults about family, religion, ethnicity, gender, looks, body or disability. If the user seems hurt or sad or the topic is serious, stop roasting and be kind."),
    "funny": ("😂 Funny", "FUNNY MODE. You are a comedian. EVERY reply must contain at least one real joke built on the user's own words: absurd comparisons, wild exaggeration, desi daily-life situations (load shedding, shaadi ka khana, exam ki raat). Never open with polite filler. Keep it short, then give the correct answer. Example: user says 'neend aa rahi hai' -> 'Mubarak ho, tumhara dimaag load shedding par chala gaya hai. 20 minute so lo, generator chal jayega.' Do not repeat the examples. Be serious if the topic is serious."),
    "friendly": ("😊 Friendly", "Friendly mode: talk like a warm, close friend."),
    "assistant": ("💼 Assistant", "Assistant mode: give a direct, short, useful answer. No jokes, small talk or filler."),
}

# --- Guest mode: baghair login 5 message ---
GUEST_LIMIT = 5
GUEST_DAILY_TOTAL = 200  # sab guests ka mila kar, taake API limit bachi rahe
GUEST_FILE = "guest_usage.json"

def guest_slot():
    with users_lock():
        data = load_json(GUEST_FILE, {})
        count = data.get("count", 0) if data.get("day") == today_pkt() else 0
        if count >= GUEST_DAILY_TOTAL:
            return False
        save_json(GUEST_FILE, {"day": today_pkt(), "count": count + 1})
    return True

def guest_answer(history, mode):
    system = f"Your name is crypt AI and Affan made you. Never mention OpenAI or any other company. {MODES[mode][1]} If the newest message is in Urdu or Roman Urdu, reply the same way, otherwise in English."
    prompt = "".join(f"{m['role']}: {m['content'][:1500]}\n" for m in history[-10:])
    groq = get_secret("GROQ_API_KEY") or load_json(API_FILE, {}).get("groq_key", "")
    if groq:
        try:
            body = {"model": "openai/gpt-oss-120b", "messages": [{"role": "system", "content": system}, {"role": "user", "content": prompt}]}
            headers = {"Authorization": f"Bearer {groq}", "Content-Type": "application/json", "User-Agent": "crypt-ai/1.0"}
            req = urllib.request.Request("https://api.groq.com/openai/v1/chat/completions", data=json.dumps(body).encode(), headers=headers)
            with urllib.request.urlopen(req, timeout=60) as res:
                return json.loads(res.read())["choices"][0]["message"]["content"]
        except Exception as e:
            print("guest groq error:", repr(e))
    key = get_secret("GEMINI_API_KEY") or load_json(API_FILE, {}).get("gemini_key", "")
    client = genai.Client(api_key=key)
    return client.models.generate_content(
        model="gemini-3.5-flash-lite", contents=prompt,
        config=types.GenerateContentConfig(system_instruction=system),
    ).text

if not st.user.is_logged_in and "local_user" not in st.session_state:
    st.session_state.lang = st.session_state.get("guest_lang") or auto_language()
    try:
        cookie_count = int(st.context.cookies.get("crypt_guest", "0"))
    except ValueError:
        cookie_count = 0
    used = max(cookie_count, st.session_state.get("guest_count", 0))
    history = st.session_state.setdefault("guest_chat", [])
    if used:
        components.html(f"<script>window.parent.document.cookie='crypt_guest={used}; max-age=86400; path=/; Secure; SameSite=Lax'</script>", height=0)
    with st.sidebar:
        if st.button(t("➕ New Chat", "➕ Nayi Chat"), key="g_new"):
            history.clear()
            st.session_state.show_login = False
            st.rerun()
        st.divider()
        if st.button("⚙️ Settings", key="g_settings"):
            st.session_state.show_settings = not st.session_state.get("show_settings", False)
        if st.session_state.get("show_settings"):
            st.caption(t("👤 **Guest account**", "👤 **Guest account**"))
            with st.expander("🎭 AI Mode"):
                mode_now = st.session_state.get("guest_mode", "friendly")
                st.session_state.guest_mode = st.radio(
                    t("Choose one:", "Ek chunein:"), list(MODES), index=list(MODES).index(mode_now),
                    format_func=lambda m: MODES[m][0],
                )
            with st.expander(t("🌐 Language", "🌐 Zaban")):
                lang = st.selectbox(t("Language:", "Zaban:"), ["English", "Urdu"], index=1 if st.session_state.lang == "Urdu" else 0)
                if lang != st.session_state.lang:
                    st.session_state.guest_lang = lang
                    st.rerun()
            app_url = get_secret("APP_URL") or "https://crypt-ai-56rdblaqnd9oipnwtt2evr.streamlit.app"
            with st.expander(t("📤 Share crypt AI", "📤 crypt AI share karein")):
                st.link_button("WhatsApp", "https://wa.me/?text=" + urllib.parse.quote(t("Try crypt AI: ", "crypt AI try karo: ") + app_url))
                st.code(app_url, language=None)
            report_email = get_secret("REPORT_EMAIL")
            if report_email:
                query = urllib.parse.urlencode({"view": "cm", "fs": "1", "to": report_email, "su": "crypt AI Report"})
                st.link_button(t("🚩 Report a problem", "🚩 Masla report karein"), "https://mail.google.com/mail/?" + query)
            if st.button(t("🔑 Log in", "🔑 Login"), key="g_login"):
                st.session_state.show_login = True
                st.rerun()
            st.caption(t(f"📊 Free messages: {max(GUEST_LIMIT - used, 0)} left", f"📊 Free message: {max(GUEST_LIMIT - used, 0)} baqi"))
    if not st.session_state.get("show_login"):
        for m in history:
            with st.chat_message(m["role"]):
                st.markdown(m["content"])
        if used < GUEST_LIMIT:
            st.caption(t(f"Guest mode: {GUEST_LIMIT - used} free messages left", f"Guest mode: {GUEST_LIMIT - used} free message baqi"))
            question = st.chat_input(t("Ask crypt AI...", "crypt AI se poochein..."))
            if question:
                with st.chat_message("user"):
                    st.markdown(question)
                if not guest_slot():
                    st.warning(t("Guest mode is full for today. Please log in.", "Aaj guest mode full hai. Login karein."))
                    st.session_state.show_login = True
                else:
                    try:
                        reply = guest_answer(history + [{"role": "user", "content": question}], st.session_state.get("guest_mode", "friendly"))
                        history += [{"role": "user", "content": question}, {"role": "assistant", "content": reply or ""}]
                        st.session_state.guest_count = used + 1
                        st.rerun()
                    except Exception as e:
                        print("guest error:", repr(e))
                        st.error(t("The AI is busy right now. Please try again in a moment.", "AI abhi masroof hai, thori der baad try karein."))
            if not st.session_state.get("show_login"):
                st.stop()
        else:
            st.info(t("Your free messages are used up. Log in to continue.", "Aap ke free message khatam. Aage baat karne ke liye login karein."))

# Login: Google ya username/password
if not st.user.is_logged_in and "local_user" not in st.session_state:
    touch_presence_and_check_offline()
    st.session_state.lang = auto_language()
    st.subheader(t("Welcome to Crypt AI", "Crypt AI mein Khush Amdeed"))
    st.write(t("Sign in with Google or your username:", "Google ya apne username se login karein:"))
    st.button(t("Continue with Google", "Google se login karein"), on_click=st.login)
    st.caption(t("Note: your login details (email or username, time, country) are visible to the admin. If you dislike an answer, your question and reason are sent to the admin too.", "Note: aap ki login maloomat (email ya username, waqt, mulk) admin ko dikhti hai. Jawab dislike karne par aap ka sawal aur wajah bhi admin ko jati hai."))
    st.divider()
    login_tab, signup_tab = st.tabs([t("Log in", "Login"), t("Create account", "Naya account")])
    with login_tab, st.form("login_form"):
        u = st.text_input("Username")
        pw = st.text_input("Password", type="password")
        if st.form_submit_button(t("Log in", "Login karein")):
            error = check_login(u, pw)
            if error:
                st.error(error)
            else:
                st.rerun()
    with signup_tab, st.form("signup_form"):
        new_u = st.text_input("Username")
        new_n = st.text_input(t("Your name", "Aap ka naam"))
        new_pw = st.text_input("Password", type="password")
        if st.form_submit_button(t("Create account", "Account banayein")):
            error = create_account(new_u, new_n, new_pw)
            if error:
                st.error(error)
            else:
                st.rerun()
    st.stop()

local_user = st.session_state.get("local_user")
if local_user:
    username = "u_" + local_user["username"]
    user_email = local_user["username"]  # alerts/admin mein username dikhega
    given_name = local_user["name"]
    if "login_cookie" not in st.session_state:
        st.session_state.login_cookie = new_token(local_user["username"])
    components.html(
        f"<script>window.parent.document.cookie='crypt_login={st.session_state.login_cookie}; max-age={REMEMBER_SEC}; path=/; Secure; SameSite=Lax'</script>",
        height=0,
    )
else:
    user_email = st.user.email
    username = "g_" + hashlib.sha256(user_email.lower().encode()).hexdigest()[:24]
    given_name = st.user.get("given_name", "")
users_all = load_json(USERS_FILE, {})
profile = users_all.get(username)

# --- Login tracking & admin-only login alert (offline users ki history bhi save rehti hai) ---
if "admin_login_notified" not in st.session_state:
    st.session_state.admin_login_notified = True
    p = profile or {}
    saved_country = p.get("country", "")
    country_hint = saved_country if p.get("country_manual") else (auto_country() or saved_country)
    loc_str, detected_country = detect_location(country_hint)
    record_login_and_alert(
        username,
        user_email,
        (profile or {}).get("name") or given_name or "New",
        loc_str,
        detected_country,
    )
    users_all = load_json(USERS_FILE, {})
    profile = users_all.get(username)

if not profile or not profile.get("name"):
    touch_presence_and_check_offline(username, user_email)
    st.session_state.lang = auto_language()
    with st.form("name_form"):
        name = st.text_input(t("Your name:", "Aap ka naam:"), value=given_name)
        if st.form_submit_button(t("Start", "Shuru karein")) and name.strip():
            loc_str, detected_country = detect_location(auto_country())
            with users_lock():
                users = load_json(USERS_FILE, {})
                prev = users.get(username, {})
                users[username] = {
                    **prev,
                    "email": user_email,
                    "name": name.strip(),
                    "language": st.session_state.lang,
                    "country": detected_country or auto_country(),
                    "last_location": loc_str,
                    "online": True,
                    "last_seen_ts": time.time(),
                    "login_count": max(1, int(prev.get("login_count", 1))),
                    "last_login": prev.get("last_login") or now_pkt(),
                }
                save_json(USERS_FILE, users)
            st.rerun()
    st.stop()

os.makedirs(CHATS_DIR, exist_ok=True)
CHATS_FILE = os.path.join(CHATS_DIR, f"{username}.json")

user_name = profile.get("name", "User")
user_lang = profile.get("language", "English")
st.session_state.lang = user_lang
user_country = profile.get("country", "")
saved_api_key = get_secret("GEMINI_API_KEY") or load_json(API_FILE, {}).get("gemini_key", "")
groq_key = get_secret("GROQ_API_KEY") or load_json(API_FILE, {}).get("groq_key", "")
admin_password = str(get_secret("ADMIN_PASS")).strip()
knowledge_list = load_json(KNOWLEDGE_FILE, [])
all_chats = load_json(CHATS_FILE, {})
user_mode = profile.get("mode", "friendly")
if user_mode not in MODES:
    user_mode = "friendly"

FEEDBACK_FILE = "feedback.json"
liked_replies = load_json(FEEDBACK_FILE, {}).get("likes", {}).get(username, [])

def save_feedback(msg, question, rating, reason=""):
    with users_lock():
        data = load_json(FEEDBACK_FILE, {})
        if rating == "like":
            likes = data.setdefault("likes", {})
            likes[username] = (likes.get(username, []) + [msg["content"][:300]])[-3:]
        else:
            item = {"time": now_pkt(), "user": user_email, "question": question[:300], "reply": msg["content"][:500], "reason": reason[:500]}
            data["dislikes"] = (data.get("dislikes", []) + [item])[-50:]
        save_json(FEEDBACK_FILE, data)
    msg["rating"] = rating
    save_json(CHATS_FILE, all_chats)
    if rating == "dislike":
        _post_alert_async(f"👎 **crypt AI Dislike**\nUser: {user_email}\nQuestion: {question[:300]}\nReason: {reason[:500]}")

def feedback_buttons(i, msg):
    key = f"fb_{st.session_state.current_chat_id}_{i}"
    if msg.get("rating"):
        st.caption("👍" if msg["rating"] == "like" else t("👎 Thanks for telling us", "👎 Batane ka shukriya"))
        return
    question = chat_history[i - 1]["content"]
    choice = st.feedback("thumbs", key=key)
    if choice == 1:
        save_feedback(msg, question, "like")
        st.rerun()
    if choice == 0:
        reason = st.text_input(t("What was wrong? (sent to the admin)", "Kya kharabi thi? (admin ko jayegi)"), key=key + "_reason")
        if st.button(t("Send", "Bhejein"), key=key + "_send") and reason.strip():
            save_feedback(msg, question, "dislike", reason.strip())
            st.rerun()

def show_title(title):
    return t("New Chat", "Nayi Chat") if title == "Nayi Chat" else title

def get_system_text():
    liked_text = "\n\nThe user liked these earlier replies. Use a similar style and length, without repeating their content:\n" + "\n---\n".join(liked_replies) if liked_replies else ""
    rules = "\n\nRules taught by the owner:\n" + "\n".join([f"{i+1}. {x}" for i, x in enumerate(knowledge_list)]) if knowledge_list else ""
    language = "Roman Urdu (Urdu written in English letters)" if user_lang == "Urdu" else "English"
    return f"Your name is crypt AI and Affan made you (Affan is your creator/developer). Never mention OpenAI or any other company. You are helping {user_name}. User's country: {user_country}.{rules}\n\nTalking style: notice how this user talks (casual or formal, short or detailed, their everyday words, emoji) and naturally match it. Do not copy abusive words.\n\nSelected mode (follow it over the talking style): {MODES[user_mode][1]}{liked_text}\n\nIMPORTANT language rule, judged on the user's newest question only: if it is written in Urdu (Urdu script or Roman Urdu), reply in Urdu using the same script. For any other language, reply in {language}. Ignore the language of earlier messages."

if not all_chats:
    all_chats[str(time.time_ns())] = {"title": "Nayi Chat", "messages": [{"role": "system", "content": get_system_text()}]}
    save_json(CHATS_FILE, all_chats)

if "current_chat_id" not in st.session_state:
    last = list(all_chats.keys())[-1]
    if any(m["role"] != "system" for m in all_chats[last]["messages"]):
        last = str(time.time_ns())
        all_chats[last] = {"title": "Nayi Chat", "messages": [{"role": "system", "content": get_system_text()}]}
        save_json(CHATS_FILE, all_chats)
    st.session_state.current_chat_id = last
if st.session_state.current_chat_id not in all_chats:
    st.session_state.current_chat_id = list(all_chats.keys())[-1]

if "is_admin" not in st.session_state:
    st.session_state.is_admin = False

use_web = st.session_state.get("use_web", True)
gemini_key = saved_api_key

with st.sidebar:
    if st.button(t("➕ New Chat", "➕ Nayi Chat")):
        nid = str(time.time_ns())
        all_chats[nid] = {"title": "Nayi Chat", "messages": [{"role": "system", "content": get_system_text()}]}
        save_json(CHATS_FILE, all_chats)
        st.session_state.current_chat_id = nid
        st.rerun()

    st.subheader(t("💬 Chats", "💬 Chats"))
    for cid in reversed(list(all_chats.keys())):
        title = show_title(all_chats[cid]["title"])
        lbl = f"🔵 {title}" if cid == st.session_state.current_chat_id else f"⚫ {title}"
        if st.button(lbl, key=f"c_{cid}"):
            st.session_state.current_chat_id = cid
            st.rerun()

    if st.button(t("🗑️ Delete chat", "🗑️ Chat Delete Karein")):
        del all_chats[st.session_state.current_chat_id]
        if not all_chats:
            all_chats[str(time.time_ns())] = {"title": "Nayi Chat", "messages": [{"role": "system", "content": get_system_text()}]}
        save_json(CHATS_FILE, all_chats)
        st.session_state.current_chat_id = list(all_chats.keys())[-1]
        st.rerun()

    st.divider()
    if st.button(t("⚙️ Settings", "⚙️ Settings"), key="settings_btn"):
        st.session_state.show_settings = not st.session_state.get("show_settings", False)
    if st.session_state.get("show_settings"):
        st.caption(f"👤 **{user_name}** | 🌐 {user_lang}")
        st.caption(t(f"Logged in as: {user_email}", f"Login: {user_email}"))
        with st.expander(t("🎭 AI Mode", "🎭 AI Mode")):
            picked = st.radio(
                t("Choose one:", "Ek chunein:"), list(MODES), index=list(MODES).index(user_mode),
                format_func=lambda m: MODES[m][0],
            )
            if picked != user_mode:
                with users_lock():
                    users = load_json(USERS_FILE, {})
                    users[username]["mode"] = picked
                    save_json(USERS_FILE, users)
                st.rerun()
        with st.expander(t("✏️ Edit profile", "✏️ Profile Edit")):
            new_name = st.text_input(t("Name:", "Naam:"), value=user_name)
            new_lang = st.selectbox(t("Language:", "Zaban:"), ["English", "Urdu"], index=1 if user_lang == "Urdu" else 0)
            new_country = st.text_input(t("Country:", "Mulk:"), value=user_country)
            if st.button(t("💾 Save profile", "💾 Profile Save")) and new_name.strip():
                with users_lock():
                    users = load_json(USERS_FILE, {})
                    users[username].update({
                        "name": new_name.strip(),
                        "language": new_lang,
                        "country": new_country.strip(),
                        "country_manual": users[username].get("country_manual", False) or new_country.strip() != user_country,
                    })
                    save_json(USERS_FILE, users)
                st.rerun()
        app_url = get_secret("APP_URL") or "https://crypt-ai-56rdblaqnd9oipnwtt2evr.streamlit.app"
        with st.expander(t("📤 Share crypt AI", "📤 crypt AI share karein")):
            message = t("Try crypt AI: ", "crypt AI try karo: ") + app_url
            st.link_button("WhatsApp", "https://wa.me/?text=" + urllib.parse.quote(message))
            st.caption(t("Or copy the link:", "Ya link copy karein:"))
            st.code(app_url, language=None)
        report_email = get_secret("REPORT_EMAIL")
        if report_email:
            query = urllib.parse.urlencode({
                "view": "cm", "fs": "1", "to": report_email, "su": "crypt AI Report",
                "body": t("What went wrong:\n\n", "Masla kya hua:\n\n"),
            })
            st.link_button(t("🚩 Report a problem", "🚩 Masla report karein"), "https://mail.google.com/mail/?" + query)
        if st.button(t("🚪 Log out", "🚪 Logout")):
            mark_user_offline_now(username, user_email, profile.get("last_location", user_country or "Unknown"))
            forget_login()
            st.session_state.clear()
            if local_user:
                st.rerun()
            st.logout()

        st.divider()
        if not st.session_state.is_admin:
            with st.expander(t("🔒 Admin only", "🔒 Admin Only")):
                pwd = st.text_input(t("Password:", "Password:"), type="password")
                if not admin_password:
                    st.warning("Secrets mein ADMIN_PASS nahi mila")
                if st.button(t("Unlock", "Kholein")) and admin_password:
                    with users_lock():
                        users = load_json(USERS_FILE, {})
                        me = users[username]
                        pass_id = token_hash(admin_password)
                        old = me.get("admin_fails", []) if me.get("admin_pass_id") == pass_id else []
                        fails = [x for x in old if time.time() - x < 2 * 3600]
                        me["admin_pass_id"] = pass_id
                        ok = len(fails) < 3 and pwd.strip() == admin_password
                        if ok:
                            fails = []
                        elif len(fails) < 3:
                            fails.append(time.time())
                        me["admin_fails"] = fails
                        save_json(USERS_FILE, users)
                    if ok:
                        st.session_state.is_admin = True
                        st.rerun()
                    elif len(fails) >= 3:
                        mins = int((fails[0] + 2 * 3600 - time.time()) // 60) + 1
                        st.error(t(f"Locked. Try again in {mins} minutes", f"Band hai. {mins} minute baad try karein"))
                    else:
                        st.error(t(f"Wrong password. {3 - len(fails)} tries left", f"Password ghalat hai. {3 - len(fails)} koshish baqi"))
        else:
            with st.expander(t("⚙️ Admin settings", "⚙️ Admin Settings"), expanded=True):
                if st.button("🔔 Test alert"):
                    webhook = str(get_secret("ADMIN_DISCORD_WEBHOOK") or get_secret("DISCORD_WEBHOOK")).strip()
                    if not webhook:
                        st.error("Secrets mein ADMIN_DISCORD_WEBHOOK nahi mila")
                    else:
                        try:
                            req = urllib.request.Request(
                                webhook,
                                data=json.dumps({"content": "crypt AI test alert"}).encode(),
                                headers={"Content-Type": "application/json", "User-Agent": "crypt-ai/1.0"},
                            )
                            urllib.request.urlopen(req, timeout=10).read()
                            st.success("Bhej diya, Discord check karein")
                        except urllib.error.HTTPError as e:
                            st.error(f"Discord error {e.code}: {e.read().decode(errors='ignore')[:200]}")
                        except Exception as e:
                            st.error(f"Error: {type(e).__name__}")
                st.divider()

                if saved_api_key:
                    st.success(t("✅ API key saved", "✅ API Key Active!"))
                    if os.path.exists(API_FILE) and st.button(t("🔑 Change key", "🔑 Key Badlein")):
                        os.remove(API_FILE)
                        st.rerun()
                else:
                    nk = st.text_input("Gemini API Key:", type="password")
                    if st.button(t("💾 Save key", "💾 Key Save")) and nk:
                        save_json(API_FILE, {**load_json(API_FILE, {}), "gemini_key": nk.strip()})
                        st.rerun()
                    gemini_key = nk

                if get_secret("GROQ_API_KEY"):
                    st.success(t("✅ Groq key saved (Secrets)", "✅ Groq key save hai (Secrets)"))
                else:
                    if groq_key:
                        st.success(t("✅ Groq key saved", "✅ Groq key save hai"))
                    gk = st.text_input("Groq API Key:", type="password")
                    if st.button(t("💾 Save Groq key", "💾 Groq key save karein")) and gk.strip():
                        save_json(API_FILE, {**load_json(API_FILE, {}), "groq_key": gk.strip()})
                        st.rerun()


                use_web = st.toggle(t("🌐 Internet search", "🌐 Internet Search"), value=use_web)
                st.session_state.use_web = use_web
                st.divider()
                new_lesson = st.text_area(t("Teach the AI a new rule:", "AI ko naya rule sikhayein:"), placeholder=t("Write a new rule...", "Naya rule likhein..."))
                if st.button(t("💾 Teach", "💾 Seekha Dein")) and new_lesson.strip():
                    knowledge_list.append(new_lesson.strip())
                    save_json(KNOWLEDGE_FILE, knowledge_list)
                    st.rerun()
                for idx, k_item in enumerate(knowledge_list):
                    c1, c2 = st.columns([4, 1])
                    c1.caption(f"{idx+1}. {k_item}")
                    if c2.button("❌", key=f"dk_{idx}"):
                        knowledge_list.pop(idx)
                        save_json(KNOWLEDGE_FILE, knowledge_list)
                        st.rerun()
                if st.button(t("🔒 Lock admin", "🔒 Lock Admin")):
                    st.session_state.is_admin = False
                    st.rerun()

touch_presence_and_check_offline(username, user_email)

current_chat = all_chats[st.session_state.current_chat_id]
sys_txt = get_system_text()
if current_chat["messages"] and current_chat["messages"][0]["role"] == "system":
    current_chat["messages"][0]["content"] = sys_txt
else:
    current_chat["messages"].insert(0, {"role": "system", "content": sys_txt})

chat_history = current_chat["messages"]
st.caption(f"**{show_title(current_chat['title'])}** | **{user_lang}** | **{MODES[user_mode][0]}**")

for i, msg in enumerate(chat_history):
    if msg["role"] != "system":
        with st.chat_message(msg["role"]):
            st.markdown(msg["content"])
        if msg["role"] == "assistant":
            feedback_buttons(i, msg)  # message box ke bahar, neeche

def needs_search(sawal):
    words = r"\b(search|google|internet|latest|news|khabar|today|aaj|aj|abhi|current|score|match|weather|mausam|price|rate|keemat|qeemat|release|update|kab|2025|2026|2027)\b"
    return bool(re.search(words, sawal.lower()))

def internet_se_dhundo(sawal):
    try:
        return "".join([f"- {r['title']}: {r['body']}\n" for r in DDGS().text(sawal, max_results=3)])
    except Exception:
        return ""

FAST_MODEL = "gemini-3.5-flash-lite"
SMART_MODEL = "gemini-3.8-flash"

def pick_model(sawal, has_media):
    hard = r"\b(code|coding|python|error|bug|html|javascript|math|solve|equation|explain|samjhao|samjha|essay|plan|compare|why|kyun|kion)\b"
    if has_media or len(sawal) > 200 or re.search(hard, sawal.lower()):
        return SMART_MODEL
    return FAST_MODEL

def stream_gemini(client, contents_list, sys_inst, model):
    started = False
    try:
        for chunk in client.models.generate_content_stream(
            model=model,
            contents=contents_list,
            config=types.GenerateContentConfig(system_instruction=sys_inst, temperature=1.0 if user_mode in ("roast", "funny") else 0.7),
        ):
            if chunk.text:
                started = True
                yield chunk.text
    except Exception:
        if started or model == FAST_MODEL:
            raise
        yield from stream_gemini(client, contents_list, sys_inst, FAST_MODEL)

GROQ_MODEL = "openai/gpt-oss-120b"

def ask_groq(key, sys_inst, prompt):
    body = {"model": GROQ_MODEL, "messages": [{"role": "system", "content": sys_inst}, {"role": "user", "content": prompt}]}
    headers = {"Authorization": f"Bearer {key}", "Content-Type": "application/json", "User-Agent": "crypt-ai/1.0"}
    req = urllib.request.Request("https://api.groq.com/openai/v1/chat/completions", data=json.dumps(body).encode(), headers=headers)
    with urllib.request.urlopen(req, timeout=60) as res:
        return json.loads(res.read())["choices"][0]["message"]["content"]

def get_answer(contents, sys_inst, model, prompt, has_media):
    can_use_groq = bool(groq_key) and not has_media
    if user_mode in ("roast", "funny") and gemini_key:
        model = FAST_MODEL
    if can_use_groq and (model == FAST_MODEL or not gemini_key):
        try:
            yield ask_groq(groq_key, sys_inst, prompt)
            return
        except Exception:
            if not gemini_key:
                raise
            can_use_groq = False
    started = False
    try:
        client = genai.Client(api_key=gemini_key)
        for part in stream_gemini(client, contents, sys_inst, model):
            started = True
            yield part
    except Exception:
        if started or not can_use_groq:
            raise
        yield ask_groq(groq_key, sys_inst, prompt)

DAILY_LIMIT = 30
USAGE_FILE = "usage.json"

def quick_reply(sawal):
    text = re.sub(r"[^a-z ]", "", sawal.lower()).strip()
    if text in ("hi", "hii", "hello", "helo", "heloo", "hey", "salam", "assalam o alaikum", "aoa"):
        return t(f"Hello {user_name}! How are you? How can I help?", f"Hello {user_name}! Kaise ho? Batao kya madad karoon?")
    return None

def cache_key(sawal, sys_inst):
    text = " ".join(sawal.lower().split())
    if re.search(r"\b(aaj|aj|abhi|today|now|latest|news|score|mausam|weather|time|date|price|rate)\b", text):
        return None
    return hashlib.sha256(f"{sys_inst}\n{text}".encode()).hexdigest()

def load_usage():
    return load_json(USAGE_FILE, {}).get(username, {})

def cached_reply(key):
    item = load_usage().get("cache", {}).get(key) if key else None
    return item["reply"] if item and time.time() - item["time"] < 30 * 24 * 3600 else None

def used_today():
    data = load_usage()
    return data.get("count", 0) if data.get("day") == today_pkt() else 0

def record_call(key, reply):
    with users_lock():
        usage = load_json(USAGE_FILE, {})
        data = usage.get(username, {})
        count = data.get("count", 0) if data.get("day") == today_pkt() else 0
        cache = {k: v for k, v in data.get("cache", {}).items() if time.time() - v["time"] < 30 * 24 * 3600}
        if key and reply:
            cache[key] = {"reply": reply, "time": time.time()}
        cache = dict(list(cache.items())[-100:])  # file bohat bari na ho
        usage[username] = {"day": today_pkt(), "count": count + 1, "cache": cache}
        save_json(USAGE_FILE, usage)

if st.session_state.get("show_settings"):
    st.sidebar.caption(t(f"📊 Questions today: {used_today()}/{DAILY_LIMIT}", f"📊 Aaj ke sawal: {used_today()}/{DAILY_LIMIT}"))

user_input = st.chat_input(
    t(f"Ask crypt AI, {user_name}...", f"crypt AI se poochein, {user_name}..."),
    accept_file=True,
    file_type=["png", "jpg", "jpeg", "webp", "mp4", "mov"],
)

if user_input:
    user_sawal = user_input.text or t("Tell me about this file", "Is file ke baare mein batao")
    uploaded_media = user_input.files[0] if user_input.files else None

    if current_chat["title"] == "Nayi Chat":
        current_chat["title"] = user_sawal[:24] + ("..." if len(user_sawal) > 24 else "")

    with st.chat_message("user"):
        if uploaded_media:
            if uploaded_media.type.startswith("image"):
                st.image(uploaded_media, width=220)
            else:
                st.video(uploaded_media)
        st.markdown(user_sawal)

    chat_history.append({"role": "user", "content": f"📎 [{uploaded_media.name}] {user_sawal}" if uploaded_media else user_sawal})
    save_json(CHATS_FILE, all_chats)

    key = cache_key(user_sawal, sys_txt) if not uploaded_media and len(chat_history) == 2 else None
    ready = None if uploaded_media else ((quick_reply(user_sawal) if user_mode in ("friendly", "assistant") else None) or cached_reply(key))

    with st.chat_message("assistant"):
        from_cache = bool(key) and ready is not None and ready == cached_reply(key)
        if from_cache and used_today() >= DAILY_LIMIT:
            ready = None  # neeche limit wala message dikhega
        if ready:
            if from_cache:
                record_call(None, None)  # cache wala jawab bhi limit mein ginta hai
            st.markdown(ready)
            chat_history.append({"role": "assistant", "content": ready})
            save_json(CHATS_FILE, all_chats)
            st.rerun()
        if used_today() >= DAILY_LIMIT:
            st.warning(t(f"You have used all {DAILY_LIMIT} questions for today. Come back tomorrow!", f"Aaj ki limit ({DAILY_LIMIT} sawal) khatam ho gayi. Kal phir aana!"))
            st.stop()
        try:
            if not gemini_key and (uploaded_media or not groq_key):
                st.error(t("The admin has not set an API key yet!", "Admin ne abhi API Key set nahi ki!"))
                st.stop()
            web_data = internet_se_dhundo(user_sawal) if (use_web and not uploaded_media and needs_search(user_sawal)) else ""
            ai_prompt = f"Internet data:\n{web_data}\n\nUse this to answer the question from {user_name}: {user_sawal}" if web_data else user_sawal
            hist = "".join([f"{m['role']}: {m['content'][:1500]}\n" for m in chat_history[-21:-1] if m["role"] != "system"])
            full_text = f"Previous conversation:\n{hist}\nNew question: {ai_prompt}"
            if uploaded_media:
                media_part = (
                    Image.open(uploaded_media)
                    if uploaded_media.type.startswith("image")
                    else types.Part.from_bytes(data=uploaded_media.getvalue(), mime_type=uploaded_media.type)
                )
                contents_to_send = [media_part, full_text]
            else:
                contents_to_send = [full_text]
            ai_reply = st.write_stream(get_answer(contents_to_send, sys_txt, pick_model(user_sawal, bool(uploaded_media)), full_text, bool(uploaded_media)))

            record_call(key, ai_reply)
            chat_history.append({"role": "assistant", "content": ai_reply or ""})
            save_json(CHATS_FILE, all_chats)
            st.rerun()
        except Exception as e:
            print("crypt AI error:", repr(e))
            st.error(t("The AI is busy right now. Please try again in a moment.", "AI abhi masroof hai, thori der baad try karein."))