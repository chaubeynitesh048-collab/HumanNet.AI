"""Global & Pan-India Location, Geocoding, Reverse-GPS & Area-Isolation Service."""

from __future__ import annotations

import json
import math
import re
import urllib.error
import urllib.parse
import urllib.request
from functools import lru_cache
from typing import Any

from humannet.ai.matchmaking import haversine_km
from humannet.services.location_hubs import INDIA_LOCATION_HUBS

_PINCODE_INDIA_RE = re.compile(r"^\d{6}$")
_WHITESPACE_RE = re.compile(r"\s+")


def canonical_city(name: str | None) -> str:
    """Normalize common city aliases (e.g., Varanasi -> Banaras, NCR -> Delhi)."""
    clean = (name or "").strip().lower()
    if clean in ("banaras", "varanasi", "kashi"):
        return "Banaras"
    if clean in ("delhi", "new delhi", "ncr"):
        return "Delhi"
    if clean in INDIA_LOCATION_HUBS:
        return INDIA_LOCATION_HUBS[clean]["city"]
    return (name or "").strip() or "Delhi"


def bounding_box_coords(lat: float, lng: float, radius_km: float) -> tuple[float, float, float, float]:
    """Compute a conservative `(min_lat, max_lat, min_lng, max_lng)` SQL bounding box for `radius_km`."""
    safe_radius = max(1.0, float(radius_km)) * 1.05
    d_lat = safe_radius / 111.0
    cos_lat = max(0.15, abs(math.cos(math.radians(lat))))
    d_lng = safe_radius / (111.0 * cos_lat)
    return (lat - d_lat, lat + d_lat, lng - d_lng, lng + d_lng)


def normalize_pincode(pincode: str | None) -> str:
    """Clean and normalize postal/PIN code string."""
    return _WHITESPACE_RE.sub("", str(pincode or "").strip())[:12]


def validate_location_fields(payload: dict[str, Any], require_full: bool = False) -> tuple[bool, str]:
    """Validate country, state, district, pincode and coordinates when provided."""
    country = str(payload.get("country") or "").strip()
    state = str(payload.get("state") or "").strip()
    district = str(payload.get("district") or "").strip()
    pincode = normalize_pincode(payload.get("pincode"))

    if require_full and not (country and state and district and pincode):
        return False, "Country, State, District, and Pincode are all required."
    if pincode and country.lower() in ("", "india") and not _PINCODE_INDIA_RE.fullmatch(pincode):
        return False, "Indian Pincode must be exactly 6 digits (e.g., 221001 or 110001)."

    lat, lng = payload.get("lat"), payload.get("lng")
    if lat is not None and lng is not None:
        try:
            f_lat, f_lng = float(lat), float(lng)
        except (TypeError, ValueError):
            return False, "Invalid GPS latitude/longitude values."
        if not (-90.0 <= f_lat <= 90.0 and -180.0 <= f_lng <= 180.0):
            return False, "GPS coordinates out of valid geographic range."
    return True, ""


def _nominatim_get(url: str) -> dict[str, Any] | list[Any] | None:
    """Query OpenStreetMap Nominatim/OSRM with short timeout; return None when offline/blocked."""
    try:
        req = urllib.request.Request(
            url,
            headers={"User-Agent": "HumanNet.AI/2.2 (hyperlocal-safety-app)"},
            method="GET",
        )
        with urllib.request.urlopen(req, timeout=2.0) as resp:
            return json.loads(resp.read().decode("utf-8"))
    except (urllib.error.URLError, ValueError, TimeoutError, OSError):
        return None


def _parse_nominatim_address(addr: dict[str, Any], lat_r: float, lng_r: float) -> dict[str, Any]:
    """Normalize a Nominatim reverse-geocode address dictionary."""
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
        "lat": round(lat_r, 6),
        "lng": round(lng_r, 6),
        "source": "osm_nominatim",
    }


def _nearest_offline_hub(lat_r: float, lng_r: float, max_dist_km: float = 45.0) -> dict[str, Any] | None:
    """Find the closest pre-seeded Indian city hub within `max_dist_km`."""
    best_hub = None
    best_dist = max_dist_km
    for key, hub in INDIA_LOCATION_HUBS.items():
        if key == "varanasi":
            continue
        dist = haversine_km(lat_r, lng_r, hub["lat"], hub["lng"])
        if dist <= best_dist:
            best_dist = dist
            best_hub = hub
    return best_hub


@lru_cache(maxsize=512)
def _reverse_geocode_cached(lat_r: float, lng_r: float) -> dict[str, Any]:
    """Cached reverse-geocoding worker rounded to ~11m precision."""
    url = "https://nominatim.openstreetmap.org/reverse?" + urllib.parse.urlencode({
        "format": "jsonv2",
        "lat": f"{lat_r:.6f}",
        "lon": f"{lng_r:.6f}",
        "addressdetails": 1,
        "zoom": 18,
    })
    data = _nominatim_get(url)
    if isinstance(data, dict) and data.get("address"):
        return _parse_nominatim_address(data["address"], lat_r, lng_r)

    best_hub = _nearest_offline_hub(lat_r, lng_r)
    if best_hub:
        return {
            "country": best_hub["country"],
            "state": best_hub["state"],
            "district": best_hub["district"],
            "city": best_hub["city"],
            "pincode": best_hub["pincode"],
            "area_name": f"{best_hub['area']} (GPS)",
            "lat": round(lat_r, 6),
            "lng": round(lng_r, 6),
            "source": "offline_hub_match",
        }

    return {
        "country": "India",
        "state": "GPS Tracked State",
        "district": "GPS Tracked District",
        "city": f"GPS ({lat_r:.3f}, {lng_r:.3f})",
        "pincode": "",
        "area_name": f"Live GPS ({lat_r:.4f}, {lng_r:.4f})",
        "lat": round(lat_r, 6),
        "lng": round(lng_r, 6),
        "source": "raw_gps",
    }


def reverse_geocode_coords(lat: float, lng: float) -> dict[str, Any]:
    """Resolve exact GPS coordinates to Country, State, District, City, Pincode & Area."""
    return dict(_reverse_geocode_cached(round(float(lat), 4), round(float(lng), 4)))


@lru_cache(maxsize=512)
def _forward_geocode_cached(
    clean_country: str,
    clean_state: str,
    clean_district: str,
    clean_city: str,
    clean_pin: str,
) -> dict[str, Any]:
    """Cached forward-geocoding worker."""
    for candidate_key in (clean_city.lower(), clean_district.lower()):
        if candidate_key and candidate_key in INDIA_LOCATION_HUBS:
            hub = INDIA_LOCATION_HUBS[candidate_key]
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

    query_parts = [p for p in (clean_city, clean_district, clean_state, clean_pin, clean_country) if p]
    if query_parts:
        url = "https://nominatim.openstreetmap.org/search?" + urllib.parse.urlencode({
            "format": "jsonv2",
            "q": ", ".join(query_parts),
            "limit": 1,
            "addressdetails": 1,
        })
        results = _nominatim_get(url)
        if isinstance(results, list) and results:
            try:
                hit = results[0]
                return {
                    "country": clean_country,
                    "state": clean_state or clean_district,
                    "district": clean_district or clean_city,
                    "city": clean_city or clean_district or clean_pin,
                    "pincode": clean_pin,
                    "area_name": ", ".join([p for p in (clean_city or clean_district, clean_state) if p]) or clean_country,
                    "lat": round(float(hit["lat"]), 6),
                    "lng": round(float(hit["lon"]), 6),
                    "source": "osm_nominatim",
                }
            except (KeyError, TypeError, ValueError):
                pass

    seed_str = f"{clean_country}:{clean_state}:{clean_district}:{clean_city}:{clean_pin}".lower()
    h = sum(ord(ch) * (idx + 1) for idx, ch in enumerate(seed_str))
    display_city = clean_city or clean_district or clean_state or "Local Zone"
    return {
        "country": clean_country,
        "state": clean_state or display_city,
        "district": clean_district or display_city,
        "city": display_city,
        "pincode": clean_pin,
        "area_name": f"{display_city}, {clean_state or clean_country}",
        "lat": round(20.5 + (h % 1100) / 100.0, 6),
        "lng": round(73.0 + ((h // 7) % 1400) / 100.0, 6),
        "source": "deterministic_fallback",
    }


def forward_geocode_address(
    country: str = "India",
    state: str = "",
    district: str = "",
    city: str = "",
    pincode: str = "",
) -> dict[str, Any]:
    """Resolve Country/State/District/City/Pincode into coordinates and normalized fields."""
    return dict(
        _forward_geocode_cached(
            (country or "India").strip() or "India",
            (state or "").strip(),
            (district or "").strip(),
            (city or "").strip(),
            normalize_pincode(pincode),
        )
    )


def resolve_location_payload(
    payload: dict[str, Any],
    fallback_user: dict[str, Any] | None = None,
    default_city_fallback: str = "Local GPS Zone",
) -> dict[str, Any]:
    """Shared location resolver for signup, Captain registration, GPS updates, and request creation."""
    fb = fallback_user or {}
    if payload.get("lat") is not None and payload.get("lng") is not None:
        lat, lng = float(payload["lat"]), float(payload["lng"])
        state = str(payload.get("state") or "").strip()
        district = str(payload.get("district") or "").strip()
        raw_city = str(payload.get("city") or "").strip()
        geo = reverse_geocode_coords(lat, lng) if not (state and district and raw_city) else {}
        city = canonical_city(raw_city or geo.get("city") or fb.get("city") or default_city_fallback)
        district = district or geo.get("district", city)
        return {
            "country": str(payload.get("country") or "").strip() or geo.get("country") or fb.get("country") or "India",
            "state": state or geo.get("state", ""),
            "district": district,
            "city": city,
            "pincode": normalize_pincode(payload.get("pincode")) or geo.get("pincode", ""),
            "lat": lat,
            "lng": lng,
            "area_name": str(payload.get("area_name") or geo.get("area_name") or f"{city}, {district}"),
        }

    country = str(payload.get("country") or fb.get("country") or "India").strip() or "India"
    state = str(payload.get("state") or "").strip()
    district = str(payload.get("district") or "").strip()
    pincode = normalize_pincode(payload.get("pincode"))
    raw_city = str(payload.get("city") or district or "").strip()

    if raw_city or district or pincode:
        geo = forward_geocode_address(country=country, state=state, district=district, city=raw_city, pincode=pincode)
        return {
            "country": country,
            "state": state or geo["state"],
            "district": district or geo["district"],
            "city": canonical_city(raw_city or geo["city"]),
            "pincode": pincode or geo["pincode"],
            "lat": float(geo["lat"]),
            "lng": float(geo["lng"]),
            "area_name": str(payload.get("area_name") or geo["area_name"]),
        }

    if fb:
        city = canonical_city(fb.get("city") or "Delhi")
        return {
            "country": country,
            "state": state or fb.get("state", ""),
            "district": district or fb.get("district", ""),
            "city": city,
            "pincode": pincode or fb.get("pincode", ""),
            "lat": float(fb.get("lat", 28.6280)),
            "lng": float(fb.get("lng", 77.2185)),
            "area_name": str(payload.get("area_name") or fb.get("area_name") or f"{city} GPS Zone"),
        }

    geo = forward_geocode_address(country=country, city="Delhi")
    return {
        "country": country,
        "state": state or geo["state"],
        "district": district or geo["district"],
        "city": geo["city"],
        "pincode": pincode or geo["pincode"],
        "lat": float(geo["lat"]),
        "lng": float(geo["lng"]),
        "area_name": str(payload.get("area_name") or geo["area_name"]),
    }


def is_in_same_area(
    user_loc: dict[str, Any],
    target_loc: dict[str, Any],
    max_radius_km: float = 25.0,
) -> bool:
    """Strict area isolation check: returns True ONLY if target is in user's local GPS area/district/pincode."""
    try:
        if haversine_km(
            float(user_loc.get("lat")),
            float(user_loc.get("lng")),
            float(target_loc.get("lat")),
            float(target_loc.get("lng")),
        ) <= max_radius_km:
            return True
    except (TypeError, ValueError):
        pass

    u_pin, t_pin = normalize_pincode(user_loc.get("pincode")), normalize_pincode(target_loc.get("pincode"))
    if u_pin and t_pin and u_pin == t_pin:
        return True

    u_state = str(user_loc.get("state") or "").strip().lower()
    t_state = str(target_loc.get("state") or "").strip().lower()
    same_state = not u_state or not t_state or u_state == t_state

    u_dist, t_dist = str(user_loc.get("district") or "").strip().lower(), str(target_loc.get("district") or "").strip().lower()
    if u_dist and t_dist and u_dist == t_dist and same_state:
        return True

    u_city, t_city = str(user_loc.get("city") or "").strip().lower(), str(target_loc.get("city") or "").strip().lower()
    return bool(u_city and t_city and u_city == t_city and same_state)


@lru_cache(maxsize=256)
def _fetch_navigation_route_cached(
    start_lat: float,
    start_lng: float,
    end_lat: float,
    end_lng: float,
    clean_profile: str,
    base: str,
) -> dict[str, Any]:
    """Cached street route computation via OSRM with geodesic fallback."""
    url = (
        f"{base}/route/v1/{clean_profile}/"
        f"{start_lng:.6f},{start_lat:.6f};{end_lng:.6f},{end_lat:.6f}"
        "?overview=full&geometries=geojson&steps=true"
    )
    data = _nominatim_get(url)
    if isinstance(data, dict) and data.get("code") == "Ok" and data.get("routes"):
        route = data["routes"][0]
        coords = route.get("geometry", {}).get("coordinates") or []
        geometry = [[round(float(c[1]), 6), round(float(c[0]), 6)] for c in coords if len(c) >= 2]
        steps = []
        for leg in route.get("legs") or []:
            for st in leg.get("steps") or []:
                maneuver = st.get("maneuver") or {}
                m_type = str(maneuver.get("type") or "continue").replace("_", " ").title()
                m_mod = str(maneuver.get("modifier") or "").strip()
                road = str(st.get("name") or "").strip()
                instr = f"{m_type} {m_mod}".strip() + (f" onto {road}" if road else "")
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
        "steps": [{"instruction": f"Head toward destination ({dist_m:.0f} m)", "distance_m": dist_m, "duration_s": duration_s}],
    }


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
    return dict(
        _fetch_navigation_route_cached(
            round(float(start_lat), 4),
            round(float(start_lng), 4),
            round(float(end_lat), 4),
            round(float(end_lng), 4),
            clean_profile,
            base,
        )
    )
