# AMD GPU Service (`src/ai/services/amd_gpu.py`)

This file provides platform-specific logic to query memory usage, adapter details, and process consumption for AMD GPUs on both Windows and Linux systems.

## Look here to
- How do I get a list of all detected AMD GPU adapters?
- Where is the logic to read GPU process memory usage on Windows?
- How are AMD GPU details gathered on Linux using sysfs?
- What is the structure of the returned adapter dictionary?
- How can I modify the process name retrieval for a given PID on Windows?

## Not here
- General GPU monitoring or advice logic: handled by `gpu_advisor`.
- Knowledge store interactions: not present in this file.

## How it works
### Detecting Adapters
1. `adapters()` checks `sys.platform` to dispatch to either `_windows_adapters()` or `_linux_adapters()`.
2. If Windows, `_windows_adapters()` calls `_dxgi_adapters()` to find hardware adapters, then uses `_pdh_read` to aggregate dedicated memory usage per adapter.
3. If Linux, `_linux_adapters()` iterates through directories under `/sys/class/drm/card[0-9]*`, checks vendor ID, and reads `mem_info_vram_total` and `mem_info_vram_used` from the device path.

### Reading Windows Performance Counters
1. `_pdh_read(path)` opens a PDH query, adds the specified English counter path, collects data, and retrieves formatted counter values.
2. `processes(adapter)` uses `_pdh_read` for "\GPU Process Memory(*)\Dedicated Usage" and parses the resulting instances to map usage back to PIDs associated with the adapter's LUID.

### Retrieving Process Name on Windows
1. `_process_name(pid)` uses `kernel32.OpenProcess` with `PROCESS_QUERY_LIMITED_INFORMATION` to get a handle for the PID.
2. It then calls `QueryFullProcessImageNameW` to retrieve the executable name, falling back to `"pid {pid}"` on failure.

### Reading Linux Sysfs Files
1. `_linux_adapters()` iterates over directories matching `card[0-9]*` in `/sys/class/drm`.
2. It verifies the vendor ID by reading the `vendor` file.
3. It reads `mem_info_vram_total` and `mem_info_vram_used` using `_read()`.
4. It attempts to read temperature from `hwmon` directories and uses `_number()` to safely convert text to integers.

## Changing it
### Modifying Linux Adapter Discovery Logic
1. Change the glob pattern in `_linux_adapters()` if different card directories need to be scanned.
2. Update the vendor ID check in `_linux_adapters()` if support for other vendors is required.
3. Adjust the path construction in `_linux_adapters()` if the sysfs structure changes.

### Changing Windows Memory Counter Paths
1. Modify the path string passed to `_pdh_read()` within `_windows_adapters()` if the performance counter names change.
2. Update the parsing logic in `processes()` if the instance naming convention in the PDH output changes.

## Contracts & pitfalls
- All functions return empty results (`[]` or `{}`) instead of raising exceptions when memory cannot be read, which is a documented behavior.
- On Windows, `processes()` requires a valid `luid` from the adapter dictionary to function.
- Linux adapter detection relies on the specific structure of `/sys/class/drm/card[0-9]*/device` and the presence of `mem_info_vram_total`/`mem_info_vram_used`.
- The LUID formatting in `_dxgi_adapters()` relies on specific bitwise operations on `HighPart` and `LowPart`.

## Configuration
No configuration.
