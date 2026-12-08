"""Risk & Urgency Triage AI classifying requests into Green, Yellow, Orange, and Red tiers."""

from __future__ import annotations

import re
from dataclasses import dataclass
from typing import Any

from humannet.ai.need_interpreter import InterpretedNeed


RED_SIGNALS = (
    "gir gaye", "gir gayi", "fell", "fall", "chest pain", "heart attack", "stroke",
    "unconscious", "behosh", "bleeding", "khoon", "fire", "aag", "gas leak",
    "accident", "assault", "stalking", "attack", "choking", "not breathing",
    "sos", "emergency", "turant", "life", "fracture", "burn", "flood", "earthquake",
)

ORANGE_SIGNALS = (
    "dadi", "dada", "nani", "nana", "70 saal", "80 saal", "elderly", "senior",
    "akeeli", "akela", "alone", "disabled", "wheelchair", "solo female",
    "night", "raat", "unsafe", "hospital", "pregnant",
)

YELLOW_SIGNALS = (
    "urgent", "aaj", "today", "dawai", "medicine", "exam", "kal subah",
    "leak", "short circuit", "power cut", "stranded",
)


@dataclass
class RiskAssessment:
    """Output of Risk & Urgency Triage AI."""

    risk_tier: str  # GREEN | YELLOW | ORANGE | RED
    urgency_level: str  # normal | urgent | emergency
    risk_score: float  # 0 to 100
    risk_reasons: list[str]
    auto_escalate: bool
    escalation_targets: list[str]

    def to_dict(self) -> dict[str, Any]:
        return {
            "risk_tier": self.risk_tier,
            "urgency_level": self.urgency_level,
            "risk_score": self.risk_score,
            "risk_reasons": self.risk_reasons,
            "auto_escalate": self.auto_escalate,
            "escalation_targets": self.escalation_targets,
        }


class RiskUrgencyAI:
    """Evaluates life-safety risk, vulnerability, and emergency escalation rules."""

    def assess(
        self,
        raw_text: str,
        interpreted: InterpretedNeed,
        channel: str = "web",
        force_emergency: bool = False,
    ) -> RiskAssessment:
        lower = (raw_text or "").lower()
        score = 12.0
        reasons: list[str] = []

        red_hits = [s for s in RED_SIGNALS if re.search(rf"\b{re.escape(s)}\b", lower) or s in lower]
        orange_hits = [s for s in ORANGE_SIGNALS if s in lower]
        yellow_hits = [s for s in YELLOW_SIGNALS if s in lower]

        if force_emergency or channel in ("iot_band", "kiosk") and "fall" in lower:
            score += 75.0
            reasons.append("Hardware SOS / manual emergency trigger activated")

        if red_hits:
            score += min(68.0, 48.0 + len(red_hits) * 8.0)
            reasons.append(f"Critical life-safety indicators detected: {', '.join(red_hits[:3])}")

        if interpreted.need_type in ("medical_support", "disaster_relief"):
            score += 22.0
            reasons.append(f"High-priority category: {interpreted.need_type.replace('_', ' ')}")

        if interpreted.vulnerable_person or orange_hits:
            score += 28.0
            reasons.append("Vulnerable beneficiary or lone safety situation involved")

        if interpreted.female_helper_preferred and interpreted.need_type == "safety_escort":
            score += 18.0
            reasons.append("Female safety escort requires elevated verification & live trip tracking")

        if yellow_hits or interpreted.urgency_hint == "urgent":
            score += 16.0
            reasons.append("Time-sensitive request window")

        if interpreted.urgency_hint == "emergency":
            score = max(score, 82.0)

        score = round(min(99.0, max(5.0, score)), 1)

        if score >= 78.0 or force_emergency or (red_hits and len(red_hits) >= 1 and interpreted.need_type in ("medical_support", "disaster_relief", "elderly_care")):
            risk_tier = "RED"
            urgency_level = "emergency"
            auto_escalate = True
            escalation_targets = [
                "Nearest First-Aid Verified Responders",
                "Family Circle & Emergency Contacts",
                "Official Emergency Dispatch (112 / 108 Ambulance)",
            ]
        elif score >= 52.0:
            risk_tier = "ORANGE"
            urgency_level = "urgent"
            auto_escalate = False
            escalation_targets = [
                "Police-Verified & Govt-ID Helpers",
                "Family Circle Guardian Live Feed",
            ]
        elif score >= 30.0:
            risk_tier = "YELLOW"
            urgency_level = "urgent"
            auto_escalate = False
            escalation_targets = ["Nearby Fast-Response Verified Helpers"]
        else:
            risk_tier = "GREEN"
            urgency_level = "normal"
            auto_escalate = False
            escalation_targets = ["Verified Community Helpers"]

        if not reasons:
            reasons.append("Standard community assistance with routine verification")

        return RiskAssessment(
            risk_tier=risk_tier,
            urgency_level=urgency_level,
            risk_score=score,
            risk_reasons=reasons,
            auto_escalate=auto_escalate,
            escalation_targets=escalation_targets,
        )
