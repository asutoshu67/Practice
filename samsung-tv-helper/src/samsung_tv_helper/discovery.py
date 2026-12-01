"""Find Samsung TVs on the local network.

Two methods, used in order:
1. SSDP (the "who's out there?" broadcast that smart TVs answer).
2. A quick scan of the local /24 subnet for Samsung's TV API port (8001),
   for networks or routers that block SSDP broadcasts.

Every candidate is confirmed by asking the TV's info endpoint
(http://<ip>:8001/api/v2/), which only Samsung Tizen TVs answer.
"""

from __future__ import annotations

import ipaddress
import json
import re
import socket
import urllib.error
import urllib.request
from concurrent.futures import ThreadPoolExecutor
from dataclasses import dataclass, asdict
from typing import Any

SSDP_ADDR = ("239.255.255.250", 1900)
SSDP_TARGETS = (
    "urn:samsung.com:device:RemoteControlReceiver:1",
    "urn:dial-multiscreen-org:service:dial:1",
)
TV_API_PORT = 8001

_LOCATION_RE = re.compile(r"^location:\s*(\S+)", re.IGNORECASE | re.MULTILINE)


@dataclass
class TVInfo:
    ip: str
    name: str
    model_name: str
    model_code: str
    year: int | None
    frame_tv: bool
    os: str
    token_auth: bool

    def to_dict(self) -> dict[str, Any]:
        return asdict(self)


def parse_year(model_code: str) -> int | None:
    """Samsung model codes start with the year, e.g. '18_KANTM2_UHD' -> 2018."""
    match = re.match(r"^(\d{2})_", model_code or "")
    return 2000 + int(match.group(1)) if match else None


def parse_device_info(ip: str, data: dict[str, Any]) -> TVInfo | None:
    """Turn the TV's /api/v2/ JSON into a TVInfo, or None if it isn't a Samsung TV."""
    device = data.get("device") or {}
    if not device or device.get("type", "Samsung SmartTV") != "Samsung SmartTV":
        return None
    model_code = str(device.get("model", ""))
    return TVInfo(
        ip=device.get("ip") or ip,
        name=str(device.get("name") or data.get("name") or "Samsung TV"),
        model_name=str(device.get("modelName", "")),
        model_code=model_code,
        year=parse_year(model_code),
        frame_tv=str(device.get("FrameTVSupport", "false")).lower() == "true",
        os=str(device.get("OS", "Tizen")),
        token_auth=str(device.get("TokenAuthSupport", "false")).lower() == "true",
    )


def probe(ip: str, timeout: float = 1.5) -> TVInfo | None:
    """Ask one IP address whether it is a Samsung TV."""
    url = f"http://{ip}:{TV_API_PORT}/api/v2/"
    try:
        with urllib.request.urlopen(url, timeout=timeout) as resp:
            data = json.loads(resp.read().decode("utf-8", "replace"))
    except (OSError, ValueError, urllib.error.URLError):
        return None
    return parse_device_info(ip, data)


def parse_ssdp_response(payload: bytes) -> str | None:
    """Return the IP address from an SSDP reply's LOCATION header."""
    match = _LOCATION_RE.search(payload.decode("utf-8", "replace"))
    if not match:
        return None
    host = urllib.request.urlparse(match.group(1)).hostname
    return host or None


def ssdp_search(timeout: float = 3.0) -> set[str]:
    """Broadcast an SSDP search and collect the IPs of devices that answer."""
    ips: set[str] = set()
    sock = socket.socket(socket.AF_INET, socket.SOCK_DGRAM, socket.IPPROTO_UDP)
    try:
        sock.setsockopt(socket.IPPROTO_IP, socket.IP_MULTICAST_TTL, 2)
        sock.settimeout(timeout)
        for target in SSDP_TARGETS:
            msg = (
                "M-SEARCH * HTTP/1.1\r\n"
                f"HOST: {SSDP_ADDR[0]}:{SSDP_ADDR[1]}\r\n"
                'MAN: "ssdp:discover"\r\n'
                "MX: 2\r\n"
                f"ST: {target}\r\n\r\n"
            )
            sock.sendto(msg.encode(), SSDP_ADDR)
        while True:
            try:
                payload, addr = sock.recvfrom(65507)
            except socket.timeout:
                break
            ips.add(parse_ssdp_response(payload) or addr[0])
    except OSError:
        pass
    finally:
        sock.close()
    return ips


def local_ip() -> str | None:
    """This computer's address on the home network (no traffic is actually sent)."""
    s = socket.socket(socket.AF_INET, socket.SOCK_DGRAM)
    try:
        s.connect(("10.255.255.255", 1))
        return s.getsockname()[0]
    except OSError:
        return None
    finally:
        s.close()


def subnet_hosts(ip: str) -> list[str]:
    net = ipaddress.ip_network(f"{ip}/24", strict=False)
    return [str(h) for h in net.hosts() if str(h) != ip]


def _port_open(ip: str, port: int = TV_API_PORT, timeout: float = 0.4) -> bool:
    try:
        with socket.create_connection((ip, port), timeout=timeout):
            return True
    except OSError:
        return False


def discover(timeout: float = 3.0, scan_subnet: bool = True) -> list[TVInfo]:
    """Find Samsung TVs. Tries SSDP first, then a subnet scan if nothing answered."""
    found: dict[str, TVInfo] = {}

    def check(ips: set[str] | list[str]) -> None:
        with ThreadPoolExecutor(max_workers=32) as pool:
            for info in pool.map(probe, ips):
                if info:
                    found[info.ip] = info

    check(ssdp_search(timeout))

    if not found and scan_subnet:
        me = local_ip()
        if me and ipaddress.ip_address(me).is_private:
            hosts = subnet_hosts(me)
            with ThreadPoolExecutor(max_workers=64) as pool:
                open_hosts = [h for h, ok in zip(hosts, pool.map(_port_open, hosts)) if ok]
            check(open_hosts)

    return sorted(found.values(), key=lambda t: t.ip)
