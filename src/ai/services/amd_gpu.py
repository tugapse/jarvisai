"""Memory of AMD GPUs, for the checks gpu_advisor makes with nvidia-smi on NVIDIA GPUs.

Windows: the adapters come from DXGI (name, vendor, dedicated memory, LUID) and what they use from
the "GPU Adapter Memory" / "GPU Process Memory" performance counters, read through PDH by their
English names (so on any Windows language). Only dedicated memory counts: on an integrated GPU that
is the memory the BIOS reserves for it, and llama.cpp's Vulkan backend fails once it runs out, even
though Vulkan also reports the shared system memory as free.

Linux: the amdgpu driver's sysfs files (mem_info_vram_total / mem_info_vram_used).

Every function returns empty results instead of raising when the memory cannot be read.
"""

import glob
import os
import sys
from typing import List, Optional, Tuple
from ai.services.locale_service import LocaleService


def _t(key: str, /, **kwargs: object) -> str:
    """
    Retrieves a localized string using a specific key.

    :param key: The localization key to look up.
    :param kwargs: Keyword arguments to format the string.
    :return: The translated string.
    """
    return LocaleService.get_instance().get(f"services.amd_gpu.{key}", **kwargs)


AMD_VENDOR_ID = 0x1002
DRM_ROOT = "/sys/class/drm"  # Linux: one cardN folder per GPU
_MB = 1024 * 1024


def adapters() -> List[dict]:
    """
    Retrieves information for all detected AMD GPUs.

    Returns a list of dictionaries, where each dictionary represents a GPU
    and contains details such as name, total memory, used memory, utilization,
    temperature, and LUID (if on Windows). Returns an empty list if no
    GPUs are found or if an error occurs during detection.
    """
    try:
        if sys.platform == "win32":
            return _windows_adapters()
        if sys.platform.startswith("linux"):
            return _linux_adapters()
    except Exception:
        pass
    return []


def processes(adapter: dict) -> List[Tuple[int, str, int]]:
    """
    Retrieves the processes currently using a specific AMD GPU adapter.

    :param adapter: A dictionary representing the GPU adapter, expected to contain 'luid'.
    :return: A list of tuples, where each tuple is (pid, process name, dedicated MB)
             for a process using the adapter. Returns an empty list if on Linux or if
             the LUID is missing or if reading performance counters fails.
    """
    luid = adapter.get("luid")
    if sys.platform != "win32" or not luid:
        return []
    try:
        usage = _pdh_read(r"\GPU Process Memory(*)\Dedicated Usage")
    except Exception:
        return []
    per_pid = {}
    for instance, used in usage.items():  # pid_1234_luid_0x00000000_0x0001A0B5_phys_0
        head, _, rest = instance.partition("_luid_")
        if not ("luid_" + rest).startswith(luid + "_") or not head.startswith("pid_"):
            continue
        try:
            pid = int(head[4:])
        except ValueError:
            continue
        per_pid[pid] = per_pid.get(pid, 0) + used
    return [(pid, _process_name(pid), used // _MB) for pid, used in per_pid.items()]


# --- Windows ---------------------------------------------------------------------------------

def _windows_adapters() -> List[dict]:
    """
    Detects all AMD GPU adapters on Windows using DXGI and PDH.

    It first finds all DXGI adapters, filters for AMD vendor IDs, and then
    queries performance counters to determine the dedicated memory usage for each adapter.

    :return: A list of dictionaries, each describing an AMD GPU adapter.
    """
    found = [a for a in _dxgi_adapters() if a["vendor_id"] == AMD_VENDOR_ID]
    if not found:
        return []
    usage = _pdh_read(r"\GPU Adapter Memory(*)\Dedicated Usage")
    result = []
    for adapter in found:
        # A linked adapter has one instance per physical GPU (phys_0, phys_1...).
        used = sum(v for name, v in usage.items() if name.startswith(adapter["luid"] + "_phys_"))
        result.append({
            "name": adapter["name"],
            "total_mb": adapter["dedicated"] // _MB,
            "used_mb": used // _MB,
            "utilization_percent": None,
            "temperature_c": None,
            "luid": adapter["luid"],
        })
    return result


def _dxgi_adapters() -> List[dict]:
    """
    Enumerates hardware adapters using the DXGI interface.

    This function uses ctypes to interact with the DirectX Graphics Infrastructure (DXGI)
    to list all available GPU adapters. It filters out software adapters and formats
    the LUID into a readable string.

    :return: A list of dictionaries, each describing a hardware adapter found by DXGI.
    """
    import ctypes
    from ctypes import wintypes

    class LUID(ctypes.Structure):
        _fields_ = [("LowPart", wintypes.DWORD), ("HighPart", wintypes.LONG)]

    class DXGI_ADAPTER_DESC1(ctypes.Structure):
        _fields_ = [("Description", wintypes.WCHAR * 128), ("VendorId", wintypes.UINT),
                    ("DeviceId", wintypes.UINT), ("SubSysId", wintypes.UINT), ("Revision", wintypes.UINT),
                    ("DedicatedVideoMemory", ctypes.c_size_t), ("DedicatedSystemMemory", ctypes.c_size_t),
                    ("SharedSystemMemory", ctypes.c_size_t), ("AdapterLuid", LUID), ("Flags", wintypes.UINT)]

    class GUID(ctypes.Structure):
        _fields_ = [("Data1", wintypes.DWORD), ("Data2", wintypes.WORD), ("Data3", wintypes.WORD),
                    ("Data4", ctypes.c_ubyte * 8)]

    DXGI_ADAPTER_FLAG_SOFTWARE = 2
    iid_factory1 = GUID(0x770AAE78, 0xF26F, 0x4DBA, (ctypes.c_ubyte * 8)(0xA8, 0x29, 0x25, 0x3C, 0x83, 0xD1, 0xB3, 0x87))

    def method(obj, index, *argtypes):
        """
        Helper function to call a specific method on a COM object's vtable.

        :param obj: The COM object instance.
        :param index: The index of the method in the vtable.
        :param argtypes: Arguments to pass to the method.
        :return: The result of the method call.
        """
        vtable = ctypes.cast(obj, ctypes.POINTER(ctypes.POINTER(ctypes.c_void_p))).contents
        return ctypes.WINFUNCTYPE(ctypes.c_long, ctypes.c_void_p, *argtypes)(vtable[index])

    def release(obj):
        """
        Helper function to release a COM object reference.
        """
        method(obj, 2)(obj)  # IUnknown::Release

    factory = ctypes.c_void_p()
    if ctypes.WinDLL("dxgi").CreateDXGIFactory1(ctypes.byref(iid_factory1), ctypes.byref(factory)) < 0:
        return []
    result = []
    try:
        enum_adapters1 = method(factory, 12, wintypes.UINT, ctypes.POINTER(ctypes.c_void_p))  # IDXGIFactory1
        index = 0
        while True:
            adapter = ctypes.c_void_p()
            if enum_adapters1(factory, index, ctypes.byref(adapter)) < 0:  # DXGI_ERROR_NOT_FOUND: no more
                break
            index += 1
            try:
                desc = DXGI_ADAPTER_DESC1()
                if method(adapter, 10, ctypes.POINTER(DXGI_ADAPTER_DESC1))(adapter, ctypes.byref(desc)) < 0:
                    continue  # IDXGIAdapter1::GetDesc1
                if desc.Flags & DXGI_ADAPTER_FLAG_SOFTWARE:
                    continue
                luid = desc.AdapterLuid
                result.append({
                    "name": desc.Description,
                    "vendor_id": desc.VendorId,
                    "dedicated": desc.DedicatedVideoMemory,
                    # As the performance counters name the adapter: luid_0x00000000_0x0001A0B5
                    "luid": f"luid_0x{luid.HighPart & 0xFFFFFFFF:08X}_0x{luid.LowPart:08X}",
                })
            finally:
                release(adapter)
    finally:
        release(factory)
    return result


def _pdh_read(path: str) -> dict:
    """
    Reads a specific performance counter path using the PDH API.

    This function opens a query, adds the specified counter path, collects data,
    and retrieves the formatted counter values.

    :param path: The English path of the performance counter (e.g., r"\GPU Adapter Memory(*)\Dedicated Usage").
    :return: A dictionary mapping instance names to their counter values. Returns an empty dictionary on failure.
    """
    import ctypes
    from ctypes import wintypes

    class PDH_FMT_COUNTERVALUE(ctypes.Structure):
        _fields_ = [("CStatus", wintypes.DWORD), ("largeValue", ctypes.c_longlong)]

    class PDH_FMT_COUNTERVALUE_ITEM_W(ctypes.Structure):
        _fields_ = [("szName", wintypes.LPWSTR), ("FmtValue", PDH_FMT_COUNTERVALUE)]

    PDH_FMT_LARGE = 0x00000400
    PDH_MORE_DATA = 0x800007D2
    pdh = ctypes.WinDLL("pdh")
    for name in ("PdhOpenQueryW", "PdhAddEnglishCounterW", "PdhCollectQueryData",
                 "PdhGetFormattedCounterArrayW", "PdhCloseQuery"):
        getattr(pdh, name).restype = wintypes.DWORD

    query, counter = ctypes.c_void_p(), ctypes.c_void_p()
    if pdh.PdhOpenQueryW(None, None, ctypes.byref(query)) != 0:
        return {}
    try:
        if (pdh.PdhAddEnglishCounterW(query, path, None, ctypes.byref(counter)) != 0
                or pdh.PdhCollectQueryData(query) != 0):
            return {}
        size, count = wintypes.DWORD(0), wintypes.DWORD(0)
        if pdh.PdhGetFormattedCounterArrayW(counter, PDH_FMT_LARGE, ctypes.byref(size),
                                            ctypes.byref(count), None) != PDH_MORE_DATA:
            return {}
        buffer = (ctypes.c_byte * size.value)()
        if pdh.PdhGetFormattedCounterArrayW(counter, PDH_FMT_LARGE, ctypes.byref(size),
                                            ctypes.byref(count), buffer) != 0:
            return {}
        items = ctypes.cast(buffer, ctypes.POINTER(PDH_FMT_COUNTERVALUE_ITEM_W))
        return {items[i].szName: items[i].FmtValue.largeValue for i in range(count.value)}
    finally:
        pdh.PdhCloseQuery(query)


def _process_name(pid: int) -> str:
    """
    Retrieves the executable name associated with a given process ID (PID).

    If the process cannot be queried (e.g., due to permissions or if the PID is invalid),
    it returns a default string indicating the PID.

    :param pid: The process ID to look up.
    :return: The basename of the executable file, or a string like "pid XXXX" if retrieval fails.
    """
    import ctypes
    from ctypes import wintypes

    kernel32 = ctypes.WinDLL("kernel32", use_last_error=True)
    kernel32.OpenProcess.restype = wintypes.HANDLE
    PROCESS_QUERY_LIMITED_INFORMATION = 0x1000
    handle = kernel32.OpenProcess(PROCESS_QUERY_LIMITED_INFORMATION, False, pid)
    if not handle:
        return f"pid {pid}"
    try:
        buffer = ctypes.create_unicode_buffer(1024)
        size = wintypes.DWORD(len(buffer))
        if kernel32.QueryFullProcessImageNameW(handle, 0, buffer, ctypes.byref(size)):
            return os.path.basename(buffer.value)
        return f"pid {pid}"
    finally:
        kernel32.CloseHandle(handle)


# --- Linux -----------------------------------------------------------------------------------

def _read(path: str) -> Optional[str]:
    """
    Safely reads the content of a file.

    :param path: The full path to the file.
    :return: The stripped content of the file as a string, or None if the file cannot be read.
    """
    try:
        with open(path) as f:
            return f.read().strip()
    except OSError:
        return None


def _number(text: Optional[str]) -> Optional[int]:
    """
    Safely converts a string to an integer.

    :param text: The string to convert.
    :return: The integer value if conversion is successful, otherwise None.
    """
    try:
        return int(text) if text is not None else None
    except ValueError:
        return None


def _linux_adapters() -> List[dict]:
    """
    Scans the sysfs filesystem to detect AMD GPU adapters on Linux.

    It iterates through directories under /sys/class/drm/cardN, checks for the
    AMD vendor ID, and reads memory usage, temperature, and utilization data from
    the respective device files.

    :return: A list of dictionaries, each describing an AMD GPU adapter found.
    """
    result, seen = [], set()
    for card in sorted(glob.glob(os.path.join(DRM_ROOT, "card[0-9]*"))):
        device = os.path.realpath(os.path.join(card, "device"))
        if "-" in os.path.basename(card) or device in seen:  # card0-HDMI-A-1: a connector
            continue
        seen.add(device)
        if _read(os.path.join(device, "vendor")) != f"0x{AMD_VENDOR_ID:04x}":
            continue
        total = _number(_read(os.path.join(device, "mem_info_vram_total")))
        used = _number(_read(os.path.join(device, "mem_info_vram_used")))
        if total is None or used is None:
            continue
        temps = sorted(glob.glob(os.path.join(device, "hwmon", "hwmon*", "temp1_input")))
        temp = _number(_read(temps[0])) if temps else None
        device_id = (_read(os.path.join(device, "device")) or "").replace("0x", "")
        result.append({
            "name": _read(os.path.join(device, "product_name")) or f"AMD GPU [1002:{device_id}]",
            "total_mb": total // _MB,
            "used_mb": used // _MB,
            "utilization_percent": _number(_read(os.path.join(device, "gpu_busy_percent"))),
            "temperature_c": temp // 1000 if temp is not None else None,
            "luid": None,
        })
    return result