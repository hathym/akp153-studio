"""Standalone Windows USB HID driver for Ajazz AKP153 / AKP153E / Mirabox 293-family decks.

Zero C-extension dependencies: uses Windows hid.dll / setupapi.dll / kernel32.dll via ctypes.
"""

from __future__ import annotations

import ctypes
import ctypes.wintypes as w
import io
import threading
from dataclasses import dataclass
from typing import Optional

from PIL import Image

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


def find_devices() -> list[DeviceInfo]:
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


class AKP153Device:
    """Thread-safe direct USB HID driver for Ajazz AKP153 / AKP153E."""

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

    @property
    def is_open(self) -> bool:
        return self._handle is not None

    @property
    def is_asleep(self) -> bool:
        return self._asleep

    def open(self) -> "AKP153Device":
        if self._handle is not None:
            return self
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
        self._sent_cache.clear()
        self._asleep = False
        self._write_report(b"\x00CRT\x00\x00DIS")
        self._write_report(b"\x00CRT\x00\x00LIG\x00\x00\x00\x00")
        return self

    def close(self) -> None:
        with self._write_lock:
            if self._handle is not None:
                _kernel32.CloseHandle(self._handle)
                self._handle = None
            if self._write_event is not None:
                _kernel32.CloseHandle(self._write_event)
                self._write_event = None
            if self._read_event is not None:
                _kernel32.CloseHandle(self._read_event)
                self._read_event = None
            self._sent_cache.clear()

    def _write_report(self, payload: bytes, timeout_ms: int = 2000) -> None:
        with self._write_lock:
            if self._handle is None:
                raise OSError("Device handle closed")
            padded = payload.ljust(self._out_len, b"\x00")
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
        handle = self._handle
        read_event = self._read_event
        if handle is None or read_event is None:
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
        if len(raw) < 12:
            return None
        data = raw[1:] if raw[0] == 0x00 and raw[1:4] == b"ACK" else raw
        if self.info.protocol_version > 0 and not data.startswith(b"ACK"):
            return None

        dev_key_1based = data[9]
        if dev_key_1based == 0 or dev_key_1based > KEY_COUNT:
            return None
        logical_key = DEVICE_TO_LOGICAL[dev_key_1based - 1]
        is_pressed = bool(data[10]) if self.info.protocol_version > 2 else True
        return (logical_key, is_pressed)
