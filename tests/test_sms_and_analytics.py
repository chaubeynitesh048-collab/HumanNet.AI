"""Tests for Offline SMS Gateway, IoT Hardware Triggers, City Resources & Authority Analytics."""

from __future__ import annotations


def test_offline_sms_gateway_dispatch_and_status(requester_client):
    sms = requester_client.post(
        "/api/sms/simulate",
        json={
            "sender_phone": "+919811004102",
            "raw_sms": "HELP Dadi ko khana aur dawai check karwani hai",
        },
    )
    assert sms.status_code == 200
    data = sms.get_json()
    assert data["ok"] is True
    assert len(data["reply_sms"]) <= 160
    assert "PIN:" in data["reply_sms"]

    status_sms = requester_client.post(
        "/api/sms/simulate",
        json={"sender_phone": "+919811004102", "raw_sms": f"STATUS {data['request_id']}"},
    )
    assert status_sms.status_code == 200
    assert f"#{data['request_id']}" in status_sms.get_json()["reply_sms"]

    logs = requester_client.get("/api/sms/logs")
    assert logs.status_code == 200
    assert len(logs.get_json()["logs"]) >= 2


def test_iot_hardware_and_resources_and_admin_overview(requester_client, admin_client):
    iot = requester_client.post("/api/hardware/iot-trigger", json={"device_type": "home_care_hub"})
    assert iot.status_code == 201
    assert iot.get_json()["risk_assessment"]["risk_tier"] == "RED"

    res_all = requester_client.get("/api/resources")
    assert res_all.status_code == 200
    assert len(res_all.get_json()["resources"]) >= 14

    res_banaras = requester_client.get("/api/resources?city=Banaras")
    assert res_banaras.status_code == 200
    assert all(r["city"] == "Banaras" for r in res_banaras.get_json()["resources"])

    res_clinics = requester_client.get("/api/resources?category=clinic&city=Delhi")
    assert res_clinics.status_code == 200
    assert all(r["category"] == "clinic" and r["city"] == "Delhi" for r in res_clinics.get_json()["resources"])

    rep = requester_client.post(
        "/api/safety/report",
        json={"category": "FAKE_PROFILE", "description": "Suspicious profile photo", "anonymous": True},
    )
    assert rep.status_code == 201
    rep_id = rep.get_json()["report_id"]

    resolved = admin_client.patch(f"/api/admin/reports/{rep_id}", json={"status": "RESOLVED"})
    assert resolved.status_code == 200
    assert resolved.get_json()["status"] == "RESOLVED"

    overview = admin_client.get("/api/admin/overview")
    assert overview.status_code == 200
    assert overview.get_json()["summary"]["active_sos_alerts"] >= 1
