"""Рисует иконку AEconv (assets/AEconv.ico и assets/AEconv.png)."""
import os
from PIL import Image, ImageDraw, ImageFont, ImageFilter

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
N = 1024
img = Image.new("RGBA", (N, N), (0, 0, 0, 0))

# фон: тёплый диагональный градиент (оранжевый -> малиновый), скруглённый квадрат
grad = Image.new("RGB", (N, N))
c0, c1 = (255, 138, 72), (196, 46, 112)
px = grad.load()
for y in range(N):
    for x in range(N):
        t = (x * 0.45 + y * 0.55) / N
        px[x, y] = tuple(int(a + (b - a) * t) for a, b in zip(c0, c1))
mask = Image.new("L", (N, N), 0)
ImageDraw.Draw(mask).rounded_rectangle((40, 40, N - 40, N - 40), radius=230, fill=255)
shadow = Image.new("RGBA", (N, N), (0, 0, 0, 0))
ImageDraw.Draw(shadow).rounded_rectangle((60, 80, N - 40, N - 20), radius=230, fill=(0, 0, 0, 110))
img.alpha_composite(shadow.filter(ImageFilter.GaussianBlur(28)))
img.paste(grad, (0, 0), mask)

d = ImageDraw.Draw(img)
# блик сверху
hl = Image.new("RGBA", (N, N), (0, 0, 0, 0))
ImageDraw.Draw(hl).ellipse((-200, -620, N + 200, 420), fill=(255, 255, 255, 40))
hl.putalpha(Image.composite(hl.getchannel("A"), Image.new("L", (N, N), 0), mask))
img.alpha_composite(hl)

font = ImageFont.truetype(r"C:\Windows\Fonts\segoeuib.ttf", 470)
txt = "AE"
bb = d.textbbox((0, 0), txt, font=font)
tx = (N - (bb[2] - bb[0])) / 2 - bb[0]
ty = 170 - bb[1]
d.text((tx + 8, ty + 12), txt, font=font, fill=(90, 10, 40, 110))
d.text((tx, ty), txt, font=font, fill=(255, 255, 255, 255))

# плашка со стрелкой вниз («в старую версию»)
cx, cy, r = N / 2, 790, 120
d.ellipse((cx - r, cy - r, cx + r, cy + r), fill=(255, 255, 255, 255))
a = [(cx - 62, cy - 8), (cx - 24, cy - 8), (cx - 24, cy - 70), (cx + 24, cy - 70),
     (cx + 24, cy - 8), (cx + 62, cy - 8), (cx, cy + 66)]
d.polygon(a, fill=(214, 70, 98, 255))

os.makedirs(os.path.join(ROOT, "assets"), exist_ok=True)
img.resize((256, 256), Image.LANCZOS).save(os.path.join(ROOT, "assets", "AEconv.png"))
img.save(os.path.join(ROOT, "assets", "AEconv.ico"),
         sizes=[(16, 16), (24, 24), (32, 32), (48, 48), (64, 64), (128, 128), (256, 256)])
print("ok")
