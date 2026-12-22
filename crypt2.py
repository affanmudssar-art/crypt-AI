import hashlib
import hmac
import json
import os
import re
import secrets
import threading
import time
import urllib.parse
import urllib.request
import streamlit as st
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
st.set_page_config(page_title="crypt AI", page_icon="✨", layout="centered")

st.markdown("""
<style>
    #MainMenu {visibility: hidden;}
    footer {visibility: hidden;}
    header {visibility: hidden;}
    .stApp { background: radial-gradient(circle at top right, #1b0d2e 0%, #07070b 55%, #050508 100%); color: #f3f0f8; }
    [data-testid="stSidebar"] { background-color: #09080e; border-right: 1px solid #2d1b4e; }
    .modern-title { font-size: 2.5rem; font-weight: 800; background: linear-gradient(90deg, #9333ea 0%, #c084fc 50%, #e879f9 100%); -webkit-background-clip: text; -webkit-text-fill-color: transparent; margin-bottom: 0px; }
    [data-testid="stChatMessage"] { background-color: rgba(168, 85, 247, 0.05); border: 1px solid rgba(168, 85, 247, 0.18); border-radius: 16px; padding: 12px 16px; margin-bottom: 10px; }
    .stButton > button { border-radius: 10px; border: 1px solid #3b2063; background-color: #120d1d; color: #f3e8ff; width: 100%; }
    .stButton > button:hover { border-color: #a855f7; background-color: #221438; box-shadow: 0 0 12px rgba(168, 85, 247, 0.35); }
    [data-testid="stExpander"] { background-color: #0e0b16; border: 1px solid #2d1b4e; border-radius: 12px; }
</style>
""", unsafe_allow_html=True)

st.markdown('<p class="modern-title">✨ crypt AI</p>', unsafe_allow_html=True)

def t(english, urdu):
    return urdu if st.session_state.get("lang") == "Urdu" else english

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
        # error par default wapas nahi karte, warna purana data overwrite ho sakta hai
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

def get_secret(name):
    try:
        return st.secrets.get(name, "")
    except FileNotFoundError:
        return ""

@st.cache_resource
def users_lock():
    return threading.Lock()

def hash_password(password, salt):
    return hashlib.pbkdf2_hmac("sha256", password.encode(), bytes.fromhex(salt), 200_000).hex()

def signup(username, password, name, language, country):
    if not re.fullmatch(r"[a-z0-9_]{3,20}", username):
        return t("Username must be 3-20 characters (a-z, 0-9, _ only).", "Username 3-20 characters ka ho (sirf a-z, 0-9, _).")
    if len(password) < 6:
        return t("Password must be at least 6 characters.", "Password kam az kam 6 characters ka ho.")
    if not name.strip():
        return t("Please enter your name.", "Apna naam likhein.")
    with users_lock():
        users = load_json(USERS_FILE, {})
        if username in users:
            return t("This username is already taken.", "Ye username pehle se liya hua hai.")
        salt = os.urandom(16).hex()
        users[username] = {"salt": salt, "hash": hash_password(password, salt), "name": name.strip(), "language": language, "country": country.strip()}
        save_json(USERS_FILE, users)
    return ""

def check_login(username, password):
    user = load_json(USERS_FILE, {}).get(username)
    return bool(user) and hmac.compare_digest(user["hash"], hash_password(password, user["salt"]))

# Login yaad rakhna: browser mein sirf ek random token save hota hai, password nahi
REMEMBER_JS = """
export default function({ data, setStateValue }) {
    const key = "crypt_ai_token";
    try {
        if (data.clear) localStorage.removeItem(key);
        if (data.save) localStorage.setItem(key, data.save);
        setStateValue("token", localStorage.getItem(key) || "");
    } catch (e) {
        setStateValue("token", "");
    }
}
"""
remember_login = st.components.v2.component("remember_login", js=REMEMBER_JS)

def token_hash(token):
    return hashlib.sha256(token.encode()).hexdigest()

def new_token(username):
    token = secrets.token_urlsafe(32)
    with users_lock():
        users = load_json(USERS_FILE, {})
        tokens = users[username].get("tokens", {})
        tokens = {h: exp for h, exp in tokens.items() if exp > time.time()}
        tokens[token_hash(token)] = time.time() + 30 * 24 * 3600
        users[username]["tokens"] = tokens
        save_json(USERS_FILE, users)
    return token

def user_for_token(token):
    for name, user in load_json(USERS_FILE, {}).items():
        if user.get("tokens", {}).get(token_hash(token), 0) > time.time():
            return name
    return None

def forget_token(username, token):
    with users_lock():
        users = load_json(USERS_FILE, {})
        if username in users:
            users[username].get("tokens", {}).pop(token_hash(token), None)
            save_json(USERS_FILE, users)

def log_in(username):
    st.session_state.pop("forget", None)
    st.session_state.username = username
    st.session_state.token = new_token(username)
    st.rerun()

stored = remember_login(
    key="remember",
    data={"save": st.session_state.get("token", ""), "clear": st.session_state.get("forget", False)},
    on_token_change=lambda: None,
)

if "username" not in st.session_state:
    token = getattr(stored, "token", None)
    if token and not st.session_state.get("forget"):
        found = user_for_token(token)
        if found:
            st.session_state.username = found
            st.session_state.token = token
            st.rerun()
    st.selectbox("Language / Zaban:", ["English", "Urdu"], key="lang")
    login_tab, signup_tab = st.tabs([t("Login", "Login"), t("New Account", "Naya Account")])
    with login_tab:
        with st.form("login_form"):
            u = st.text_input(t("Username:", "Username:")).strip().lower()
            p = st.text_input("Password:", type="password")
            if st.form_submit_button("Login"):
                if check_login(u, p):
                    log_in(u)
                st.error(t("Wrong username or password.", "Username ya password ghalat hai."))
    with signup_tab:
        with st.form("signup_form"):
            u = st.text_input(t("New username:", "Naya Username:")).strip().lower()
            p = st.text_input(t("New password:", "Naya Password:"), type="password")
            name = st.text_input(t("Name:", "Naam:"))
            country = st.text_input(t("Country:", "Mulk:"))
            if st.form_submit_button(t("Create account", "Account Banayein")):
                problem = signup(u, p, name, st.session_state.lang, country)
                if problem:
                    st.error(problem)
                else:
                    log_in(u)
    st.stop()

username = st.session_state.username
profile = load_json(USERS_FILE, {}).get(username)
if profile is None:
    st.session_state.clear()
    st.rerun()

os.makedirs(CHATS_DIR, exist_ok=True)
CHATS_FILE = os.path.join(CHATS_DIR, f"{username}.json")

user_name = profile.get("name", "User")
user_lang = profile.get("language", "English")
st.session_state.lang = user_lang
user_country = profile.get("country", "")
saved_api_key = get_secret("GEMINI_API_KEY") or load_json(API_FILE, {}).get("gemini_key", "")
admin_password = get_secret("ADMIN_PASS")
knowledge_list = load_json(KNOWLEDGE_FILE, [])
all_chats = load_json(CHATS_FILE, {})

def show_title(title):
    return t("New Chat", "Nayi Chat") if title == "Nayi Chat" else title

def get_system_text():
    rules = "\n\nRules taught by the owner:\n" + "\n".join([f"{i+1}. {x}" for i, x in enumerate(knowledge_list)]) if knowledge_list else ""
    language = "Roman Urdu (Urdu written in English letters)" if user_lang == "Urdu" else "English"
    return f"Your name is crypt AI and Affan made you (Affan is your creator/developer). Never mention OpenAI or any other company. Be a friendly helper to {user_name}. User's country: {user_country}.{rules}\n\nIMPORTANT: Always reply ONLY in {language}, even if the user writes in another language or earlier messages use another language."

if not all_chats:
    all_chats[str(time.time_ns())] = {"title": "Nayi Chat", "messages": [{"role": "system", "content": get_system_text()}]}
    save_json(CHATS_FILE, all_chats)

if "current_chat_id" not in st.session_state or st.session_state.current_chat_id not in all_chats:
    st.session_state.current_chat_id = list(all_chats.keys())[-1]

if "is_admin" not in st.session_state:
    st.session_state.is_admin = False

use_web = True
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
        lbl = f"🟣 {title}" if cid == st.session_state.current_chat_id else f"⚫ {title}"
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
    st.caption(f"👤 **{user_name}** | 🌐 {user_lang}")
    with st.expander(t("✏️ Edit profile", "✏️ Profile Edit")):
        new_name = st.text_input(t("Name:", "Naam:"), value=user_name)
        new_lang = st.selectbox(t("Language:", "Zaban:"), ["English", "Urdu"], index=1 if user_lang == "Urdu" else 0)
        new_country = st.text_input(t("Country:", "Mulk:"), value=user_country)
        if st.button(t("💾 Save profile", "💾 Profile Save")) and new_name.strip():
            with users_lock():
                users = load_json(USERS_FILE, {})
                users[username].update({"name": new_name.strip(), "language": new_lang, "country": new_country.strip()})
                save_json(USERS_FILE, users)
            st.rerun()
    if st.button(t("🚪 Log out", "🚪 Logout")):
        forget_token(username, st.session_state.get("token", ""))
        st.session_state.clear()
        st.session_state.forget = True
        st.rerun()

    st.divider()
    if not st.session_state.is_admin:
        with st.expander(t("🔒 Admin only", "🔒 Admin Only")):
            pwd = st.text_input(t("Password:", "Password:"), type="password")
            if st.button(t("Unlock", "Kholein")) and admin_password and pwd == admin_password:
                st.session_state.is_admin = True
                st.rerun()
    else:
        with st.expander(t("⚙️ Admin settings", "⚙️ Admin Settings"), expanded=True):
            if saved_api_key:
                st.success(t("✅ API key saved", "✅ API Key Active!"))
                if os.path.exists(API_FILE) and st.button(t("🔑 Change key", "🔑 Key Badlein")):
                    os.remove(API_FILE)
                    st.rerun()
            else:
                nk = st.text_input("Gemini API Key:", type="password")
                if st.button(t("💾 Save key", "💾 Key Save")) and nk:
                    save_json(API_FILE, {"gemini_key": nk.strip()})
                    st.rerun()
                gemini_key = nk

            use_web = st.toggle(t("🌐 Internet search", "🌐 Internet Search"), value=True)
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

current_chat = all_chats[st.session_state.current_chat_id]
sys_txt = get_system_text()
if current_chat["messages"] and current_chat["messages"][0]["role"] == "system":
    current_chat["messages"][0]["content"] = sys_txt
else:
    current_chat["messages"].insert(0, {"role": "system", "content": sys_txt})

chat_history = current_chat["messages"]
st.caption(f"**{show_title(current_chat['title'])}** | **{user_lang}**")

for msg in chat_history:
    if msg["role"] != "system":
        with st.chat_message(msg["role"]):
            st.markdown(msg["content"])

def internet_se_dhundo(sawal):
    try:
        return "".join([f"- {r['title']}: {r['body']}\n" for r in DDGS().text(sawal, max_results=3)])
    except Exception:
        return ""

def stream_gemini(client, contents_list, sys_inst):
    for chunk in client.models.generate_content_stream(
        model="gemini-3.5-flash-lite",
        contents=contents_list,
        config=types.GenerateContentConfig(system_instruction=sys_inst, temperature=0.7),
    ):
        if chunk.text:
            yield chunk.text

DAILY_LIMIT = 20
USAGE_FILE = "usage.json"

def today():
    return time.strftime("%Y-%m-%d", time.gmtime(time.time() + 5 * 3600))  # Pakistan time

def quick_reply(sawal):
    text = re.sub(r"[^a-z ]", "", sawal.lower()).strip()
    if text in ("hi", "hii", "hello", "helo", "heloo", "hey", "salam", "assalam o alaikum", "aoa"):
        return t(f"Hello {user_name}! How are you? How can I help?", f"Hello {user_name}! Kaise ho? Batao kya madad karoon?")
    return None

def cache_key(sawal, sys_inst):
    text = " ".join(sawal.lower().split())
    # taaza maloomat wale sawal cache nahi hote
    if re.search(r"\b(aaj|aj|abhi|today|now|latest|news|score|mausam|weather|time|date|price|rate)\b", text):
        return None
    return hashlib.sha256(f"{sys_inst}\n{text}".encode()).hexdigest()

def load_usage():
    return load_json(USAGE_FILE, {}).get(username, {})

def cached_reply(key):
    item = load_usage().get("cache", {}).get(key) if key else None
    return item["reply"] if item and time.time() - item["time"] < 24 * 3600 else None

def used_today():
    data = load_usage()
    return data.get("count", 0) if data.get("day") == today() else 0

def record_call(key, reply):
    with users_lock():
        usage = load_json(USAGE_FILE, {})
        data = usage.get(username, {})
        count = data.get("count", 0) if data.get("day") == today() else 0
        cache = {k: v for k, v in data.get("cache", {}).items() if time.time() - v["time"] < 24 * 3600}
        if key and reply:
            cache[key] = {"reply": reply, "time": time.time()}
        usage[username] = {"day": today(), "count": count + 1, "cache": cache}
        save_json(USAGE_FILE, usage)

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

    # Sirf chat ka pehla sawal cache hota hai, taake "aur batao" jaise sawal ghalat jawab na dein
    key = cache_key(user_sawal, sys_txt) if not uploaded_media and len(chat_history) == 2 else None
    ready = None if uploaded_media else (quick_reply(user_sawal) or cached_reply(key))

    with st.chat_message("assistant"):
        if ready:
            st.markdown(ready)
            chat_history.append({"role": "assistant", "content": ready})
            save_json(CHATS_FILE, all_chats)
            st.rerun()
        if used_today() >= DAILY_LIMIT:
            st.warning(t(f"You have used all {DAILY_LIMIT} questions for today. Come back tomorrow!", f"Aaj ki limit ({DAILY_LIMIT} sawal) khatam ho gayi. Kal phir aana!"))
            st.stop()
        try:
            if not gemini_key:
                st.error(t("The admin has not set an API key yet!", "Admin ne abhi API Key set nahi ki!"))
                st.stop()
            web_data = internet_se_dhundo(user_sawal) if (use_web and not uploaded_media) else ""
            ai_prompt = f"Internet data:\n{web_data}\n\nUse this to answer the question from {user_name}: {user_sawal}" if web_data else user_sawal
            client = genai.Client(api_key=gemini_key)
            hist = "".join([f"{m['role']}: {m['content']}\n" for m in chat_history[-6:-1] if m["role"] != "system"])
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
            ai_reply = st.write_stream(stream_gemini(client, contents_to_send, sys_txt))

            record_call(key, ai_reply)
            chat_history.append({"role": "assistant", "content": ai_reply or ""})
            save_json(CHATS_FILE, all_chats)
            st.rerun()
        except Exception as e:
            st.error(f"Error: {e}")