"""AMD GPU memory: Windows (DXGI adapters + PDH counters, mocked) and Linux (amdgpu sysfs)."""

import os

from ai.services import amd_gpu

MB = 1024 * 1024
LUID = "luid_0x00000000_0x0001A0B5"


def windows(monkeypatch, dxgi, adapter_usage=None, process_usage=None, names=None):
    monkeypatch.setattr(amd_gpu.sys, "platform", "win32")
    monkeypatch.setattr(amd_gpu, "_dxgi_adapters", lambda: dxgi)
    counters = {r"\GPU Adapter Memory(*)\Dedicated Usage": adapter_usage or {},
                r"\GPU Process Memory(*)\Dedicated Usage": process_usage or {}}
    monkeypatch.setattr(amd_gpu, "_pdh_read", lambda path: counters[path])
    monkeypatch.setattr(amd_gpu, "_process_name", lambda pid: (names or {}).get(pid, f"pid {pid}"))


def test_windows_reads_dedicated_memory_of_amd_adapters_only(monkeypatch):
    windows(monkeypatch, [
        {"name": "AMD Radeon PRO Graphics", "vendor_id": 0x1002, "dedicated": 4096 * MB, "luid": LUID},
        {"name": "Intel UHD", "vendor_id": 0x8086, "dedicated": 128 * MB, "luid": "luid_0x00000000_0x00000001"},
    ], adapter_usage={f"{LUID}_phys_0": 600 * MB, "luid_0x00000000_0x00000001_phys_0": 50 * MB})

    assert amd_gpu.adapters() == [{"name": "AMD Radeon PRO Graphics", "total_mb": 4096, "used_mb": 600,
                                   "utilization_percent": None, "temperature_c": None, "luid": LUID}]


def test_windows_linked_adapter_adds_up_its_physical_gpus(monkeypatch):
    windows(monkeypatch, [{"name": "AMD", "vendor_id": 0x1002, "dedicated": 8192 * MB, "luid": LUID}],
            adapter_usage={f"{LUID}_phys_0": 100 * MB, f"{LUID}_phys_1": 200 * MB})
    assert amd_gpu.adapters()[0]["used_mb"] == 300


def test_windows_without_an_amd_adapter(monkeypatch):
    windows(monkeypatch, [{"name": "NVIDIA", "vendor_id": 0x10DE, "dedicated": 8192 * MB, "luid": LUID}])
    assert amd_gpu.adapters() == []


def test_a_failure_reading_the_gpu_gives_no_adapters(monkeypatch):
    monkeypatch.setattr(amd_gpu.sys, "platform", "win32")

    def broken():
        raise OSError("dxgi.dll")

    monkeypatch.setattr(amd_gpu, "_dxgi_adapters", broken)
    assert amd_gpu.adapters() == []


def test_windows_processes_on_the_adapter(monkeypatch):
    windows(monkeypatch, [], process_usage={
        f"pid_100_{LUID}_phys_0": 900 * MB,
        f"pid_200_{LUID}_phys_0": 60 * MB,
        "pid_300_luid_0x00000000_0x00000001_phys_0": 500 * MB,  # another adapter
    }, names={100: "python.exe"})
    adapter = {"luid": LUID}
    assert sorted(amd_gpu.processes(adapter)) == [(100, "python.exe", 900), (200, "pid 200", 60)]


def test_processes_need_a_windows_adapter(monkeypatch):
    monkeypatch.setattr(amd_gpu.sys, "platform", "linux")
    assert amd_gpu.processes({"luid": LUID}) == []
    monkeypatch.setattr(amd_gpu.sys, "platform", "win32")
    assert amd_gpu.processes({"luid": None}) == []


def write(path, text):
    os.makedirs(os.path.dirname(path), exist_ok=True)
    with open(path, "w") as f:
        f.write(text)


def test_linux_reads_amdgpu_sysfs(monkeypatch, tmp_path):
    monkeypatch.setattr(amd_gpu.sys, "platform", "linux")
    monkeypatch.setattr(amd_gpu, "DRM_ROOT", str(tmp_path))
    amd = tmp_path / "card1" / "device"
    write(str(amd / "vendor"), "0x1002\n")
    write(str(amd / "device"), "0x73bf\n")
    write(str(amd / "mem_info_vram_total"), str(16 * 1024 * MB))
    write(str(amd / "mem_info_vram_used"), str(2048 * MB))
    write(str(amd / "gpu_busy_percent"), "37")
    write(str(amd / "hwmon" / "hwmon3" / "temp1_input"), "54000")
    write(str(tmp_path / "card0" / "device" / "vendor"), "0x8086\n")  # Intel: left out
    write(str(tmp_path / "card1-DP-1" / "device" / "vendor"), "0x1002\n")  # a connector: left out

    assert amd_gpu.adapters() == [{"name": "AMD GPU [1002:73bf]", "total_mb": 16384, "used_mb": 2048,
                                   "utilization_percent": 37, "temperature_c": 54, "luid": None}]


def test_linux_without_vram_files_is_skipped(monkeypatch, tmp_path):
    monkeypatch.setattr(amd_gpu.sys, "platform", "linux")
    monkeypatch.setattr(amd_gpu, "DRM_ROOT", str(tmp_path))
    write(str(tmp_path / "card0" / "device" / "vendor"), "0x1002\n")
    assert amd_gpu.adapters() == []
