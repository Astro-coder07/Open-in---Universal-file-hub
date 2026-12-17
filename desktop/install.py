#!/usr/bin/env python3
"""Adds (or with --remove, deletes) the right-click entry. Linux (Nautilus) and Windows."""
import shlex, subprocess, sys
from pathlib import Path

app = Path(__file__).resolve().parent / "openin_radial.py"
remove = "--remove" in sys.argv

if sys.platform == "win32":
    import winreg
    key = r"Software\Classes\*\shell\OpenIn"
    items = [("pdf", "Convert to PDF"), ("md", "Convert to Markdown"), ("docx", "Convert to Word"),
             ("txt", "Convert to Text"), ("compress", "Compress"), ("copy", "Copy file to share"), ("", "Open wheel")]

    def delete(path):
        try:
            with winreg.OpenKey(winreg.HKEY_CURRENT_USER, path) as k:
                children = [winreg.EnumKey(k, i) for i in range(winreg.QueryInfoKey(k)[0])]
        except FileNotFoundError:
            return
        for child in children:
            delete(path + "\\" + child)
        winreg.DeleteKey(winreg.HKEY_CURRENT_USER, path)

    delete(key)
    helper = app.with_name("openin_hotclick.py")
    run_key = r"Software\Microsoft\Windows\CurrentVersion\Run"
    with winreg.OpenKey(winreg.HKEY_CURRENT_USER, run_key, 0, winreg.KEY_SET_VALUE) as k:
        if remove:
            try: winreg.DeleteValue(k, "OpenInWheel")
            except FileNotFoundError: pass
        else:
            pyw = Path(sys.executable).with_name("pythonw.exe")
            winreg.SetValueEx(k, "OpenInWheel", 0, winreg.REG_SZ, f'"{pyw}" "{helper}"')
            subprocess.Popen([str(pyw), str(helper)])
    if not remove:
        pyw = Path(sys.executable).with_name("pythonw.exe")
        with winreg.CreateKey(winreg.HKEY_CURRENT_USER, key) as k:
            winreg.SetValueEx(k, "MUIVerb", 0, winreg.REG_SZ, "Open in…")
            winreg.SetValueEx(k, "SubCommands", 0, winreg.REG_SZ, "")
        for n, (action, label) in enumerate(items):
            sub = f"{key}\\shell\\{n:02}"
            with winreg.CreateKey(winreg.HKEY_CURRENT_USER, sub) as k:
                winreg.SetValueEx(k, "MUIVerb", 0, winreg.REG_SZ, label)
            flag = f"--do {action} " if action else ""
            winreg.SetValue(winreg.HKEY_CURRENT_USER, sub + "\\command", winreg.REG_SZ, f'"{pyw}" "{app}" {flag}"%1"')
else:
    script = Path.home() / ".local/share/nautilus/scripts/Open In"
    if remove:
        script.unlink(missing_ok=True)
    else:
        script.parent.mkdir(parents=True, exist_ok=True)
        script.write_text(f'#!/bin/bash\nmapfile -t F <<< "$NAUTILUS_SCRIPT_SELECTED_FILE_PATHS"\n'
                          f'exec {shlex.quote(sys.executable)} {shlex.quote(str(app))} "${{F[@]}}"\n')
        script.chmod(0o755)
print("Removed." if remove else "Installed. Right-click a file to use Open In.")
