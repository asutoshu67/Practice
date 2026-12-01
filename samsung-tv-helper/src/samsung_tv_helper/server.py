"""The MCP server: the tools Claude Desktop sees for your Samsung TV."""

from __future__ import annotations

import os
from pathlib import Path
from typing import Any

from mcp.server.mcpserver import MCPServer

from . import guides
from .discovery import discover
from .tv import TV, TVError, load_config, remembered_tv, save_config

ART_TYPES = {".jpg": "jpg", ".jpeg": "jpg", ".png": "png"}
MAX_ART_BYTES = 20 * 1024 * 1024

mcp = MCPServer(
    "samsung-tv",
    instructions=(
        "Tools for the user's Samsung Tizen TV on their home Wi-Fi. Start with find_tvs, then "
        "pair_tv. You cannot see the TV screen: when navigating menus with press_buttons, ask the "
        "user what they see after each few presses. Never claim an app was deleted unless the "
        "user confirms it; deletions are always confirmed by the user on the TV itself. Ask the "
        "user before guiding the removal of each app."
    ),
)


def _ok(message: str, **extra: Any) -> dict[str, Any]:
    return {"ok": True, "message": message, **extra}


def _fail(exc: Exception) -> dict[str, Any]:
    return {"ok": False, "message": str(exc)}


def _with_tv(fn):
    tv = remembered_tv()
    try:
        return fn(tv)
    finally:
        tv.close()


@mcp.tool()
def find_tvs() -> dict[str, Any]:
    """Search the home Wi-Fi network for Samsung TVs. The TV must be switched on."""
    tvs = discover()
    if not tvs:
        return {
            "ok": False,
            "message": (
                "No Samsung TV found. Make sure the TV is on and on the same Wi-Fi as this Mac. "
                "On macOS, also allow Claude under System Settings > Privacy & Security > Local "
                "Network. If you know the TV's IP address (TV: Settings > General > Network > "
                "Network Status > IP Settings), use pair_tv with it directly."
            ),
        }
    return _ok(f"Found {len(tvs)} TV(s).", tvs=[t.to_dict() for t in tvs])


@mcp.tool()
def pair_tv(ip: str) -> dict[str, Any]:
    """Pair with the TV at this IP address and remember it.

    The first time, the TV shows an 'Allow' popup: tell the user to accept it with the TV
    remote within 30 seconds.
    """
    tv = TV(ip.strip())
    try:
        info = tv.info()
        port = tv.connect()
    except TVError as exc:
        return _fail(exc)
    finally:
        tv.close()
    save_config({"ip": info.ip, "port": port, "year": info.year, "frame_tv": info.frame_tv,
                 "name": info.name})
    return _ok(f"Paired with {info.name}. I'll remember it.", tv=info.to_dict())


@mcp.tool()
def tv_status() -> dict[str, Any]:
    """Show the paired TV's model, year, and which features it supports."""
    try:
        info = remembered_tv().info()
    except TVError as exc:
        return _fail(exc)
    return _ok(
        info.name,
        tv=info.to_dict(),
        backgrounds=guides.background_options(info.frame_tv, info.year),
    )


@mcp.tool()
def press_buttons(buttons: list[str]) -> dict[str, Any]:
    """Press remote-control buttons on the TV, in order (max 20 per call).

    Use names like HOME, UP, DOWN, LEFT, RIGHT, ENTER (OK), RETURN (back), EXIT, MENU
    (settings), VOLUP, VOLDOWN, MUTE, AMBIENT. Power and factory reset are not allowed.
    """
    try:
        pressed = _with_tv(lambda tv: tv.press(buttons))
    except TVError as exc:
        return _fail(exc)
    return _ok("Pressed: " + ", ".join(pressed) + ". Ask the user what's on screen now.")


@mcp.tool()
def list_tv_apps() -> dict[str, Any]:
    """List the apps installed on the TV (not every 2016-2019 model supports this)."""
    try:
        apps = _with_tv(lambda tv: tv.list_apps())
    except TVError as exc:
        return _fail(exc)
    return _ok(
        f"{len(apps)} apps installed. Samsung doesn't report app sizes; ask the user which "
        "ones they never use.",
        apps=apps,
    )


@mcp.tool()
def open_tv_app(app_id: str) -> dict[str, Any]:
    """Open an app on the TV by its app_id (from list_tv_apps)."""
    try:
        _with_tv(lambda tv: tv.open_app(app_id))
    except TVError as exc:
        return _fail(exc)
    return _ok("Opened the app.")


@mcp.tool()
def start_app_removal(app_name: str, user_confirmed: bool) -> dict[str, Any]:
    """Begin removing one app: go to the TV's Home screen and return step-by-step guidance.

    Only call with user_confirmed=true after the user said yes to removing this specific app.
    The actual deletion is always confirmed by the user on the TV.
    """
    if not user_confirmed:
        return {"ok": False, "message": f"Ask the user to confirm removing '{app_name}' first."}
    year = load_config().get("year")
    try:
        _with_tv(lambda tv: tv.press(["KEY_HOME"]))
    except TVError as exc:
        return _fail(exc)
    return _ok(guides.remove_app_guide(app_name, year))


@mcp.tool()
def free_up_space() -> dict[str, Any]:
    """Get the ways to free up storage and speed up this TV, matched to its model year."""
    return _ok(guides.free_up_space_guide(load_config().get("year")))


@mcp.tool()
def background_options() -> dict[str, Any]:
    """Explain which backgrounds/wallpapers this TV supports (Frame Art Mode, Ambient Mode)."""
    cfg = load_config()
    if not cfg:
        return {"ok": False, "message": "Pair a TV first."}
    return _ok(guides.background_options(bool(cfg.get("frame_tv")), cfg.get("year")))


@mcp.tool()
def list_art() -> dict[str, Any]:
    """Frame TVs only: list the pictures stored in Art Mode."""
    try:
        items = _with_tv(lambda tv: tv.art().available())
    except TVError as exc:
        return _fail(exc)
    except Exception as exc:  # art API errors vary by firmware
        return _fail(TVError(f"The TV's Art Mode didn't answer: {exc}"))
    slim = [{"content_id": i.get("content_id"), "category": i.get("category_id")} for i in items]
    return _ok(f"{len(slim)} pictures in Art Mode.", art=slim)


@mcp.tool()
def upload_art(image_path: str, show_now: bool = True) -> dict[str, Any]:
    """Frame TVs only: upload a JPG or PNG from this Mac to Art Mode (16:9, 3840x2160 looks best)."""
    path = Path(os.path.expanduser(image_path))
    file_type = ART_TYPES.get(path.suffix.lower())
    if not file_type:
        return {"ok": False, "message": "Only .jpg, .jpeg and .png pictures are supported."}
    if not path.is_file():
        return {"ok": False, "message": f"No file at {path}."}
    if path.stat().st_size > MAX_ART_BYTES:
        return {"ok": False, "message": "That picture is over 20 MB; please use a smaller one."}

    def run(tv: TV) -> str:
        art = tv.art()
        content_id = art.upload(path.read_bytes(), file_type=file_type, matte="none")
        if show_now:
            art.select_image(content_id, show=True)
        return content_id

    try:
        content_id = _with_tv(run)
    except TVError as exc:
        return _fail(exc)
    except Exception as exc:
        return _fail(TVError(f"Upload failed: {exc}"))
    return _ok("Uploaded" + (" and showing it now." if show_now else "."), content_id=content_id)


@mcp.tool()
def show_art(content_id: str) -> dict[str, Any]:
    """Frame TVs only: show a picture already in Art Mode (content_id from list_art)."""
    try:
        _with_tv(lambda tv: tv.art().select_image(content_id, show=True))
    except TVError as exc:
        return _fail(exc)
    except Exception as exc:
        return _fail(TVError(f"Couldn't show that picture: {exc}"))
    return _ok("Showing it now.")


def main() -> None:
    mcp.run()


if __name__ == "__main__":
    main()
