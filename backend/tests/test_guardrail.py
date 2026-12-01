"""Physical-grade safety guardrail, agronomy thermodynamics, IoT ingestion & dual-protocol MCP tests."""
import json
from pathlib import Path
import sys

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))

from fastapi.testclient import TestClient  # noqa: E402
from app.main import (  # noqa: E402
    CONTRACT,
    app,
    compute_vpd_and_dew,
    engine,
    parse_agentarts_sse,
    sanitize_agentarts_session_id,
)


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

    # 6. Mobile AI Q&A Copilot & Guardrail integration via POST /api/chat
    engine.reset()
    cfg_res = client.get("/api/agentarts/config")
    assert cfg_res.status_code == 200 and "connected" in cfg_res.json()

    q_status = client.post("/api/chat", json={"message": "当前棚况和VPD怎么样？"})
    assert q_status.status_code == 200
    assert "VPD" in q_status.json()["reply"]

    q_light = client.post("/api/chat", json={"message": "帮我打开补光灯"})
    assert q_light.status_code == 200
    light_data = q_light.json()
    assert light_data["actions"][0]["status"] == "EXECUTED"
    assert client.get("/api/state").json()["devices"]["grow_light"] == "ON"

    q_vent = client.post("/api/chat", json={"message": "帮我打开顶窗"})
    assert q_vent.status_code == 200
    vent_data = q_vent.json()
    assert vent_data["actions"][0]["status"] == "NEED_HUMAN_APPROVAL"
    assert vent_data["actions"][0]["approval_id"].startswith("APR-")
    assert client.get("/api/state").json()["devices"]["roof_vent"] == "CLOSED"

    # 7. Huawei Cloud AgentArts SSE parser & session-id sanitizer test
    assert sanitize_agentarts_session_id("Mobile_H5! #01") == "mobile-h5-01"
    sample_sse = "\n\n".join(
        [
            'data: {"event":"start","createdTime":1}',
            'data: {"event":"plugin_end","content":{"error_code":0,"result":[{"type":"text","text":"{\\"status\\": \\"NEED_HUMAN_APPROVAL\\", \\"approval_id\\": \\"APR-7205\\", \\"risk_warning\\": \\"严禁寒潮开窗\\"}"}]}}',
            'data: {"event":"message","content":"已触发"}',
            'data: {"event":"summary_response","content":"已触发物理护栏，工单 APR-7205 待审批。"}',
            'data: {"event":"done"}',
        ]
    )
    mock_tickets = [{"approval_id": "APR-7205", "device_id": "roof_vent", "device_label": "顶窗", "action": "OPEN"}]
    parsed_reply, parsed_actions = parse_agentarts_sse(sample_sse, approvals_lookup=mock_tickets)
    assert parsed_reply == "已触发物理护栏，工单 APR-7205 待审批。"
    assert len(parsed_actions) == 1
    assert parsed_actions[0]["device_id"] == "roof_vent"
    assert parsed_actions[0]["approval_id"] == "APR-7205"

    print("ALL_V21_AGRONOMY_MCP_TESTS_PASSED", len(CONTRACT["devices"]))


if __name__ == "__main__":
    run_all()
