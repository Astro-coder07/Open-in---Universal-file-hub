"""Windows background helper: double right-click a file in Explorer to open the wheel."""
import ctypes, subprocess, sys, threading, time
from ctypes import wintypes as w
from pathlib import Path

u, k, shell = ctypes.WinDLL("user32"), ctypes.WinDLL("kernel32"), ctypes.WinDLL("shell32")
HOOK = ctypes.WINFUNCTYPE(ctypes.c_ssize_t, ctypes.c_int, w.WPARAM, w.LPARAM)

class Mouse(ctypes.Structure):
    _fields_ = [("pt", w.POINT), ("data", w.DWORD), ("flags", w.DWORD), ("time", w.DWORD), ("extra", ctypes.c_size_t)]

u.SetWindowsHookExW.argtypes = [ctypes.c_int, HOOK, w.HINSTANCE, w.DWORD]
u.CallNextHookEx.argtypes = [w.HHOOK, ctypes.c_int, w.WPARAM, w.LPARAM]
u.CallNextHookEx.restype = ctypes.c_ssize_t
u.GetForegroundWindow.restype = w.HWND
u.GetWindowThreadProcessId.argtypes = [w.HWND, ctypes.POINTER(w.DWORD)]
u.GetClipboardData.restype = w.HANDLE
k.OpenProcess.restype = w.HANDLE
k.QueryFullProcessImageNameW.argtypes = [w.HANDLE, w.DWORD, w.LPWSTR, ctypes.POINTER(w.DWORD)]
k.CloseHandle.argtypes = [w.HANDLE]
shell.DragQueryFileW.argtypes = [w.HANDLE, w.UINT, w.LPWSTR, w.UINT]

def in_explorer():
    pid = w.DWORD()
    u.GetWindowThreadProcessId(u.GetForegroundWindow(), ctypes.byref(pid))
    handle = k.OpenProcess(0x1000, False, pid.value)
    buf, size = ctypes.create_unicode_buffer(520), w.DWORD(520)
    k.QueryFullProcessImageNameW(handle, 0, buf, ctypes.byref(size))
    k.CloseHandle(handle)
    return buf.value.lower().endswith("\\explorer.exe")

def keys(*codes):
    for code in codes: u.keybd_event(code, 0, 0, 0)
    for code in reversed(codes): u.keybd_event(code, 0, 2, 0)

def open_wheel():
    time.sleep(0.25)
    keys(0x1B)  # close the context menu
    time.sleep(0.15)
    before = u.GetClipboardSequenceNumber()
    keys(0x11, 0x43)  # Ctrl+C copies the selected files
    time.sleep(0.25)
    if u.GetClipboardSequenceNumber() == before or not u.OpenClipboard(None):
        return
    files = []
    drop = u.GetClipboardData(15)  # CF_HDROP
    if drop:
        for i in range(shell.DragQueryFileW(drop, 0xFFFFFFFF, None, 0)):
            buf = ctypes.create_unicode_buffer(32768)
            shell.DragQueryFileW(drop, i, buf, 32768)
            files.append(buf.value)
    u.CloseClipboard()
    if files:
        subprocess.Popen([sys.executable, str(Path(__file__).with_name("openin_radial.py")), *files])

last, swallow = (0, 0, 0), False

@HOOK
def hook(code, message, pointer):
    global last, swallow
    if code == 0 and message in (0x204, 0x205):
        m = Mouse.from_address(pointer)
        if message == 0x205 and swallow:
            swallow = False
            return 1
        if message == 0x204:
            t, x, y = last
            double = m.time - t <= u.GetDoubleClickTime() and abs(m.pt.x - x) < 8 and abs(m.pt.y - y) < 8
            last = (0, 0, 0) if double else (m.time, m.pt.x, m.pt.y)
            if double and in_explorer():
                swallow = True
                threading.Thread(target=open_wheel, daemon=True).start()
                return 1
    return u.CallNextHookEx(None, code, message, pointer)

if __name__ == "__main__":
    u.SetProcessDPIAware()
    k.CreateMutexW(None, False, "OpenInWheel")
    if ctypes.get_last_error() != 183 and k.GetLastError() != 183:  # not already running
        u.SetWindowsHookExW(14, hook, None, 0)
        msg = w.MSG()
        while u.GetMessageW(ctypes.byref(msg), None, 0, 0) > 0:
            pass
