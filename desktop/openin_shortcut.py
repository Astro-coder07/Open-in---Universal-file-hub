"""Windows shortcut for opening the wheel from any application."""
import ctypes
from ctypes import wintypes as w
import json
from pathlib import Path
import subprocess
import sys
import time
import tkinter as tk
from tkinter import messagebox

EVENT = r"Local\OpenInWheelShortcutStop"


def windows_api():
    user = ctypes.WinDLL("user32", use_last_error=True)
    kernel = ctypes.WinDLL("kernel32", use_last_error=True)
    kernel.CreateEventW.argtypes = [w.LPVOID, w.BOOL, w.BOOL, w.LPCWSTR]
    kernel.CreateEventW.restype = w.HANDLE
    kernel.OpenEventW.argtypes = [w.DWORD, w.BOOL, w.LPCWSTR]
    kernel.OpenEventW.restype = w.HANDLE
    kernel.SetEvent.argtypes = [w.HANDLE]
    kernel.CloseHandle.argtypes = [w.HANDLE]
    kernel.WaitForSingleObject.argtypes = [w.HANDLE, w.DWORD]
    user.GetForegroundWindow.restype = w.HWND
    return user, kernel


def selected_files(hwnd):
    # Query the foreground Explorer window's selection using the Shell API.
    script = r"""
[Console]::OutputEncoding = New-Object System.Text.UTF8Encoding($false)
$shell = New-Object -ComObject Shell.Application
$items = @()
foreach ($window in $shell.Windows()) {
    if ([long]$window.HWND -eq [long]$args[0]) {
        $items = @($window.Document.SelectedItems() | ForEach-Object { $_.Path })
        break
    }
}
ConvertTo-Json -InputObject @($items) -Compress
"""
    try:
        result = subprocess.run(
            ["powershell.exe", "-NoProfile", "-NonInteractive", "-Command",
             "& { " + script + " } " + str(int(hwnd or 0))],
            capture_output=True, encoding="utf-8", timeout=6,
            creationflags=subprocess.CREATE_NO_WINDOW, check=True,
        )
        paths = json.loads(result.stdout.strip() or "[]")
        return [str(Path(p)) for p in paths if p and Path(p).is_file()]
    except (OSError, ValueError, subprocess.SubprocessError):
        return []


def launch_wheel(user):
    hwnd = user.GetForegroundWindow()
    class_name = ctypes.create_unicode_buffer(64)
    user.GetClassNameW.argtypes = [w.HWND, w.LPWSTR, ctypes.c_int]
    user.GetClassNameW(hwnd, class_name, len(class_name))
    files = selected_files(hwnd) if class_name.value in ("CabinetWClass", "ExploreWClass") else []
    subprocess.Popen([str(Path(sys.executable).with_name("pythonw.exe")),
                      str(Path(__file__).with_name("openin_radial.py")), *files])


def main():
    if sys.platform != "win32":
        return
    user, kernel = windows_api()
    if "--stop" in sys.argv:
        event = kernel.OpenEventW(0x0002, False, EVENT)
        if event:
            kernel.SetEvent(event)
            kernel.CloseHandle(event)
        return
    event = kernel.CreateEventW(None, True, False, EVENT)
    if not event:
        return
    if ctypes.get_last_error() == 183:
        kernel.CloseHandle(event)
        return
    if not user.RegisterHotKey(None, 42, 0x4000 | 0x0001 | 0x0002, ord("O")):
        root = tk.Tk()
        root.withdraw()
        messagebox.showwarning("Open-In", "Ctrl+Alt+O is already in use by another application.")
        root.destroy()
        kernel.CloseHandle(event)
        return
    msg = w.MSG()
    try:
        while kernel.WaitForSingleObject(event, 0) != 0:
            while user.PeekMessageW(ctypes.byref(msg), None, 0, 0, 1):
                if msg.message == 0x0312 and msg.wParam == 42:
                    launch_wheel(user)
            time.sleep(.05)
    finally:
        user.UnregisterHotKey(None, 42)
        kernel.CloseHandle(event)


if __name__ == "__main__":
    main()
