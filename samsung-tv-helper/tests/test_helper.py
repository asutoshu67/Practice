import asyncio
import json
import threading
from http.server import BaseHTTPRequestHandler, HTTPServer

import pytest

from samsung_tv_helper import discovery, guides, server, tv

SAMPLE_INFO = {
    "device": {
        "FrameTVSupport": "false",
        "OS": "Tizen",
        "TokenAuthSupport": "true",
        "ip": "192.168.1.50",
        "model": "18_KANTM2_UHD",
        "modelName": "UN55NU7100",
        "name": "[TV] Samsung 7 Series (55)",
        "type": "Samsung SmartTV",
    },
    "name": "[TV] Samsung 7 Series (55)",
}


# --- discovery -------------------------------------------------------------

def test_parse_year():
    assert discovery.parse_year("18_KANTM2_UHD") == 2018
    assert discovery.parse_year("16_JAZZM_UHD") == 2016
    assert discovery.parse_year("weird") is None


def test_parse_device_info():
    info = discovery.parse_device_info("192.168.1.50", SAMPLE_INFO)
    assert info.year == 2018 and not info.frame_tv and info.token_auth
    assert info.model_name == "UN55NU7100"


def test_parse_device_info_rejects_non_tv():
    assert discovery.parse_device_info("1.2.3.4", {"hello": 1}) is None
    assert discovery.parse_device_info("1.2.3.4", {"device": {"type": "Speaker"}}) is None


def test_parse_ssdp_response():
    reply = (b"HTTP/1.1 200 OK\r\nCACHE-CONTROL: max-age=1800\r\n"
             b"LOCATION: http://192.168.1.50:7676/smp_15_\r\nST: urn:samsung.com:device:"
             b"RemoteControlReceiver:1\r\n\r\n")
    assert discovery.parse_ssdp_response(reply) == "192.168.1.50"
    assert discovery.parse_ssdp_response(b"HTTP/1.1 200 OK\r\n\r\n") is None


def test_subnet_hosts_excludes_self():
    hosts = discovery.subnet_hosts("192.168.1.10")
    assert len(hosts) == 253 and "192.168.1.10" not in hosts


def test_probe_against_fake_tv(monkeypatch):
    class Handler(BaseHTTPRequestHandler):
        def do_GET(self):
            body = json.dumps(SAMPLE_INFO).encode() if self.path == "/api/v2/" else b"{}"
            self.send_response(200)
            self.end_headers()
            self.wfile.write(body)

        def log_message(self, *a):
            pass

    srv = HTTPServer(("127.0.0.1", 0), Handler)
    threading.Thread(target=srv.serve_forever, daemon=True).start()
    monkeypatch.setattr(discovery, "TV_API_PORT", srv.server_port)
    try:
        info = discovery.probe("127.0.0.1")
        assert info and info.name.startswith("[TV]")
        assert discovery.probe("127.0.0.2", timeout=0.3) is None
    finally:
        srv.shutdown()


# --- safety ----------------------------------------------------------------

def test_validate_keys_normalises():
    assert tv.validate_keys(["home", "KEY_UP", " enter "]) == ["KEY_HOME", "KEY_UP", "KEY_ENTER"]


@pytest.mark.parametrize("bad", [["POWER"], ["KEY_FACTORY"], ["KEY_POWEROFF"], []])
def test_validate_keys_blocks_dangerous(bad):
    with pytest.raises(tv.TVError):
        tv.validate_keys(bad)


def test_validate_keys_limit():
    with pytest.raises(tv.TVError):
        tv.validate_keys(["UP"] * 21)


# --- guides ----------------------------------------------------------------

def test_guides_match_year():
    assert "Device Care" in guides.free_up_space_guide(2021)
    assert "no 'clear cache'" in guides.free_up_space_guide(2018)
    assert "Netflix" in guides.remove_app_guide("Netflix", 2017)
    assert "upload_art" in guides.background_options(True, 2019)
    assert "Ambient" in guides.background_options(False, 2019)


# --- MCP server ------------------------------------------------------------

class FakeTV:
    pressed: list = []

    def __init__(self, ip="192.168.1.50", port=None):
        self.ip = ip

    def press(self, keys):
        keys = tv.validate_keys(keys)
        FakeTV.pressed.extend(keys)
        return keys

    def list_apps(self):
        return [{"name": "Netflix", "app_id": "11101200001", "type": "app"}]

    def close(self):
        pass


@pytest.fixture
def paired(tmp_path, monkeypatch):
    monkeypatch.setattr(tv, "CONFIG_DIR", tmp_path)
    tv.save_config({"ip": "192.168.1.50", "port": 8002, "year": 2018, "frame_tv": False})
    monkeypatch.setattr(server, "remembered_tv", lambda: FakeTV())
    FakeTV.pressed = []


def call(name, args=None):
    result = asyncio.run(server.mcp.call_tool(name, args or {}))
    # call_tool returns content blocks and/or structured output depending on SDK version
    if isinstance(result, tuple):
        result = result[1]
    if isinstance(result, dict) and "result" in result and "ok" not in result:
        result = result["result"]
    if not isinstance(result, dict):
        blocks = getattr(result, "content", result)
        result = json.loads(blocks[0].text)
    return result


def test_tools_registered():
    names = {t.name for t in asyncio.run(server.mcp.list_tools())}
    assert {"find_tvs", "pair_tv", "press_buttons", "list_tv_apps", "start_app_removal",
            "free_up_space", "upload_art"} <= names


def test_press_buttons_tool(paired):
    assert call("press_buttons", {"buttons": ["home", "down"]})["ok"]
    assert FakeTV.pressed == ["KEY_HOME", "KEY_DOWN"]
    assert not call("press_buttons", {"buttons": ["power"]})["ok"]


def test_removal_requires_confirmation(paired):
    res = call("start_app_removal", {"app_name": "Netflix", "user_confirmed": False})
    assert not res["ok"] and FakeTV.pressed == []
    res = call("start_app_removal", {"app_name": "Netflix", "user_confirmed": True})
    assert res["ok"] and "Netflix" in res["message"] and FakeTV.pressed == ["KEY_HOME"]


def test_list_apps_tool(paired):
    res = call("list_tv_apps")
    assert res["apps"][0]["name"] == "Netflix"


def test_upload_art_rejects_bad_files(paired, tmp_path):
    assert not call("upload_art", {"image_path": str(tmp_path / "x.gif")})["ok"]
    assert not call("upload_art", {"image_path": str(tmp_path / "missing.jpg")})["ok"]
