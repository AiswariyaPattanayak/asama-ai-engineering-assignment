"""Safe command execution. The ONLY way this project touches the system.

- Fixed allow-list: callers pass a key, never a command string.
- argv lists only (no shell), timeout, output size cap.
- Privileged commands try `sudo -n` (never prompts) and degrade to a clear error.
"""
from __future__ import annotations

import os
import shutil
import subprocess
from dataclasses import dataclass
from typing import Dict, Optional

# key -> (argv, needs_root)
COMMANDS: Dict[str, tuple] = {
    "lscpu": (["lscpu", "-J"], False),
    "lsblk": (["lsblk", "-J", "-b", "-o", "NAME,SIZE,TYPE,ROTA,TRAN,MODEL"], False),
    "free": (["free", "-b"], False),
    "lspci": (["lspci", "-mm"], False),
    "dmidecode_memory": (["dmidecode", "-t", "memory"], True),
}
# Non-sensitive DMI fields only. Serial numbers / UUIDs are deliberately absent.
DMI_FILES: Dict[str, str] = {
    "vendor": "/sys/class/dmi/id/sys_vendor",
    "product": "/sys/class/dmi/id/product_name",
    "bios_version": "/sys/class/dmi/id/bios_version",
}
MAX_OUTPUT = 200_000
TIMEOUT_S = 5


@dataclass
class Result:
    ok: bool
    output: str = ""
    error: Optional[str] = None  # not_installed | permission_denied | timeout | failed | unavailable


class SystemRunner:
    def run(self, key: str) -> Result:
        if key not in COMMANDS:
            raise ValueError(f"command not allow-listed: {key!r}")
        argv, needs_root = COMMANDS[key]
        argv = list(argv)
        if shutil.which(argv[0]) is None:
            # dmidecode often lives in /usr/sbin, which may not be on a user's PATH
            alt = "/usr/sbin/" + argv[0]
            if os.path.exists(alt):
                argv[0] = alt
            else:
                return Result(False, error="not_installed")
        if needs_root and hasattr(os, "geteuid") and os.geteuid() != 0:
            if shutil.which("sudo") is None:
                return Result(False, error="permission_denied")
            argv = ["sudo", "-n"] + argv
        try:
            p = subprocess.run(argv, capture_output=True, text=True, timeout=TIMEOUT_S, shell=False)
        except subprocess.TimeoutExpired:
            return Result(False, error="timeout")
        except OSError:
            return Result(False, error="failed")
        if p.returncode != 0:
            err = (p.stderr or "").lower()
            if "permission" in err or "password" in err or "not allowed" in err:
                return Result(False, error="permission_denied")
            return Result(False, error="failed")
        return Result(True, output=p.stdout[:MAX_OUTPUT])

    def read_dmi(self, field: str) -> Result:
        path = DMI_FILES.get(field)
        if path is None:
            raise ValueError(f"dmi field not allow-listed: {field!r}")
        try:
            with open(path, "r", encoding="utf-8", errors="replace") as f:
                return Result(True, output=f.read(500).strip())
        except OSError:
            return Result(False, error="unavailable")


class FakeRunner:
    """Replays canned output. Used by tests and by --mock (handy on non-Linux machines)."""

    def __init__(self, outputs: Dict[str, str], dmi: Optional[Dict[str, str]] = None,
                 errors: Optional[Dict[str, str]] = None):
        self.outputs, self.dmi, self.errors = outputs, dmi or {}, errors or {}

    def run(self, key: str) -> Result:
        if key not in COMMANDS:
            raise ValueError(f"command not allow-listed: {key!r}")
        if key in self.errors:
            return Result(False, error=self.errors[key])
        if key in self.outputs:
            return Result(True, output=self.outputs[key])
        return Result(False, error="not_installed")

    def read_dmi(self, field: str) -> Result:
        if field not in DMI_FILES:
            raise ValueError(f"dmi field not allow-listed: {field!r}")
        return Result(True, output=self.dmi[field]) if field in self.dmi else Result(False, error="unavailable")
