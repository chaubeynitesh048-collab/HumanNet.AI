"""Global & Pan-India Location, Geocoding, Reverse-GPS & Area-Isolation Service."""

from __future__ import annotations

import json
import re
import urllib.error
import urllib.parse
import urllib.request
from typing import Any

from humannet.ai.matchmaking import haversine_km


# Comprehensive offline lookup for major Indian cities/districts/capitals + coordinates
# Used as instant zero-latency fallback when offline; Nominatim enriches any address worldwide when online.
INDIA_LOCATION_HUBS: dict[str, dict[str, Any]] = {
    "delhi": {"city": "Delhi", "district": "New Delhi", "state": "Delhi", "country": "India", "pincode": "110001", "lat": 28.6280, "lng": 77.2185, "area": "Connaught Place, New Delhi"},
    "new delhi": {"city": "Delhi", "district": "New Delhi", "state": "Delhi", "country": "India", "pincode": "110001", "lat": 28.6139, "lng": 77.2090, "area": "Central Delhi"},
    "banaras": {"city": "Banaras", "district": "Varanasi", "state": "Uttar Pradesh", "country": "India", "pincode": "221001", "lat": 25.3025, "lng": 82.9945, "area": "Godowlia / Sigra, Banaras"},
    "varanasi": {"city": "Banaras", "district": "Varanasi", "state": "Uttar Pradesh", "country": "India", "pincode": "221001", "lat": 25.3025, "lng": 82.9945, "area": "Godowlia / Sigra, Varanasi"},
    "lucknow": {"city": "Lucknow", "district": "Lucknow", "state": "Uttar Pradesh", "country": "India", "pincode": "226001", "lat": 26.8467, "lng": 80.9462, "area": "Hazratganj, Lucknow"},
    "mumbai": {"city": "Mumbai", "district": "Mumbai City", "state": "Maharashtra", "country": "India", "pincode": "400001", "lat": 19.0760, "lng": 72.8777, "area": "Dadar / Fort, Mumbai"},
    "bengaluru": {"city": "Bengaluru", "district": "Bengaluru Urban", "state": "Karnataka", "country": "India", "pincode": "560001", "lat": 12.9716, "lng": 77.5946, "area": "MG Road, Bengaluru"},
    "bangalore": {"city": "Bengaluru", "district": "Bengaluru Urban", "state": "Karnataka", "country": "India", "pincode": "560001", "lat": 12.9716, "lng": 77.5946, "area": "MG Road, Bengaluru"},
    "hyderabad": {"city": "Hyderabad", "district": "Hyderabad", "state": "Telangana", "country": "India", "pincode": "500001", "lat": 17.3850, "lng": 78.4867, "area": "Abids, Hyderabad"},
    "chennai": {"city": "Chennai", "district": "Chennai", "state": "Tamil Nadu", "country": "India", "pincode": "600001", "lat": 13.0827, "lng": 80.2707, "area": "George Town, Chennai"},
    "kolkata": {"city": "Kolkata", "district": "Kolkata", "state": "West Bengal", "country": "India", "pincode": "700001", "lat": 22.5726, "lng": 88.3639, "area": "Esplanade, Kolkata"},
    "pune": {"city": "Pune", "district": "Pune", "state": "Maharashtra", "country": "India", "pincode": "411001", "lat": 18.5204, "lng": 73.8567, "area": "Shivajinagar, Pune"},
    "jaipur": {"city": "Jaipur", "district": "Jaipur", "state": "Rajasthan", "country": "India", "pincode": "302001", "lat": 26.9124, "lng": 75.7873, "area": "MI Road, Jaipur"},
    "ahmedabad": {"city": "Ahmedabad", "district": "Ahmedabad", "state": "Gujarat", "country": "India", "pincode": "380001", "lat": 23.0225, "lng": 72.5714, "area": "Lal Darwaja, Ahmedabad"},
    "patna": {"city": "Patna", "district": "Patna", "state": "Bihar", "country": "India", "pincode": "800001", "lat": 25.5941, "lng": 85.1376, "area": "Gandhi Maidan, Patna"},
    "bhopal": {"city": "Bhopal", "district": "Bhopal", "state": "Madhya Pradesh", "country": "India", "pincode": "462001", "lat": 23.2599, "lng": 77.4126, "area": "MP Nagar, Bhopal"},
    "indore": {"city": "Indore", "district": "Indore", "state": "Madhya Pradesh", "country": "India", "pincode": "452001", "lat": 22.7196, "lng": 75.8577, "area": "Rajwada, Indore"},
    "chandigarh": {"city": "Chandigarh", "district": "Chandigarh", "state": "Chandigarh", "country": "India", "pincode": "160001", "lat": 30.7333, "lng": 76.7794, "area": "Sector 17, Chandigarh"},
    "kanpur": {"city": "Kanpur", "district": "Kanpur Nagar", "state": "Uttar Pradesh", "country": "India", "pincode": "208001", "lat": 26.4499, "lng": 80.3319, "area": "Civil Lines, Kanpur"},
    "prayagraj": {"city": "Prayagraj", "district": "Prayagraj", "state": "Uttar Pradesh", "country": "India", "pincode": "211001", "lat": 25.4358, "lng": 81.8463, "area": "Civil Lines, Prayagraj"},
    "allahabad": {"city": "Prayagraj", "district": "Prayagraj", "state": "Uttar Pradesh", "country": "India", "pincode": "211001", "lat": 25.4358, "lng": 81.8463, "area": "Civil Lines, Prayagraj"},
    "agra": {"city": "Agra", "district": "Agra", "state": "Uttar Pradesh", "country": "India", "pincode": "282001", "lat": 27.1767, "lng": 78.0081, "area": "Sadar Bazaar, Agra"},
    "noida": {"city": "Noida", "district": "Gautam Buddha Nagar", "state": "Uttar Pradesh", "country": "India", "pincode": "201301", "lat": 28.5355, "lng": 77.3910, "area": "Sector 18, Noida"},
    "gurugram": {"city": "Gurugram", "district": "Gurugram", "state": "Haryana", "country": "India", "pincode": "122001", "lat": 28.4595, "lng": 77.0266, "area": "Cyber City, Gurugram"},
    "gurgaon": {"city": "Gurugram", "district": "Gurugram", "state": "Haryana", "country": "India", "pincode": "122001", "lat": 28.4595, "lng": 77.0266, "area": "Cyber City, Gurugram"},
    "surat": {"city": "Surat", "district": "Surat", "state": "Gujarat", "country": "India", "pincode": "395001", "lat": 21.1702, "lng": 72.8311, "area": "Athwa, Surat"},
    "nagpur": {"city": "Nagpur", "district": "Nagpur", "state": "Maharashtra", "country": "India", "pincode": "440001", "lat": 21.1458, "lng": 79.0882, "area": "Sitabuldi, Nagpur"},
    "ranchi": {"city": "Ranchi", "district": "Ranchi", "state": "Jharkhand", "country": "India", "pincode": "834001", "lat": 23.3441, "lng": 85.3096, "area": "Main Road, Ranchi"},
    "guwahati": {"city": "Guwahati", "district": "Kamrup Metropolitan", "state": "Assam", "country": "India", "pincode": "781001", "lat": 26.1445, "lng": 91.7362, "area": "Pan Bazaar, Guwahati"},
    "bhubaneswar": {"city": "Bhubaneswar", "district": "Khordha", "state": "Odisha", "country": "India", "pincode": "751001", "lat": 20.2961, "lng": 85.8245, "area": "Master Canteen, Bhubaneswar"},
    "kochi": {"city": "Kochi", "district": "Ernakulam", "state": "Kerala", "country": "India", "pincode": "682001", "lat": 9.9312, "lng": 76.2673, "area": "Ernakulam, Kochi"},
    "thiruvananthapuram": {"city": "Thiruvananthapuram", "district": "Thiruvananthapuram", "state": "Kerala", "country": "India", "pincode": "695001", "lat": 8.5241, "lng": 76.9366, "area": "Statue Junction, Trivandrum"},
    "dehradun": {"city": "Dehradun", "district": "Dehradun", "state": "Uttarakhand", "country": "India", "pincode": "248001", "lat": 30.3165, "lng": 78.0322, "area": "Clock Tower, Dehradun"},
    "shimla": {"city": "Shimla", "district": "Shimla", "state": "Himachal Pradesh", "country": "India", "pincode": "171001", "lat": 31.1048, "lng": 77.1734, "area": "Mall Road, Shimla"},
    "amritsar": {"city": "Amritsar", "district": "Amritsar", "state": "Punjab", "country": "India", "pincode": "143001", "lat": 31.6340, "lng": 74.8723, "area": "Hall Bazaar, Amritsar"},
    "srinagar": {"city": "Srinagar", "district": "Srinagar", "state": "Jammu and Kashmir", "country": "India", "pincode": "190001", "lat": 34.0837, "lng": 74.7973, "area": "Lal Chowk, Srinagar"},
    "raipur": {"city": "Raipur", "district": "Raipur", "state": "Chhattisgarh", "country": "India", "pincode": "492001", "lat": 21.2514, "lng": 81.6296, "area": "Shastri Chowk, Raipur"},
    "visakhapatnam": {"city": "Visakhapatnam", "district": "Visakhapatnam", "state": "Andhra Pradesh", "country": "India", "pincode": "530001", "lat": 17.6868, "lng": 83.2185, "area": "MVP Colony, Visakhapatnam"},
}


def normalize_pincode(pincode: str | None) -> str:
    """Clean and normalize postal/PIN code string."""
    raw = re.sub(r"\s+", "", str(pincode or "").strip())
    return raw[:12]


def validate_location_fields(payload: dict[str, Any], require_full: bool = False) -> tuple[bool, str]:
    """Validate country, state, district, pincode and coordinates when provided."""
    country = str(payload.get("country") or "").strip()
    state = str(payload.get("state") or "").strip()
    district = str(payload.get("district") or "").strip()
    pincode = normalize_pincode(payload.get("pincode"))

    if require_full:
        if not country or not state or not district or not pincode:
            return False, "Country, State, District, and Pincode are all required."
    if pincode and country.lower() in ("", "india") and not re.fullmatch(r"\d{6}", pincode):
        return False, "Indian Pincode must be exactly 6 digits (e.g., 221001 or 110001)."

    lat = payload.get("lat")
    lng = payload.get("lng")
    if lat is not None and lng is not None:
        try:
            f_lat, f_lng = float(lat), float(lng)
        except (TypeError, ValueError):
            return False, "Invalid GPS latitude/longitude values."
        if not (-90.0 <= f_lat <= 90.0 and -180.0 <= f_lng <= 180.0):
            return False, "GPS coordinates out of valid geographic range."
    return True, ""


def _nominatim_get(url: str) -> dict[str, Any] | list[Any] | None:
    """Query OpenStreetMap Nominatim with short timeout; return None when offline/blocked."""
    try:
        req = urllib.request.Request(
            url,
            headers={"User-Agent": "HumanNet.AI/2.2 (hyperlocal-safety-app)"},
            method="GET",
        )
        with urllib.request.urlopen(req, timeout=3.5) as resp:
            return json.loads(resp.read().decode("utf-8"))
    except (urllib.error.URLError, ValueError, TimeoutError, OSError):
        return None


def reverse_geocode_coords(lat: float, lng: float) -> dict[str, Any]:
    """Resolve exact GPS coordinates to Country, State, District, City, Pincode & Area."""
    url = (
        "https://nominatim.openstreetmap.org/reverse?"
        + urllib.parse.urlencode({
            "format": "jsonv2",
            "lat": f"{lat:.6f}",
            "lon": f"{lng:.6f}",
            "addressdetails": 1,
            "zoom": 18,
        })
    )
    data = _nominatim_get(url)
    if isinstance(data, dict) and data.get("address"):
        addr = data["address"]
        city = (
            addr.get("city")
            or addr.get("town")
            or addr.get("village")
            or addr.get("municipality")
            or addr.get("county")
            or addr.get("state_district")
            or "Local GPS Zone"
        )
        if city.lower() in ("varanasi", "kashi"):
            city = "Banaras"
        district = addr.get("state_district") or addr.get("county") or addr.get("city_district") or city
        state = addr.get("state") or addr.get("region") or ""
        country = addr.get("country") or "India"
        pincode = normalize_pincode(addr.get("postcode") or "")
        suburb = addr.get("suburb") or addr.get("neighbourhood") or addr.get("road") or addr.get("quarter") or ""
        area_name = f"{suburb}, {city}" if suburb and suburb.lower() != city.lower() else f"{city}, {state or country}"
        return {
            "country": country,
            "state": state or district,
            "district": district,
            "city": city,
            "pincode": pincode,
            "area_name": area_name.strip(", "),
            "lat": round(lat, 6),
            "lng": round(lng, 6),
            "source": "osm_nominatim",
        }

    # Offline fallback: nearest known hub within 45 km
    best_hub = None
    best_dist = 45.0
    for key, hub in INDIA_LOCATION_HUBS.items():
        if key == "varanasi":
            continue
        d = haversine_km(lat, lng, hub["lat"], hub["lng"])
        if d <= best_dist:
            best_dist = d
            best_hub = hub

    if best_hub:
        return {
            "country": best_hub["country"],
            "state": best_hub["state"],
            "district": best_hub["district"],
            "city": best_hub["city"],
            "pincode": best_hub["pincode"],
            "area_name": f"{best_hub['area']} (GPS)",
            "lat": round(lat, 6),
            "lng": round(lng, 6),
            "source": "offline_hub_match",
        }

    return {
        "country": "India",
        "state": "GPS Tracked State",
        "district": "GPS Tracked District",
        "city": f"GPS ({lat:.3f}, {lng:.3f})",
        "pincode": "",
        "area_name": f"Live GPS ({lat:.4f}, {lng:.4f})",
        "lat": round(lat, 6),
        "lng": round(lng, 6),
        "source": "raw_gps",
    }


def forward_geocode_address(
    country: str = "India",
    state: str = "",
    district: str = "",
    city: str = "",
    pincode: str = "",
) -> dict[str, Any]:
    """Resolve Country/State/District/City/Pincode into coordinates and normalized fields."""
    clean_country = (country or "India").strip() or "India"
    clean_state = (state or "").strip()
    clean_district = (district or "").strip()
    clean_city = (city or "").strip()
    clean_pin = normalize_pincode(pincode)

    # Check offline hub dictionary first for instant lookup on known cities/districts
    for candidate_key in (clean_city.lower(), clean_district.lower()):
        if candidate_key and candidate_key in INDIA_LOCATION_HUBS:
            hub = INDIA_LOCATION_HUBS[candidate_key]
            # If user didn't pass explicit pincode/state, fill from hub; otherwise keep user's exact inputs
            return {
                "country": clean_country,
                "state": clean_state or hub["state"],
                "district": clean_district or hub["district"],
                "city": hub["city"] if candidate_key in ("banaras", "varanasi", "delhi", "new delhi") else (clean_city or hub["city"]),
                "pincode": clean_pin or hub["pincode"],
                "area_name": f"{clean_city or clean_district or hub['city']}, {clean_state or hub['state']}",
                "lat": hub["lat"],
                "lng": hub["lng"],
                "source": "offline_hub",
            }

    # Try online Nominatim forward geocoding for any town/village/district/pincode worldwide
    query_parts = [p for p in (clean_city, clean_district, clean_state, clean_pin, clean_country) if p]
    if query_parts:
        url = (
            "https://nominatim.openstreetmap.org/search?"
            + urllib.parse.urlencode({"format": "jsonv2", "q": ", ".join(query_parts), "limit": 1, "addressdetails": 1})
        )
        results = _nominatim_get(url)
        if isinstance(results, list) and results:
            hit = results[0]
            try:
                lat = round(float(hit["lat"]), 6)
                lng = round(float(hit["lon"]), 6)
                return {
                    "country": clean_country,
                    "state": clean_state or clean_district,
                    "district": clean_district or clean_city,
                    "city": clean_city or clean_district or clean_pin,
                    "pincode": clean_pin,
                    "area_name": ", ".join([p for p in (clean_city or clean_district, clean_state) if p]) or clean_country,
                    "lat": lat,
                    "lng": lng,
                    "source": "osm_nominatim",
                }
            except (KeyError, TypeError, ValueError):
                pass

    # Deterministic pincode/string fallback coordinates inside India so distinct districts don't collide
    seed_str = f"{clean_country}:{clean_state}:{clean_district}:{clean_city}:{clean_pin}".lower()
    h = sum(ord(ch) * (idx + 1) for idx, ch in enumerate(seed_str))
    lat = round(20.5 + (h % 1100) / 100.0, 6)
    lng = round(73.0 + ((h // 7) % 1400) / 100.0, 6)
    display_city = clean_city or clean_district or clean_state or "Local Zone"
    return {
        "country": clean_country,
        "state": clean_state or display_city,
        "district": clean_district or display_city,
        "city": display_city,
        "pincode": clean_pin,
        "area_name": f"{display_city}, {clean_state or clean_country}",
        "lat": lat,
        "lng": lng,
        "source": "deterministic_fallback",
    }


def is_in_same_area(
    user_loc: dict[str, Any],
    target_loc: dict[str, Any],
    max_radius_km: float = 25.0,
) -> bool:
    """Strict area isolation check: returns True ONLY if target is in user's local GPS area/district/pincode."""
    try:
        u_lat = float(user_loc.get("lat"))
        u_lng = float(user_loc.get("lng"))
        t_lat = float(target_loc.get("lat"))
        t_lng = float(target_loc.get("lng"))
        if haversine_km(u_lat, u_lng, t_lat, t_lng) <= max_radius_km:
            return True
    except (TypeError, ValueError):
        pass

    u_pin = normalize_pincode(user_loc.get("pincode"))
    t_pin = normalize_pincode(target_loc.get("pincode"))
    if u_pin and t_pin and u_pin == t_pin:
        return True

    u_dist = str(user_loc.get("district") or "").strip().lower()
    t_dist = str(target_loc.get("district") or "").strip().lower()
    u_state = str(user_loc.get("state") or "").strip().lower()
    t_state = str(target_loc.get("state") or "").strip().lower()
    if u_dist and t_dist and u_dist == t_dist and (not u_state or not t_state or u_state == t_state):
        return True

    u_city = str(user_loc.get("city") or "").strip().lower()
    t_city = str(target_loc.get("city") or "").strip().lower()
    if u_city and t_city and u_city == t_city and (not u_state or not t_state or u_state == t_state):
        return True

    return False


def fetch_navigation_route(
    start_lat: float,
    start_lng: float,
    end_lat: float,
    end_lng: float,
    profile: str = "driving",
    osrm_base_url: str = "https://router.project-osrm.org",
) -> dict[str, Any]:
    """Compute a street route via OSRM with clean geodesic fallback when offline."""
    clean_profile = profile if profile in ("driving", "walking", "cycling", "foot") else "driving"
    if clean_profile == "walking":
        clean_profile = "foot"

    base = (osrm_base_url or "https://router.project-osrm.org").strip().rstrip("/")
    url = (
        f"{base}/route/v1/{clean_profile}/"
        f"{start_lng:.6f},{start_lat:.6f};{end_lng:.6f},{end_lat:.6f}"
        "?overview=full&geometries=geojson&steps=true"
    )
    data = _nominatim_get(url)
    if isinstance(data, dict) and data.get("code") == "Ok" and data.get("routes"):
        route = data["routes"][0]
        coords_lng_lat = route.get("geometry", {}).get("coordinates") or []
        geometry = [[round(float(c[1]), 6), round(float(c[0]), 6)] for c in coords_lng_lat if len(c) >= 2]
        steps: list[dict[str, Any]] = []
        for leg in route.get("legs") or []:
            for st in leg.get("steps") or []:
                maneuver = st.get("maneuver") or {}
                m_type = str(maneuver.get("type") or "continue").replace("_", " ").title()
                m_mod = str(maneuver.get("modifier") or "").strip()
                road = str(st.get("name") or "").strip()
                instr = f"{m_type} {m_mod}".strip()
                if road:
                    instr += f" onto {road}"
                steps.append({
                    "instruction": instr,
                    "distance_m": round(float(st.get("distance") or 0), 1),
                    "duration_s": round(float(st.get("duration") or 0), 1),
                })
        return {
            "ok": True,
            "provider": "osrm",
            "profile": clean_profile,
            "distance_m": round(float(route.get("distance") or 0), 1),
            "duration_s": round(float(route.get("duration") or 0), 1),
            "geometry": geometry or [[start_lat, start_lng], [end_lat, end_lng]],
            "steps": steps[:25],
        }

    # Geodesic fallback when OSRM is unreachable offline
    dist_km = haversine_km(start_lat, start_lng, end_lat, end_lng)
    dist_m = round(dist_km * 1000.0, 1)
    speed_kmh = 28.0 if clean_profile == "driving" else (14.0 if clean_profile == "cycling" else 5.0)
    duration_s = max(15.0, round((dist_km / speed_kmh) * 3600.0, 1))
    return {
        "ok": True,
        "provider": "geodesic_fallback",
        "profile": clean_profile,
        "distance_m": dist_m,
        "duration_s": duration_s,
        "geometry": [[round(start_lat, 6), round(start_lng, 6)], [round(end_lat, 6), round(end_lng, 6)]],
        "steps": [
            {
                "instruction": f"Head toward destination ({dist_m:.0f} m)",
                "distance_m": dist_m,
                "duration_s": duration_s,
            }
        ],
    }
