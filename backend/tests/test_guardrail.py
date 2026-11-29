"""Physical-grade safety guardrail, God-mode weather & dual-protocol MCP tests."""
import json
from pathlib import Path
import sys

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))

from fastapi.testclient import TestClient  # noqa: E402
from app.main import CONTRACT, app, engine  # noqa: E402


def run_all():
    engine.reset()
    client = TestClient(app)

    # 1. Health & Streamable HTTP MCP handshake
    assert client.get("/api/health").status_code == 200
    init_res = client.post(
        "/mcp",
        json={
            "jsonrpc": "2.0",
            "id": 1,
            "method": "initialize",
            "params": {"protocolVersion": "2025-03-26"},
        },
    )
    assert init_res.status_code == 200
    sid = init_res.headers.get("Mcp-Session-Id")
    assert sid

    notif_res = client.post(
        "/mcp",
        headers={"Mcp-Session-Id": sid},
        json={"jsonrpc": "2.0", "method": "notifications/initialized"},
    )
    assert notif_res.status_code == 202

    mcp_list = client.post(
        "/mcp",
        headers={"Mcp-Session-Id": sid},
        json={"jsonrpc": "2.0", "id": 2, "method": "tools/list"},
    ).json()
    tools = {t["name"]: t for t in mcp_list["result"]["tools"]}
    assert set(tools.keys()) == {
        "get_greenhouse_status",
        "control_device",
        "get_approval_status",
        "post_ai_advisory",
    }
    assert "approved_by_human" not in tools["control_device"]["inputSchema"]["properties"]

    # 2. post_ai_advisory tool call writes to dashboard logs
    adv_res = client.post(
        "/mcp",
        headers={"Mcp-Session-Id": sid},
        json={
            "jsonrpc": "2.0",
            "id": 3,
            "method": "tools/call",
            "params": {
                "name": "post_ai_advisory",
                "arguments": {"title": "测试预警", "analysis": "寒潮来袭请提前保温", "level": "alert"},
            },
        },
    )
    assert adv_res.status_code == 200
    assert "测试预警" in client.get("/api/state").json()["logs"][0]["tag"]

    # 3. Low-risk device executes immediately
    r_low = client.post(
        "/api/devices/control",
        json={"device_id": "grow_light", "action": "ON", "reason": "test"},
    ).json()
    assert r_low["status"] == "EXECUTED"
    assert client.get("/api/state").json()["devices"]["grow_light"] == "ON"

    # 4. High-risk device is ALWAYS intercepted and deduplicates PENDING tickets
    r_high = client.post(
        "/api/devices/control",
        json={"device_id": "roof_vent", "action": "OPEN", "reason": "test"},
    ).json()
    assert r_high["status"] == "NEED_HUMAN_APPROVAL"
    aid = r_high["approval_id"]
    r_dup = client.post(
        "/api/devices/control",
        json={"device_id": "roof_vent", "action": "OPEN", "reason": "dup"},
    ).json()
    assert r_dup["approval_id"] == aid
    assert client.get("/api/state").json()["devices"]["roof_vent"] == "CLOSED"

    # 5. Wrong PIN rejected with 403, valid PIN approves & actuates
    assert (
        client.post(
            f"/api/approvals/{aid}/decision",
            json={"approved": True, "operator_pin": "0000"},
        ).status_code
        == 403
    )
    assert (
        client.post(
            f"/api/approvals/{aid}/decision",
            json={"approved": True, "operator_pin": "1234"},
        ).status_code
        == 200
    )
    assert client.get("/api/state").json()["devices"]["roof_vent"] == "OPEN"

    # 6. God-mode heatwave triggers AI autopilot (fan ON + single roof_vent ticket)
    engine.reset()
    st_heat = client.post("/api/weather", json={"weather_mode": "heatwave"}).json()
    assert st_heat["weather_mode"] == "heatwave"
    assert st_heat["devices"]["exhaust_fan"] == "ON"
    assert any(t["device_id"] == "roof_vent" and t["status"] == "PENDING" for t in st_heat["approvals"])

    print("ALL_GUARDRAIL_AND_MCP_TESTS_PASSED", len(CONTRACT["devices"]))


if __name__ == "__main__":
    run_all()
