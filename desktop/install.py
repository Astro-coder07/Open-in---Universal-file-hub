"""Install the Explorer entry and the Open-In keyboard shortcut."""
import subprocess
import sys
import time
from pathlib import Path


def main():
    if sys.platform != "win32":
        raise SystemExit("This installer is for Windows Explorer.")
    import winreg
    startup = r"Software\Microsoft\Windows\CurrentVersion\Run"
    helper = Path(__file__).resolve().with_name("openin_shortcut.py")
    pythonw = Path(sys.executable).with_name("pythonw.exe")

    key = r"Software\Classes\*\shell\OpenInWheel"
    if "--remove" in sys.argv:
        subprocess.run([str(pythonw), str(helper), "--stop"], check=False,
                       creationflags=subprocess.CREATE_NO_WINDOW)
        try:
            with winreg.OpenKey(winreg.HKEY_CURRENT_USER, startup, 0, winreg.KEY_SET_VALUE) as entry:
                winreg.DeleteValue(entry, "OpenInWheelShortcut")
        except FileNotFoundError:
            pass
        for path in (key + r"\command", key):
            try:
                winreg.DeleteKey(winreg.HKEY_CURRENT_USER, path)
            except FileNotFoundError:
                pass
        print("Open-In shortcut and Explorer entry removed.")
        return

    wheel = Path(__file__).resolve().with_name("openin_radial.py")
    if not pythonw.exists():
        raise SystemExit("Run this installer with the Windows Python environment.")
    with winreg.CreateKey(winreg.HKEY_CURRENT_USER, key) as entry:
        winreg.SetValueEx(entry, "MUIVerb", 0, winreg.REG_SZ, "Open-In action wheel")
    with winreg.CreateKey(winreg.HKEY_CURRENT_USER, key + r"\command") as command:
        winreg.SetValueEx(command, "", 0, winreg.REG_SZ, f'"{pythonw}" "{wheel}" "%1"')
    with winreg.CreateKey(winreg.HKEY_CURRENT_USER, startup) as entry:
        winreg.SetValueEx(entry, "OpenInWheelShortcut", 0, winreg.REG_SZ, f'"{pythonw}" "{helper}"')
    # Restart an older running helper so the updated wheel is used immediately.
    subprocess.run([str(pythonw), str(helper), "--stop"], check=False,
                   creationflags=subprocess.CREATE_NO_WINDOW)
    time.sleep(.5)
    subprocess.Popen([str(pythonw), str(helper)], creationflags=subprocess.CREATE_NO_WINDOW)
    print("Installed. Press Ctrl+Alt+O from any application to open the wheel.")


if __name__ == "__main__":
    main()
