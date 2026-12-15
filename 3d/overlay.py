# Adds the line "Autopilot knows ___" to the rendered frames. Timing mirrors chain_film.py.
#   python3 overlay.py <frames_in> <frames_out> [first last]
import sys, os
from PIL import Image, ImageDraw, ImageFont, ImageFilter

SRC, DST = sys.argv[1], sys.argv[2]
FPS, STEP, T0, D = 30, 2.0, 1.0, .55
WORDS = ['capacity.', 'the count.', 'the paperwork.', 'the driver.', 'the seal.', 'detention.', 'the yard.', 'the dock.', 'freight.']
N = len(WORDS)
END = T0 + N * STEP + 2.0
FRAMES = round(END * FPS)
A, B = (int(sys.argv[3]), int(sys.argv[4])) if len(sys.argv) > 4 else (0, FRAMES)
MODE = sys.argv[5] if len(sys.argv) > 5 else 'below'   # 'below': line under the object; 'side': text left and right of it
W, H, SIZE, GAP, BASE, BAND = (1920, 1080, 62, 20, 520, 110) if MODE == 'side' else (1920, 1080, 76, 20, 905, 110)
LX, RX = 530, 1390   # side mode: right edge of the left text, left edge of the word
AV = '/System/Library/Fonts/Avenir Next.ttc'
F_REG, F_BOLD = ImageFont.truetype(AV, SIZE, index=5), ImageFont.truetype(AV, SIZE, index=0)
CREAM, GOLD = (253, 243, 226), (244, 169, 64)


def bez(x1, y1, x2, y2):
    f = lambda t, a, b: ((1 - 3 * b + 3 * a) * t + (3 * b - 6 * a)) * t * t + 3 * a * t
    def e(x):
        if x <= 0:
            return 0.0
        if x >= 1:
            return 1.0
        lo, hi, t = 0.0, 1.0, x
        for _ in range(40):
            v = f(t, x1, x2)
            if abs(v - x) < 1e-6:
                break
            if v < x:
                lo = t
            else:
                hi = t
            t = (lo + hi) / 2
        return f(t, y1, y2)
    return e


E3 = bez(.72, 0, .28, 1)
p = lambda t, a, b: min(1, max(0, (t - a) / (b - a)))


def sprite(text, font, color):
    w = int(font.getlength(text)) + 8
    im = Image.new('RGBA', (w, BAND * 2), (0, 0, 0, 0))
    ImageDraw.Draw(im).text((4, BAND), text, font=font, fill=color, anchor='ls')
    return im


CK = sprite('Autopilot knows', F_REG, CREAM)
WS = [sprite(w, F_BOLD, GOLD) for w in WORDS]
vig = Image.radial_gradient('L').resize((int(W * 1.5), int(H * 1.5))).crop((W // 4, H // 4, W // 4 + W, H // 4 + H))
vig = vig.point(lambda v: max(0, int((v - 150) * 1.2)))

os.makedirs(DST, exist_ok=True)
for f in range(A, B + 1):
    src = os.path.join(SRC, 'f%04d.png' % f)
    if not os.path.exists(src):
        continue
    t = f / FPS
    im = Image.open(src).convert('RGB')
    im.paste((6, 2, 5), (0, 0), vig)
    layer = Image.new('RGBA', (W, H), (0, 0, 0, 0))
    wnow = WS[0].width
    offs = []
    for i in range(N):
        a = T0 + i * STEP
        kin = E3(p(t, a - D, a + D)) if i else E3(p(t, a - D, a))
        kout = E3(p(t, a + STEP - D, a + STEP + D)) if i < N - 1 else 0
        if i:
            wnow = wnow + (WS[i].width - wnow) * kin
        offs.append((1 - kin) * 150 - kout * 150)
    x0 = (W - (CK.width + GAP + wnow)) / 2
    wx = x0 + CK.width + GAP
    if MODE == 'side':
        x0, wx = LX - CK.width, RX
    layer.alpha_composite(CK, (round(x0), BASE - BAND))
    band = Image.new('RGBA', (W, BAND + 30), (0, 0, 0, 0))
    for i in range(N):
        if abs(offs[i]) < 145:
            y = round(offs[i]) - BAND + 86
            sp = WS[i]
            tmp = Image.new('RGBA', band.size, (0, 0, 0, 0))
            tmp.paste(sp, (round(wx), y), sp)
            band = Image.alpha_composite(band, tmp)
    layer.alpha_composite(band, (0, BASE - 86))
    fade = p(t, .15, .6)
    if fade < 1:
        layer.putalpha(layer.getchannel('A').point(lambda v: int(v * fade)))
    im.paste(layer, (0, 0), layer)
    g = min(p(t, 0, .35), 1 - p(t, END - .4, END - .05))
    if g < 1:
        im = Image.blend(Image.new('RGB', im.size, (0, 0, 0)), im, g)
    im.save(os.path.join(DST, 'f%04d.png' % f), compress_level=1)
print('overlay done', A, B)
