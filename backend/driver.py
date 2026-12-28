"""Standalone cross-platform USB HID driver for Ajazz AKP153 / AKP153E / Mirabox 293-family decks.

Zero C-extension dependencies:
- Windows: uses hid.dll / setupapi.dll / kernel32.dll via ctypes.
- Linux: uses native kernel `/dev/hidraw*` and `/sys/class/hidraw` via stdlib os/select.
- macOS: uses native IOKit.framework / CoreFoundation.framework via ctypes.
"""

from __future__ import annotations

import errno
import io
import os
import queue
import select
import sys
import threading
import time
from dataclasses import dataclass
from pathlib import Path
from typing import Optional

from PIL import Image

IS_WINDOWS = sys.platform == "win32"
IS_LINUX = sys.platform.startswith("linux")
IS_MACOS = sys.platform == "darwin"

KNOWN_DEVICES: dict[tuple[int, int], tuple[int, str]] = {
    (0x0300, 0x3010): (3, "Ajazz AKP153E (rev. 2)"),
    (0x0300, 0x3011): (3, "Ajazz AKP153R (rev. 2)"),
    (0x0300, 0x1010): (1, "Ajazz AKP153E"),
    (0x0300, 0x1020): (1, "Ajazz AKP153R"),
    (0x5548, 0x6674): (1, "Ajazz AKP153"),
    (0x5548, 0x6670): (1, "Mirabox HSV293S"),
    (0x6603, 0x1014): (3, "Mirabox HSV293SV3"),
    (0x6603, 0x1005): (3, "Mirabox HSV293SV3"),
}

USAGE_PAGE_MIRABOX = 0xFFA0
USAGE_MIRABOX = 0x0001

ROWS = 3
COLS = 6
KEY_COUNT = ROWS * COLS  # 15 physical keys (cols 0..4) + 3 side info tiles (col 5)
SIDE_SLOTS = frozenset({5, 11, 17})

# Logical index (row * 6 + col, 0..17) <-> device key index (0..17)
LOGICAL_TO_DEVICE = (12, 9, 6, 3, 0, 15, 13, 10, 7, 4, 1, 16, 14, 11, 8, 5, 2, 17)
DEVICE_TO_LOGICAL = (4, 10, 16, 3, 9, 15, 2, 8, 14, 1, 7, 13, 0, 6, 12, 5, 11, 17)


if IS_WINDOWS:
    import ctypes
    import ctypes.wintypes as w

    GENERIC_READ = 0x80000000
    GENERIC_WRITE = 0x40000000
    FILE_SHARE_READ = 0x00000001
    FILE_SHARE_WRITE = 0x00000002
    OPEN_EXISTING = 3
    FILE_FLAG_OVERLAPPED = 0x40000000
    INVALID_HANDLE_VALUE = w.HANDLE(-1).value
    ERROR_IO_PENDING = 997
    WAIT_OBJECT_0 = 0x00000000
    WAIT_TIMEOUT = 0x00000102
    DIGCF_PRESENT = 0x00000002
    DIGCF_DEVICEINTERFACE = 0x00000010

    class _GUID(ctypes.Structure):
        _fields_ = [
            ("Data1", w.DWORD),
            ("Data2", w.WORD),
            ("Data3", w.WORD),
            ("Data4", ctypes.c_ubyte * 8),
        ]

    class _SP_DEVICE_INTERFACE_DATA(ctypes.Structure):
        _fields_ = [
            ("cbSize", w.DWORD),
            ("InterfaceClassGuid", _GUID),
            ("Flags", w.DWORD),
            ("Reserved", ctypes.c_void_p),
        ]

    class _HIDD_ATTRIBUTES(ctypes.Structure):
        _fields_ = [
            ("Size", w.ULONG),
            ("VendorID", w.USHORT),
            ("ProductID", w.USHORT),
            ("VersionNumber", w.USHORT),
        ]

    class _HIDP_CAPS(ctypes.Structure):
        _fields_ = [
            ("Usage", w.USHORT),
            ("UsagePage", w.USHORT),
            ("InputReportByteLength", w.USHORT),
            ("OutputReportByteLength", w.USHORT),
            ("FeatureReportByteLength", w.USHORT),
            ("Reserved", w.USHORT * 17),
            ("NumberLinkCollectionNodes", w.USHORT),
            ("NumberInputButtonCaps", w.USHORT),
            ("NumberInputValueCaps", w.USHORT),
            ("NumberInputDataIndices", w.USHORT),
            ("NumberOutputButtonCaps", w.USHORT),
            ("NumberOutputValueCaps", w.USHORT),
            ("NumberOutputDataIndices", w.USHORT),
            ("NumberFeatureButtonCaps", w.USHORT),
            ("NumberFeatureValueCaps", w.USHORT),
            ("NumberFeatureDataIndices", w.USHORT),
        ]

    class _OVERLAPPED(ctypes.Structure):
        _fields_ = [
            ("Internal", ctypes.c_void_p),
            ("InternalHigh", ctypes.c_void_p),
            ("Offset", w.DWORD),
            ("OffsetHigh", w.DWORD),
            ("hEvent", w.HANDLE),
        ]

    _setupapi = ctypes.WinDLL("setupapi", use_last_error=True)
    _hid = ctypes.WinDLL("hid", use_last_error=True)
    _kernel32 = ctypes.WinDLL("kernel32", use_last_error=True)

    _setupapi.SetupDiGetClassDevsW.restype = w.HANDLE
    _setupapi.SetupDiGetClassDevsW.argtypes = [ctypes.POINTER(_GUID), w.LPCWSTR, w.HWND, w.DWORD]
    _setupapi.SetupDiEnumDeviceInterfaces.argtypes = [
        w.HANDLE, ctypes.c_void_p, ctypes.POINTER(_GUID), w.DWORD, ctypes.POINTER(_SP_DEVICE_INTERFACE_DATA)
    ]
    _setupapi.SetupDiGetDeviceInterfaceDetailW.argtypes = [
        w.HANDLE, ctypes.POINTER(_SP_DEVICE_INTERFACE_DATA), ctypes.c_void_p, w.DWORD, ctypes.POINTER(w.DWORD), ctypes.c_void_p
    ]
    _setupapi.SetupDiDestroyDeviceInfoList.argtypes = [w.HANDLE]

    _hid.HidD_GetHidGuid.argtypes = [ctypes.POINTER(_GUID)]
    _hid.HidD_GetAttributes.argtypes = [w.HANDLE, ctypes.POINTER(_HIDD_ATTRIBUTES)]
    _hid.HidD_GetPreparsedData.argtypes = [w.HANDLE, ctypes.POINTER(ctypes.c_void_p)]
    _hid.HidD_FreePreparsedData.argtypes = [ctypes.c_void_p]
    _hid.HidP_GetCaps.argtypes = [ctypes.c_void_p, ctypes.POINTER(_HIDP_CAPS)]
    _hid.HidD_GetSerialNumberString.argtypes = [w.HANDLE, ctypes.c_void_p, w.ULONG]

    _kernel32.CreateFileW.restype = w.HANDLE
    _kernel32.CreateFileW.argtypes = [w.LPCWSTR, w.DWORD, w.DWORD, ctypes.c_void_p, w.DWORD, w.DWORD, w.HANDLE]
    _kernel32.CloseHandle.argtypes = [w.HANDLE]
    _kernel32.CreateEventW.restype = w.HANDLE
    _kernel32.CreateEventW.argtypes = [ctypes.c_void_p, w.BOOL, w.BOOL, w.LPCWSTR]
    _kernel32.ResetEvent.argtypes = [w.HANDLE]
    _kernel32.WriteFile.argtypes = [w.HANDLE, ctypes.c_void_p, w.DWORD, ctypes.POINTER(w.DWORD), ctypes.POINTER(_OVERLAPPED)]
    _kernel32.ReadFile.argtypes = [w.HANDLE, ctypes.c_void_p, w.DWORD, ctypes.POINTER(w.DWORD), ctypes.POINTER(_OVERLAPPED)]
    _kernel32.WaitForSingleObject.argtypes = [w.HANDLE, w.DWORD]
    _kernel32.GetOverlappedResult.argtypes = [w.HANDLE, ctypes.POINTER(_OVERLAPPED), ctypes.POINTER(w.DWORD), w.BOOL]
    _kernel32.CancelIoEx.argtypes = [w.HANDLE, ctypes.POINTER(_OVERLAPPED)]


if IS_MACOS:
    import ctypes

    _cf = ctypes.CDLL("/System/Library/Frameworks/CoreFoundation.framework/CoreFoundation")
    _iokit = ctypes.CDLL("/System/Library/Frameworks/IOKit.framework/IOKit")

    _kCFStringEncodingUTF8 = 0x08000100
    _kCFNumberSInt64Type = 4
    _kIOHIDOptionsTypeNone = 0
    _kIOHIDReportTypeOutput = 1
    _kIOReturnSuccess = 0

    _IOHIDReportCallback = ctypes.CFUNCTYPE(
        None,
        ctypes.c_void_p,               # context
        ctypes.c_int32,                # result
        ctypes.c_void_p,               # sender
        ctypes.c_int32,                # report type
        ctypes.c_uint32,               # reportID
        ctypes.POINTER(ctypes.c_uint8),  # report bytes
        ctypes.c_long,                 # reportLength
    )

    _cf.CFStringCreateWithCString.argtypes = [ctypes.c_void_p, ctypes.c_char_p, ctypes.c_uint32]
    _cf.CFStringCreateWithCString.restype = ctypes.c_void_p
    _cf.CFStringGetCString.argtypes = [ctypes.c_void_p, ctypes.c_char_p, ctypes.c_long, ctypes.c_uint32]
    _cf.CFStringGetCString.restype = ctypes.c_bool
    _cf.CFNumberGetValue.argtypes = [ctypes.c_void_p, ctypes.c_long, ctypes.c_void_p]
    _cf.CFNumberGetValue.restype = ctypes.c_bool
    _cf.CFGetTypeID.argtypes = [ctypes.c_void_p]
    _cf.CFGetTypeID.restype = ctypes.c_ulong
    _cf.CFNumberGetTypeID.argtypes = []
    _cf.CFNumberGetTypeID.restype = ctypes.c_ulong
    _cf.CFStringGetTypeID.argtypes = []
    _cf.CFStringGetTypeID.restype = ctypes.c_ulong
    _cf.CFSetGetCount.argtypes = [ctypes.c_void_p]
    _cf.CFSetGetCount.restype = ctypes.c_long
    _cf.CFSetGetValues.argtypes = [ctypes.c_void_p, ctypes.POINTER(ctypes.c_void_p)]
    _cf.CFSetGetValues.restype = None
    _cf.CFRetain.argtypes = [ctypes.c_void_p]
    _cf.CFRetain.restype = ctypes.c_void_p
    _cf.CFRelease.argtypes = [ctypes.c_void_p]
    _cf.CFRelease.restype = None
    _cf.CFRunLoopGetCurrent.argtypes = []
    _cf.CFRunLoopGetCurrent.restype = ctypes.c_void_p
    _cf.CFRunLoopRun.argtypes = []
    _cf.CFRunLoopRun.restype = None
    _cf.CFRunLoopStop.argtypes = [ctypes.c_void_p]
    _cf.CFRunLoopStop.restype = None

    _kCFRunLoopDefaultMode = ctypes.c_void_p.in_dll(_cf, "kCFRunLoopDefaultMode")

    _iokit.IOHIDManagerCreate.argtypes = [ctypes.c_void_p, ctypes.c_uint32]
    _iokit.IOHIDManagerCreate.restype = ctypes.c_void_p
    _iokit.IOHIDManagerSetDeviceMatching.argtypes = [ctypes.c_void_p, ctypes.c_void_p]
    _iokit.IOHIDManagerSetDeviceMatching.restype = None
    _iokit.IOHIDManagerOpen.argtypes = [ctypes.c_void_p, ctypes.c_uint32]
    _iokit.IOHIDManagerOpen.restype = ctypes.c_int32
    _iokit.IOHIDManagerClose.argtypes = [ctypes.c_void_p, ctypes.c_uint32]
    _iokit.IOHIDManagerClose.restype = ctypes.c_int32
    _iokit.IOHIDManagerCopyDevices.argtypes = [ctypes.c_void_p]
    _iokit.IOHIDManagerCopyDevices.restype = ctypes.c_void_p
    _iokit.IOHIDDeviceGetProperty.argtypes = [ctypes.c_void_p, ctypes.c_void_p]
    _iokit.IOHIDDeviceGetProperty.restype = ctypes.c_void_p
    _iokit.IOHIDDeviceOpen.argtypes = [ctypes.c_void_p, ctypes.c_uint32]
    _iokit.IOHIDDeviceOpen.restype = ctypes.c_int32
    _iokit.IOHIDDeviceClose.argtypes = [ctypes.c_void_p, ctypes.c_uint32]
    _iokit.IOHIDDeviceClose.restype = ctypes.c_int32
    _iokit.IOHIDDeviceSetReport.argtypes = [
        ctypes.c_void_p, ctypes.c_int32, ctypes.c_long, ctypes.c_void_p, ctypes.c_long
    ]
    _iokit.IOHIDDeviceSetReport.restype = ctypes.c_int32
    _iokit.IOHIDDeviceRegisterInputReportCallback.argtypes = [
        ctypes.c_void_p, ctypes.c_void_p, ctypes.c_long, _IOHIDReportCallback, ctypes.c_void_p
    ]
    _iokit.IOHIDDeviceRegisterInputReportCallback.restype = None
    _iokit.IOHIDDeviceScheduleWithRunLoop.argtypes = [ctypes.c_void_p, ctypes.c_void_p, ctypes.c_void_p]
    _iokit.IOHIDDeviceScheduleWithRunLoop.restype = None
    _iokit.IOHIDDeviceUnscheduleFromRunLoop.argtypes = [ctypes.c_void_p, ctypes.c_void_p, ctypes.c_void_p]
    _iokit.IOHIDDeviceUnscheduleFromRunLoop.restype = None

    def _cfstr(text: str) -> ctypes.c_void_p:
        return _cf.CFStringCreateWithCString(None, text.encode("utf-8"), _kCFStringEncodingUTF8)

    def _iokit_get_int_prop(dev: ctypes.c_void_p, key: str) -> Optional[int]:
        kref = _cfstr(key)
        try:
            val = _iokit.IOHIDDeviceGetProperty(dev, kref)
            if not val or _cf.CFGetTypeID(val) != _cf.CFNumberGetTypeID():
                return None
            out = ctypes.c_int64(0)
            if _cf.CFNumberGetValue(val, _kCFNumberSInt64Type, ctypes.byref(out)):
                return int(out.value)
            return None
        finally:
            if kref:
                _cf.CFRelease(kref)

    def _iokit_get_str_prop(dev: ctypes.c_void_p, key: str) -> str:
        kref = _cfstr(key)
        try:
            val = _iokit.IOHIDDeviceGetProperty(dev, kref)
            if not val or _cf.CFGetTypeID(val) != _cf.CFStringGetTypeID():
                return ""
            buf = ctypes.create_string_buffer(256)
            if _cf.CFStringGetCString(val, buf, len(buf), _kCFStringEncodingUTF8):
                return buf.value.decode("utf-8", errors="ignore").strip()
            return ""
        finally:
            if kref:
                _cf.CFRelease(kref)


@dataclass(frozen=True)
class DeviceInfo:
    path: str
    vid: int
    pid: int
    serial: str
    name: str
    protocol_version: int
    in_report_len: int
    out_report_len: int

    def to_dict(self) -> dict:
        return {
            "vid": f"0x{self.vid:04x}",
            "pid": f"0x{self.pid:04x}",
            "serial": self.serial,
            "name": self.name,
            "protocol_version": self.protocol_version,
        }


def _parse_hid_report_descriptor(desc: bytes) -> dict[str, object]:
    """Parse minimal HID 1.11 report descriptor info (top-level collections & max report lengths)."""
    collections: list[tuple[int, int]] = []
    usage_page = 0
    local_usage: Optional[int] = None
    report_size = 0
    report_count = 0
    report_id = 0
    depth = 0
    in_bits: dict[int, int] = {}
    out_bits: dict[int, int] = {}

    i = 0
    n = len(desc)
    while i < n:
        prefix = desc[i]
        if prefix == 0xFE:
            # Long item: [0xFE, data_size, long_tag, data...]
            if i + 2 >= n:
                break
            data_size = desc[i + 1]
            i += 3 + data_size
            continue

        size_code = prefix & 0x03
        size = 4 if size_code == 3 else size_code
        item_type = (prefix >> 2) & 0x03
        tag = (prefix >> 4) & 0x0F
        if i + 1 + size > n:
            break
        val = int.from_bytes(desc[i + 1 : i + 1 + size], "little") if size else 0
        i += 1 + size

        if item_type == 1:  # Global
            if tag == 0:
                usage_page = val
            elif tag == 7:
                report_size = val
            elif tag == 8:
                report_id = val
            elif tag == 9:
                report_count = val
        elif item_type == 2:  # Local
            if tag == 0 and local_usage is None:
                local_usage = val
        elif item_type == 0:  # Main
            if tag == 8:  # Input
                in_bits[report_id] = in_bits.get(report_id, 0) + (report_size * report_count)
            elif tag == 9:  # Output
                out_bits[report_id] = out_bits.get(report_id, 0) + (report_size * report_count)
            elif tag == 10:  # Collection
                if depth == 0:
                    collections.append((usage_page, local_usage or 0))
                depth += 1
            elif tag == 12:  # End Collection
                depth = max(0, depth - 1)
            local_usage = None

    max_in_bytes = ((max(in_bits.values()) + 7) // 8 + 1) if in_bits else 0
    max_out_bytes = ((max(out_bits.values()) + 7) // 8 + 1) if out_bits else 0
    return {
        "collections": collections,
        "in_report_len": max_in_bytes,
        "out_report_len": max_out_bytes,
    }


def _parse_hidraw_uevent(text: str) -> Optional[tuple[int, int, str]]:
    """Extract (vid, pid, serial) from a Linux `/sys/class/hidraw/hidrawN/device/uevent` file."""
    vid: Optional[int] = None
    pid: Optional[int] = None
    uniq = ""
    for line in text.splitlines():
        line = line.strip()
        if line.startswith("HID_ID="):
            parts = line.split("=", 1)[1].split(":")
            if len(parts) == 3:
                try:
                    vid = int(parts[1], 16)
                    pid = int(parts[2], 16)
                except ValueError:
                    return None
        elif line.startswith("HID_UNIQ="):
            uniq = line.split("=", 1)[1].strip()
    if vid is None or pid is None:
        return None
    return (vid, pid, uniq)


def _read_usb_parent_serial(device_dir: Path) -> str:
    """Walk up sysfs parent directories looking for a USB `serial` attribute."""
    try:
        cur = device_dir.resolve()
    except OSError:
        cur = device_dir
    for _ in range(5):
        serial_file = cur / "serial"
        if serial_file.is_file():
            try:
                val = serial_file.read_text(encoding="utf-8", errors="ignore").strip()
                if val:
                    return val
            except OSError:
                pass
        if cur.parent == cur:
            break
        cur = cur.parent
    return ""


def _find_devices_linux(
    sysfs_root: Path = Path("/sys/class/hidraw"),
    dev_root: Path = Path("/dev"),
) -> list[DeviceInfo]:
    """Enumerate all connected AKP153-family HID devices on Linux via sysfs/hidraw."""
    if not sysfs_root.is_dir():
        return []

    found: list[DeviceInfo] = []
    entries = sorted(sysfs_root.glob("hidraw*"), key=lambda p: p.name)
    for entry in entries:
        dev_dir = entry / "device"
        uevent_path = dev_dir / "uevent"
        if not uevent_path.is_file():
            continue
        try:
            uevent_text = uevent_path.read_text(encoding="utf-8", errors="ignore")
        except OSError:
            continue

        parsed = _parse_hidraw_uevent(uevent_text)
        if parsed is None:
            continue
        vid, pid, serial = parsed
        key = (vid, pid)
        if key not in KNOWN_DEVICES:
            continue

        in_len = 0
        out_len = 0
        rdesc_path = dev_dir / "report_descriptor"
        if rdesc_path.is_file():
            try:
                rdesc = rdesc_path.read_bytes()
                caps = _parse_hid_report_descriptor(rdesc)
                collections = caps["collections"]
                assert isinstance(collections, list)
                if collections and (USAGE_PAGE_MIRABOX, USAGE_MIRABOX) not in collections:
                    # Also accept any collection on the Mirabox vendor usage page if usage differs slightly
                    if not any(up == USAGE_PAGE_MIRABOX for up, _u in collections):
                        continue
                in_len = int(caps["in_report_len"])  # type: ignore[arg-type]
                out_len = int(caps["out_report_len"])  # type: ignore[arg-type]
            except OSError:
                pass

        if not serial:
            serial = _read_usb_parent_serial(dev_dir) or "AKP153"

        proto, name = KNOWN_DEVICES[key]
        found.append(
            DeviceInfo(
                path=str(dev_root / entry.name),
                vid=vid,
                pid=pid,
                serial=serial,
                name=name,
                protocol_version=proto,
                in_report_len=in_len,
                out_report_len=out_len,
            )
        )

    return found


def _find_devices_windows() -> list[DeviceInfo]:
    """Enumerate all connected AKP153-family HID devices on Windows."""
    guid = _GUID()
    _hid.HidD_GetHidGuid(ctypes.byref(guid))
    hdev = _setupapi.SetupDiGetClassDevsW(
        ctypes.byref(guid), None, None, DIGCF_PRESENT | DIGCF_DEVICEINTERFACE
    )
    if hdev == INVALID_HANDLE_VALUE:
        return []

    found: list[DeviceInfo] = []
    try:
        idx = 0
        while True:
            iface = _SP_DEVICE_INTERFACE_DATA()
            iface.cbSize = ctypes.sizeof(iface)
            if not _setupapi.SetupDiEnumDeviceInterfaces(hdev, None, ctypes.byref(guid), idx, ctypes.byref(iface)):
                break
            idx += 1

            req = w.DWORD(0)
            _setupapi.SetupDiGetDeviceInterfaceDetailW(hdev, ctypes.byref(iface), None, 0, ctypes.byref(req), None)
            if req.value == 0:
                continue

            buf = ctypes.create_string_buffer(req.value)
            ctypes.cast(buf, ctypes.POINTER(w.DWORD))[0] = 8 if ctypes.sizeof(ctypes.c_void_p) == 8 else 6
            if not _setupapi.SetupDiGetDeviceInterfaceDetailW(hdev, ctypes.byref(iface), buf, req.value, None, None):
                continue

            path = ctypes.wstring_at(ctypes.addressof(buf) + 4)
            h = _kernel32.CreateFileW(path, 0, FILE_SHARE_READ | FILE_SHARE_WRITE, None, OPEN_EXISTING, 0, None)
            if h == INVALID_HANDLE_VALUE:
                continue
            try:
                attrs = _HIDD_ATTRIBUTES()
                attrs.Size = ctypes.sizeof(attrs)
                if not _hid.HidD_GetAttributes(h, ctypes.byref(attrs)):
                    continue
                key = (attrs.VendorID, attrs.ProductID)
                if key not in KNOWN_DEVICES:
                    continue

                pp = ctypes.c_void_p()
                caps = _HIDP_CAPS()
                if not _hid.HidD_GetPreparsedData(h, ctypes.byref(pp)):
                    continue
                try:
                    _hid.HidP_GetCaps(pp, ctypes.byref(caps))
                finally:
                    _hid.HidD_FreePreparsedData(pp)

                if caps.UsagePage != USAGE_PAGE_MIRABOX or caps.Usage != USAGE_MIRABOX:
                    continue

                s_buf = ctypes.create_unicode_buffer(128)
                _hid.HidD_GetSerialNumberString(h, s_buf, 256)
                proto, name = KNOWN_DEVICES[key]
                found.append(
                    DeviceInfo(
                        path=path,
                        vid=attrs.VendorID,
                        pid=attrs.ProductID,
                        serial=s_buf.value or "AKP153",
                        name=name,
                        protocol_version=proto,
                        in_report_len=caps.InputReportByteLength,
                        out_report_len=caps.OutputReportByteLength,
                    )
                )
            finally:
                _kernel32.CloseHandle(h)
    finally:
        _setupapi.SetupDiDestroyDeviceInfoList(hdev)

    return found


def _format_iokit_path(vid: int, pid: int, location_id: int) -> str:
    return f"iokit://{vid:04x}:{pid:04x}@{location_id:08x}"


def _build_macos_hid_report(padded: bytes) -> tuple[int, bytes]:
    """Convert report-ID-prefixed output packet for macOS `IOHIDDeviceSetReport`.

    When Report ID is 0 (unnumbered reports), IOKit expects the raw payload without the leading 0x00 byte.
    """
    if not padded:
        return (0, b"")
    report_id = padded[0]
    if report_id == 0:
        return (0, padded[1:])
    return (report_id, padded)


def _find_devices_macos() -> list[DeviceInfo]:
    """Enumerate all connected AKP153-family HID devices on macOS via IOKit.

    Note: We intentionally do NOT call `IOHIDManagerOpen` with a wildcard match because macOS TCC
    returns `kIOReturnNotPermitted` when opening keyboard interfaces without Input Monitoring permission.
    `IOHIDManagerCopyDevices` enumerates all HID interfaces cleanly, and `IOHIDDeviceOpen` opens only
    the matched vendor-defined (`0xFFA0`) interface.
    """
    mgr = _iokit.IOHIDManagerCreate(None, _kIOHIDOptionsTypeNone)
    if not mgr:
        return []
    found: list[DeviceInfo] = []
    try:
        _iokit.IOHIDManagerSetDeviceMatching(mgr, None)
        dev_set = _iokit.IOHIDManagerCopyDevices(mgr)
        if not dev_set:
            return []
        try:
            count = _cf.CFSetGetCount(dev_set)
            if count <= 0:
                return []
            arr = (ctypes.c_void_p * count)()
            _cf.CFSetGetValues(dev_set, arr)
            for i in range(count):
                dev = arr[i]
                if not dev:
                    continue
                vid = _iokit_get_int_prop(dev, "VendorID")
                pid = _iokit_get_int_prop(dev, "ProductID")
                if vid is None or pid is None or (vid, pid) not in KNOWN_DEVICES:
                    continue
                up = _iokit_get_int_prop(dev, "PrimaryUsagePage")
                u = _iokit_get_int_prop(dev, "PrimaryUsage")
                if up != USAGE_PAGE_MIRABOX or (u is not None and u != USAGE_MIRABOX):
                    continue
                loc = _iokit_get_int_prop(dev, "LocationID") or i
                serial = _iokit_get_str_prop(dev, "SerialNumber") or "AKP153"
                in_max = _iokit_get_int_prop(dev, "MaxInputReportSize") or 0
                out_max = _iokit_get_int_prop(dev, "MaxOutputReportSize") or 0
                proto, name = KNOWN_DEVICES[(vid, pid)]
                found.append(
                    DeviceInfo(
                        path=_format_iokit_path(vid, pid, loc),
                        vid=vid,
                        pid=pid,
                        serial=serial,
                        name=name,
                        protocol_version=proto,
                        in_report_len=(in_max + 1) if in_max else 0,
                        out_report_len=(out_max + 1) if out_max else 0,
                    )
                )
        finally:
            _cf.CFRelease(dev_set)
    finally:
        _cf.CFRelease(mgr)
    return found


def find_devices() -> list[DeviceInfo]:
    """Enumerate all connected AKP153-family HID devices on the current OS."""
    if IS_WINDOWS:
        return _find_devices_windows()
    if IS_LINUX:
        return _find_devices_linux()
    if IS_MACOS:
        return _find_devices_macos()
    return []


def _parse_input_report(raw: bytes, protocol_version: int) -> Optional[tuple[int, bool]]:
    """Decode one raw HID input report into `(logical_key, is_pressed)` or `None`."""
    if len(raw) < 12:
        return None
    data = raw[1:] if raw[0] == 0x00 and raw[1:4] == b"ACK" else raw
    if protocol_version > 0 and not data.startswith(b"ACK"):
        return None

    dev_key_1based = data[9]
    if dev_key_1based == 0 or dev_key_1based > KEY_COUNT:
        return None
    logical_key = DEVICE_TO_LOGICAL[dev_key_1based - 1]
    is_pressed = bool(data[10]) if protocol_version > 2 else True
    return (logical_key, is_pressed)


class AKP153Device:
    """Thread-safe direct USB HID driver for Ajazz AKP153 / AKP153E (Windows & Linux)."""

    def __init__(self, info: DeviceInfo):
        self.info = info
        self._packet_size = 1024 if info.protocol_version >= 2 else 512
        self._out_len = max(info.out_report_len, self._packet_size + 1)
        self._in_len = max(info.in_report_len, 513)
        self._handle: Optional[int] = None
        self._write_event: Optional[int] = None
        self._read_event: Optional[int] = None
        self._write_lock = threading.Lock()
        self._sent_cache: dict[int, bytes] = {}
        self._asleep = False
        # macOS IOKit runloop state
        self._mac_mgr: Optional[int] = None
        self._mac_dev: Optional[int] = None
        self._mac_runloop: Optional[int] = None
        self._mac_thread: Optional[threading.Thread] = None
        self._mac_cb: object = None
        self._mac_buf: object = None
        self._mac_queue: queue.Queue[Optional[bytes]] = queue.Queue()

    @property
    def is_open(self) -> bool:
        if IS_MACOS:
            return self._mac_dev is not None
        return self._handle is not None

    @property
    def is_asleep(self) -> bool:
        return self._asleep

    def open(self) -> "AKP153Device":
        if self.is_open:
            return self

        if IS_WINDOWS:
            h = _kernel32.CreateFileW(
                self.info.path,
                GENERIC_READ | GENERIC_WRITE,
                FILE_SHARE_READ | FILE_SHARE_WRITE,
                None,
                OPEN_EXISTING,
                FILE_FLAG_OVERLAPPED,
                None,
            )
            if h == INVALID_HANDLE_VALUE:
                err = ctypes.get_last_error()
                raise OSError(f"Failed to open HID device (WinError {err}). Close official Stream Dock AJAZZ app first.")
            self._handle = h
            self._write_event = _kernel32.CreateEventW(None, True, False, None)
            self._read_event = _kernel32.CreateEventW(None, True, False, None)
        elif IS_LINUX:
            flags = os.O_RDWR | os.O_NONBLOCK | getattr(os, "O_CLOEXEC", 0)
            try:
                self._handle = os.open(self.info.path, flags)
            except PermissionError as exc:
                raise OSError(
                    f"Permission denied opening {self.info.path}. Install udev rules: "
                    "sudo cp contrib/70-akp153-studio.rules /etc/udev/rules.d/ && "
                    "sudo udevadm control --reload-rules && sudo udevadm trigger"
                ) from exc
        elif IS_MACOS:
            self._open_macos()
        else:
            raise OSError(f"Unsupported platform for USB HID driver: {sys.platform}")

        try:
            self._sent_cache.clear()
            self._asleep = False
            self._write_report(b"\x00CRT\x00\x00DIS")
            self._write_report(b"\x00CRT\x00\x00LIG\x00\x00\x00\x00")
        except Exception:
            self.close()
            raise
        return self

    def _open_macos(self) -> None:
        mgr = _iokit.IOHIDManagerCreate(None, _kIOHIDOptionsTypeNone)
        if not mgr:
            raise OSError("Failed to create macOS IOHIDManager")
        _iokit.IOHIDManagerSetDeviceMatching(mgr, None)

        matched_dev = None
        dev_set = _iokit.IOHIDManagerCopyDevices(mgr)
        if dev_set:
            try:
                count = _cf.CFSetGetCount(dev_set)
                arr = (ctypes.c_void_p * max(1, count))()
                if count > 0:
                    _cf.CFSetGetValues(dev_set, arr)
                for i in range(count):
                    dev = arr[i]
                    if not dev:
                        continue
                    vid = _iokit_get_int_prop(dev, "VendorID")
                    pid = _iokit_get_int_prop(dev, "ProductID")
                    up = _iokit_get_int_prop(dev, "PrimaryUsagePage")
                    loc = _iokit_get_int_prop(dev, "LocationID") or i
                    if vid == self.info.vid and pid == self.info.pid and up == USAGE_PAGE_MIRABOX:
                        if _format_iokit_path(vid, pid, loc) == self.info.path or matched_dev is None:
                            matched_dev = dev
                            if _format_iokit_path(vid, pid, loc) == self.info.path:
                                break
            finally:
                _cf.CFRelease(dev_set)

        if not matched_dev:
            _cf.CFRelease(mgr)
            raise OSError(f"HID device {self.info.path} is no longer connected")

        _cf.CFRetain(matched_dev)
        _cf.CFRelease(mgr)
        ret = _iokit.IOHIDDeviceOpen(matched_dev, _kIOHIDOptionsTypeNone)
        if ret != _kIOReturnSuccess:
            _cf.CFRelease(matched_dev)
            raise OSError(
                f"Failed to open macOS HID device (IOReturn 0x{ret & 0xFFFFFFFF:08x}). "
                "Close any official Stream Dock app and grant Input Monitoring permission if prompted."
            )

        self._mac_mgr = None
        self._mac_dev = matched_dev
        self._mac_queue = queue.Queue()
        self._mac_buf = (ctypes.c_uint8 * self._in_len)()

        def _on_report(_ctx, _res, _sender, _rtype, report_id, report_ptr, report_len) -> None:
            if report_len > 0 and report_ptr:
                raw = bytes(ctypes.string_at(report_ptr, report_len))
                if report_id:
                    raw = bytes([report_id & 0xFF]) + raw
                self._mac_queue.put(raw)

        self._mac_cb = _IOHIDReportCallback(_on_report)
        ready = threading.Event()

        def _runloop_worker() -> None:
            rl = _cf.CFRunLoopGetCurrent()
            self._mac_runloop = rl
            _iokit.IOHIDDeviceRegisterInputReportCallback(
                matched_dev, self._mac_buf, self._in_len, self._mac_cb, None
            )
            _iokit.IOHIDDeviceScheduleWithRunLoop(matched_dev, rl, _kCFRunLoopDefaultMode)
            ready.set()
            _cf.CFRunLoopRun()
            _iokit.IOHIDDeviceUnscheduleFromRunLoop(matched_dev, rl, _kCFRunLoopDefaultMode)
            self._mac_runloop = None

        self._mac_thread = threading.Thread(target=_runloop_worker, name="akp153-macos-hid", daemon=True)
        self._mac_thread.start()
        ready.wait(timeout=2.0)

    def close(self) -> None:
        with self._write_lock:
            if IS_WINDOWS:
                if self._handle is not None:
                    _kernel32.CloseHandle(self._handle)
                    self._handle = None
                if self._write_event is not None:
                    _kernel32.CloseHandle(self._write_event)
                    self._write_event = None
                if self._read_event is not None:
                    _kernel32.CloseHandle(self._read_event)
                    self._read_event = None
            elif IS_MACOS:
                if self._mac_runloop is not None:
                    try:
                        _cf.CFRunLoopStop(self._mac_runloop)
                    except Exception:
                        pass
                if self._mac_thread is not None:
                    self._mac_thread.join(timeout=1.0)
                    self._mac_thread = None
                if self._mac_dev is not None:
                    try:
                        _iokit.IOHIDDeviceClose(self._mac_dev, _kIOHIDOptionsTypeNone)
                        _cf.CFRelease(self._mac_dev)
                    except Exception:
                        pass
                    self._mac_dev = None
                if self._mac_mgr is not None:
                    try:
                        _iokit.IOHIDManagerClose(self._mac_mgr, _kIOHIDOptionsTypeNone)
                        _cf.CFRelease(self._mac_mgr)
                    except Exception:
                        pass
                    self._mac_mgr = None
                self._mac_queue.put(None)
            else:
                if self._handle is not None:
                    try:
                        os.close(self._handle)
                    except OSError:
                        pass
                    self._handle = None
            self._sent_cache.clear()

    def _write_report(self, payload: bytes, timeout_ms: int = 2000) -> None:
        with self._write_lock:
            padded = payload.ljust(self._out_len, b"\x00")

            if IS_MACOS:
                if self._mac_dev is None:
                    raise OSError("Device handle closed")
                report_id, body = _build_macos_hid_report(padded)
                buf = ctypes.create_string_buffer(body, len(body))
                ret = _iokit.IOHIDDeviceSetReport(
                    self._mac_dev, _kIOHIDReportTypeOutput, report_id, buf, len(body)
                )
                if ret != _kIOReturnSuccess:
                    raise OSError(f"macOS IOHIDDeviceSetReport failed: IOReturn 0x{ret & 0xFFFFFFFF:08x}")
                return

            if self._handle is None:
                raise OSError("Device handle closed")

            if IS_WINDOWS:
                buf = ctypes.create_string_buffer(padded, self._out_len)
                _kernel32.ResetEvent(self._write_event)
                ov = _OVERLAPPED()
                ov.hEvent = self._write_event
                written = w.DWORD(0)
                ok = _kernel32.WriteFile(self._handle, buf, self._out_len, ctypes.byref(written), ctypes.byref(ov))
                if not ok:
                    err = ctypes.get_last_error()
                    if err != ERROR_IO_PENDING:
                        raise OSError(f"HID WriteFile failed: WinError {err}")
                    wait = _kernel32.WaitForSingleObject(self._write_event, timeout_ms)
                    if wait != WAIT_OBJECT_0:
                        _kernel32.CancelIoEx(self._handle, ctypes.byref(ov))
                        _kernel32.GetOverlappedResult(self._handle, ctypes.byref(ov), ctypes.byref(written), True)
                        raise TimeoutError("HID WriteFile timed out")
                    if not _kernel32.GetOverlappedResult(self._handle, ctypes.byref(ov), ctypes.byref(written), False):
                        raise OSError(f"HID GetOverlappedResult(write) failed: {ctypes.get_last_error()}")
                return

            # Linux hidraw non-blocking write with select timeout
            deadline = time.monotonic() + (timeout_ms / 1000.0)
            view = memoryview(padded)
            sent = 0
            while sent < len(padded):
                rem = deadline - time.monotonic()
                if rem <= 0:
                    raise TimeoutError("HID write timed out")
                _, writable, _ = select.select([], [self._handle], [], rem)
                if not writable:
                    raise TimeoutError("HID write timed out")
                try:
                    n = os.write(self._handle, view[sent:])
                except BlockingIOError:
                    continue
                except OSError as exc:
                    if exc.errno in (errno.EAGAIN, errno.EWOULDBLOCK):
                        continue
                    raise OSError(f"HID write failed: {exc}") from exc
                if n <= 0:
                    raise OSError("HID write returned 0 bytes")
                sent += n

    def set_brightness(self, percent: int) -> None:
        percent = max(0, min(100, int(percent)))
        self._write_report(b"\x00CRT\x00\x00LIG\x00\x00" + bytes([percent]))

    def wake(self) -> None:
        self._asleep = False
        self._write_report(b"\x00CRT\x00\x00DIS")

    def sleep(self) -> None:
        self._asleep = True
        self._write_report(b"\x00CRT\x00\x00HAN")

    def keep_alive(self) -> None:
        self._write_report(b"\x00CRT\x00\x00CONNECT")

    def flush(self) -> None:
        self._write_report(b"\x00CRT\x00\x00STP")

    def clear_key(self, logical_key: int, flush: bool = True) -> None:
        dev_key = LOGICAL_TO_DEVICE[logical_key]
        self._write_report(b"\x00CRT\x00\x00CLE\x00\x00\x00" + bytes([dev_key + 1]))
        self._sent_cache.pop(logical_key, None)
        if flush:
            self.flush()

    def clear_all(self) -> None:
        self._write_report(b"\x00CRT\x00\x00CLE\x00\x00\x00\xff")
        self._sent_cache.clear()
        if self.info.protocol_version >= 2:
            self.flush()

    def image_size_for_key(self, logical_key: int) -> tuple[int, int]:
        if self.info.protocol_version == 1:
            return (85, 85)
        return (82, 82) if logical_key in SIDE_SLOTS else (95, 95)

    def encode_jpeg(self, logical_key: int, img: Image.Image, quality: int = 90) -> bytes:
        size = self.image_size_for_key(logical_key)
        processed = (
            img.convert("RGB")
            .resize(size, Image.Resampling.LANCZOS)
            .transpose(Image.Transpose.ROTATE_90)
        )
        out = io.BytesIO()
        processed.save(out, format="JPEG", quality=quality, progressive=False, optimize=False)
        return out.getvalue()

    def set_key_image(self, logical_key: int, img: Image.Image, flush: bool = True, force: bool = False) -> bool:
        """Upload PIL Image to logical slot 0..17. Returns True if transmitted, False if unchanged."""
        jpeg = self.encode_jpeg(logical_key, img)
        if not force and self._sent_cache.get(logical_key) == jpeg:
            return False

        dev_key = LOGICAL_TO_DEVICE[logical_key]
        header = (
            b"\x00CRT\x00\x00BAT\x00\x00"
            + bytes([(len(jpeg) >> 8) & 0xFF, len(jpeg) & 0xFF, dev_key + 1])
        )
        self._write_report(header)
        for offset in range(0, len(jpeg), self._packet_size):
            self._write_report(b"\x00" + jpeg[offset : offset + self._packet_size])
        self._sent_cache[logical_key] = jpeg
        if flush:
            self.flush()
        return True

    def read_event(self, timeout_ms: int = 100) -> Optional[tuple[int, bool]]:
        """Poll one button event -> `(logical_key, is_pressed)` or `None` on timeout."""
        if IS_MACOS:
            if self._mac_dev is None:
                raise OSError("Device handle closed")
            try:
                raw = self._mac_queue.get(timeout=max(0.0, timeout_ms / 1000.0))
            except queue.Empty:
                return None
            if raw is None:
                raise OSError("Device handle closed")
            return _parse_input_report(raw, self.info.protocol_version)

        handle = self._handle
        if handle is None:
            raise OSError("Device handle closed")

        if IS_WINDOWS:
            read_event = self._read_event
            if read_event is None:
                raise OSError("Device handle closed")

            buf = ctypes.create_string_buffer(self._in_len)
            _kernel32.ResetEvent(read_event)
            ov = _OVERLAPPED()
            ov.hEvent = read_event
            nread = w.DWORD(0)

            ok = _kernel32.ReadFile(handle, buf, self._in_len, ctypes.byref(nread), ctypes.byref(ov))
            if not ok:
                err = ctypes.get_last_error()
                if err != ERROR_IO_PENDING:
                    raise OSError(f"HID ReadFile failed: WinError {err}")
                wait = _kernel32.WaitForSingleObject(read_event, timeout_ms)
                if wait == WAIT_TIMEOUT:
                    _kernel32.CancelIoEx(handle, ctypes.byref(ov))
                    _kernel32.GetOverlappedResult(handle, ctypes.byref(ov), ctypes.byref(nread), True)
                    return None
                if wait != WAIT_OBJECT_0:
                    raise OSError(f"HID WaitForSingleObject(read) returned {wait}")
                if not _kernel32.GetOverlappedResult(handle, ctypes.byref(ov), ctypes.byref(nread), False):
                    raise OSError(f"HID GetOverlappedResult(read) failed: {ctypes.get_last_error()}")

            raw = buf.raw[: nread.value]
            return _parse_input_report(raw, self.info.protocol_version)

        # Linux hidraw non-blocking read with select timeout
        try:
            readable, _, _ = select.select([handle], [], [], max(0.0, timeout_ms / 1000.0))
        except (OSError, ValueError) as exc:
            raise OSError(f"HID select failed: {exc}") from exc
        if not readable:
            return None
        try:
            raw = os.read(handle, self._in_len)
        except BlockingIOError:
            return None
        except OSError as exc:
            if exc.errno in (errno.EAGAIN, errno.EWOULDBLOCK):
                return None
            raise OSError(f"HID read failed: {exc}") from exc
        if not raw:
            raise OSError("HID device disconnected")
        return _parse_input_report(raw, self.info.protocol_version)
