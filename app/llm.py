import json
import re
from typing import Any

from google import genai
from google.genai import types

from app.config import get_settings


class LLMClient:
    def __init__(self) -> None:
        self.settings = get_settings()
        self.enabled = bool(self.settings.gemini_api_key.strip())
        self.model_name = self.settings.gemini_model
        self.client: genai.Client | None = None
        if self.enabled:
            self.client = genai.Client(api_key=self.settings.gemini_api_key)

    def _generate(self, prompt: str, system: str = "") -> str:
        if not self.enabled or self.client is None:
            return ""

        config = None
        if system:
            config = types.GenerateContentConfig(system_instruction=system)

        candidate_models = [
            self.model_name,
            "gemini-2.0-flash",
            "gemini-2.0-flash-lite",
        ]

        seen: set[str] = set()
        for model in candidate_models:
            if not model or model in seen:
                continue
            seen.add(model)
            try:
                response = self.client.models.generate_content(
                    model=model,
                    contents=prompt,
                    config=config,
                )
                text = (response.text or "").strip()
                if text:
                    return text
            except Exception:
                # If one model is unavailable, try fallback models and then degrade gracefully.
                continue

        return ""

    def detect_language(self, text: str) -> str:
        # Lightweight script-based detection for supported languages.
        if re.search(r"[\u0c80-\u0cff]", text):
            return "kn"
        if re.search(r"[\u0b80-\u0bff]", text):
            return "ta"
        if re.search(r"[\u0900-\u097f]", text):
            return "hi"
        return "en"

    def ask_next_question(self, missing_fields: list[str], language: str) -> str:
        field_map = {
            "occupation": {
                "en": "What is your current occupation?",
                "hi": "Aapka vartaman rojgar ya pesha kya hai?",
                "kn": "Nimma vartamana udyoga enu?",
                "ta": "Ungal tharpothaiya thozhil enna?",
            },
            "income": {
                "en": "What is your approximate annual household income in rupees?",
                "hi": "Aapke ghar ki lagbhag varshik aay kitni hai?",
                "kn": "Nimma mane ya varshika aadaaya eshtu?",
                "ta": "Ungal kudumbathin aandu varumanam evvalavu?",
            },
            "bpl_status": {
                "en": "Do you have a BPL card?",
                "hi": "Kya aapke paas BPL card hai?",
                "kn": "Nimma hatthira BPL card ideya?",
                "ta": "Ungalidam BPL card ullatha?",
            },
            "gender": {
                "en": "Please tell me your gender.",
                "hi": "Kripya apna ling batayen.",
                "kn": "Dayavittu nimma lingavannu heli.",
                "ta": "Dayavittu ungal palinathai sollungal.",
            },
            "age": {
                "en": "What is your age?",
                "hi": "Aapki umar kya hai?",
                "kn": "Nimma vayassu eshtu?",
                "ta": "Ungal vayathu enna?",
            },
            "state": {
                "en": "Which state and district do you live in?",
                "hi": "Aap kis rajya aur jile mein rehte hain?",
                "kn": "Nivu yava rajya mattu jilleyalli iddira?",
                "ta": "Neengal endha maanilam matrum maavattathil vaazhgireergal?",
            },
        }
        next_field = missing_fields[0]
        return field_map.get(next_field, field_map["occupation"]).get(language, field_map[next_field]["en"])

    def generate_rag_reply(
        self,
        language: str,
        profile: dict[str, Any],
        matches: list[dict[str, Any]],
        selected_type: str = "",
    ) -> str:
        if not matches:
            return (
                "I could not find confident matches yet. Please share more details about "
                "your occupation, income certificate status, and district."
            )

        fallback_lines = ["I found schemes you may be eligible for:"]
        for idx, item in enumerate(matches[:3], start=1):
            fallback_lines.append(f"{idx}. {item['scheme_name']}: {item['eligibility_reason']}")
        fallback_lines.append("Reply 'checklist' to get document list details.")
        fallback = "\n".join(fallback_lines)

        if not self.enabled:
            return fallback

        scheme_rows = []
        for idx, item in enumerate(matches[:3], start=1):
            scheme_rows.append(
                f"{idx}. name={item.get('scheme_name','')} | category={item.get('category','')} | "
                f"reason={item.get('eligibility_reason','')} | summary={item.get('benefit_summary','')}"
            )

        prompt = (
            "You are YojanaBot. Use only the provided schemes. Do not invent schemes or benefits. "
            f"Respond in language code '{language}'. Keep response concise and practical. "
            "Format: short intro, numbered top 3 schemes with one-line reason, then a one-line next step.\n\n"
            f"Selected type: {selected_type or 'not specified'}\n"
            f"User profile: {json.dumps(profile, ensure_ascii=True)}\n"
            "Retrieved schemes:\n"
            + "\n".join(scheme_rows)
        )

        generated = self._generate(
            prompt=prompt,
            system="Ground your answer in supplied RAG schemes only.",
        )
        return generated or fallback

    def generate_json(self, prompt: str, fallback: dict[str, Any]) -> dict[str, Any]:
        if not self.enabled:
            return fallback
        raw = self._generate(
            prompt=prompt,
            system="Return only JSON. Do not include markdown formatting.",
        )
        try:
            return json.loads(raw)
        except json.JSONDecodeError:
            return fallback


llm_client = LLMClient()
