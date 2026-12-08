"""Safety Guardian AI: real-time chat & request scanner for scams, OTP phishing, harassment & privacy leaks."""

from __future__ import annotations

import re
from dataclasses import dataclass
from typing import Any


OTP_PHISHING_PATTERNS = (
    re.compile(r"\b(?:otp|pin|cvv|upi\s*pin|password|passcode|bank\s*code|atm\s*pin)\b"),
    re.compile(r"(?:share|bhejo|batao|send|tell).{0,20}\b(?:otp|pin|code|password)\b"),
    re.compile(r"\bstart\s*pin\b.{0,20}(?:chat|phone|whatsapp|abhi|before)"),
)

CASH_SCAM_PATTERNS = (
    re.compile(r"(?:send|pay|transfer|bhejo|advance|deposit).{0,25}(?:\u20b9|rs\.?|inr|rupees|money|cash|gpay|phonepe|paytm|upi)"),
    re.compile(r"(?:upi|gpay|paytm|phonepe)\s*(?:pe|par|karo|bhejo|id)"),
    re.compile(r"\b(?:advance\s*fee|registration\s*fee|booking\s*charge)\b"),
)

HARASSMENT_PATTERNS = (
    re.compile(r"\b(?:kill|rape|blackmail|extort|nude|sex|threat|mar\s*dunga)\b"),
    re.compile(r"(?:come|aao|milne).{0,20}(?:alone|akele|hotel|isolated|sunsaan)"),
)

PROHIBITED_TASK_PATTERNS = (
    re.compile(r"\b(?:weapon|gun|bomb|drugs|weed|cocaine|hack\s*account|steal|fake\s*id|bribe)\b"),
)

RAW_PHONE_PATTERN = re.compile(r"(?<!\d)(?:\+91[-\s]?)?[6-9]\d{9}(?!\d)")

_SEVERITY_RANK = {"LOW": 0, "MEDIUM": 1, "HIGH": 2, "CRITICAL": 3}

_THREAT_RULES: tuple[tuple[tuple[re.Pattern[str], ...], str, str, str], ...] = (
    (
        PROHIBITED_TASK_PATTERNS,
        "PROHIBITED_OR_ILLEGAL",
        "CRITICAL",
        "Prohibited, dangerous, or illegal content detected.",
    ),
    (
        HARASSMENT_PATTERNS,
        "HARASSMENT_OR_UNSAFE_MEET",
        "CRITICAL",
        "Harassment, coercion, or unsafe meeting pattern detected.",
    ),
    (
        OTP_PHISHING_PATTERNS,
        "OTP_OR_PIN_PHISHING",
        "HIGH",
        "Requesting OTP, UPI PIN, password, or Start-PIN remotely is strictly blocked.",
    ),
)


@dataclass
class SafetyScanResult:
    """Result from Safety Guardian AI inspection."""

    verdict: str  # SAFE | WARNING | BLOCKED
    threat_categories: list[str]
    severity: str  # LOW | MEDIUM | HIGH | CRITICAL
    confidence: float
    redacted_text: str
    explanation: str
    should_alert_admin: bool

    def to_dict(self) -> dict[str, Any]:
        """Serialize safety scan verdict and metadata to a JSON-friendly dictionary."""
        return {
            "verdict": self.verdict,
            "threat_categories": self.threat_categories,
            "severity": self.severity,
            "confidence": self.confidence,
            "redacted_text": self.redacted_text,
            "explanation": self.explanation,
            "should_alert_admin": self.should_alert_admin,
        }


class SafetyGuardianAI:
    """Monitors in-app chat messages and help requests to prevent fraud, abuse, and contact leakage."""

    def scan_text(self, text: str, allow_personal_contact: bool = False) -> SafetyScanResult:
        """Scan chat or request text for phishing, cash scams, harassment, illegal tasks, and phone leaks."""
        raw = text or ""
        lower = raw.lower()
        categories: list[str] = []
        redacted = raw
        severity = "LOW"
        verdict = "SAFE"
        reasons: list[str] = []

        for patterns, category, rule_severity, message in _THREAT_RULES:
            if any(p.search(lower) for p in patterns):
                categories.append(category)
                if _SEVERITY_RANK[rule_severity] > _SEVERITY_RANK[severity]:
                    severity = rule_severity
                verdict = "BLOCKED"
                reasons.append(message)

        if any(p.search(lower) for p in CASH_SCAM_PATTERNS):
            categories.append("ADVANCE_CASH_SCAM")
            if _SEVERITY_RANK["HIGH"] > _SEVERITY_RANK[severity]:
                severity = "HIGH"
            verdict = "BLOCKED" if ("advance" in lower or "upi" in lower or "gpay" in lower) else "WARNING"
            reasons.append("Potential advance payment or cash-transfer scam signal detected.")

        if not allow_personal_contact and RAW_PHONE_PATTERN.search(raw):
            categories.append("PERSONAL_NUMBER_MASKED")
            redacted = RAW_PHONE_PATTERN.sub("+91-XXXX-MASKED", raw)
            if verdict == "SAFE":
                verdict = "WARNING"
                severity = "MEDIUM"
            reasons.append("Personal phone number automatically masked to protect privacy until trust is confirmed.")

        if verdict == "BLOCKED":
            redacted = "[Blocked by HumanNet Safety Guardian AI]"

        explanation = " ".join(reasons) if reasons else "Message verified safe by Safety Guardian AI."
        should_alert_admin = verdict == "BLOCKED" or severity in ("HIGH", "CRITICAL")
        confidence = 0.96 if categories else 0.92

        return SafetyScanResult(
            verdict=verdict,
            threat_categories=categories,
            severity=severity,
            confidence=confidence,
            redacted_text=redacted,
            explanation=explanation,
            should_alert_admin=should_alert_admin,
        )
