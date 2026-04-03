import re
from typing import Any

from app.db import db
from app.llm import llm_client
from app.rag import rag_engine


REQUIRED_FIELDS = ["occupation", "income", "bpl_status", "gender", "age", "state"]
NUMBER_WORDS = {
    "zero": 0,
    "one": 1,
    "two": 2,
    "three": 3,
    "four": 4,
    "five": 5,
    "six": 6,
    "seven": 7,
    "eight": 8,
    "nine": 9,
    "ten": 10,
    "eleven": 11,
    "twelve": 12,
    "thirteen": 13,
    "fourteen": 14,
    "fifteen": 15,
    "sixteen": 16,
    "seventeen": 17,
    "eighteen": 18,
    "nineteen": 19,
    "twenty": 20,
    "thirty": 30,
    "forty": 40,
    "fifty": 50,
    "sixty": 60,
    "seventy": 70,
    "eighty": 80,
    "ninety": 90,
}


def _extract_numeric(text: str) -> int | None:
    match = re.search(r"\b(\d{2,7})\b", text.replace(",", ""))
    if not match:
        return None
    return int(match.group(1))


def _parse_word_number(text: str) -> int | None:
    tokens = re.findall(r"[a-zA-Z]+", text.lower())
    if not tokens:
        return None

    total = 0
    current = 0
    used = False

    for token in tokens:
        if token in NUMBER_WORDS:
            current += NUMBER_WORDS[token]
            used = True
            continue
        if token == "hundred" and current > 0:
            current *= 100
            used = True
            continue
        if token == "thousand" and current > 0:
            total += current * 1000
            current = 0
            used = True
            continue
        if token in {"lakh", "lac"} and current > 0:
            total += current * 100000
            current = 0
            used = True
            continue

    value = total + current
    return value if used and value > 0 else None


def _extract_amount(text: str) -> int | None:
    num = _extract_numeric(text)
    if num is not None:
        return num
    return _parse_word_number(text)


def _normalize_yes_no(text: str) -> str | None:
    lower = text.lower()
    yes_words = ["yes", "haan", "ha", "ide", "ulli", "ullathu"]
    no_words = ["no", "nahi", "illa", "illai"]
    if any(w in lower for w in yes_words):
        return "yes"
    if any(w in lower for w in no_words):
        return "no"
    return None


def extract_profile_from_message(
    message: str,
    current: dict[str, Any],
    pending_field: str = "",
) -> dict[str, Any]:
    profile = dict(current)
    lower = message.lower()

    amount = _extract_amount(lower)

    # First, map the answer to the currently expected field.
    if pending_field == "occupation":
        profile["occupation"] = message.strip()
    elif pending_field == "income" and amount is not None:
        profile["income"] = amount
    elif pending_field == "bpl_status":
        yn = _normalize_yes_no(lower)
        if yn:
            profile["bpl_status"] = yn
    elif pending_field == "gender":
        if any(w in lower for w in ["female", "woman", "mahila"]):
            profile["gender"] = "female"
        elif any(w in lower for w in ["male", "man", "purush"]):
            profile["gender"] = "male"
        elif "transgender" in lower:
            profile["gender"] = "transgender"
    elif pending_field == "age" and amount is not None and 10 <= amount <= 120:
        profile["age"] = amount
    elif pending_field == "state":
        profile["state"] = message.strip()

    if amount and ("income" in lower or "aay" in lower or "varuman" in lower or "rupee" in lower):
        profile["income"] = amount

    if amount and ("age" in lower or "umar" in lower or "vay" in lower) and 10 <= amount <= 120:
        profile["age"] = amount

    yn = _normalize_yes_no(lower)
    if yn and ("bpl" in lower or "ration" in lower):
        profile["bpl_status"] = yn

    if any(w in lower for w in ["farmer", "labour", "labor", "student", "widow", "worker"]):
        profile["occupation"] = message.strip()

    if any(w in lower for w in ["female", "woman", "male", "transgender", "mahila", "purush"]):
        if any(w in lower for w in ["female", "woman", "mahila"]):
            profile["gender"] = "female"
        elif "male" in lower or "purush" in lower:
            profile["gender"] = "male"
        elif "transgender" in lower:
            profile["gender"] = "transgender"

    if any(w in lower for w in ["karnataka", "tamil nadu", "bengaluru", "mysuru", "india"]):
        profile["state"] = message.strip()

    return profile


def missing_fields(profile: dict[str, Any]) -> list[str]:
    return [field for field in REQUIRED_FIELDS if not profile.get(field)]


def build_query(profile: dict[str, Any]) -> str:
    selected_type = profile.get("selected_type", "")
    return (
        f"Government schemes for {profile.get('occupation', 'citizen')} with "
        f"income {profile.get('income', 'unknown')}, age {profile.get('age', 'unknown')}, "
        f"bpl {profile.get('bpl_status', 'unknown')}, state {profile.get('state', 'India')}, "
        f"type {selected_type or 'general'}"
    )


def process_user_message(
    session_id: str,
    channel: str,
    user_message: str,
    selected_type: str | None = None,
) -> dict[str, Any]:
    session = db.get_or_create_session(session_id=session_id, channel=channel)
    language = llm_client.detect_language(user_message)
    db.update_session_language(session_id, language)

    db.add_message(session_id, "user", user_message)

    profile = db.get_profile(session_id)
    if selected_type:
        profile["selected_type"] = selected_type
    profile = extract_profile_from_message(
        user_message,
        profile,
        pending_field=session.get("pending_field", ""),
    )
    db.upsert_profile(session_id, profile, confidence=0.7)

    missing = missing_fields(profile)

    if missing:
        stage = "intake"
        db.update_session_stage(session_id, stage)
        next_field = missing[0]
        db.update_pending_field(session_id, next_field)
        base_question = llm_client.ask_next_question([next_field], language)
        if profile.get("selected_type"):
            bot_message = (
                f"You selected {str(profile.get('selected_type')).replace('_', ' ')} schemes. "
                f"{base_question}"
            )
        else:
            bot_message = base_question
        matches: list[dict[str, Any]] = []
    else:
        stage = "matching"
        db.update_session_stage(session_id, stage)
        db.update_pending_field(session_id, "")
        query = build_query(profile)
        matches = rag_engine.retrieve_matches(
            query=query,
            profile=profile,
            top_k=6,
            selected_type=str(profile.get("selected_type", "")),
        )
        db.replace_matches(session_id, matches)

        bot_message = llm_client.generate_rag_reply(
            language=language,
            profile=profile,
            matches=matches,
            selected_type=str(profile.get("selected_type", "")),
        )

    db.add_message(session_id, "assistant", bot_message)

    return {
        "session_id": session_id,
        "stage": stage,
        "language": language,
        "bot_message": bot_message,
        "profile": profile,
        "matches": matches,
    }


def get_session_state(session_id: str) -> dict[str, Any]:
    session = db.get_or_create_session(session_id, "streamlit")
    return {
        "session": session,
        "profile": db.get_profile(session_id),
        "conversation": db.get_conversation(session_id),
        "matches": db.get_matches(session_id),
    }
