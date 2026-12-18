#!/usr/bin/env python3
"""Right-click circle: converts/compresses files locally, no server or internet."""
import math, subprocess, sys, tkinter as tk
from pathlib import Path
from tkinter import filedialog, messagebox

sys.path.insert(0, str(Path(__file__).resolve().parent.parent / "backend"))
from app.compressor import compress_file
from app.converters import convert_file
from app.detector import detect_file_type
from app.graph import get_options_for_type

def options(path):
    kind = detect_file_type(path.read_bytes(), path.name)
    return kind, {o["id"]: o["label"] for o in get_options_for_type(kind) if o["id"] != "edit"}

def run(path, action):
    data = path.read_bytes()
    kind = detect_file_type(data, path.name)
    if action.startswith("compress"):
        out = compress_file(data, kind, "medium", 200 if action == "compress200" else None)
        ext, stem = path.suffix.lstrip("."), path.stem + "-small"
    else:
        out = convert_file(data, kind, action)
        ext, stem = action, path.stem
    dest, n = path.with_name(f"{stem}.{ext}"), 1
    while dest.exists():  # never overwrite
        dest, n = path.with_name(f"{stem}-{n}.{ext}"), n + 1
    dest.write_bytes(out)
    return dest

def quick(action, path):
    if action == "copy":
        quoted = str(path).replace("'", "''")
        subprocess.run(["powershell", "-NoProfile", "-Command", f"Set-Clipboard -LiteralPath '{quoted}'"],
                       check=True, creationflags=getattr(subprocess, "CREATE_NO_WINDOW", 0))
        return "File copied. Paste it into WhatsApp, Outlook or any chat"
    return f"Saved {run(path, action).name}"

def main():
    if sys.platform == "win32":
        import ctypes; ctypes.windll.user32.SetProcessDPIAware()
    args = sys.argv[1:]
    action = args[1] if args[:1] == ["--do"] else None
    files = [Path(a) for a in (args[2:] if action else args) if Path(a).is_file()]
    root = tk.Tk(); root.withdraw()
    if action and files:
        try: messagebox.showinfo("Open in…", quick(action, files[0]))
        except Exception as e: messagebox.showerror("Open in…", f"{files[0].name}: {e}")
        return
    if files:
        try:
            common = options(files[0])[1]
            for f in files[1:]:
                other = options(f)[1]
                common = {k: v for k, v in common.items() if k in other}
        except Exception as e:
            return messagebox.showerror("Open in…", str(e))
        if "compress" in common:
            common["compress200"] = "Under 200 KB"
        common["copy"] = "Share (copy)"
    else:
        common = {"choose": "Choose files", "compress": "Compress", "pdf": "Convert to PDF",
                  "docx": "Convert to Word", "md": "Convert to Markdown", "copy": "Share (copy)"}

    from wheel_ui import GlassWheel

    def pick(action):
        nonlocal files
        if not files:
            root.withdraw()
            chosen = filedialog.askopenfilenames(parent=root, title="Choose files for Open-In")
            if not chosen:
                root.deiconify()
                root.focus_force()
                return
            files = [Path(p) for p in chosen]
            if action == "choose":
                subprocess.Popen([sys.executable, str(Path(__file__).resolve()), *map(str, files)])
                root.destroy()
                return
            root.deiconify()
        wheel.status("Working...")
        try:
            if action == "copy":
                for f in files:
                    quick(action, f)
            else:
                for f in files:
                    run(f, action)
        except Exception as e:
            messagebox.showerror("Open in...", str(e))
            root.destroy()
            return
        wheel.status("Copied" if action == "copy" else "Saved")
        root.after(800, root.destroy)

    actions = list(common.items())
    name = files[0].name if len(files) == 1 else f"{len(files)} files" if files else "Open In"
    wheel = GlassWheel(root, name, actions, pick)
    root.mainloop()

if __name__ == "__main__":
    main()
