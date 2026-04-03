from dataclasses import dataclass
from pathlib import Path
from typing import Any

import chromadb
from chromadb.utils import embedding_functions

from app.config import get_settings


@dataclass
class SchemeDocument:
    doc_id: str
    name: str
    content: str
    metadata: dict[str, Any]


class RAGEngine:
    def __init__(self) -> None:
        settings = get_settings()
        self.schemes_path = Path(settings.schemes_path)
        self.chroma_path = settings.chroma_path
        self.client = None
        self.embedding_fn = None
        self.collection = None
        self._ingested = False

    def _ensure_collection(self) -> None:
        if self.collection is not None:
            return
        self.client = chromadb.PersistentClient(path=self.chroma_path)
        self.embedding_fn = embedding_functions.SentenceTransformerEmbeddingFunction(
            model_name="all-MiniLM-L6-v2"
        )
        self.collection = self.client.get_or_create_collection(
            name="schemes",
            embedding_function=self.embedding_fn,
        )

    @staticmethod
    def _parse_frontmatter(text: str) -> tuple[dict[str, str], str]:
        if not text.startswith("---"):
            return {}, text
        lines = text.splitlines()
        if len(lines) < 3:
            return {}, text
        try:
            end_idx = lines[1:].index("---") + 1
        except ValueError:
            return {}, text

        meta_lines = lines[1:end_idx]
        body = "\n".join(lines[end_idx + 1 :]).strip()
        meta: dict[str, str] = {}
        for line in meta_lines:
            if ":" not in line:
                continue
            key, value = line.split(":", 1)
            meta[key.strip()] = value.strip().strip('"')
        return meta, body

    def load_documents(self) -> list[SchemeDocument]:
        docs: list[SchemeDocument] = []
        for path in sorted(self.schemes_path.glob("*.md")):
            raw = path.read_text(encoding="utf-8")
            meta, body = self._parse_frontmatter(raw)
            docs.append(
                SchemeDocument(
                    doc_id=path.stem,
                    name=meta.get("name", path.stem.replace("_", " ").title()),
                    content=body,
                    metadata=meta,
                )
            )
        return docs

    def ingest(self) -> int:
        self._ensure_collection()
        docs = self.load_documents()
        if not docs:
            self._ingested = True
            return 0

        ids = [d.doc_id for d in docs]
        existing = set(self.collection.get(ids=ids).get("ids", []))

        for doc in docs:
            if doc.doc_id in existing:
                continue
            meta = {k: str(v) for k, v in doc.metadata.items()}
            meta["scheme_name"] = doc.name
            self.collection.add(
                ids=[doc.doc_id],
                documents=[doc.content],
                metadatas=[meta],
            )
        self._ingested = True
        return len(docs)

    def _eligibility_score(self, meta: dict[str, Any], profile: dict[str, Any]) -> float:
        score = 0.0
        income = float(profile.get("income", 0) or 0)
        age = int(profile.get("age", 0) or 0)
        occupation = str(profile.get("occupation", "")).lower()
        gender = str(profile.get("gender", "")).lower()
        bpl = str(profile.get("bpl_status", "")).lower()

        if meta.get("occupation") and meta.get("occupation", "").lower() in occupation:
            score += 0.3
        if meta.get("gender") and meta.get("gender", "").lower() == gender:
            score += 0.3
        if meta.get("bpl_required", "false").lower() == "true" and bpl == "yes":
            score += 0.2
        if meta.get("max_income"):
            try:
                if income <= float(meta["max_income"]):
                    score += 0.2
            except ValueError:
                pass
        if meta.get("min_age"):
            try:
                if age >= int(meta["min_age"]):
                    score += 0.1
            except ValueError:
                pass

        return min(score, 1.0)

    @staticmethod
    def _normalize_category(value: str) -> str:
        return str(value or "").strip().lower().replace("-", "_").replace(" ", "_")

    def _category_matches(self, selected_type: str, meta_category: str) -> bool:
        selected = self._normalize_category(selected_type)
        category = self._normalize_category(meta_category)
        if not selected:
            return True

        aliases = {
            "agriculture": {"agriculture", "agriculture_rural_environment"},
            "benefits_social": {"benefits_social", "benefits_social_development", "social_security"},
            "business_self_employed": {"business_self_employed"},
            "health_wellness": {"health_wellness", "health"},
            "education_learning": {"education_learning"},
            "jobs_skills": {"jobs", "jobs_skills"},
        }

        if selected in aliases:
            return category in aliases[selected]
        return selected == category

    def retrieve_matches(
        self,
        query: str,
        profile: dict[str, Any],
        top_k: int = 5,
        selected_type: str = "",
    ) -> list[dict]:
        self._ensure_collection()
        if not self._ingested:
            self.ingest()
        search_k = max(top_k * 3, 10)
        results = self.collection.query(query_texts=[query], n_results=search_k)
        docs = results.get("documents", [[]])[0]
        metas = results.get("metadatas", [[]])[0]

        ranked: list[dict] = []
        for doc, meta in zip(docs, metas):
            if selected_type and not self._category_matches(selected_type, str(meta.get("category", ""))):
                continue
            score = self._eligibility_score(meta, profile)
            checklist = [
                "Aadhaar card",
                "Address proof",
                "Income certificate",
                "Bank passbook",
            ]
            if str(profile.get("bpl_status", "")).lower() == "yes":
                checklist.append("BPL card")

            ranked.append(
                {
                    "scheme_name": meta.get("scheme_name", "Unknown Scheme"),
                    "category": meta.get("category", "general"),
                    "eligibility_reason": (
                        "Matched based on profile attributes such as income,"
                        " occupation, age, and social category."
                    ),
                    "benefit_summary": doc[:320].strip() + ("..." if len(doc) > 320 else ""),
                    "checklist": checklist,
                    "score": round(score, 3),
                    "confidence_tier": "top_likely" if score >= 0.25 else "other_possible",
                }
            )

        ranked.sort(key=lambda m: m["score"], reverse=True)
        if not ranked:
            return []

        strong = [item for item in ranked if item["score"] >= 0.15]
        min_results = min(3, len(ranked))

        # If strict scoring leaves very few items, backfill from top semantic results.
        if len(strong) < min_results:
            strong = ranked[:min_results]
            for item in strong:
                if item["score"] < 0.15:
                    item["eligibility_reason"] = (
                        "Potential match from scheme similarity. Share more profile details "
                        "for higher-confidence eligibility confirmation."
                    )
                    item["confidence_tier"] = "other_possible"

        return strong[:top_k]


rag_engine = RAGEngine()
