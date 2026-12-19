"""What this computer has (CPU cores, memory) and the recommended Threads / Memory defaults for the aligners."""
from __future__ import annotations
import os, subprocess, sys


def cpu_count() -> int:
    try: return len(os.sched_getaffinity(0))
    except Exception: return os.cpu_count() or 4


def total_mem_gb() -> int:
    """Physical memory in GB (0 if unknown)."""
    try:
        if sys.platform == "darwin":
            return int(int(subprocess.run(["sysctl", "-n", "hw.memsize"], capture_output=True, text=True, timeout=3).stdout.strip()) / 1024**3)
        if sys.platform.startswith("win"):
            import ctypes
            class MS(ctypes.Structure):
                _fields_ = [("dwLength", ctypes.c_ulong), ("dwMemoryLoad", ctypes.c_ulong), ("ullTotalPhys", ctypes.c_ulonglong), ("ullAvailPhys", ctypes.c_ulonglong),
                            ("ullTotalPageFile", ctypes.c_ulonglong), ("ullAvailPageFile", ctypes.c_ulonglong), ("ullTotalVirtual", ctypes.c_ulonglong),
                            ("ullAvailVirtual", ctypes.c_ulonglong), ("ullAvailExtendedVirtual", ctypes.c_ulonglong)]
            m = MS(); m.dwLength = ctypes.sizeof(MS); ctypes.windll.kernel32.GlobalMemoryStatusEx(ctypes.byref(m))
            return int(m.ullTotalPhys / 1024**3)
        return int(os.sysconf("SC_PAGE_SIZE") * os.sysconf("SC_PHYS_PAGES") / 1024**3)
    except Exception:
        return 0


def default_threads(cores: int | None = None) -> int:
    """All cores but one, so the computer stays usable."""
    return max(1, (cores or cpu_count()) - 1)


def default_mem_gb(total: int | None = None) -> int:
    """About 85% of memory, leaving at least 4 GB for the system (32 GB if memory is unknown)."""
    total = total_mem_gb() if total is None else total
    if total <= 0: return 32
    return max(4, min(total - 4, int(total * 0.85)))


def summary() -> dict:
    c, m = cpu_count(), total_mem_gb()
    return {"cores": c, "mem_gb": m, "threads": default_threads(c), "mem": default_mem_gb(m)}
