import uuid

import requests
import streamlit as st

from app.config import get_settings

settings = get_settings()

st.set_page_config(page_title="YojanaBot", page_icon="🌾", layout="wide")

st.markdown(
    """
    <style>
    @import url('https://fonts.googleapis.com/css2?family=Manrope:wght@400;600;800&family=Space+Grotesk:wght@500;700&display=swap');

    .stApp {
        background: radial-gradient(1200px 600px at 0% 0%, #f8ffe5, transparent),
                    radial-gradient(900px 500px at 100% 0%, #e0f2fe, transparent),
                    linear-gradient(145deg, #f7f9fb 0%, #eef6ff 100%);
        font-family: 'Manrope', sans-serif;
    }

    .hero {
        padding: 1rem 1.2rem;
        border-radius: 16px;
        background: rgba(255,255,255,0.85);
        border: 1px solid #dbeafe;
    }

    .hero-title {
        font-family: 'Space Grotesk', sans-serif;
        font-size: 2rem;
        font-weight: 700;
        color: #0f172a;
    }

    .hero-sub {
        color: #334155;
        margin-top: 0.35rem;
    }
    </style>
    """,
    unsafe_allow_html=True,
)

if "session_id" not in st.session_state:
    st.session_state.session_id = f"demo-{uuid.uuid4().hex[:10]}"

if "messages" not in st.session_state:
    st.session_state.messages = []

if "profile" not in st.session_state:
    st.session_state.profile = {}

if "matches" not in st.session_state:
    st.session_state.matches = []

st.markdown(
    """
    <div class='hero'>
        <div class='hero-title'>YojanaBot</div>
        <div class='hero-sub'>Multilingual welfare scheme guide for rural citizens</div>
    </div>
    """,
    unsafe_allow_html=True,
)

left, right = st.columns([2, 1], gap="large")

with left:
    st.subheader("Conversation")
    for msg in st.session_state.messages:
        with st.chat_message(msg["role"]):
            st.write(msg["content"])

    user_text = st.chat_input("Describe your situation in Hindi, Kannada, Tamil, or English")
    if user_text:
        st.session_state.messages.append({"role": "user", "content": user_text})

        payload = {
            "session_id": st.session_state.session_id,
            "user_message": user_text,
            "channel": "streamlit",
        }
        response = requests.post(
            f"{settings.backend_base_url}/chat",
            json=payload,
            timeout=60,
        )
        response.raise_for_status()
        data = response.json()

        bot_text = data["bot_message"]
        st.session_state.messages.append({"role": "assistant", "content": bot_text})
        st.session_state.profile = data["profile"]
        st.session_state.matches = data["matches"]
        st.rerun()

with right:
    st.subheader("Extracted Profile")
    if st.session_state.profile:
        st.json(st.session_state.profile)
    else:
        st.info("Profile will appear as conversation progresses.")

    st.subheader("Matched Schemes")
    if st.session_state.matches:
        for item in st.session_state.matches:
            with st.container(border=True):
                st.markdown(f"**{item['scheme_name']}**")
                st.write(item["benefit_summary"])
                st.caption(f"Score: {item['score']}")
                st.write("Checklist:")
                for doc in item["checklist"]:
                    st.write(f"- {doc}")
    else:
        st.info("Matching results will appear once profile is complete.")
