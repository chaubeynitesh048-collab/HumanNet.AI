# HumanNet.AI — AI + Real Human Help Network

> **HumanNet: AI finds the right human, at the right time, when it matters most.**

HumanNet is an AI-driven hyperlocal mutual-aid, verified community help, and emergency-response platform. When an AI assistant alone is not enough—such as an elderly fall at home, a solo traveler needing a safe companion, an urgent hospital trip, exam help, or a local disaster—HumanNet understands the need, triages life-safety risk, dispatches SMS alerts to nearby verified Captains, and protects every session with **HumanNet Field Shield** zero-trust security.

---

## Key Features

### 1. Locked Role-Based Authentication & Profile Security (`humannet/services/auth_service.py`)
- **Portal Gate on Launch**: Users sign in specifically as **Requester / Family Guardian** (Mobile + Name + Password, with Sign Up & OTP Forgot Password), **Captain / Verified Responder** (Unique HumanNet Code + Mobile + Password), or **Authority Admin** (Authority Code + Mobile + Password).
- **Strict Access Control**:
  - Requesters can only access their own requests/Family Circle feeds and are blocked (`403`) from Captain controls and Authority telemetry.
  - Captains can accept duty alerts, stream live GPS, and enter the doorstep PIN, while being strictly prevented (`403`) from modifying other Captains' profiles, seeing the Requester's secret PIN, or opening the Authority dashboard.
  - Passwords are stored using PBKDF2/Werkzeug hashes; phone numbers stay masked (`+91-XXXX-XXXX`) in all API responses.

### 2. Hybrid Multilingual AI Engine (`humannet/ai/`)
- **Need Understanding AI (`need_interpreter.py`)**: Multilingual TF-IDF Cosine Similarity + Hindi/Hinglish/English slot extraction + optional **Gemini / OpenAI** LLM enrichment.
- **Risk & Urgency Triage AI (`risk_triage.py`)**: Classifies requests into **GREEN / YELLOW / ORANGE / RED** tiers with automated Red emergency escalation.
- **Matchmaking AI (`matchmaking.py`)**: Haversine geospatial ranking implementing:
  $$\text{MatchScore} = w_1(\text{Distance}) + w_2(\text{Skill}) + w_3(\text{Availability}) + w_4(\text{Trust}) + w_5(\text{Language}) + w_6(\text{Safety})$$
- **Safety Guardian AI (`safety_guardian.py`)**: Real-time chat & request scanner blocking OTP/Start-PIN phishing, advance cash/UPI scams, harassment, and prohibited tasks while auto-masking phone numbers.

### 3. Bidirectional SMS Dispatch, 4-Digit PIN & Real GPS Tracking (`humannet/services/security.py`)
- **Request → Captain SMS Alert**: Creating a request immediately dispatches SMS alerts to the top matched nearby verified Captains.
- **Captain Accept → Requester 4-Digit PIN SMS**: Accepting a request generates a cryptographic 4-digit Start-Help PIN and sends it via SMS to the Requester (hidden from the Captain).
- **Doorstep PIN Verification**: The Captain enters the 4-digit PIN upon physical arrival (`5` max attempts before auto-lock & security report) to enable `IN_PROGRESS` active help.
- **Real Leaflet Street GPS & SOS Mode**: Live street map with Captain GPS trail polyline, distance/ETA telemetry, browser `navigator.geolocation`, and 1-tap Red SOS escalation (notifying responders, Family Circle, 112/108/100, and nearest clinics/police) with de-escalation support.

---

## Demo Credentials (Pre-Seeded)
- **Requester / Family Guardian**: Mobile `9811004102` | Password `User@123` (or create your own via Sign Up)
- **Verified Captain (Medical Responder)**: Code `HN-CAP-901` | Mobile `9811003011` | Password `Captain@123`
- **Authority Admin**: Code `HN-ADM-001` | Mobile `9811000001` | Password `Admin@123`

---

## Quick Start in VS Code

1. Open the `HumanNet.AI` folder in **VS Code**.
2. Install dependencies (if not already installed):
   ```bash
   pip install -r requirements.txt
   ```
3. Run the app:
   ```bash
   python run.py
   ```
   Or press **F5** using `.vscode/launch.json`, then open **http://127.0.0.1:5000**.
4. Run the full `pytest` suite:
   ```bash
   python -m pytest -v
   ```
