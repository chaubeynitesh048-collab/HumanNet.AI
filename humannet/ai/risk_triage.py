"""Risk & Urgency Triage AI classifying requests into Green, Yellow, Orange, and Red tiers."""

from __future__ import annotations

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

_TIER_CONFIG: tuple[tuple[str, str, bool, list[str]], ...] = (
    (
        "RED",
        "emergency",
        True,
        [
            "Nearest First-Aid Verified Responders",
            "Family Circle & Emergency Contacts",
            "Official Emergency Dispatch (112 / 108 Ambulance)",
        ],
    ),
    (
        "ORANGE",
        "urgent",
        False,
        [
            "Police-Verified & Govt-ID Helpers",
            "Family Circle Guardian Live Feed",
        ],
    ),
    (
        "YELLOW",
        "urgent",
        False,
        ["Nearby Fast-Response Verified Helpers"],
    ),
    (
        "GREEN",
        "normal",
        False,
        ["Verified Community Helpers"],
    ),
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
        """Serialize risk assessment fields to a JSON-friendly dictionary."""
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
        """Assess life-safety risk score and assign GREEN, YELLOW, ORANGE, or RED tier."""
        lower = (raw_text or "").lower()
        score = 12.0
        reasons: list[str] = []

        red_hits = [s for s in RED_SIGNALS if s in lower]
        orange_hits = [s for s in ORANGE_SIGNALS if s in lower]
        yellow_hits = [s for s in YELLOW_SIGNALS if s in lower]

        if force_emergency or (channel in ("iot_band", "kiosk") and "fall" in lower):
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

        if score >= 78.0 or force_emergency or (
            red_hits and interpreted.need_type in ("medical_support", "disaster_relief", "elderly_care")
        ):
            tier_idx = 0
        elif score >= 52.0:
            tier_idx = 1
        elif score >= 30.0:
            tier_idx = 2
        else:
            tier_idx = 3

        risk_tier, urgency_level, auto_escalate, escalation_targets = _TIER_CONFIG[tier_idx]
        if not reasons:
            reasons.append("Standard community assistance with routine verification")

        return RiskAssessment(
            risk_tier=risk_tier,
            urgency_level=urgency_level,
            risk_score=score,
            risk_reasons=reasons,
            auto_escalate=auto_escalate,
            escalation_targets=list(escalation_targets),
        )
