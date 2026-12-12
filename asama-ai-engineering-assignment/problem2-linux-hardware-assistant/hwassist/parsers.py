"""Turn raw command output into small, normalised dicts. Pure functions, easy to test."""
from __future__ import annotations

import json
import re
import shlex
from typing import Any, Dict, List, Optional


def _num(s: Any) -> Optional[float]:
    try:
        return float(str(s).strip())
    except (TypeError, ValueError):
        return None


def to_gb(s: str) -> Optional[float]:
    """'16 GB' / '32768 MB' / '1 TB' -> GB. 'No Module Installed' -> None."""
    m = re.match(r"\s*(\d+(?:\.\d+)?)\s*(kB|KB|MB|GB|TB)\b", s or "")
    if not m:
        return None
    return float(m.group(1)) * {"KB": 1 / 1024 / 1024, "MB": 1 / 1024, "GB": 1.0, "TB": 1024.0}[m.group(2).upper()]


def _flatten_lscpu(items: List[dict], out: Dict[str, str]) -> None:
    for it in items:
        out[it.get("field", "").rstrip(":").strip()] = (it.get("data") or "").strip()
        _flatten_lscpu(it.get("children") or [], out)


def parse_lscpu(text: str) -> Dict[str, Any]:
    f: Dict[str, str] = {}
    _flatten_lscpu(json.loads(text).get("lscpu", []), f)
    sockets, cps = _num(f.get("Socket(s)")), _num(f.get("Core(s) per socket"))
    return {
        "model": f.get("Model name") or None,
        "architecture": f.get("Architecture") or None,
        "logical_cpus": int(_num(f.get("CPU(s)"))) if _num(f.get("CPU(s)")) is not None else None,
        "physical_cores": int(sockets * cps) if sockets and cps else None,
        "threads_per_core": int(_num(f.get("Thread(s) per core"))) if _num(f.get("Thread(s) per core")) else None,
        "max_mhz": _num(f.get("CPU max MHz")),
    }


def parse_free(text: str) -> Dict[str, Any]:
    out: Dict[str, Any] = {}
    for line in text.splitlines():
        parts = line.split()
        if parts and parts[0] == "Mem:" and len(parts) >= 7:
            out.update(total_bytes=int(parts[1]), used_bytes=int(parts[2]), available_bytes=int(parts[6]))
        elif parts and parts[0] == "Swap:" and len(parts) >= 3:
            out.update(swap_total_bytes=int(parts[1]))
    if "total_bytes" not in out:
        raise ValueError("unrecognised `free` output")
    return out


def parse_lsblk(text: str) -> List[Dict[str, Any]]:
    disks = []
    for d in json.loads(text).get("blockdevices", []):
        if d.get("type") != "disk":
            continue
        rota = d.get("rota")
        rotational = rota in (True, 1, "1", "true")
        name, tran = d.get("name", ""), (d.get("tran") or "").lower() or None
        nvme = name.startswith("nvme") or tran == "nvme"
        kind = "NVMe SSD" if nvme else ("HDD" if rotational else "SSD")
        size = _num(d.get("size"))
        disks.append({
            "name": name, "kind": kind, "is_nvme": nvme, "rotational": rotational,
            "transport": tran, "model": (d.get("model") or "").strip() or None,
            "size_gb": round(size / 1e9, 1) if size else None,
        })
    return disks


def parse_lspci_gpus(text: str) -> List[Dict[str, str]]:
    gpus = []
    for line in text.splitlines():
        try:
            parts = shlex.split(line)
        except ValueError:
            continue
        if len(parts) >= 4 and any(k in parts[1] for k in ("VGA", "3D controller", "Display controller")):
            gpus.append({"slot": parts[0], "class": parts[1], "vendor": parts[2], "model": parts[3]})
    return gpus


def parse_dmidecode_memory(text: str) -> Dict[str, Any]:
    """Slots, installed modules and max capacity. Serial numbers etc. are never read."""
    arrays: List[Dict[str, str]] = []
    devices: List[Dict[str, str]] = []
    for block in re.split(r"\n\s*\n", text):
        lines = [l.strip() for l in block.strip().splitlines()]
        fields = {k.strip(): v.strip() for k, _, v in (l.partition(":") for l in lines if ":" in l)}
        if "Physical Memory Array" in lines:
            arrays.append(fields)
        elif "Memory Device" in lines:
            devices.append(fields)
    if not arrays and not devices:
        raise ValueError("no memory info in dmidecode output")
    modules = []
    for d in devices:
        gb = to_gb(d.get("Size", ""))
        modules.append({"slot": d.get("Locator"), "size_gb": gb, "type": d.get("Type"),
                        "speed": d.get("Configured Memory Speed") or d.get("Speed")})
    slots_total = sum(int(_num(a.get("Number Of Devices")) or 0) for a in arrays) or len(devices)
    maxes = [to_gb(a.get("Maximum Capacity", "")) for a in arrays]
    max_gb = sum(m for m in maxes if m is not None) if maxes and all(m is not None for m in maxes) else None
    used = [m for m in modules if m["size_gb"]]
    return {"slots_total": slots_total, "slots_used": len(used),
            "installed_gb": sum(m["size_gb"] for m in used), "max_capacity_gb": max_gb,
            "modules": modules}
