"""Passive carrier inventory and dry connection plans; never opens a carrier.

Providers and drivers are registered by source code, never loaded from a device
advertisement. Presence and configured capabilities remain unverified. This
module grants no authority to connect, transmit, record, pair, or probe.
"""
from __future__ import annotations

from dataclasses import dataclass
from itertools import islice
from pathlib import Path
import os
import re
import socket
from typing import Callable, Iterable, Mapping

MAX_CARRIERS = 128
Provider = Callable[[], Iterable[Mapping[str, object]]]


def _text(value: object, maximum: int = 160) -> str:
    if not isinstance(value, str) or not value or len(value) > maximum or any(ord(c) < 32 for c in value):
        raise ValueError("invalid carrier text")
    return value


def _names(values: object) -> tuple[str, ...]:
    if not isinstance(values, (list, tuple, set, frozenset)) or len(values) > 8:
        raise ValueError("invalid carrier capabilities")
    if any(not isinstance(v, str) or re.fullmatch(r"[a-z][a-z0-9_.-]{0,63}", v) is None for v in values):
        raise ValueError("invalid capability name")
    return tuple(sorted(set(values)))


@dataclass(frozen=True)
class AdapterDriver:
    """Source-defined transport limits, not an assertion about attached hardware."""

    name: str
    capabilities: tuple[str, ...]
    mtu: int
    encoding: str

    def __post_init__(self) -> None:
        _names((self.name,))
        capabilities = _names(self.capabilities)
        if not capabilities or type(self.mtu) is not int or not 32 <= self.mtu <= 65535:
            raise ValueError("invalid driver limits")
        object.__setattr__(self, "capabilities", capabilities)
        _names((self.encoding,))


class DriverRegistry:
    def __init__(self, drivers: Iterable[AdapterDriver] = ()) -> None:
        self._drivers: dict[str, AdapterDriver] = {}
        for driver in drivers:
            self.register(driver)

    def register(self, driver: AdapterDriver) -> None:
        if not isinstance(driver, AdapterDriver) or driver.name in self._drivers or len(self._drivers) >= 32:
            raise ValueError("invalid or duplicate carrier driver")
        self._drivers[driver.name] = driver

    def plans(self, capabilities: tuple[str, ...], required: tuple[str, ...], mtu: int | None) -> list[dict]:
        result = []
        for driver in sorted(self._drivers.values(), key=lambda item: item.name):
            supported = set(driver.capabilities)
            if supported.issubset(capabilities) and set(required).issubset(supported):
                link_mtu = min(driver.mtu, mtu or driver.mtu)
                frame_mtu = min(link_mtu, 512)
                result.append({"driver": driver.name, "capabilities": list(driver.capabilities),
                               "payload_mtu": link_mtu,
                               "suggested_mtu": frame_mtu if frame_mtu >= 64 else None, "encoding": driver.encoding,
                               "mtu_scope": "PAYLOAD_BEFORE_CARRIER_ENCODING",
                               "state": "CONNECTION_REQUIRED" if frame_mtu >= 64 else "UNSUPPORTED_FRAME_MTU", "connected": False,
                               "requires": ["explicit_task_approval", "verified_target", "active_deadline"],
                               "verification": "DECLARED_UNVERIFIED"})
        return result


def default_registry() -> DriverRegistry:
    # Payload suggestions for a future verified adapter; no device is selected.
    return DriverRegistry((AdapterDriver("ip_data", ("ip_data",), 1200, "binary"),
                           AdapterDriver("text_packet", ("text_packet",), 96, "base64"),
                           AdapterDriver("kiss_host", ("kiss_host",), 128, "kiss")))


def _serial_inventory() -> Iterable[Mapping[str, object]]:
    if os.name == "nt":
        import winreg
        try:
            with winreg.OpenKey(winreg.HKEY_LOCAL_MACHINE, r"HARDWARE\DEVICEMAP\SERIALCOMM") as key:
                for index in range(MAX_CARRIERS):
                    try:
                        _, port, _ = winreg.EnumValue(key, index)
                    except OSError:
                        break
                    yield {"id": port, "label": port, "kind": "serial_port"}
        except FileNotFoundError:
            return
    else:
        seen = set()
        for pattern in ("serial/by-id/*", "ttyUSB*", "ttyACM*", "ttyS*", "cu.*"):
            for port in islice(Path("/dev").glob(pattern), MAX_CARRIERS):
                name = str(port)
                if name not in seen:
                    seen.add(name)
                    yield {"id": name, "label": name, "kind": "serial_port"}


def _interface_inventory() -> Iterable[Mapping[str, object]]:
    for index, name in socket.if_nameindex():
        yield {"id": f"interface:{index}:{name}", "label": name, "kind": "network_interface"}


def _descriptor(raw: Mapping[str, object], source: str, registry: DriverRegistry, required: tuple[str, ...]) -> dict:
    if not isinstance(raw, Mapping) or set(raw) - {"id", "label", "kind", "capabilities", "mtu"}:
        raise ValueError("invalid carrier descriptor fields")
    identity = _text(raw.get("id"), 512)
    capabilities = _names(raw.get("capabilities", ()))
    mtu = raw.get("mtu")
    if mtu is not None and (type(mtu) is not int or not 32 <= mtu <= 65535):
        raise ValueError("invalid carrier mtu")
    plans = registry.plans(capabilities, required, mtu)
    return {"id": identity, "source": source, "label": _text(raw.get("label", identity), 512),
            "kind": _text(raw.get("kind", "unknown"), 64), "state": "PRESENT_UNVERIFIED", "connected": False,
            "reported_capabilities": list(capabilities), "capability_evidence": "DECLARED_UNVERIFIED",
            "known_capabilities": sorted({cap for plan in registry.plans(capabilities, (), mtu) for cap in plan["capabilities"]}),
            "connection_plans": plans}


def discover(*, providers: Mapping[str, Provider] | None = None, adapters: Iterable[Mapping[str, object]] = (),
             registry: DriverRegistry | None = None, required_capabilities: Iterable[str] = ()) -> dict:
    """Return JSON-safe passive observations; inject providers={} for fixtures.

    Optional configured/installed adapter descriptions are bounded hints. A
    matching plan proves neither a live link nor AX.25/physical radio operation.
    Actual connection must use the application's existing approval policy.
    """
    registry = registry if registry is not None else default_registry()
    required = _names(tuple(islice(required_capabilities, 9)))
    sources = {"os_serial": _serial_inventory, "os_interfaces": _interface_inventory} if providers is None else dict(providers)
    if len(sources) > 16:
        raise ValueError("too many carrier providers")
    carriers, errors, seen = [], [], set()
    truncated = False
    for source, provider in sources.items():
        _names((source,))
        if not callable(provider):
            raise ValueError("invalid carrier provider")
        try:
            for index, raw in enumerate(islice(provider(), MAX_CARRIERS + 1)):
                if index >= MAX_CARRIERS:
                    truncated = True
                    break
                carrier = _descriptor(raw, source, registry, required)
                key = (source, carrier["id"])
                if key in seen:
                    continue
                if len(carriers) >= MAX_CARRIERS:
                    truncated = True
                    break
                seen.add(key)
                carriers.append(carrier)
        except Exception as exc:
            errors.append({"source": source, "error": type(exc).__name__})
    for index, raw in enumerate(islice(adapters, MAX_CARRIERS + 1)):
        if index >= MAX_CARRIERS or len(carriers) >= MAX_CARRIERS:
            raise ValueError("too many configured carriers")
        carriers.append(_descriptor(raw, "configured", registry, required))
    return {"schema": "gg.carrier-discovery.v1", "state": "DISCOVERY_ONLY", "connected": False,
            "carriers": carriers, "errors": errors, "truncated": truncated,
            "required_capabilities": list(required),
            "limitations": ["presence_and_capabilities_unverified", "no_connection_or_transmission",
                            "kiss_host_does_not_verify_ax25_or_physical_radio"]}
