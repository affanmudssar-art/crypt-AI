import json
import os
import time
import streamlit as st
from ddgs import DDGS
from google import genai
from google.genai import types
from PIL import Image

PROFILE_FILE, ALL_CHATS_FILE, API_FILE, KNOWLEDGE_FILE = (
    "user_profile.json",
    "all_chats.json",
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

def load_json(path, default):
    if not os.path.exists(path):
        return default
    with open(path, "r", encoding="utf-8") as f:
        return json.load(f)

def save_json(path, data):
    with open(path, "w", encoding="utf-8") as f:
        json.dump(data, f, indent=4)

if not os.path.exists(PROFILE_FILE):
    with st.form("profile_form"):
        name = st.text_input("Name:")
        language = st.selectbox("Language:", ["English", "Urdu"])
        country = st.text_input("Country:")
        if st.form_submit_button("Start Chat") and name:
            save_json(PROFILE_FILE, {"name": name, "language": language, "country": country})
            st.rerun()
    st.stop()

profile = load_json(PROFILE_FILE, {})
user_name = profile.get("name", "User")
user_lang = profile.get("language", "English")
user_country = profile.get("country", "")
saved_api_key = st.secrets.get("GEMINI_API_KEY", "") or load_json(API_FILE, {}).get("gemini_key", "")
admin_password = st.secrets.get("ADMIN_PASS", "affan123")
knowledge_list = load_json(KNOWLEDGE_FILE, [])
all_chats = load_json(ALL_CHATS_FILE, {})

def get_system_text():
    rules = "\n\nOwner ne yeh rules sikhaye hain:\n" + "\n".join([f"{i+1}. {x}" for i, x in enumerate(knowledge_list)]) if knowledge_list else ""
    return f"Tumhara naam crypt AI hai aur tumhein Affan ne banaya hai (Affan tumhara creator/developer hai). Kabhi bhi OpenAI ya kisi aur ka naam mat lena. Tum {user_name} ke pakke dost ho. User ka country: {user_country}. Hamesha {user_lang} language mein dostana jawab do.{rules}"

if not all_chats:
    all_chats[str(int(time.time()))] = {"title": "Nayi Chat", "messages": [{"role": "system", "content": get_system_text()}]}
    save_json(ALL_CHATS_FILE, all_chats)

if "current_chat_id" not in st.session_state or st.session_state.current_chat_id not in all_chats:
    st.session_state.current_chat_id = list(all_chats.keys())[-1]

if "is_admin" not in st.session_state:
    st.session_state.is_admin = False

use_web = True
gemini_key = saved_api_key

with st.sidebar:
    if st.button("➕ New Chat"):
        nid = str(int(time.time()))
        all_chats[nid] = {"title": "Nayi Chat", "messages": [{"role": "system", "content": get_system_text()}]}
        save_json(ALL_CHATS_FILE, all_chats)
        st.session_state.current_chat_id = nid
        st.rerun()

    st.subheader("💬 Chats")
    for cid in reversed(list(all_chats.keys())):
        lbl = f"🟣 {all_chats[cid]['title']}" if cid == st.session_state.current_chat_id else f"⚫ {all_chats[cid]['title']}"
        if st.button(lbl, key=f"c_{cid}"):
            st.session_state.current_chat_id = cid
            st.rerun()

    if st.button("🗑️ Chat Delete Karein"):
        del all_chats[st.session_state.current_chat_id]
        if not all_chats:
            all_chats[str(int(time.time()))] = {"title": "Nayi Chat", "messages": [{"role": "system", "content": get_system_text()}]}
        save_json(ALL_CHATS_FILE, all_chats)
        st.session_state.current_chat_id = list(all_chats.keys())[-1]
        st.rerun()

    st.divider()
    st.caption(f"👤 **{user_name}** | 🌐 {user_lang}")
    if st.button("✏️ Profile Edit"):
        os.remove(PROFILE_FILE)
        st.rerun()

    st.divider()
    if not st.session_state.is_admin:
        with st.expander("🔒 Admin Only"):
            pwd = st.text_input("Password:", type="password")
            if st.button("Unlock") and pwd == admin_password:
                st.session_state.is_admin = True
                st.rerun()
    else:
        with st.expander("⚙️ Admin Settings", expanded=True):
            if saved_api_key:
                st.success("✅ API Key Active!")
                if os.path.exists(API_FILE) and st.button("🔑 Key Badlein"):
                    os.remove(API_FILE)
                    st.rerun()
            else:
                nk = st.text_input("Gemini API Key:", type="password")
                if st.button("💾 Key Save") and nk:
                    save_json(API_FILE, {"gemini_key": nk.strip()})
                    st.rerun()
                gemini_key = nk

            use_web = st.toggle("🌐 Internet Search", value=True)
            st.divider()
            new_lesson = st.text_area("AI ko naya rule sikhayein:", placeholder="Naya rule likhein...")
            if st.button("💾 Seekha Dein") and new_lesson.strip():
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
            if st.button("🔒 Lock Admin"):
                st.session_state.is_admin = False
                st.rerun()

current_chat = all_chats[st.session_state.current_chat_id]
sys_txt = get_system_text()
if current_chat["messages"] and current_chat["messages"][0]["role"] == "system":
    current_chat["messages"][0]["content"] = sys_txt
else:
    current_chat["messages"].insert(0, {"role": "system", "content": sys_txt})

chat_history = current_chat["messages"]
st.caption(f"**{current_chat['title']}** | **{user_lang}**")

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

user_input = st.chat_input(
    f"crypt AI se poochein, {user_name}...",
    accept_file=True,
    file_type=["png", "jpg", "jpeg", "webp", "mp4", "mov"],
)

if user_input:
    user_sawal = user_input.text or "Is file ke baare mein batao"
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

    web_data = internet_se_dhundo(user_sawal) if (use_web and not uploaded_media) else ""
    ai_prompt = f"Internet data:\n{web_data}\n\nIs ki madad se {user_name} ke sawal ka jawab do: {user_sawal}" if web_data else user_sawal
    chat_history.append({"role": "user", "content": f"📎 [{uploaded_media.name}] {user_sawal}" if uploaded_media else user_sawal})

    with st.chat_message("assistant"):
        try:
            if not gemini_key:
                st.error("Admin ne abhi API Key set nahi ki!")
                st.stop()
            client = genai.Client(api_key=gemini_key)
            hist = "".join([f"{m['role']}: {m['content']}\n" for m in chat_history[-6:-1] if m["role"] != "system"])
            full_text = f"Pichli baat:\n{hist}\nNaya sawal: {ai_prompt}"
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

            chat_history.append({"role": "assistant", "content": ai_reply or ""})
            save_json(ALL_CHATS_FILE, all_chats)
            st.rerun()
        except Exception as e:
            st.error(f"Error: {e}")
