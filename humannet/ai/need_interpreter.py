"""Multilingual Need Understanding AI using TF-IDF Cosine Similarity + Slot Extraction + Optional LLM."""

from __future__ import annotations

import json
import math
import re
import urllib.error
import urllib.request
from collections import Counter
from dataclasses import dataclass, field
from typing import Any

from humannet.config import get_settings


# Rich multilingual training corpus (Hindi/Hinglish/English) per need category
INTENT_CORPUS: dict[str, list[str]] = {
    "elderly_care": [
        "meri 70 saal ki dadi ghar par akeeli hain khana aur dawai check",
        "dadi ko khana dena hai aur dawai yaad dilani hai",
        "elderly grandmother grandfather alone at home check meal medication",
        "senior citizen fall risk wellness check caregiver needed at home",
        "dada ji akela hai unko walking wheelchair aur medicine help chahiye",
        "budhe maa baap ki dekhbhal 1 ghante ke liye ghar par",
        "home care hub alert elderly person fell inactivity detected",
    ],
    "medical_support": [
        "mere papa gir gaye hain chot lagi hai turant madad chahiye",
        "chest pain breathing problem heart attack unconscious medical emergency",
        "bleeding fracture burn injury ambulance first aid responder needed",
        "hospital emergency blood bank oxygen cylinder medicine pickup urgent",
        "fever high bp sugar low doctor clinic first aid help",
        "dawai lani hai pharmacy se urgent medical support",
    ],
    "safety_escort": [
        "solo female traveler safe route trusted companion escort night",
        "akeli ladki ko raat mein safe ghar pahunchne ke liye companion chahiye",
        "unsafe street following stalking feeling threatened need safe companion",
        "railway station bus stand se ghar tak trusted female helper saath chahiye",
        "mujhe kal subah hospital tak jaana hai koi trusted person saath de sakta hai",
    ],
    "study_help": [
        "student ko exam se pehle kisi ne padhana hai tuition maths science",
        "kal exam hai calculus physics chemistry coding samajhne ke liye study buddy",
        "homework assignment doubt clearing teacher mentor volunteer",
        "college student needs tutor for exam preparation 1 hour",
    ],
    "form_translation": [
        "government form samajhne mein madad chahiye ration card pension aadhaar",
        "sarkari yojana scholarship bank kyc form bharna aur translate karna hai",
        "language translation hindi english regional document reading help",
        "low literacy elder needs help reading hospital bill or legal notice",
    ],
    "transport": [
        "kal subah hospital tak jaana hai wheelchair accessible ride transport",
        "patient ko clinic le jaane ke liye vehicle driving volunteer chahiye",
        "airport station pickup drop senior citizen mobility support",
    ],
    "repair_trade": [
        "paani pipe leak plumbing electrician power cut short circuit repair",
        "ghar mein bijli kharab hai fan wiring switch ya lock repair chahiye",
        "small business owner ko 2 ghante ke liye skilled volunteer carpenter technician",
    ],
    "disaster_relief": [
        "flood earthquake fire disaster relief food shelter water rescue",
        "baadh tufan aag lag gayi hai shelter food packet first aid chahiye",
        "storm power outage stranded family rescue transport cooling center",
    ],
    "food_shelter": [
        "bhookh lagi hai khana ration food bank night shelter chahiye",
        "homeless stranded traveler needs warm meal drinking water shelter bed",
    ],
    "business_volunteer": [
        "small shop owner needs 2 hours volunteer accounting inventory billing",
        "dukaan ya community stall ke liye 2 ghante skilled volunteer help",
    ],
}

NEED_TO_SKILLS: dict[str, list[str]] = {
    "elderly_care": ["elder_care", "meal_support"],
    "medical_support": ["first_aid", "medical_support"],
    "safety_escort": ["female_companion", "driving"],
    "study_help": ["teaching", "study_buddy"],
    "form_translation": ["form_help", "translation"],
    "transport": ["driving", "transport"],
    "repair_trade": ["repair", "plumbing"],
    "disaster_relief": ["disaster_relief", "first_aid"],
    "food_shelter": ["meal_support", "elder_care"],
    "business_volunteer": ["tech_support", "form_help"],
}

NEED_DEFAULT_TASKS: dict[str, list[str]] = {
    "elderly_care": ["Wellness check", "Meal & hydration check", "Medication reminder"],
    "medical_support": ["Immediate first-aid assessment", "Vitals/emergency stabilization", "Clinic/ambulance coordination"],
    "safety_escort": ["Verified companion escort", "Live trip safety tracking", "Safe drop-off confirmation"],
    "study_help": ["Topic explanation", "Practice problems", "Exam readiness review"],
    "form_translation": ["Document reading & explanation", "Form filling guidance", "Checklist verification"],
    "transport": ["Doorstep pickup", "Assisted transit", "Safe arrival check-in"],
    "repair_trade": ["Safety inspection", "Quick repair fix", "Post-repair check"],
    "disaster_relief": ["Immediate shelter/ration dispatch", "First-aid triage", "Authority coordination"],
    "food_shelter": ["Meal pack / water support", "Nearest shelter routing"],
    "business_volunteer": ["2-hour operational assistance", "Digital/inventory help"],
}


def _tokenize(text: str) -> list[str]:
    cleaned = re.sub(r"[^a-z0-9\s]", " ", text.lower())
    tokens = [t for t in cleaned.split() if len(t) > 1]
    # Add bigrams for stronger Hinglish phrase matching
    bigrams = [f"{tokens[i]}_{tokens[i + 1]}" for i in range(len(tokens) - 1)]
    return tokens + bigrams


@dataclass
class InterpretedNeed:
    """Structured representation extracted from free-text or voice request."""

    need_type: str
    tasks: list[str]
    urgency_hint: str
    skills_required: list[str]
    duration_minutes: int
    radius_km: float
    language_preference: str
    accessibility_needs: list[str]
    female_helper_preferred: bool
    vulnerable_person: bool
    confidence: float
    provider: str
    semantic_scores: dict[str, float] = field(default_factory=dict)

    def to_dict(self) -> dict[str, Any]:
        return {
            "need_type": self.need_type,
            "tasks": self.tasks,
            "urgency_hint": self.urgency_hint,
            "skills_required": self.skills_required,
            "duration_minutes": self.duration_minutes,
            "radius_km": self.radius_km,
            "language_preference": self.language_preference,
            "accessibility_needs": self.accessibility_needs,
            "female_helper_preferred": self.female_helper_preferred,
            "vulnerable_person": self.vulnerable_person,
            "confidence": self.confidence,
            "provider": self.provider,
            "semantic_scores": self.semantic_scores,
        }


class NeedInterpreterAI:
    """Hybrid Multilingual AI: TF-IDF Cosine Semantic Classifier + Slot Extractor + Optional LLM."""

    def __init__(self) -> None:
        self._doc_tokens: dict[str, Counter[str]] = {}
        self._idf: dict[str, float] = {}
        self._build_tfidf_index()

    def _build_tfidf_index(self) -> None:
        df: Counter[str] = Counter()
        num_docs = len(INTENT_CORPUS)
        for category, phrases in INTENT_CORPUS.items():
            combined = " ".join(phrases)
            tokens = _tokenize(combined)
            counts = Counter(tokens)
            self._doc_tokens[category] = counts
            for term in set(tokens):
                df[term] += 1

        self._idf = {
            term: math.log((1 + num_docs) / (1 + freq)) + 1.0
            for term, freq in df.items()
        }

    def _tfidf_vector(self, counts: Counter[str]) -> dict[str, float]:
        total = sum(counts.values()) or 1
        vec: dict[str, float] = {}
        for term, cnt in counts.items():
            idf = self._idf.get(term, 1.2)
            vec[term] = (cnt / total) * idf
        return vec

    @staticmethod
    def _cosine_similarity(v1: dict[str, float], v2: dict[str, float]) -> float:
        dot = sum(val * v2.get(term, 0.0) for term, val in v1.items())
        norm1 = math.sqrt(sum(val * val for val in v1.values()))
        norm2 = math.sqrt(sum(val * val for val in v2.values()))
        if norm1 == 0.0 or norm2 == 0.0:
            return 0.0
        return dot / (norm1 * norm2)

    def _classify_semantic(self, text: str) -> tuple[str, dict[str, float], float]:
        query_counts = Counter(_tokenize(text))
        query_vec = self._tfidf_vector(query_counts)
        scores: dict[str, float] = {}
        for category, doc_counts in self._doc_tokens.items():
            doc_vec = self._tfidf_vector(doc_counts)
            scores[category] = round(self._cosine_similarity(query_vec, doc_vec), 4)

        best_cat = max(scores, key=lambda k: scores[k])
        best_score = scores[best_cat]

        # Keyword boost fallback for very short Hinglish prompts
        lower = text.lower()
        if best_score < 0.05:
            if any(w in lower for w in ("gir", "fall", "pain", "bleed", "doctor", "heart", "ambulance", "sos")):
                best_cat = "medical_support"
                best_score = 0.72
            elif any(w in lower for w in ("dadi", "nani", "dada", "elder", "dawai", "khana")):
                best_cat = "elderly_care"
                best_score = 0.70
            elif any(w in lower for w in ("exam", "study", "padh", "math", "tuition")):
                best_cat = "study_help"
                best_score = 0.68
            elif any(w in lower for w in ("form", "sarkari", "translate", "aadhaar")):
                best_cat = "form_translation"
                best_score = 0.68
            elif any(w in lower for w in ("solo", "female", "raat", "safe", "escort", "companion")):
                best_cat = "safety_escort"
                best_score = 0.70
            elif any(w in lower for w in ("hospital", "jaana", "ride", "pickup", "wheelchair")):
                best_cat = "transport"
                best_score = 0.66
            else:
                best_score = 0.55

        sorted_scores = sorted(scores.values(), reverse=True)
        margin = (sorted_scores[0] - sorted_scores[1]) if len(sorted_scores) > 1 else 0.2
        confidence = min(0.98, max(0.62, round(0.68 + best_score * 0.45 + margin * 0.5, 2)))
        return best_cat, scores, confidence

    @staticmethod
    def _extract_slots(text: str, need_type: str, overrides: dict[str, Any]) -> dict[str, Any]:
        lower = text.lower()

        # Duration extraction ("1 ghante", "2 hours", "30 min")
        duration = 60
        hr_match = re.search(r"(\d+)\s*(?:ghant[ae]?|hr|hrs|hour|hours)", lower)
        min_match = re.search(r"(\d+)\s*(?:min|mins|minute|minutes)", lower)
        if hr_match:
            duration = max(30, min(480, int(hr_match.group(1)) * 60))
        elif min_match:
            duration = max(15, min(240, int(min_match.group(1))))

        # Accessibility & safety preferences
        accessibility: list[str] = list(overrides.get("accessibility_needs") or [])
        female_pref = bool(overrides.get("female_helper_preferred", False))

        if any(k in lower for k in ("wheelchair", "chair", "walking stick")):
            if "wheelchair_access" not in accessibility:
                accessibility.append("wheelchair_access")
        if any(k in lower for k in ("sign language", "deaf", "mute", "ishara")):
            if "sign_language" not in accessibility:
                accessibility.append("sign_language")
        if any(k in lower for k in ("female", "mahila", "lady", "ladki", "dadi", "mother", "sister", "solo female")):
            female_pref = True
            if "female_helper" not in accessibility:
                accessibility.append("female_helper")

        # Vulnerability check (elderly age >= 60, child, disabled, alone)
        age_match = re.search(r"\b(6\d|7\d|8\d|9\d)\s*(?:saal|yr|yrs|year|years)\b", lower)
        vulnerable = bool(
            age_match
            or any(
                k in lower
                for k in (
                    "dadi", "dada", "nana", "nani", "elder", "senior", "akeeli", "akela",
                    "alone", "disabled", "blind", "wheelchair", "pregnant", "child", "baby",
                    "female traveler", "solo female",
                )
            )
        )

        # Dynamic tasks extraction
        tasks = list(NEED_DEFAULT_TASKS.get(need_type, ["On-site community assistance"]))
        if "khana" in lower or "meal" in lower or "food" in lower:
            if "Meal support" not in tasks:
                tasks.insert(0, "Meal support")
        if "dawai" in lower or "medicine" in lower or "tablet" in lower:
            if "Medication reminder" not in tasks:
                tasks.insert(0, "Medication reminder")
        if "gir" in lower or "fell" in lower or "fall" in lower:
            tasks = ["Immediate fall injury check", "First-aid stabilization", "Family & clinic escalation"]

        # Skills extraction
        if "gir" in lower or "fell" in lower or "fall" in lower:
            skills = ["first_aid", "elder_care"]
        else:
            skills = list(NEED_TO_SKILLS.get(need_type, ["first_aid"]))
            if "first aid" in lower or "bleed" in lower or "pain" in lower:
                if "first_aid" not in skills:
                    skills.insert(0, "first_aid")
            if "wheelchair" in lower and "wheelchair_assist" not in skills:
                skills.append("wheelchair_assist")
            if "sign" in lower and "sign_language" not in skills:
                skills.append("sign_language")
            if female_pref and "female_companion" not in skills and need_type in ("elderly_care", "safety_escort"):
                skills.append("female_companion")

        # Language detection
        lang = overrides.get("language_preference") or ""
        if not lang:
            hinglish_markers = ("hai", "hain", "ko", "ke", "ki", "mujhe", "meri", "mere", "chahiye", "sak", "ghar", "par")
            if any(re.search(rf"\b{m}\b", lower) for m in hinglish_markers):
                lang = "Hindi/English"
            elif "tamil" in lower:
                lang = "Tamil/English"
            elif "bengali" in lower:
                lang = "Bengali/English"
            else:
                lang = "English/Hindi"

        # Radius & urgency hint
        radius_km = float(overrides.get("radius_km") or (5.0 if need_type in ("medical_support", "disaster_relief") else 3.0))
        urgency_hint = str(overrides.get("urgency_hint") or "normal").lower()
        if any(k in lower for k in ("turant", "immediately", "gir", "fell", "chest pain", "emergency", "sos", "bleeding", "fire", "attack", "unconscious")):
            urgency_hint = "emergency"
        elif any(k in lower for k in ("aaj", "today", "kal subah", "urgent", "akeeli", "alone", "dawai", "hospital")):
            if urgency_hint != "emergency":
                urgency_hint = "urgent"

        return {
            "tasks": tasks[:4],
            "skills_required": skills[:4],
            "duration_minutes": int(overrides.get("duration_minutes") or duration),
            "radius_km": radius_km,
            "language_preference": lang,
            "accessibility_needs": accessibility,
            "female_helper_preferred": female_pref,
            "vulnerable_person": vulnerable,
            "urgency_hint": urgency_hint,
        }

    def _try_llm_enrichment(self, text: str) -> dict[str, Any] | None:
        """Optionally enrich need extraction via Gemini or OpenAI REST API when configured."""
        settings = get_settings()
        prompt = (
            "You are HumanNet Need Understanding AI. Extract JSON only with keys: "
            "need_type (one of elderly_care, medical_support, safety_escort, study_help, "
            "form_translation, transport, repair_trade, disaster_relief, food_shelter, business_volunteer), "
            "tasks (list of 2-3 short strings), urgency_hint (normal|urgent|emergency), "
            "skills_required (list), duration_minutes (int), female_helper_preferred (bool). "
            f"User request: {text}"
        )

        if settings.gemini_api_key:
            url = (
                f"https://generativelanguage.googleapis.com/v1beta/models/"
                f"{settings.gemini_model}:generateContent?key={settings.gemini_api_key}"
            )
            payload = {
                "contents": [{"parts": [{"text": prompt}]}],
                "generationConfig": {"responseMimeType": "application/json", "temperature": 0.1},
            }
            try:
                req = urllib.request.Request(
                    url,
                    data=json.dumps(payload).encode("utf-8"),
                    headers={"Content-Type": "application/json"},
                    method="POST",
                )
                with urllib.request.urlopen(req, timeout=6) as resp:
                    body = json.loads(resp.read().decode("utf-8"))
                    raw_text = body["candidates"][0]["content"]["parts"][0]["text"]
                    parsed = json.loads(raw_text)
                    parsed["_provider"] = f"Gemini ({settings.gemini_model}) + Hybrid-AI"
                    return parsed
            except (urllib.error.URLError, KeyError, ValueError, TimeoutError):
                return None

        if settings.openai_api_key:
            url = "https://api.openai.com/v1/chat/completions"
            payload = {
                "model": settings.openai_model,
                "messages": [{"role": "user", "content": prompt}],
                "response_format": {"type": "json_object"},
                "temperature": 0.1,
            }
            try:
                req = urllib.request.Request(
                    url,
                    data=json.dumps(payload).encode("utf-8"),
                    headers={
                        "Content-Type": "application/json",
                        "Authorization": f"Bearer {settings.openai_api_key}",
                    },
                    method="POST",
                )
                with urllib.request.urlopen(req, timeout=6) as resp:
                    body = json.loads(resp.read().decode("utf-8"))
                    raw_text = body["choices"][0]["message"]["content"]
                    parsed = json.loads(raw_text)
                    parsed["_provider"] = f"OpenAI ({settings.openai_model}) + Hybrid-AI"
                    return parsed
            except (urllib.error.URLError, KeyError, ValueError, TimeoutError):
                return None

        return None

    def interpret(self, text: str, **overrides: Any) -> InterpretedNeed:
        """Analyze free-text or voice transcript into structured HumanNet request metadata."""
        clean_text = (text or "").strip()
        if not clean_text:
            clean_text = "Need local community assistance"

        semantic_need, semantic_scores, confidence = self._classify_semantic(clean_text)
        explicit_category = overrides.get("need_type")
        need_type = explicit_category if explicit_category in INTENT_CORPUS else semantic_need

        slots = self._extract_slots(clean_text, need_type, overrides)
        provider = "HumanNet-Hybrid-AI (TF-IDF + Hinglish NLP)"

        # Optional live LLM enrichment when API key exists
        llm_data = self._try_llm_enrichment(clean_text)
        if llm_data:
            provider = llm_data.get("_provider", provider)
            if not explicit_category and llm_data.get("need_type") in INTENT_CORPUS:
                need_type = llm_data["need_type"]
            if isinstance(llm_data.get("tasks"), list) and llm_data["tasks"]:
                slots["tasks"] = [str(t) for t in llm_data["tasks"][:4]]
            if llm_data.get("urgency_hint") in ("normal", "urgent", "emergency"):
                slots["urgency_hint"] = llm_data["urgency_hint"]
            if isinstance(llm_data.get("female_helper_preferred"), bool):
                slots["female_helper_preferred"] = slots["female_helper_preferred"] or llm_data["female_helper_preferred"]
            confidence = min(0.99, max(confidence, 0.94))

        return InterpretedNeed(
            need_type=need_type,
            tasks=slots["tasks"],
            urgency_hint=slots["urgency_hint"],
            skills_required=slots["skills_required"],
            duration_minutes=slots["duration_minutes"],
            radius_km=slots["radius_km"],
            language_preference=slots["language_preference"],
            accessibility_needs=slots["accessibility_needs"],
            female_helper_preferred=slots["female_helper_preferred"],
            vulnerable_person=slots["vulnerable_person"],
            confidence=confidence,
            provider=provider,
            semantic_scores=semantic_scores,
        )
