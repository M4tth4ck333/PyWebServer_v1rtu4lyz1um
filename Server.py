from __future__ import annotations

import asyncio
import datetime
from dataclasses import dataclass, field
from typing import Any

from bleak import BleakClient, BleakScanner


@dataclass
class MotionControllerBridge:
    """Kapselt GamepadMotionHelpers- und JoyShockMapper-Zustände für BLE- und Emulator-Ziele."""

    mapper_profile: str = "joyshock_default"
    gyro_sensitivity: float = 1.0
    deadzone: float = 0.08
    last_motion: dict[str, Any] = field(default_factory=dict)

    def normalize_motion_sample(
        self,
        device_address: str,
        gx: float = 0.0,
        gy: float = 0.0,
        gz: float = 0.0,
        ax: float = 0.0,
        ay: float = 0.0,
        az: float = 1.0,
        buttons: list[str] | None = None,
    ) -> dict[str, Any]:
        # Deadzone-Filterung für ruhige Gyro-/Stick-Werte
        rx = 0.0 if abs(gx) < self.deadzone else round(gx * self.gyro_sensitivity, 4)
        ry = 0.0 if abs(gy) < self.deadzone else round(gy * self.gyro_sensitivity, 4)
        rz = 0.0 if abs(gz) < self.deadzone else round(gz * self.gyro_sensitivity, 4)

        sample = {
            "source": "ble+GamepadMotionHelpers+JoyShockMapper",
            "profile": self.mapper_profile,
            "device": device_address,
            "gyro": {"x": rx, "y": ry, "z": rz},
            "accel": {"x": round(ax, 4), "y": round(ay, 4), "z": round(az, 4)},
            "buttons": list(buttons or []),
            "utc": datetime.datetime.now(datetime.timezone.utc).isoformat(),
        }
        self.last_motion = sample
        return sample


@dataclass
class MetaKernelBleIgvmHub:
    """Verbindet BLEManager, Motion/JoyShockMapper, buildigvm und DOM/JSONPath am MetaKernel."""

    scanner: BleakScanner = field(default_factory=BleakScanner)
    connected_devices: dict[str, BleakClient] = field(default_factory=dict)
    motion_bridge: MotionControllerBridge = field(default_factory=MotionControllerBridge)
    igvm_bridge: Any | None = None  # BuildIgvmBridge aus buildigvm_cffi.py
    dom_registry: Any | None = None  # AstDomRegistry, falls vorhanden
    event_log: list[dict[str, Any]] = field(default_factory=list)

    def _record_event(self, kind: str, payload: dict[str, Any]) -> dict[str, Any]:
        entry = {
            "kind": kind,
            "utc": datetime.datetime.now(datetime.timezone.utc).isoformat(),
            "payload": payload,
        }
        self.event_log.append(entry)
        return entry

    async def scan_devices(self, timeout: float = 4.0) -> list[dict[str, Any]]:
        devices = await BleakScanner.discover(timeout=timeout)
        found = [
            {
                "name": getattr(d, "name", None) or "UnknownBLE",
                "address": getattr(d, "address", ""),
                "rssi": getattr(d, "rssi", None),
            }
            for d in devices
        ]
        self._record_event("ble_scan", {"count": len(found), "devices": found})
        return found

    async def connect_device(self, address: str) -> dict[str, Any]:
        client = BleakClient(address)
        try:
            await client.connect()
            self.connected_devices[address] = client
            info = {"address": address, "connected": True}
        except Exception as exc:
            info = {"address": address, "connected": False, "error": str(exc)}
        return self._record_event("ble_connect", info)

    async def disconnect_device(self, address: str) -> dict[str, Any]:
        client = self.connected_devices.pop(address, None)
        if client is not None:
            try:
                await client.disconnect()
            except Exception:
                pass
        return self._record_event("ble_disconnect", {"address": address, "connected": False})

    def push_motion_frame(self, address: str, motion_data: dict[str, Any]) -> dict[str, Any]:
        sample = self.motion_bridge.normalize_motion_sample(
            device_address=address,
            gx=float(motion_data.get("gx", 0.0)),
            gy=float(motion_data.get("gy", 0.0)),
            gz=float(motion_data.get("gz", 0.0)),
            ax=float(motion_data.get("ax", 0.0)),
            ay=float(motion_data.get("ay", 0.0)),
            az=float(motion_data.get("az", 1.0)),
            buttons=list(motion_data.get("buttons") or []),
        )
        return self._record_event("motion_sample", sample)

    def trigger_igvm_build(self, regions: list[dict[str, Any]], out_path: str = "./guest_bundle.igvm") -> dict[str, Any]:
        if self.igvm_bridge is None:
            raise RuntimeError("Kein buildigvm-Bridge-Objekt (BuildIgvmBridge) an MetaKernelBleIgvmHub gebunden.")
        build_res = self.igvm_bridge.build_image(regions=regions, out_path=out_path)
        return self._record_event("igvm_build", build_res)

    def dom_snapshot(self) -> dict[str, Any]:
        return {
            "connected_ble": list(self.connected_devices.keys()),
            "last_motion": self.motion_bridge.last_motion,
            "events_count": len(self.event_log),
            "recent_events": self.event_log[-10:],
        }

    def query_dom(self, path_expr: str = "$", default: Any = None) -> Any:
        return JsonPathDunder(self.dom_snapshot())(path_expr, default=default)
