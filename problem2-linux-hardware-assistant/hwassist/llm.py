"""LLM backends with one interface: chat(messages, tools) -> {"content": str, "tool_calls": [{"name", "arguments"}]}

- OllamaClient: a LOCAL model (nothing leaves the machine). Needs `ollama serve` and a tool-capable model.
- KeywordLLM: offline fallback that routes by keywords and writes templated answers from tool output.
  Lets the whole pipeline run (and be tested) with no model installed.
"""
from __future__ import annotations

import json
import urllib.request
from typing import Any, Dict, List


class OllamaClient:
    def __init__(self, model: str = "qwen2.5:7b", host: str = "http://localhost:11434", timeout: int = 120):
        self.model, self.host, self.timeout = model, host.rstrip("/"), timeout

    def available(self) -> bool:
        """True only if the server is up AND the requested model is installed."""
        self.reason = ""
        try:
            data = json.loads(urllib.request.urlopen(self.host + "/api/tags", timeout=2).read())
        except Exception:
            self.reason = "Ollama is not reachable on " + self.host
            return False
        names = [m.get("name", "") for m in data.get("models", [])]
        if self.model in names or (self.model + ":latest") in names:
            return True
        self.reason = f"model '{self.model}' is not installed (run: ollama pull {self.model})"
        return False

    def chat(self, messages: List[dict], tools: List[dict]) -> Dict[str, Any]:
        body = json.dumps({"model": self.model, "messages": messages, "tools": tools,
                           "stream": False, "options": {"temperature": 0}}).encode()
        req = urllib.request.Request(self.host + "/api/chat", body, {"Content-Type": "application/json"})
        msg = json.loads(urllib.request.urlopen(req, timeout=self.timeout).read())["message"]
        calls = [{"name": c["function"]["name"], "arguments": c["function"].get("arguments", {})}
                 for c in msg.get("tool_calls") or []]
        return {"content": msg.get("content", ""), "tool_calls": calls}


def _topics(text: str) -> List[str]:
    t = text.lower()
    tools: List[str] = []
    mem = any(w in t for w in ("ram", "memory"))
    if (mem or "slot" in t) and any(w in t for w in ("upgrade", "add more", "add ", "expand", "maximum", "max ", "support")):
        tools.append("get_ram_upgrade_options")
    elif "slot" in t:
        tools.append("get_memory_slots")
    elif mem:
        tools.append("get_memory_usage")
    if any(w in t for w in ("cpu", "processor", "cores", "threads")):
        tools.append("get_cpu")
    if any(w in t for w in ("ssd", "nvme", "hdd", "disk", "storage", "drive")):
        tools.append("get_storage")
    if any(w in t for w in ("gpu", "graphics", "video card")):
        tools.append("get_gpu")
    if any(w in t for w in ("laptop model", "which laptop", "manufacturer", "bios", "kernel", "what machine", "model is my")):
        tools.append("get_system_info")
    return tools


def _fmt(name: str, r: Dict[str, Any]) -> str:
    if not r.get("ok"):
        return f"I couldn't determine that ({r.get('error')}). {r.get('hint', '')}".strip()
    d = r["data"]
    if name == "get_cpu":
        cores = f"{d['physical_cores']} cores / " if d.get("physical_cores") else ""
        return f"Your CPU is {d.get('model') or 'unknown'} ({cores}{d.get('logical_cpus', '?')} threads)."
    if name == "get_memory_usage":
        gib = 1024 ** 3
        return f"The system sees {d['total_bytes'] / gib:.1f} GB of RAM, with {d['available_bytes'] / gib:.1f} GB available right now."
    if name == "get_memory_slots":
        mods = ", ".join(f"{m['slot']}: {m['size_gb']:g} GB {m['type']}" for m in d["modules"] if m["size_gb"]) or "none"
        mx = f"{d['max_capacity_gb']:g} GB" if d["max_capacity_gb"] else "not reported"
        return f"{d['slots_used']} of {d['slots_total']} slots are used ({mods}). Board maximum: {mx}."
    if name == "get_ram_upgrade_options":
        base = f"You have {d['installed_gb']:g} GB in {d['slots_used']} of {d['slots_total']} slots."
        if d["max_capacity_gb"] is None:
            return base + " I can't tell the board's maximum capacity from this machine, so I can't say how much you can add."
        if d["can_add"]:
            return (f"{base} The board supports up to {d['max_capacity_gb']:g} GB, so you can add a stick of up to "
                    f"{d['max_stick_gb']} GB. (Note: firmware-reported limits can be conservative or optimistic; check the vendor spec.)")
        return f"{base} The board supports up to {d['max_capacity_gb']:g} GB, but I can't suggest an addition: {d['reason']}."
    if name == "get_storage":
        if not d:
            return "I found no disks."
        return "Disks: " + "; ".join(f"{x['name']} is a {x['size_gb']} GB {x['kind']}" + (f" ({x['model']})" if x['model'] else "") for x in d) + "."
    if name == "get_gpu":
        if not d:
            return "I found no graphics adapter via lspci."
        return "Graphics: " + "; ".join(f"{g['vendor']} {g['model']}" for g in d) + "."
    if name == "get_system_info":
        return f"This is a {d.get('vendor') or 'unknown vendor'} {d.get('product') or 'unknown model'} (BIOS {d.get('bios_version') or 'unknown'}, kernel {d.get('kernel') or 'unknown'})."
    return json.dumps(d)


class KeywordLLM:
    def chat(self, messages: List[dict], tools: List[dict]) -> Dict[str, Any]:
        last = messages[-1]
        if last["role"] == "user":
            names = _topics(last["content"])
            if not names:
                return {"content": "I can answer questions about this machine's CPU, RAM (and upgrades), storage, GPU and model. "
                                   "I don't know the answer to that from what I can inspect.", "tool_calls": []}
            return {"content": "", "tool_calls": [{"name": n, "arguments": {}} for n in names]}
        parts = []
        for m in reversed(messages):
            if m["role"] == "user":
                break
            if m["role"] == "tool":
                parts.append(_fmt(m["tool_name"], json.loads(m["content"])))
        return {"content": " ".join(reversed(parts)), "tool_calls": []}
