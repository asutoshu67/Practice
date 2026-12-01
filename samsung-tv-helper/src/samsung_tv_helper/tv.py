"""Connect to and control one Samsung TV.

Remembers the paired TV in ~/.samsung-tv-helper/ so you only have to press
"Allow" on the TV once.
"""

from __future__ import annotations

import json
import os
from pathlib import Path
from typing import Any

from samsungtvws import SamsungTVWS

from .discovery import TVInfo, probe

APP_NAME = "Claude TV Helper"  # shown on the TV's "Allow this device?" popup
CONFIG_DIR = Path(os.environ.get("SAMSUNG_TV_HELPER_HOME", Path.home() / ".samsung-tv-helper"))

# Remote buttons Claude may press. Power and factory-reset keys are left out on purpose.
ALLOWED_KEYS = frozenset(
    {
        "KEY_HOME", "KEY_MENU", "KEY_RETURN", "KEY_EXIT", "KEY_ENTER",
        "KEY_UP", "KEY_DOWN", "KEY_LEFT", "KEY_RIGHT",
        "KEY_VOLUP", "KEY_VOLDOWN", "KEY_MUTE",
        "KEY_PLAY", "KEY_PAUSE", "KEY_STOP",
        "KEY_SOURCE", "KEY_TOOLS", "KEY_INFO", "KEY_GUIDE",
        "KEY_RED", "KEY_GREEN", "KEY_YELLOW", "KEY_BLUE",
        "KEY_AMBIENT",
    }
)
MAX_KEYS_PER_CALL = 20


class TVError(Exception):
    """A problem worth showing to the user in plain words."""


def _config_file() -> Path:
    return CONFIG_DIR / "config.json"


def _token_file() -> Path:
    return CONFIG_DIR / "token.txt"


def load_config() -> dict[str, Any]:
    try:
        return json.loads(_config_file().read_text())
    except (OSError, ValueError):
        return {}


def save_config(cfg: dict[str, Any]) -> None:
    CONFIG_DIR.mkdir(parents=True, exist_ok=True)
    _config_file().write_text(json.dumps(cfg, indent=2))


def validate_keys(keys: list[str]) -> list[str]:
    if not keys:
        raise TVError("No buttons given.")
    if len(keys) > MAX_KEYS_PER_CALL:
        raise TVError(f"At most {MAX_KEYS_PER_CALL} button presses per step, so we don't get lost in a menu.")
    normalised = []
    for key in keys:
        k = key.strip().upper()
        if not k.startswith("KEY_"):
            k = "KEY_" + k
        if k not in ALLOWED_KEYS:
            raise TVError(f"Button {key!r} isn't allowed. Allowed: {', '.join(sorted(ALLOWED_KEYS))}")
        normalised.append(k)
    return normalised


class TV:
    """A paired Samsung TV."""

    def __init__(self, ip: str, port: int | None = None):
        self.ip = ip
        self.port = port
        self._remote: SamsungTVWS | None = None

    # --- connection -------------------------------------------------------

    def info(self) -> TVInfo:
        info = probe(self.ip, timeout=3)
        if not info:
            raise TVError(
                f"No Samsung TV answered at {self.ip}. Check that the TV is on (not standby) "
                "and on the same Wi-Fi as this Mac."
            )
        return info

    def connect(self) -> int:
        """Open the remote-control connection. Returns the port that worked.

        2018+ TVs use the secure port 8002; 2016-2017 TVs use 8001.
        The first time, the TV shows an "Allow" popup that must be accepted
        with the TV remote within about 30 seconds.
        """
        CONFIG_DIR.mkdir(parents=True, exist_ok=True)
        ports = [self.port] if self.port else [8002, 8001]
        last_error: Exception | None = None
        for port in ports:
            remote = SamsungTVWS(
                host=self.ip, port=port, token_file=str(_token_file()),
                timeout=30, key_press_delay=0.6, name=APP_NAME,
            )
            try:
                remote.open()
            except Exception as exc:  # library raises many types; try the next port
                last_error = exc
                continue
            self._remote, self.port = remote, port
            return port
        raise TVError(
            "Couldn't connect to the TV's remote control. If a popup appeared on the TV, choose "
            "'Allow' and try again. If you pressed 'Deny' before, go to Settings > General > "
            "External Device Manager > Device Connect Manager > Device List on the TV and allow "
            f"'{APP_NAME}'. (Details: {last_error})"
        )

    @property
    def remote(self) -> SamsungTVWS:
        if self._remote is None:
            self.connect()
        assert self._remote is not None
        return self._remote

    def close(self) -> None:
        if self._remote is not None:
            try:
                self._remote.close()
            finally:
                self._remote = None

    # --- actions ----------------------------------------------------------

    def press(self, keys: list[str]) -> list[str]:
        keys = validate_keys(keys)
        for key in keys:
            self.remote.send_key(key)
        return keys

    def list_apps(self) -> list[dict[str, Any]]:
        apps = self.remote.app_list()
        if not apps:
            raise TVError(
                "This TV didn't share its app list (some 2016-2019 models don't). "
                "You can still open the Apps screen on the TV with the remote and read the list to me."
            )
        result = []
        for app in apps:
            result.append(
                {
                    "name": app.get("name", "?"),
                    "app_id": app.get("appId", ""),
                    "type": {2: "app", 4: "web app"}.get(app.get("app_type"), str(app.get("app_type"))),
                }
            )
        return sorted(result, key=lambda a: a["name"].lower())

    def open_app(self, app_id: str) -> None:
        if not app_id:
            raise TVError("No app id given.")
        self.remote.run_app(app_id)

    # --- Frame TV art -----------------------------------------------------

    def art(self):
        art = self.remote.art()
        if not art.supported():
            raise TVError(
                "This TV isn't a Frame TV, so Samsung doesn't let programs upload backgrounds. "
                "If it has Ambient Mode, I can open it with the 'ambient' button and you pick a style there."
            )
        return art


def remembered_tv() -> TV:
    cfg = load_config()
    ip = cfg.get("ip")
    if not ip:
        raise TVError("No TV paired yet. Run find_tvs, then pair_tv with the TV's IP address.")
    return TV(ip, cfg.get("port"))
