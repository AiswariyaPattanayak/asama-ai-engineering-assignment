"""Tools the LLM may call. Each is narrow, read-only, takes NO arguments, returns structured JSON.

The model never supplies a command, path or argument: it can only pick a tool name from this list.
Arithmetic (e.g. RAM upgrade headroom) is done here in code, not left to the model.
"""
from __future__ import annotations

import platform
import time
from typing import Any, Callable, Dict, List

from . import parsers

STANDARD_STICKS_GB = [2, 4, 8, 16, 32, 64, 128]
HINTS = {
    "permission_denied": "This needs root. Run the assistant with sudo, or allow exactly this command via a sudoers rule (see README).",
    "not_installed": "The required system tool is not installed on this machine.",
    "unavailable": "This information is not exposed by this machine (common inside VMs).",
    "timeout": "The command took too long to respond.",
    "failed": "The command failed.",
}


def _err(code: str) -> Dict[str, Any]:
    return {"ok": False, "error": code, "hint": HINTS.get(code, "")}


class Toolbox:
    CACHE_TTL_S = 30

    def __init__(self, runner):
        self.runner = runner
        self._cache: Dict[str, tuple] = {}
        self._tools: Dict[str, tuple] = {
            "get_cpu": ("CPU model, cores and threads.", self.get_cpu),
            "get_memory_usage": ("Total and available RAM right now.", self.get_memory_usage),
            "get_memory_slots": ("RAM slots: total, used, installed modules, board maximum capacity (needs root).", self.get_memory_slots),
            "get_ram_upgrade_options": ("Whether more RAM can be added and the largest stick that fits.", self.get_ram_upgrade_options),
            "get_storage": ("Disks: size, SSD/HDD, NVMe or not.", self.get_storage),
            "get_gpu": ("Graphics adapters (integrated and discrete).", self.get_gpu),
            "get_system_info": ("Laptop vendor, model, BIOS version, kernel.", self.get_system_info),
        }

    # ---- public API used by the agent
    def specs(self) -> List[dict]:
        return [{"type": "function", "function": {"name": n, "description": d,
                 "parameters": {"type": "object", "properties": {}}}} for n, (d, _) in self._tools.items()]

    def call(self, name: str) -> Dict[str, Any]:
        if name not in self._tools:
            return {"ok": False, "error": "unknown_tool", "hint": "Only the listed tools exist."}
        hit = self._cache.get(name)
        if hit and time.time() - hit[0] < self.CACHE_TTL_S:
            return hit[1]
        try:
            res = self._tools[name][1]()
        except Exception:  # malformed output etc: report, never guess
            res = _err("failed")
        if res.get("ok"):
            self._cache[name] = (time.time(), res)
        return res

    # ---- tools
    def _run(self, key: str, parser: Callable[[str], Any]) -> Dict[str, Any]:
        r = self.runner.run(key)
        if not r.ok:
            return _err(r.error or "failed")
        try:
            return {"ok": True, "data": parser(r.output)}
        except (ValueError, KeyError, TypeError):
            return _err("failed")

    def get_cpu(self):
        return self._run("lscpu", parsers.parse_lscpu)

    def get_memory_usage(self):
        return self._run("free", parsers.parse_free)

    def get_memory_slots(self):
        return self._run("dmidecode_memory", parsers.parse_dmidecode_memory)

    def get_storage(self):
        return self._run("lsblk", parsers.parse_lsblk)

    def get_gpu(self):
        return self._run("lspci", parsers.parse_lspci_gpus)

    def get_system_info(self):
        data: Dict[str, Any] = {"kernel": platform.release() or None}
        for field in ("vendor", "product", "bios_version"):
            r = self.runner.read_dmi(field)
            data[field] = r.output if r.ok and r.output else None
        return {"ok": True, "data": data}

    def get_ram_upgrade_options(self):
        s = self.get_memory_slots()
        if not s["ok"]:
            return s
        d = s["data"]
        total, used, installed, maxc = d["slots_total"], d["slots_used"], d["installed_gb"], d["max_capacity_gb"]
        free = total - used
        out: Dict[str, Any] = {"slots_total": total, "slots_used": used, "slots_free": free,
                               "installed_gb": installed, "max_capacity_gb": maxc,
                               "can_add": None, "max_stick_gb": None, "reason": None,
                               "caveat": "Firmware-reported maximum can differ from what the board really supports."}
        if maxc is None:
            out["reason"] = "board maximum capacity not reported"
        elif free <= 0:
            out.update(can_add=False, reason="all slots are in use; you would have to replace modules")
        elif maxc - installed <= 0:
            out.update(can_add=False, reason="already at the board's maximum capacity")
        else:
            per_slot = (maxc - installed) / free
            fits = [s_ for s_ in STANDARD_STICKS_GB if s_ <= per_slot]
            out.update(can_add=bool(fits), max_stick_gb=max(fits) if fits else None,
                       reason=None if fits else "remaining headroom is smaller than the smallest standard module")
        return {"ok": True, "data": out}
