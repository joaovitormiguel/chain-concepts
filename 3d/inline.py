# Inline layout on a flat colour: "Autopilot knows [object] word."
#   python3 inline.py <flat_frames_in> <frames_out> [first last]
import sys, os, math
from PIL import Image, ImageDraw, ImageFont

SRC, DST = sys.argv[1], sys.argv[2]
FPS, STEP, T0, D = 30, 2.0, 1.0, .55
WORDS = ['capacity.', 'the count.', 'the paperwork.', 'the driver.', 'the seal.', 'detention.', 'the yard.', 'the dock.', 'freight.']
# resting width of each object in the 640 px render, plus breathing room
# alpha bounds of each object at rest in the 640 px render (x0, y0, x1, y1), measured from the frames
BOX = [(78, 240, 532, 539), (126, 245, 513, 545), (216, 143, 441, 499), (239, 142, 405, 498), (189, 150, 457, 507),
       (198, 143, 448, 495), (164, 206, 470, 532), (145, 121, 468, 533), (170, 198, 470, 496)]
SLOT = [b[2] - b[0] + 30 for b in BOX]
CXO = [(b[0] + b[2]) / 2 for b in BOX]     # object's visual centre inside its render
CYO = [(b[1] + b[3]) / 2 for b in BOX]
N = len(WORDS)
END = T0 + N * STEP + 2.0
FRAMES = round(END * FPS)
A, B = (int(sys.argv[3]), int(sys.argv[4])) if len(sys.argv) > 4 else (0, FRAMES)
W, H, SIZE, GAP, BAND, ROLL = 1920, 1080, 92, 26, 130, 170
BG = (66, 31, 48)
BASE = H // 2 + 32          # cap height 65, so the caps are centred on H/2
MID = H // 2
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

os.makedirs(DST, exist_ok=True)
for f in range(A, B + 1):
    src = os.path.join(SRC, 'f%04d.png' % f)
    if not os.path.exists(src):
        continue
    t = f / FPS
    wnow, slot, cxo, cyo, offs = WS[0].width, SLOT[0], CXO[0], CYO[0], []
    for i in range(N):
        a = T0 + i * STEP
        kin = E3(p(t, a - D, a + D)) if i else E3(p(t, a - D, a))
        kout = E3(p(t, a + STEP - D, a + STEP + D)) if i < N - 1 else 0
        if i:
            wnow += (WS[i].width - wnow) * kin
            slot += (SLOT[i] - slot) * kin
            cxo += (CXO[i] - cxo) * kin
            cyo += (CYO[i] - cyo) * kin
        offs.append((1 - kin) * ROLL - kout * ROLL)
    total = CK.width + GAP + slot + GAP + wnow
    x0 = (W - total) / 2
    cx = x0 + CK.width + GAP + slot / 2
    wx = x0 + CK.width + GAP + slot + GAP

    im = Image.new('RGB', (W, H), BG)
    layer = Image.new('RGBA', (W, H), (0, 0, 0, 0))
    layer.alpha_composite(CK, (round(x0), BASE - BAND))
    band = Image.new('RGBA', (W, BAND + 36), (0, 0, 0, 0))
    for i in range(N):
        if abs(offs[i]) < ROLL - 4:
            tmp = Image.new('RGBA', band.size, (0, 0, 0, 0))
            sp = WS[i]
            fa = max(0.0, 1 - (abs(offs[i]) / ROLL) ** 1.4)   # words fade as they roll, no hard slivers
            if fa < 1:
                sp = sp.copy(); sp.putalpha(sp.getchannel('A').point(lambda v: int(v * fa)))
            tmp.paste(sp, (round(wx), round(offs[i]) - BAND + 100), sp)
            band = Image.alpha_composite(band, tmp)
    layer.alpha_composite(band, (0, BASE - 100))
    obj = Image.open(src).convert('RGBA')
    layer.alpha_composite(obj, (round(cx - cxo), round(MID - cyo)))
    fade = p(t, .15, .6)
    if fade < 1:
        layer.putalpha(layer.getchannel('A').point(lambda v: int(v * fade)))
    im.paste(layer, (0, 0), layer)
    g = 1 - p(t, END - .4, END - .05)
    if g < 1:
        im = Image.blend(Image.new('RGB', im.size, BG), im, g)
    im.save(os.path.join(DST, 'f%04d.png' % f), compress_level=1)
print('inline done', A, B)
