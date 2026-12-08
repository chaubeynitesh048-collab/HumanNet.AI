# HumanNet.AI System Architecture

## 1. Layered Design
```
Templates / Modular UI (index.html + style.css + gps-nav.js / app.js / auth.js / maps.js / missions.js)
        │
        ▼
Modular Flask REST API (humannet/routes/ — shared.py, auth_routes.py, request_routes.py, helper_routes.py, community_routes.py)
        ├── Hybrid AI Pipeline (humannet/ai/)
        │     ├── NeedInterpreterAI   (Precomputed TF-IDF Cosine + Hinglish Slot Extractor + Optional LLM via llm_client.py)
        │     ├── RiskUrgencyAI       (Green / Yellow / Orange / Red Triage & Escalation)
        │     ├── MatchmakingAI       (Haversine + SQL Bounding-Box Prefilter + Safety-Weighted Ranking)
        │     ├── SafetyGuardianAI    (Compiled-Regex OTP Phishing, Cash Scam, Harassment & Phone Masking)
        │     └── HumanNetAssistantAI (Area-Aware First-Aid, Captains & PIN Assistant)
        └── Domain & Security Services (humannet/services/)
              ├── AuthService         (Locked Role Portals, Scrypt/PBKDF2 Hashing, OTP Password Reset)
              ├── SecurityService     (4-Digit Start-PIN, Verification Tiers, Live GPS Trail, SOS)
              ├── RequestService      (Captain SMS Alerts, Acceptance, Masked Chat, Trust/Karma)
              ├── LocationService     (LRU-Cached Geocoding, OSRM Routing & SQL Bounding-Box Filtering)
              ├── SMSGatewayService   (Zero-Internet 160-char GSM Dispatch)
              └── AnalyticsService    (SQL-Aggregated Authority Hotspots, Resource Gaps & Reports)
        │
        ▼
Indexed SQLite Persistence (humannet/database.py + humannet/seed.py)
```

## 2. Bidirectional SMS & 4-Digit Start-Help PIN Flow
1. Requester creates a request (`POST /api/requests`) → AI triages risk & ranks Captains → outbound SMS alerts are sent to nearby matched Captains.
2. Captain accepts the duty (`POST /api/requests/<id>/accept`) → `SecurityService.generate_start_pin()` creates a 4-digit PIN (stored as HMAC-SHA256) and sends it via SMS to the Requester.
3. All `GET /api/requests` responses for `helper`/`responder` roles omit `start_pin`.
4. Upon doorstep arrival, the Captain submits the PIN (`POST /api/requests/<id>/verify-pin`) → work transitions to `IN_PROGRESS` and SafeStart SMS is sent. After `5` failed attempts, the session locks (`423`) and logs a `CRITICAL` `PIN_BRUTE_FORCE` report.
