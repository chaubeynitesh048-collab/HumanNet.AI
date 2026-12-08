"""Initial realistic multi-city seed data (Delhi & Banaras/Varanasi) for HumanNet.AI."""

from __future__ import annotations

import json
import sqlite3
from functools import lru_cache
from werkzeug.security import generate_password_hash

from humannet.database import hash_identifier, utc_now


@lru_cache(maxsize=8)
def _cached_demo_hash(plain_password: str) -> str:
    """Compute and cache salted password hash once per process for fast DB seeding."""
    return generate_password_hash(plain_password)


def _build_seed_users(now: str) -> list[tuple]:
    """Return initial multi-city user tuples for Delhi, Banaras, and Authority Admin."""
    user_pw = _cached_demo_hash("User@123")
    captain_pw = _cached_demo_hash("Captain@123")
    admin_pw = _cached_demo_hash("Admin@123")
    _hash_val = hash_identifier

    return [
        # Delhi Requesters & Family Guardians
        (
            "Ramesh Verma", "family_guardian", "HN-REQ-101", user_pw, "male",
            "9811004102", "+91-XXXX-4102", _hash_val("9811004102"), "ramesh.verma@example.in",
            "India", "Delhi", "New Delhi", "Delhi", "110001", 28.6280, 77.2185, "Connaught Place, Delhi", 1,
            json.dumps(["Hindi", "English"]), json.dumps([]), json.dumps([]),
            "24x7 Family Monitor", 1, 4.9, 6, 4.0, 99.0, 1, 1, 1, "Aadhaar-Masked", "XXXX-XXXX-4102", _hash_val("4102"), "aadhaar_ramesh.pdf", 1, 0,
            "HN-REQ-101", 120, 1, "Suresh Verma (Son)", "+91-XXXX-9910",
            "Family Guardian monitoring senior mother Kamla Devi at Connaught Place, Delhi.", now,
        ),
        (
            "Ananya Sharma", "requester", "HN-REQ-102", user_pw, "female",
            "9811007721", "+91-XXXX-7721", _hash_val("9811007721"), "ananya.s@example.in",
            "India", "Delhi", "New Delhi", "Delhi", "110001", 28.6185, 77.2110, "Mandi House, Delhi", 1,
            json.dumps(["Hindi", "English"]), json.dumps(["teaching"]), json.dumps([]),
            "9:00 AM - 10:00 PM", 1, 4.8, 4, 3.5, 97.0, 1, 1, 1, "Aadhaar-Masked", "XXXX-XXXX-7721", _hash_val("7721"), "aadhaar_ananya.pdf", 1, 0,
            "HN-REQ-102", 80, 1, "Meera Sharma (Mother)", "+91-XXXX-8801",
            "University student in Mandi House, Delhi.", now,
        ),
        # Delhi Verified Captains & Emergency Responders
        (
            "Dr. Priya Nair", "responder", "HN-CAP-901", captain_pw, "female",
            "9811003011", "+91-XXXX-3011", _hash_val("9811003011"), "priya.nair@humannet.in",
            "India", "Delhi", "New Delhi", "Delhi", "110001", 28.6245, 77.2140, "Janpath, Delhi", 1,
            json.dumps(["Hindi", "English", "Malayalam"]),
            json.dumps(["first_aid", "elder_care", "medical_support", "nursing"]),
            json.dumps(["Red Cross First Aid", "BLS Certified", "Govt ID Verified", "Police Clearance"]),
            "Always On-Call (Emergency)", 1, 4.96, 84, 2.2, 99.2, 1, 1, 1, "Aadhaar + Medical Reg", "XXXX-XXXX-3011", _hash_val("3011"), "medical_reg_priya.pdf", 1, 1,
            "HN-CAP-901", 1840, 1, "Control Room", "+91-112-RELAY",
            "Platinum Medical Responder & geriatric care specialist stationed near Janpath, Delhi.", now,
        ),
        (
            "Vikram Singh", "responder", "HN-CAP-902", captain_pw, "male",
            "9811005520", "+91-XXXX-5520", _hash_val("9811005520"), "vikram.singh@humannet.in",
            "India", "Delhi", "New Delhi", "Delhi", "110001", 28.6312, 77.2218, "Barakhamba Road, Delhi", 1,
            json.dumps(["Hindi", "English", "Punjabi"]),
            json.dumps(["first_aid", "driving", "transport", "disaster_relief"]),
            json.dumps(["Commercial Driving License", "St. John First Aid", "Police Clearance"]),
            "6:00 AM - 11:00 PM", 1, 4.88, 62, 3.1, 96.5, 1, 1, 1, "Driving License", "DL-01-XXXX-5520", _hash_val("5520"), "dl_vikram.pdf", 1, 1,
            "HN-CAP-902", 1420, 1, "Kavita Singh", "+91-XXXX-3319",
            "Certified emergency driver & St. John First-Aid volunteer in Central Delhi.", now,
        ),
        (
            "Kavita Meena", "helper", "HN-CAP-903", captain_pw, "female",
            "9811006642", "+91-XXXX-6642", _hash_val("9811006642"), "kavita.meena@humannet.in",
            "India", "Delhi", "New Delhi", "Delhi", "110001", 28.6220, 77.2245, "Bengali Market, Delhi", 1,
            json.dumps(["Hindi", "English"]),
            json.dumps(["elder_care", "meal_support", "female_companion", "translation", "form_help"]),
            json.dumps(["Community Caregiver Cert", "Govt ID Verified", "Selfie Liveness"]),
            "4:00 PM - 9:00 PM", 1, 4.92, 47, 2.8, 98.0, 1, 1, 1, "Aadhaar-Masked", "XXXX-XXXX-6642", _hash_val("6642"), "aadhaar_kavita.pdf", 1, 1,
            "HN-CAP-903", 1120, 1, "Rohan Meena", "+91-XXXX-2204",
            "Trusted female safety companion, elder caregiver & bilingual form advisor in Delhi.", now,
        ),
        (
            "Arjun Malhotra", "helper", "HN-CAP-904", captain_pw, "male",
            "9811008190", "+91-XXXX-8190", _hash_val("9811008190"), "arjun.m@humannet.in",
            "India", "Delhi", "New Delhi", "Delhi", "110001", 28.6160, 77.2045, "Patel Chowk, Delhi", 1,
            json.dumps(["Hindi", "English"]),
            json.dumps(["teaching", "form_help", "tech_support", "study_buddy"]),
            json.dumps(["PAN + College ID", "Selfie Liveness"]),
            "10:00 AM - 8:00 PM", 1, 4.78, 29, 3.8, 94.0, 1, 1, 1, "PAN Card", "ABCDEXXXXF", _hash_val("8190"), "pan_arjun.pdf", 1, 0,
            "HN-CAP-904", 690, 1, "Neha Malhotra", "+91-XXXX-1182",
            "Engineering mentor helping students & elders in Central Delhi.", now,
        ),
        (
            "Sunita Devi", "helper", "HN-CAP-905", captain_pw, "female",
            "9811009234", "+91-XXXX-9234", _hash_val("9811009234"), "sunita.devi@humannet.in",
            "India", "Delhi", "Central Delhi", "Delhi", "110055", 28.6340, 77.2135, "Paharganj, Delhi", 1,
            json.dumps(["Hindi", "Bhojpuri"]),
            json.dumps(["elder_care", "first_aid", "medicine_pickup", "female_companion"]),
            json.dumps(["ASHA Health Worker ID", "First Aid Trained", "Police Clearance"]),
            "7:00 AM - 10:00 PM", 1, 4.94, 71, 2.5, 98.6, 1, 1, 1, "Aadhaar + ASHA ID", "XXXX-XXXX-9234", _hash_val("9234"), "asha_sunita.pdf", 1, 1,
            "HN-CAP-905", 1630, 1, "Mohan Lal", "+91-XXXX-7410",
            "ASHA community health Captain in Paharganj, Delhi.", now,
        ),
        (
            "Imran Qureshi", "helper", "HN-CAP-906", captain_pw, "male",
            "9811001148", "+91-XXXX-1148", _hash_val("9811001148"), "imran.q@humannet.in",
            "India", "Delhi", "New Delhi", "Delhi", "110002", 28.6095, 77.2290, "Pragati Maidan, Delhi", 1,
            json.dumps(["Hindi", "Urdu", "English"]),
            json.dumps(["repair", "plumbing", "electrical", "sign_language", "wheelchair_assist"]),
            json.dumps(["ITI Trade Certificate", "Sign Language Level-2", "Govt ID Verified"]),
            "8:00 AM - 8:00 PM", 1, 4.83, 38, 4.1, 95.2, 1, 1, 1, "Aadhaar-Masked", "XXXX-XXXX-1148", _hash_val("1148"), "aadhaar_imran.pdf", 1, 1,
            "HN-CAP-906", 880, 1, "Farhan Qureshi", "+91-XXXX-5023",
            "Certified technician & Level-2 Sign Language interpreter in Delhi.", now,
        ),
        # BANARAS (VARANASI) Verified Captains & Requester
        (
            "Dr. Alok Tiwari", "responder", "HN-CAP-907", captain_pw, "male",
            "9811009901", "+91-XXXX-9901", _hash_val("9811009901"), "alok.tiwari@humannet.in",
            "India", "Uttar Pradesh", "Varanasi", "Banaras", "221005", 25.2820, 82.9913, "Lanka / BHU Gate, Banaras", 1,
            json.dumps(["Hindi", "Bhojpuri", "English"]),
            json.dumps(["first_aid", "elder_care", "medical_support", "disaster_relief"]),
            json.dumps(["BHU First-Aid Cert", "Govt ID Verified", "Police Clearance"]),
            "Always On-Call (Banaras)", 1, 4.95, 58, 2.4, 98.9, 1, 1, 1, "Aadhaar + Medical ID", "XXXX-XXXX-9901", _hash_val("9901"), "bhu_id_alok.pdf", 1, 1,
            "HN-CAP-907", 1520, 1, "Vikas Tiwari", "+91-XXXX-4401",
            "Banaras (Varanasi) medical responder stationed near Lanka & BHU Trauma Center.", now,
        ),
        (
            "Shalini Pandey", "responder", "HN-CAP-908", captain_pw, "female",
            "9811009902", "+91-XXXX-9902", _hash_val("9811009902"), "shalini.pandey@humannet.in",
            "India", "Uttar Pradesh", "Varanasi", "Banaras", "221010", 25.3109, 82.9870, "Sigra, Banaras", 1,
            json.dumps(["Hindi", "Bhojpuri", "English"]),
            json.dumps(["elder_care", "first_aid", "female_companion", "meal_support", "form_help"]),
            json.dumps(["Red Cross First Aid", "Aadhaar Verified", "Police Clearance"]),
            "6:00 AM - 10:30 PM", 1, 4.93, 49, 2.7, 98.4, 1, 1, 1, "Aadhaar-Masked", "XXXX-XXXX-9902", _hash_val("9902"), "aadhaar_shalini.pdf", 1, 1,
            "HN-CAP-908", 1310, 1, "Anil Pandey", "+91-XXXX-4402",
            "Verified female safety companion & geriatric caregiver in Sigra, Banaras.", now,
        ),
        (
            "Raghavendra Singh", "helper", "HN-CAP-909", captain_pw, "male",
            "9811009903", "+91-XXXX-9903", _hash_val("9811009903"), "raghav.bns@humannet.in",
            "India", "Uttar Pradesh", "Varanasi", "Banaras", "221005", 25.2906, 83.0055, "Assi Ghat, Banaras", 1,
            json.dumps(["Hindi", "Bhojpuri", "English"]),
            json.dumps(["driving", "transport", "first_aid", "repair", "study_buddy"]),
            json.dumps(["Driving License", "Selfie Liveness", "Police Clearance"]),
            "7:00 AM - 11:00 PM", 1, 4.86, 36, 3.2, 96.8, 1, 1, 1, "Driving License", "UP-65-XXXX-9903", _hash_val("9903"), "dl_raghav.pdf", 1, 1,
            "HN-CAP-909", 940, 1, "Manoj Singh", "+91-XXXX-4403",
            "Assi Ghat & Dashashwamedh area responder with wheelchair-ready transport.", now,
        ),
        (
            "Suman Mishra", "requester", "HN-REQ-103", user_pw, "female",
            "9811009910", "+91-XXXX-9910", _hash_val("9811009910"), "suman.mishra@example.in",
            "India", "Uttar Pradesh", "Varanasi", "Banaras", "221001", 25.3025, 82.9945, "Godowlia / Sigra, Banaras", 1,
            json.dumps(["Hindi", "Bhojpuri"]), json.dumps([]), json.dumps([]),
            "24x7 Resident", 1, 4.9, 3, 4.0, 98.0, 1, 1, 1, "Aadhaar-Masked", "XXXX-XXXX-9910", _hash_val("9910"), "aadhaar_suman.pdf", 1, 0,
            "HN-REQ-103", 60, 1, "Rajesh Mishra", "+91-XXXX-9911",
            "Banaras resident caring for elderly parents near Godowlia.", now,
        ),
        # Authority / Community Admin
        (
            "Meera Joshi (NGO Admin)", "community_admin", "HN-ADM-001", admin_pw, "female",
            "9811000001", "+91-XXXX-0001", _hash_val("9811000001"), "admin@humannet.in",
            "India", "Delhi", "New Delhi", "Delhi", "110001", 28.6250, 77.2160, "CP Civic Center, Delhi", 1,
            json.dumps(["Hindi", "English"]),
            json.dumps(["crisis_coordination", "shelter_management"]),
            json.dumps(["NDMA Volunteer Lead", "Govt ID Verified"]),
            "24x7 Command Center", 1, 5.0, 110, 1.5, 100.0, 1, 1, 1, "Official ID", "ADM-XXXX-001", _hash_val("0001"), "official_meera.pdf", 1, 1,
            "HN-ADM-001", 3200, 1, "NDMA Desk", "+91-1078-RELAY",
            "Municipal & NGO Safety Command Administrator.", now,
        ),
    ]


SEED_RESOURCES: list[tuple] = [
        # Delhi Community Resources
        ("Ram Manohar Lohia Hospital Emergency", "clinic", "India", "Delhi", "New Delhi", "Delhi", "110001", 28.6256, 77.2022, "Baba Kharak Singh Marg, New Delhi", "011-23404286", 1, "Open - Emergency Ready"),
        ("Red Cross Blood Bank Central", "blood_bank", "India", "Delhi", "New Delhi", "Delhi", "110001", 28.6211, 77.2116, "1 Red Cross Road, Sansad Marg", "011-23711551", 1, "All Major Groups Available"),
        ("CP Night Shelter & Relief Hub", "shelter", "India", "Delhi", "New Delhi", "Delhi", "110001", 28.6328, 77.2197, "Outer Circle, Connaught Place", "011-23412200", 1, "42 Beds Open"),
        ("Janpath 24x7 Jan Aushadhi Pharmacy", "pharmacy", "India", "Delhi", "New Delhi", "Delhi", "110001", 28.6238, 77.2188, "Janpath Lane, New Delhi", "011-23328891", 1, "Stocked"),
        ("Connaught Place Police Station", "police", "India", "Delhi", "New Delhi", "Delhi", "110001", 28.6304, 77.2177, "Sansad Marg, Connaught Place", "112", 1, "Active Patrol"),
        ("Mandi House Community Food Bank", "food_bank", "India", "Delhi", "New Delhi", "Delhi", "110001", 28.6174, 77.2321, "Tansen Marg, Mandi House", "011-23384410", 0, "180 Meal Packs"),
        ("Patel Chowk Cooling & Hydration Center", "cooling_center", "India", "Delhi", "New Delhi", "Delhi", "110001", 28.6194, 77.2132, "Metro Gate 2 Plaza", "011-23745512", 0, "Open 8AM-8PM"),
        ("HumanNet Solar Help Kiosk #04", "kiosk", "India", "Delhi", "New Delhi", "Delhi", "110001", 28.6289, 77.2152, "Palika Bazaar North Gate", "SMS: 56767", 1, "Online + Solar 94%"),
        # Banaras (Varanasi) Community Resources
        ("BHU Sir Sunderlal & Trauma Center", "clinic", "India", "Uttar Pradesh", "Varanasi", "Banaras", "221005", 25.2747, 82.9990, "Lanka, Banaras (Varanasi)", "0542-2309412", 1, "24x7 Trauma Ready"),
        ("Varanasi Central Blood Bank (Kabir Chaura)", "blood_bank", "India", "Uttar Pradesh", "Varanasi", "Banaras", "221001", 25.3186, 83.0056, "Kabir Chaura, Banaras", "0542-2401211", 1, "All Groups Stocked"),
        ("Dashashwamedh Police Help Booth", "police", "India", "Uttar Pradesh", "Varanasi", "Banaras", "221001", 25.3071, 83.0103, "Dashashwamedh Road, Banaras", "112", 1, "24x7 Ghat Patrol"),
        ("Lanka 24x7 Jan Aushadhi Pharmacy", "pharmacy", "India", "Uttar Pradesh", "Varanasi", "Banaras", "221005", 25.2804, 82.9958, "Lanka Crossing, Banaras", "0542-2367711", 1, "Open 24x7"),
        ("Sigra Night Shelter & Relief Hub", "shelter", "India", "Uttar Pradesh", "Varanasi", "Banaras", "221010", 25.3135, 82.9855, "Sigra Stadium Road, Banaras", "0542-2224490", 1, "56 Beds Open"),
        ("Assi Ghat Solar Help Kiosk #12", "kiosk", "India", "Uttar Pradesh", "Varanasi", "Banaras", "221005", 25.2896, 83.0067, "Assi Ghat Promenade, Banaras", "SMS: 56767", 1, "Online + Solar 97%"),
    ]


def _build_seed_requests(now: str) -> list[tuple]:
    return [
        (
            2, None, "Ananya Sharma",
            "Mujhe exam se pehle calculus aur statistics samajhne ke liye 1 ghante ki study help chahiye.",
            "web", "study_help", json.dumps(["Exam revision", "Concept explanation"]),
            "normal", "GREEN", 18.0, json.dumps(["Standard low-risk educational assistance"]),
            json.dumps(["teaching", "study_buddy"]), "Hindi/English", json.dumps([]), 0, 5.0,
            "India", "Delhi", "New Delhi", "Delhi", "110001", 1, 28.6185, 77.2110, "Mandi House, Delhi", 60, "COMPLETED", 6,
            "", "", 0, 1, "SHARE-MND-101", 28.6185, 77.2110, json.dumps([[28.6160, 77.2045], [28.6185, 77.2110]]),
            now, "OK", 0.93, "HumanNet-Hybrid-AI", now, now,
        ),
        (
            1, 1, "Kamla Devi (70 yrs)",
            "Meri 70 saal ki dadi ghar par akeeli hain. Aaj shaam ko koi 1 ghante ke liye khana aur dawai check kar sakta hai?",
            "whatsapp", "elderly_care", json.dumps(["Meal support", "Medication reminder", "Wellness check"]),
            "urgent", "ORANGE", 64.0, json.dumps(["Vulnerable senior citizen (70+ yrs)", "Home visit requires verified helper"]),
            json.dumps(["elder_care", "meal_support"]), "Hindi/English", json.dumps(["female_helper"]), 1, 4.0,
            "India", "Delhi", "New Delhi", "Delhi", "110001", 1, 28.6280, 77.2185, "Connaught Place, Delhi", 60, "OPEN", None,
            "", "", 0, 0, "SHARE-CP-202", None, None, json.dumps([]),
            "", "OK", 0.95, "HumanNet-Hybrid-AI", now, now,
        ),
    ]


def seed_database(conn: sqlite3.Connection) -> None:
    """Populate multi-city Captains, Requesters, Admin, Community Resources, and sample missions."""
    if conn.execute("SELECT COUNT(*) FROM users").fetchone()[0] > 0:
        return

    now = utc_now()
    conn.executemany(
        """
        INSERT INTO users (
            name, role, humannet_code, password_hash, gender,
            phone_raw, phone_masked, phone_hash, email,
            country, state, district, city, pincode, lat, lng, area_name, gps_enabled,
            languages, skills, certifications, availability_window, is_available,
            trust_score, completed_requests, response_time_min, reliability_pct,
            phone_verified, email_verified, gov_id_verified, gov_id_type,
            gov_id_number_masked, gov_id_hash, gov_id_doc_name,
            selfie_verified, police_verified, safety_tag_id, karma_points,
            safety_gear_checked, emergency_contact_name, emergency_contact_phone, bio, created_at
        ) VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?)
        """,
        _build_seed_users(now),
    )
    conn.executemany(
        """
        INSERT INTO community_resources (name, category, country, state, district, city, pincode, lat, lng, address, phone, open_24x7, capacity_status)
        VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?)
        """,
        SEED_RESOURCES,
    )
    conn.executemany(
        """
        INSERT INTO help_requests (
            requester_id, guardian_id, beneficiary_name, raw_text, channel, need_type, tasks,
            urgency_level, risk_tier, risk_score, risk_reasons, skills_required,
            language_preference, accessibility_needs, female_helper_preferred, radius_km,
            country, state, district, city, pincode, gps_enabled, lat, lng, area_name, duration_minutes, status, assigned_helper_id,
            start_pin_hash, start_pin_plain, pin_attempts, pin_verified, live_share_token,
            helper_lat, helper_lng, captain_gps_history, last_checkin_at, checkin_status,
            ai_confidence, ai_provider, created_at, updated_at
        ) VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?)
        """,
        _build_seed_requests(now),
    )
