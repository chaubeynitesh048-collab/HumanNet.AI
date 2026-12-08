"""Safety Guardian AI: real-time chat & request scanner for scams, OTP phishing, harassment & privacy leaks."""

from __future__ import annotations

import re
from dataclasses import dataclass
from typing import Any


OTP_PHISHING_PATTERNS = (
    r"\b(?:otp|pin|cvv|upi\s*pin|password|passcode|bank\s*code|atm\s*pin)\b",
    r"(?:share|bhejo|batao|send|tell).{0,20}\b(?:otp|pin|code|password)\b",
    r"\bstart\s*pin\b.{0,20}(?:chat|phone|whatsapp|abhi|before)",
)

CASH_SCAM_PATTERNS = (
    r"(?:send|pay|transfer|bhejo|advance|deposit).{0,25}(?:\u20b9|rs\.?|inr|rupees|money|cash|gpay|phonepe|paytm|upi)",
    r"(?:upi|gpay|paytm|phonepe)\s*(?:pe|par|karo|bhejo|id)",
    r"\b(?:advance\s*fee|registration\s*fee|booking\s*charge)\b",
)

HARASSMENT_PATTERNS = (
    r"\b(?:kill|rape|blackmail|extort|nude|sex|threat|mar\s*dunga)\b",
    r"(?:come|aao|milne).{0,20}(?:alone|akele|hotel|isolated|sunsaan)",
)

PROHIBITED_TASK_PATTERNS = (
    r"\b(?:weapon|gun|bomb|drugs|weed|cocaine|hack\s*account|steal|fake\s*id|bribe)\b",
)

RAW_PHONE_PATTERN = re.compile(r"(?<!\d)(?:\+91[-\s]?)?[6-9]\d{9}(?!\d)")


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
        raw = text or ""
        lower = raw.lower()
        categories: list[str] = []
        redacted = raw
        severity = "LOW"
        verdict = "SAFE"
        reasons: list[str] = []

        if any(re.search(p, lower) for p in PROHIBITED_TASK_PATTERNS):
            categories.append("PROHIBITED_OR_ILLEGAL")
            severity = "CRITICAL"
            verdict = "BLOCKED"
            reasons.append("Prohibited, dangerous, or illegal content detected.")

        if any(re.search(p, lower) for p in HARASSMENT_PATTERNS):
            categories.append("HARASSMENT_OR_UNSAFE_MEET")
            severity = "CRITICAL"
            verdict = "BLOCKED"
            reasons.append("Harassment, coercion, or unsafe meeting pattern detected.")

        if any(re.search(p, lower) for p in OTP_PHISHING_PATTERNS):
            categories.append("OTP_OR_PIN_PHISHING")
            if severity != "CRITICAL":
                severity = "HIGH"
            verdict = "BLOCKED"
            reasons.append("Requesting OTP, UPI PIN, password, or Start-PIN remotely is strictly blocked.")

        if any(re.search(p, lower) for p in CASH_SCAM_PATTERNS):
            categories.append("ADVANCE_CASH_SCAM")
            if severity not in ("CRITICAL", "HIGH"):
                severity = "HIGH"
            verdict = "BLOCKED" if "advance" in lower or "upi" in lower or "gpay" in lower else "WARNING"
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
