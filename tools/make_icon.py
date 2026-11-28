"""Render the Instinct icon (arc-reactor style) to assets/icon.png and assets/icon.ico."""
import math
import os
import sys

from PIL import Image, ImageDraw, ImageFilter

out_dir = sys.argv[1] if len(sys.argv) > 1 else os.path.join(os.path.dirname(__file__), "..", "app", "assets")
os.makedirs(out_dir, exist_ok=True)

N = 1024
C = (62, 224, 255)
img = Image.new("RGBA", (N, N), (0, 0, 0, 0))
d = ImageDraw.Draw(img)
cx = cy = N / 2

# dark disc
d.ellipse((24, 24, N - 24, N - 24), fill=(6, 14, 28, 255), outline=(*C, 90), width=10)

glow = Image.new("RGBA", (N, N), (0, 0, 0, 0))
g = ImageDraw.Draw(glow)
g.ellipse((cx - 300, cy - 300, cx + 300, cy + 300), fill=(*C, 70))
glow = glow.filter(ImageFilter.GaussianBlur(90))
img = Image.alpha_composite(img, glow)
d = ImageDraw.Draw(img)

# segmented outer ring
r = 400
for i in range(12):
    a0 = i * 30 + 4
    d.arc((cx - r, cy - r, cx + r, cy + r), a0, a0 + 22, fill=(*C, 255), width=34)
# middle ring
r = 290
d.ellipse((cx - r, cy - r, cx + r, cy + r), outline=(*C, 230), width=22)
# tick marks
for i in range(48):
    a = math.radians(i * 7.5)
    r0, r1 = 325, 350
    d.line((cx + math.cos(a) * r0, cy + math.sin(a) * r0, cx + math.cos(a) * r1, cy + math.sin(a) * r1),
           fill=(*C, 160), width=8)

core = Image.new("RGBA", (N, N), (0, 0, 0, 0))
k = ImageDraw.Draw(core)
for rad, alpha in ((210, 60), (170, 120), (135, 255)):
    k.ellipse((cx - rad, cy - rad, cx + rad, cy + rad), fill=(*C, alpha))
k.ellipse((cx - 80, cy - 80, cx + 80, cy + 80), fill=(235, 252, 255, 255))
core = core.filter(ImageFilter.GaussianBlur(10))
img = Image.alpha_composite(img, core)

png = img.resize((256, 256), Image.LANCZOS)
png.save(os.path.join(out_dir, "icon.png"))
img.save(os.path.join(out_dir, "icon.ico"), sizes=[(16, 16), (24, 24), (32, 32), (48, 48), (64, 64), (128, 128), (256, 256)])
# installer splash (shown while InstinctSetup.exe unpacks)
from PIL import ImageFont
sp = Image.new("RGB", (460, 200), (4, 7, 13))
sp.paste(img.resize((130, 130), Image.LANCZOS), (24, 35), img.resize((130, 130), Image.LANCZOS))
dr = ImageDraw.Draw(sp)
try:
    big = ImageFont.truetype("bahnschrift.ttf", 40)
    small = ImageFont.truetype("bahnschrift.ttf", 15)
except Exception:
    big = small = ImageFont.load_default()
dr.text((172, 62), "INSTINCT", font=big, fill=(215, 236, 255))
dr.text((174, 116), "Preparing setup...", font=small, fill=(111, 138, 166))
dr.rectangle((174, 146, 420, 148), fill=(27, 53, 80))
dr.rectangle((174, 146, 300, 148), fill=C)
sp.save(os.path.join(out_dir, "splash.png"))
print("icon written to", os.path.abspath(out_dir))
