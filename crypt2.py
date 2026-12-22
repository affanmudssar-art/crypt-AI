import streamlit as st

st.set_page_config(page_title="Crypt AI")

# Check karein ke user login hai ya nahi
if not st.user.is_logged_in:
    st.title("Crypt AI mein Khush Amdeed")
    st.write("Aage barhne ke liye Google se login karein:")
    if st.button("Sign in with Google"):
        st.login()
    st.stop()  # Jab tak login na ho, neeche wala AI code nahi chalega

# --- Login hone ke baad ka code ---
st.sidebar.write(f"Logged in as: **{st.user.name}**")
if st.sidebar.button("Logout"):
    st.logout()

# Yahan se neeche apna Crypt AI (Gemini) ka baqi code rakhein...
