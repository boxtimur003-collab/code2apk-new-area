"""Рисует иконку приложения (icon.png + icon.ico). Запускается в GitHub Actions перед сборкой exe."""
import os
from PIL import Image, ImageDraw

OUT = os.path.dirname(os.path.abspath(__file__))
N = 512
grad = Image.new("RGB", (N, N))
px = grad.load()
for y in range(N):
    for x in range(N):
        t = (x + y) / (2 * N)
        px[x, y] = (int(109 + 59 * t), int(40 + 45 * t), int(217 + 30 * t))
mask = Image.new("L", (N, N), 0)
ImageDraw.Draw(mask).rounded_rectangle((0, 0, N - 1, N - 1), radius=112, fill=255)
img = Image.new("RGBA", (N, N), (0, 0, 0, 0))
img.paste(grad, (0, 0), mask)
d = ImageDraw.Draw(img)
for pts in (((190, 168), (100, 256), (190, 344)), ((322, 168), (412, 256), (322, 344)), ((290, 148), (222, 364))):
    d.line(pts, fill="white", width=40, joint="curve")
    for p in (pts[0], pts[-1]):
        d.ellipse((p[0] - 20, p[1] - 20, p[0] + 20, p[1] + 20), fill="white")
img.save(os.path.join(OUT, "icon.png"))
img.resize((256, 256), Image.LANCZOS).save(os.path.join(OUT, "icon.ico"), sizes=[(256, 256), (128, 128), (64, 64), (48, 48), (32, 32), (16, 16)])
print("icon ok")
