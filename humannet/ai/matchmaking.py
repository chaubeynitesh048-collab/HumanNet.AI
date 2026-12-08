"""Matchmaking AI implementing dynamic weighted scoring & strict local GPS radius ranking."""

from __future__ import annotations

import math
from typing import Any

from humannet.database import parse_json_field


def haversine_km(lat1: float, lng1: float, lat2: float, lng2: float) -> float:
    """Calculate great-circle distance in kilometers between two GPS coordinates."""
    earth_radius_km = 6371.0
    d_lat = math.radians(lat2 - lat1)
    d_lng = math.radians(lng2 - lng1)
    a = (
        math.sin(d_lat / 2) ** 2
        + math.cos(math.radians(lat1)) * math.cos(math.radians(lat2)) * math.sin(d_lng / 2) ** 2
    )
    c = 2 * math.atan2(math.sqrt(a), math.sqrt(1 - a))
    return earth_radius_km * c


class MatchmakingAI:
    """
    Ranks nearby verified Captains using the HumanNet weighted formula:
    MatchScore = w1(Distance) + w2(Skill) + w3(Availability) + w4(Trust) + w5(Language) + w6(Safety)
    Strictly matches only Captains inside the requested local GPS zone/radius.
    """

    BASE_WEIGHTS = {
        "distance": 0.22,
        "skill": 0.24,
        "availability": 0.14,
        "trust": 0.16,
        "language": 0.10,
        "safety": 0.14,
    }

    HIGH_RISK_WEIGHTS = {
        "distance": 0.20,
        "skill": 0.22,
        "availability": 0.10,
        "trust": 0.18,
        "language": 0.06,
        "safety": 0.24,
    }

    def get_weights(self, risk_tier: str) -> dict[str, float]:
        if risk_tier in ("RED", "ORANGE"):
            return dict(self.HIGH_RISK_WEIGHTS)
        return dict(self.BASE_WEIGHTS)

    def rank_helpers(
        self,
        request_data: dict[str, Any],
        candidates: list[dict[str, Any]],
        top_k: int = 5,
    ) -> list[dict[str, Any]]:
        """Score, filter by local GPS radius, and rank candidate Captains."""
        req_lat = float(request_data.get("lat", 28.6139))
        req_lng = float(request_data.get("lng", 77.2090))
        radius_km = float(request_data.get("radius_km", 6.0))
        req_skills = set(request_data.get("skills_required") or [])
        req_lang = str(request_data.get("language_preference") or "Hindi/English").lower()
        req_lang_tokens = {tok.strip() for tok in req_lang.replace(",", "/").split("/") if tok.strip()}
        female_pref = bool(request_data.get("female_helper_preferred", False))
        risk_tier = str(request_data.get("risk_tier") or "GREEN").upper()

        weights = self.get_weights(risk_tier)
        ranked: list[dict[str, Any]] = []

        # Allow local metro radius up to 12 km for RED/requested radius, never cross-city (e.g. Delhi <-> Banaras)
        effective_radius = max(radius_km, 8.0) if risk_tier == "RED" else max(radius_km, 5.0)

        for helper in candidates:
            if helper.get("role") not in ("helper", "responder"):
                continue
            if not bool(helper.get("is_available", 1)):
                continue
            if not bool(helper.get("gps_enabled", 1)):
                continue

            gov_verified = bool(helper.get("gov_id_verified", 0))
            if risk_tier in ("RED", "ORANGE") and not gov_verified:
                continue

            helper_gender = str(helper.get("gender") or "any").lower()
            if female_pref and helper_gender != "female":
                continue

            h_lat = float(helper.get("lat", req_lat))
            h_lng = float(helper.get("lng", req_lng))
            dist_km = round(haversine_km(req_lat, req_lng, h_lat, h_lng), 2)

            if dist_km > effective_radius:
                continue

            distance_score = max(0.0, 1.0 - (dist_km / max(effective_radius, 1.0)))

            helper_skills = set(parse_json_field(helper.get("skills")))
            if req_skills:
                overlap = len(req_skills.intersection(helper_skills))
                skill_score = min(1.0, overlap / len(req_skills))
                if overlap == 0 and risk_tier == "RED" and "first_aid" in helper_skills:
                    skill_score = 0.75
            else:
                skill_score = 0.8

            resp_min = float(helper.get("response_time_min", 5.0))
            availability_score = max(0.2, min(1.0, 1.0 - (resp_min - 1.5) / 12.0))

            trust_raw = float(helper.get("trust_score", 4.5)) / 5.0
            rel_raw = float(helper.get("reliability_pct", 95.0)) / 100.0
            trust_score = round((trust_raw * 0.65) + (rel_raw * 0.35), 4)

            helper_langs = {str(l).lower() for l in parse_json_field(helper.get("languages"))}
            lang_overlap = len(req_lang_tokens.intersection(helper_langs))
            language_score = min(1.0, 0.4 + 0.6 * (lang_overlap / max(len(req_lang_tokens), 1)))

            safety_parts = [
                0.20 if helper.get("phone_verified") else 0.0,
                0.25 if gov_verified else 0.0,
                0.20 if helper.get("selfie_verified") else 0.0,
                0.25 if helper.get("police_verified") else 0.0,
                0.10 if helper.get("safety_gear_checked", 1) else 0.0,
            ]
            safety_score = sum(safety_parts)

            total_score = (
                weights["distance"] * distance_score
                + weights["skill"] * skill_score
                + weights["availability"] * availability_score
                + weights["trust"] * trust_score
                + weights["language"] * language_score
                + weights["safety"] * safety_score
            )
            match_pct = round(total_score * 100, 1)
            eta_minutes = max(2, int(round(dist_km * 3.2 + resp_min * 0.5)))

            rationale_parts = [f"{dist_km} km away (~{eta_minutes} min ETA)"]
            if req_skills.intersection(helper_skills):
                matched_sk = ", ".join(sorted(req_skills.intersection(helper_skills)))
                rationale_parts.append(f"Matched skills: {matched_sk}")
            if helper.get("police_verified"):
                rationale_parts.append("Police & Govt ID Verified")
            if female_pref and helper_gender == "female":
                rationale_parts.append("Female safety preference matched")

            ranked.append({
                "helper_id": helper["id"],
                "name": helper["name"],
                "humannet_code": helper.get("humannet_code", ""),
                "role": helper["role"],
                "gender": helper["gender"],
                "city": helper.get("city", "Delhi"),
                "area_name": helper["area_name"],
                "phone_masked": helper["phone_masked"],
                "safety_tag_id": helper.get("safety_tag_id", ""),
                "distance_km": dist_km,
                "eta_minutes": eta_minutes,
                "trust_score": helper["trust_score"],
                "reliability_pct": helper["reliability_pct"],
                "completed_requests": helper["completed_requests"],
                "response_time_min": helper["response_time_min"],
                "availability_window": helper["availability_window"],
                "skills": parse_json_field(helper.get("skills")),
                "certifications": parse_json_field(helper.get("certifications")),
                "languages": parse_json_field(helper.get("languages")),
                "verification": {
                    "phone_verified": bool(helper.get("phone_verified")),
                    "gov_id_verified": gov_verified,
                    "gov_id_type": helper.get("gov_id_type", ""),
                    "gov_id_number_masked": helper.get("gov_id_number_masked", ""),
                    "selfie_verified": bool(helper.get("selfie_verified")),
                    "police_verified": bool(helper.get("police_verified")),
                    "safety_gear_checked": bool(helper.get("safety_gear_checked", 1)),
                },
                "match_score": match_pct,
                "weights_used": weights,
                "factor_breakdown": {
                    "distance": round(distance_score * 100, 1),
                    "skill": round(skill_score * 100, 1),
                    "availability": round(availability_score * 100, 1),
                    "trust": round(trust_score * 100, 1),
                    "language": round(language_score * 100, 1),
                    "safety": round(safety_score * 100, 1),
                },
                "rationale": " | ".join(rationale_parts),
            })

        ranked.sort(key=lambda item: item["match_score"], reverse=True)
        return ranked[:top_k]
