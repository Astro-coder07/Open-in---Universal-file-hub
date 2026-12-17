#!/usr/bin/env python3
"""Right-click circle: converts/compresses files locally, no server or internet."""
import math, subprocess, sys, tkinter as tk
from pathlib import Path
from tkinter import messagebox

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
        out, ext, stem = compress_file(data, kind, "medium", 200 if action == "compress200" else None), path.suffix.lstrip("."), path.stem + "-small"
    else:
        out, ext, stem = convert_file(data, kind, action), action, path.stem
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
    if not files:
        return messagebox.showinfo("Open In", "Select a file first.")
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

    size, c, key = 400, 200, "#010203"
    x, y = max(root.winfo_pointerx() - c, 0), max(root.winfo_pointery() - c, 0)
    x, y = min(x, root.winfo_screenwidth() - size), min(y, root.winfo_screenheight() - size)
    root.overrideredirect(True); root.attributes("-topmost", True)
    if sys.platform == "win32": root.attributes("-transparentcolor", key)
    root.geometry(f"{size}x{size}+{x}+{y}")
    cv = tk.Canvas(root, width=size, height=size, bg=key, highlightthickness=0); cv.pack()

    def pick(action):
        cv.itemconfig(status, text="Working…"); root.update()
        try:
            if action == "copy":
                root.clipboard_clear()
                quick(action, files[0])
            else:
                for f in files: run(f, action)
        except Exception as e:
            messagebox.showerror("Open in…", str(e)); return root.destroy()
        cv.itemconfig(status, text="Copied" if action == "copy" else "Saved")
        root.after(900, root.destroy)

    def bubble(px, py, r, text, command):
        oval = cv.create_oval(px-r, py-r, px+r, py+r, fill="#1D1D1D", outline="#555555")
        label = cv.create_text(px, py, text=text, fill="white", width=r*1.8, justify="center", font=("Segoe UI", 9))
        for item in (oval, label):
            cv.tag_bind(item, "<Enter>", lambda _: cv.itemconfig(oval, fill="#0F7B5F"))
            cv.tag_bind(item, "<Leave>", lambda _: cv.itemconfig(oval, fill="#1D1D1D"))
            cv.tag_bind(item, "<Button-1>", lambda _: command())
        return label

    for i, (action, text) in enumerate(common.items()):
        a = i / len(common) * 2 * math.pi - math.pi / 2
        bubble(c + 155*math.cos(a), c + 155*math.sin(a), 37, text, lambda action=action: pick(action))
    name = files[0].name[:18] if len(files) == 1 else f"{len(files)} files"
    status = bubble(c, c, 60, f"{name}\n\nClick to close", root.destroy)
    root.bind("<Escape>", lambda _: root.destroy())
    cv.bind("<Button-3>", lambda _: root.destroy())
    root.deiconify(); root.focus_force(); root.mainloop()

if __name__ == "__main__":
    main()
