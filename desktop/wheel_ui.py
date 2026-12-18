"""Dark glass-style radial picker for the desktop wheel."""
import math
import tkinter as tk
from pathlib import Path
from PIL import Image, ImageChops, ImageDraw, ImageFilter, ImageFont, ImageOps, ImageTk

SIZE = 520
CENTER = SIZE / 2
KEY = "#010203"


def font(size, bold=False):
    name = "segoeui" + ("b" if bold else "") + ".ttf"
    try:
        return ImageFont.truetype(str(Path("C:/Windows/Fonts") / name), size)
    except OSError:
        return ImageFont.load_default()


class GlassWheel:
    def __init__(self, root, name, actions, on_pick):
        self.root, self.name, self.actions, self.on_pick = root, name, actions, on_pick
        self.page, self.active, self.weights = 0, -1, [0.0] * 6
        self.status_text = ""
        self.pages = max(1, math.ceil(len(actions) / 6))
        self.animating = False
        root.overrideredirect(True)
        root.attributes("-topmost", True)
        root.attributes("-alpha", .98)
        root.configure(bg=KEY)
        root.attributes("-transparentcolor", KEY)
        x = max(0, min(root.winfo_pointerx() - SIZE // 2, root.winfo_screenwidth() - SIZE))
        y = max(0, min(root.winfo_pointery() - SIZE // 2, root.winfo_screenheight() - SIZE))
        root.geometry(f"{SIZE}x{SIZE}+{x}+{y}")
        self.canvas = tk.Canvas(root, width=SIZE, height=SIZE, bg=KEY, highlightthickness=0)
        self.canvas.pack()
        self.base = self.make_base()
        self.gloss = self.make_gloss()
        self.label_font, self.small_font = font(15, True), font(12)
        self.image_item = self.canvas.create_image(0, 0, anchor="nw")
        self.canvas.bind("<Motion>", self.move)
        self.canvas.bind("<Leave>", lambda _: self.select(-1))
        self.canvas.bind("<Button-1>", self.click)
        self.canvas.bind("<Button-3>", lambda _: root.destroy())
        root.bind("<Escape>", lambda _: root.destroy())
        root.bind("<Left>", lambda _: self.step(-1))
        root.bind("<Right>", lambda _: self.step(1))
        root.bind("<Up>", lambda _: self.step(-1))
        root.bind("<Down>", lambda _: self.step(1))
        root.bind("<Return>", lambda _: self.choose())
        root.bind("<MouseWheel>", lambda e: self.step(-1 if e.delta > 0 else 1))
        for i in range(6):
            root.bind(str(i + 1), lambda _, n=i: self.choose(n))
        self.draw()
        root.deiconify()
        root.focus_force()

    def make_base(self):
        scale = 2
        n = SIZE * scale
        gradient = Image.linear_gradient("L").resize((n, n))
        glass = ImageOps.colorize(gradient, "#34303e", "#11121a").convert("RGBA")
        mask = Image.new("L", (n, n))
        ImageDraw.Draw(mask).ellipse((12, 12, n - 12, n - 12), fill=255)
        glass.putalpha(mask)
        background = Image.new("RGBA", (n, n), KEY)
        background.alpha_composite(glass)
        d = ImageDraw.Draw(background)
        d.ellipse((13, 13, n-13, n-13), outline="#766476", width=2)
        d.arc((19, 19, n-19, n-19), 195, 310, fill="#c3a4b2", width=3)
        d.ellipse((32, 32, n-32, n-32), outline="#493944", width=2)
        return background

    def make_gloss(self):
        n = SIZE * 2
        c = n / 2
        mask = Image.new("L", (n, n))
        ImageDraw.Draw(mask).ellipse((c-390, c-420, c+240, c-200), fill=35)
        mask = mask.filter(ImageFilter.GaussianBlur(48))
        clip = Image.new("L", (n, n))
        ImageDraw.Draw(clip).ellipse((c-474, c-474, c+474, c+474), fill=255)
        gloss = Image.new("RGBA", (n, n), "#e5c6df")
        gloss.putalpha(ImageChops.multiply(mask, clip))
        return gloss

    @property
    def visible(self):
        return self.actions[self.page*6:(self.page+1)*6]

    def hit(self, x, y):
        dx, dy = x - CENTER, y - CENTER
        radius = math.hypot(dx, dy)
        if not 69 <= radius <= 242 or not self.visible:
            return -1
        step = 360 / len(self.visible)
        angle = (math.degrees(math.atan2(dy, dx)) + 90 + step / 2) % 360
        return int(angle / step) % len(self.visible)

    def move(self, event):
        self.select(self.hit(event.x, event.y))

    def select(self, index):
        if self.active != index:
            self.active = index
            if not self.animating:
                self.animating = True
                self.animate()

    def animate(self):
        moving = False
        for i in range(6):
            target = 1.0 if i == self.active else 0.0
            self.weights[i] += (target - self.weights[i]) * .32
            if abs(target - self.weights[i]) > .015:
                moving = True
        self.draw()
        if moving:
            self.root.after(16, self.animate)
        else:
            self.animating = False

    def step(self, delta):
        if not self.visible:
            return
        next_index = self.active + delta
        if next_index < 0 or next_index >= len(self.visible):
            self.page = (self.page + (1 if delta > 0 else -1)) % self.pages
            next_index = 0 if delta > 0 else len(self.visible)-1
        self.select(next_index)

    def choose(self, index=None):
        index = self.active if index is None else index
        if 0 <= index < len(self.visible):
            self.on_pick(self.visible[index][0])

    def status(self, message):
        self.status_text = message
        self.draw()
        self.root.update_idletasks()

    def click(self, event):
        if math.hypot(event.x-CENTER, event.y-CENTER) < 65:
            self.root.destroy()
        else:
            self.choose(self.hit(event.x, event.y))

    def draw(self):
        image = self.base.copy()
        layer = Image.new("RGBA", image.size)
        d = ImageDraw.Draw(layer)
        scale = 2
        center = CENTER * scale
        def box(r):
            return (center-r*scale, center-r*scale, center+r*scale, center+r*scale)
        total = len(self.visible)
        for i, (action, label) in enumerate(self.visible):
            step = 360 / total
            angle = -90 + i * step
            w = self.weights[i]
            color = tuple(round(a+(b-a)*w) for a, b in zip((53, 45, 61, 155), (145, 67, 46, 220)))
            d.pieslice(box(238), angle-step/2+1, angle+step/2-1, fill=color,
                       outline="#70515a" if w > .4 else "#433842", width=2)
        image = Image.alpha_composite(image, layer)
        image = Image.alpha_composite(image, self.gloss)
        d = ImageDraw.Draw(image)
        d.ellipse(box(70), fill="#211e29", outline="#a47470", width=3)
        d.arc(box(65), 195, 310, fill="#d8a49b", width=3)
        image = image.resize((SIZE, SIZE), Image.Resampling.LANCZOS)
        d = ImageDraw.Draw(image)
        for i, (action, label) in enumerate(self.visible):
            angle = math.radians(-90 + i*360/total)
            x, y = CENTER+156*math.cos(angle), CENTER+156*math.sin(angle)
            code = {"pdf": "PDF", "md": "MD", "docx": "DOC", "txt": "TXT",
                    "compress": "ZIP", "compress200": "200", "copy": "LINK"}.get(action, action.upper()[:4])
            d.rounded_rectangle((x-24, y-26, x+24, y-5), radius=7,
                                fill="#653e39" if self.weights[i] > .4 else "#39303d", outline="#95656a")
            d.text((x, y-16), code, font=self.small_font, fill="#ffc3ae", anchor="mm")
            title = label.replace("Convert to ", "").replace(" Image", "")
            if len(title) > 15:
                title = title[:14] + "…"
            d.text((x, y+10), title, font=self.label_font, fill="#f6ecea", anchor="mm")
        short = self.name if len(self.name) <= 15 else self.name[:12] + "…"
        d.text((CENTER, CENTER-13), "OPEN IN", font=self.small_font, fill="#f4ad96", anchor="mm")
        d.text((CENTER, CENTER+6), self.status_text or short, font=self.label_font, fill="#f6ecea", anchor="mm")
        d.text((CENTER, CENTER+24), f"{self.page+1}/{self.pages} · Esc", font=self.small_font,
               fill="#b9a8b3", anchor="mm")
        self.photo = ImageTk.PhotoImage(image)
        self.canvas.itemconfigure(self.image_item, image=self.photo)
