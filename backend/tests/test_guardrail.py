"""Physical-grade safety guardrail, agronomy thermodynamics, IoT ingestion & dual-protocol MCP tests."""
import json
from pathlib import Path
import sys

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))

from fastapi.testclient import TestClient  # noqa: E402
from app.main import CONTRACT, app, compute_vpd_and_dew, engine  # noqa: E402


def run_all():
    engine.reset()
    client = TestClient(app)

    # 1. Thermodynamics check (VPD & Dew Point)
    thermo = compute_vpd_and_dew(21.5, 62.0)
    assert 0.8 <= thermo["vpd_kpa"] <= 1.2, thermo
    assert thermo["vpd_status"] == "理想区间"
    thermo_wet = compute_vpd_and_dew(11.0, 89.0)
    assert thermo_wet["vpd_status"] == "结露高危"
    assert thermo_wet["condensation_risk"] == "高危"

    # 2. Health & Streamable HTTP MCP handshake
    assert client.get("/api/health").status_code == 200
    init_res = client.post(
        "/mcp",
        json={"jsonrpc": "2.0", "id": 1, "method": "initialize", "params": {"protocolVersion": "2025-03-26"}},
    )
    assert init_res.status_code == 200
    sid = init_res.headers.get("Mcp-Session-Id")
    assert sid
    assert client.post("/mcp", headers={"Mcp-Session-Id": sid}, json={"jsonrpc": "2.0", "method": "notifications/initialized"}).status_code == 202

    # 3. MCP get_greenhouse_status exposes agronomy metrics
    st_res = client.post(
        "/mcp",
        headers={"Mcp-Session-Id": sid},
        json={"jsonrpc": "2.0", "id": 2, "method": "tools/call", "params": {"name": "get_greenhouse_status", "arguments": {}}},
    ).json()
    st_payload = json.loads(st_res["result"]["content"][0]["text"])
    assert "agronomy" in st_payload and "vpd_kpa" in st_payload["agronomy"]

    # 4. Conflict scenario + IoT hardware telemetry ingestion
    c_res = client.post("/api/scenarios/conflict_humid_cold")
    assert c_res.status_code == 200
    assert c_res.json()["agronomy"]["condensation_risk"] == "高危"

    iot_res = client.post(
        "/api/iot/telemetry",
        json={"source_id": "esp32-lab-01", "temperature": 22.8, "humidity": 60.5},
    )
    assert iot_res.status_code == 200
    assert iot_res.json()["telemetry_source"] == "hardware"
    assert iot_res.json()["sensors"]["temperature"] == 22.8

    # 5. High-risk guardrail & PIN check
    engine.reset()
    r_high = client.post(
        "/api/devices/control",
        json={"device_id": "roof_vent", "action": "OPEN", "reason": "test"},
    ).json()
    assert r_high["status"] == "NEED_HUMAN_APPROVAL"
    aid = r_high["approval_id"]
    assert client.post(f"/api/approvals/{aid}/decision", json={"approved": True, "operator_pin": "0000"}).status_code == 403
    assert client.post(f"/api/approvals/{aid}/decision", json={"approved": True, "operator_pin": "1234"}).status_code == 200
    assert client.get("/api/state").json()["devices"]["roof_vent"] == "OPEN"

    print("ALL_V21_AGRONOMY_MCP_TESTS_PASSED", len(CONTRACT["devices"]))


if __name__ == "__main__":
    run_all()
