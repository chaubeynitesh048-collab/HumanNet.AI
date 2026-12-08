"""Unit tests for HumanNet Hybrid AI Engine modules."""

from __future__ import annotations

from humannet.ai import MatchmakingAI, NeedInterpreterAI, RiskUrgencyAI, SafetyGuardianAI


def test_need_interpreter_hinglish_elderly_care():
    ai = NeedInterpreterAI()
    res = ai.interpret(
        "Meri 70 saal ki dadi ghar par akeeli hain. Aaj shaam ko koi 1 ghante ke liye khana aur dawai check kar sakta hai?"
    )
    assert res.need_type == "elderly_care"
    assert res.duration_minutes == 60
    assert res.female_helper_preferred is True
    assert res.vulnerable_person is True
    assert "Medication reminder" in res.tasks
    assert res.confidence >= 0.65


def test_need_interpreter_voice_emergency_fall():
    ai = NeedInterpreterAI()
    res = ai.interpret("Mujhe madad chahiye, mere papa gir gaye hain!")
    assert res.need_type == "medical_support"
    assert res.urgency_hint == "emergency"
    assert "first_aid" in res.skills_required


def test_need_interpreter_accessibility_and_study():
    ai = NeedInterpreterAI()
    study = ai.interpret("Student ko kal exam se pehle maths padhne ke liye 2 hours tuition chahiye")
    assert study.need_type == "study_help"
    assert study.duration_minutes == 120

    form = ai.interpret("Senior citizen needs government pension form help and wheelchair access")
    assert "wheelchair_access" in form.accessibility_needs


def test_risk_triage_four_tiers():
    interp = NeedInterpreterAI()
    risk_ai = RiskUrgencyAI()

    green_text = "Need a study buddy for calculus revision tomorrow"
    green = risk_ai.assess(green_text, interp.interpret(green_text))
    assert green.risk_tier == "GREEN"
    assert green.auto_escalate is False

    orange_text = "Meri 70 saal ki dadi ghar par akeeli hain, shaam ko meal check chahiye"
    orange = risk_ai.assess(orange_text, interp.interpret(orange_text))
    assert orange.risk_tier in ("ORANGE", "RED")

    red_text = "Emergency! Mere papa gir gaye hain aur chest pain ho raha hai turant help!"
    red = risk_ai.assess(red_text, interp.interpret(red_text))
    assert red.risk_tier == "RED"
    assert red.urgency_level == "emergency"
    assert red.auto_escalate is True


def test_matchmaking_safety_weights_and_female_filter():
    matcher = MatchmakingAI()
    base_weights = matcher.get_weights("GREEN")
    high_weights = matcher.get_weights("RED")
    assert high_weights["safety"] > base_weights["safety"]
    assert high_weights["trust"] > base_weights["trust"]

    candidates = [
        {
            "id": 10,
            "name": "Unverified Male",
            "role": "helper",
            "gender": "male",
            "lat": 28.6280,
            "lng": 77.2185,
            "area_name": "CP",
            "phone_masked": "+91-XXXX-1111",
            "skills": '["first_aid"]',
            "languages": '["Hindi"]',
            "certifications": "[]",
            "trust_score": 4.9,
            "reliability_pct": 99.0,
            "completed_requests": 20,
            "response_time_min": 2.0,
            "availability_window": "All day",
            "is_available": 1,
            "phone_verified": 1,
            "gov_id_verified": 0,
            "selfie_verified": 0,
            "police_verified": 0,
        },
        {
            "id": 11,
            "name": "Dr. Priya Nair",
            "role": "responder",
            "gender": "female",
            "lat": 28.6245,
            "lng": 77.2140,
            "area_name": "Janpath",
            "phone_masked": "+91-XXXX-3011",
            "skills": '["first_aid", "elder_care"]',
            "languages": '["Hindi", "English"]',
            "certifications": '["BLS"]',
            "trust_score": 4.96,
            "reliability_pct": 99.0,
            "completed_requests": 84,
            "response_time_min": 2.2,
            "availability_window": "24x7",
            "is_available": 1,
            "phone_verified": 1,
            "gov_id_verified": 1,
            "selfie_verified": 1,
            "police_verified": 1,
        },
    ]

    ranked = matcher.rank_helpers(
        {
            "lat": 28.6280,
            "lng": 77.2185,
            "radius_km": 4.0,
            "skills_required": ["first_aid", "elder_care"],
            "language_preference": "Hindi/English",
            "female_helper_preferred": True,
            "risk_tier": "RED",
        },
        candidates,
    )
    assert len(ranked) == 1
    assert ranked[0]["helper_id"] == 11
    assert ranked[0]["match_score"] > 75.0


def test_safety_guardian_blocks_scams_and_masks_phone():
    guardian = SafetyGuardianAI()

    safe = guardian.scan_text("Namaste, main 5 minute mein Janpath gate pahunch rahi hoon.")
    assert safe.verdict == "SAFE"

    phone_leak = guardian.scan_text("Please call me on 9811223344 right now.")
    assert phone_leak.verdict == "WARNING"
    assert "9811223344" not in phone_leak.redacted_text
    assert "+91-XXXX-MASKED" in phone_leak.redacted_text

    otp_phish = guardian.scan_text("Share your UPI PIN and OTP right now")
    assert otp_phish.verdict == "BLOCKED"
    assert otp_phish.should_alert_admin is True

    cash_scam = guardian.scan_text("Send 500 advance on GPay before I come")
    assert cash_scam.verdict == "BLOCKED"
    assert "ADVANCE_CASH_SCAM" in cash_scam.threat_categories
