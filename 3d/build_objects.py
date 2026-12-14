# Builds the Chain objects as real geometry and exports one GLB per object.
# Run:  Blender -b --factory-startup -P build_objects.py -- <glb_out_dir> <blend_out_path>
import bpy, bmesh, math, sys, os, re
from math import radians, sin, cos, pi
from mathutils import Vector, Matrix, Euler

args = sys.argv[sys.argv.index('--') + 1:]
OUT, BLEND = args[0], args[1]
os.makedirs(OUT, exist_ok=True)

for o in list(bpy.data.objects):
    bpy.data.objects.remove(o, do_unlink=True)
SC = bpy.context.scene.collection


def lin(c):
    return c / 12.92 if c <= .04045 else ((c + .055) / 1.055) ** 2.4


def mat(name, hexc, metal, rough):
    m = bpy.data.materials.new(name)
    try:
        m.use_nodes = True
    except Exception:
        pass
    b = next(n for n in m.node_tree.nodes if n.type == 'BSDF_PRINCIPLED')
    c = [lin(int(hexc[i:i + 2], 16) / 255) for i in (1, 3, 5)]
    b.inputs['Base Color'].default_value = (*c, 1)
    b.inputs['Metallic'].default_value = metal
    b.inputs['Roughness'].default_value = rough
    return m


PLUM = mat('plum', '#4a2438', 0, .5)
DARK = mat('dark', '#24111b', 0, .45)
GOLD = mat('gold', '#f2ad48', 1, .3)
CARD = mat('carton', '#e6a646', .35, .5)
TAPE = mat('tape', '#c4862c', .35, .45)
CREAM = mat('cream', '#fdf3e2', 0, .7)
INK = mat('ink', '#bfae94', 0, .7)
TYRE = mat('tyre', '#1b1116', 0, .8)
GLASS = mat('glass', '#d9cfd4', 0, .12)
SCREEN = mat('screen', '#150a10', 0, .2)

cur = []


def add(name, bm, m, loc=(0, 0, 0), rot=(0, 0, 0), bevel=0, seg=3):
    bmesh.ops.recalc_face_normals(bm, faces=bm.faces[:])
    me = bpy.data.meshes.new(name)
    bm.to_mesh(me)
    bm.free()
    for p in me.polygons:
        p.use_smooth = True
    me.materials.append(m)
    o = bpy.data.objects.new(name, me)
    SC.objects.link(o)
    o.location = loc
    o.rotation_euler = rot
    if bevel:
        b = o.modifiers.new('bevel', 'BEVEL')
        b.width = bevel
        b.segments = seg
        b.limit_method = 'ANGLE'
        b.angle_limit = radians(32)
    else:
        e = o.modifiers.new('split', 'EDGE_SPLIT')
        e.split_angle = radians(40)
    if bevel:
        w = o.modifiers.new('wn', 'WEIGHTED_NORMAL')
        w.keep_sharp = True
    cur.append(o)
    return o


def rr(w, h, r, n=8):
    r = max(1e-4, min(r, w / 2 - 1e-4, h / 2 - 1e-4))
    pts = []
    for cx, cz, a0 in ((w / 2 - r, h / 2 - r, 0), (-w / 2 + r, h / 2 - r, 90), (-w / 2 + r, -h / 2 + r, 180), (w / 2 - r, -h / 2 + r, 270)):
        for k in range(n + 1):
            a = radians(a0 + 90 * k / n)
            pts.append((cx + r * cos(a), cz + r * sin(a)))
    return pts


def prism(pts, d):
    """2D outline in XZ, extruded along Y, centred on Y."""
    bm = bmesh.new()
    f = [bm.verts.new((x, -d / 2, z)) for x, z in pts]
    b = [bm.verts.new((x, d / 2, z)) for x, z in pts]
    bm.faces.new(f)
    bm.faces.new(b[::-1])
    n = len(f)
    for i in range(n):
        bm.faces.new((f[i], b[i], b[(i + 1) % n], f[(i + 1) % n]))
    return bm


def cube(sx, sy, sz):
    bm = bmesh.new()
    bmesh.ops.create_cube(bm, size=1)
    bmesh.ops.scale(bm, vec=(sx, sy, sz), verts=bm.verts)
    return bm


def cyl(r1, r2, d, seg=64):
    bm = bmesh.new()
    bmesh.ops.create_cone(bm, cap_ends=True, cap_tris=False, segments=seg, radius1=r1, radius2=r2, depth=d)
    return bm


def tube(pts, r, closed=False, n=20):
    bm = bmesh.new()
    P = [Vector(p) for p in pts]
    N = len(P)
    rings, prev = [], None
    for i in range(N):
        t = (P[(i + 1) % N] - P[i - 1]) if closed else (P[min(i + 1, N - 1)] - P[max(i - 1, 0)])
        t.normalize()
        if prev is None:
            a = Vector((0, 1, 0)) if abs(t.y) < .9 else Vector((1, 0, 0))
            nr = t.cross(a).normalized()
        else:
            nr = (prev - t * prev.dot(t)).normalized()
        prev = nr
        b = t.cross(nr)
        rings.append([bm.verts.new(P[i] + (nr * cos(k * 2 * pi / n) + b * sin(k * 2 * pi / n)) * r) for k in range(n)])
    for i in range(N if closed else N - 1):
        A, B = rings[i], rings[(i + 1) % N]
        for k in range(n):
            bm.faces.new((A[k], A[(k + 1) % n], B[(k + 1) % n], B[k]))
    if not closed:
        bm.faces.new(rings[0][::-1])
        bm.faces.new(rings[-1])
    return bm


X90 = (pi / 2, 0, 0)


def finish(name, i):
    for o in bpy.data.objects:
        o.select_set(False)
    for o in cur:
        o.select_set(True)
    bpy.context.view_layer.objects.active = cur[0]
    # truck and pallet in models/ are generated meshes (see clean_generated.py); don't overwrite them
    if name not in ('truck', 'pallet'):
        bpy.ops.export_scene.gltf(filepath=os.path.join(OUT, name + '.glb'), export_format='GLB', use_selection=True, export_apply=True)
    col = bpy.data.collections.new(name)
    SC.children.link(col)
    for o in cur:
        SC.objects.unlink(o)
        col.objects.link(o)
        o.location.x += (i % 3) * 4.5
        o.location.z -= (i // 3) * 4
        o.select_set(False)
    cur.clear()


# ---------- truck
def truck():
    add('chassis', cube(2.9, .5, .1), DARK, (.1, 0, .4), bevel=.02)
    add('cargo', prism(rr(2.05, 1.2, .06), 1.04), GOLD, (.68, 0, 1.07), bevel=.035, seg=4)
    for x in (-.2, .68, 1.56):
        add('rib', cube(.03, 1.06, 1.16), GOLD, (x, 0, 1.07), bevel=.008)
    cab = [(-1.5, .44), (-1.5, .8), (-1.43, .88), (-1.02, .93), (-.87, 1.4), (-.81, 1.45), (-.44, 1.45), (-.44, .44)]
    add('cab', prism(cab, .98), PLUM, bevel=.04, seg=4)
    d = Vector((.15, .47)).normalized()
    nrm = Vector((-d.y, d.x))
    a, b = Vector((-1.02, .93)) + d * .05, Vector((-.87, 1.4)) - d * .05
    ws = [a + nrm * .012, b + nrm * .012, b - nrm * .01, a - nrm * .01]
    add('windshield', prism([(v.x, v.y) for v in ws], .84), GLASS)
    add('sidewin', cube(.3, 1.0, .3), GLASS, (-.63, 0, 1.2), bevel=.008)
    add('grille', cube(.03, .5, .3), DARK, (-1.5, 0, .63), bevel=.008)
    for k in range(5):
        add('slat', cube(.02, .46, .018), GOLD, (-1.52, 0, .52 + k * .055))
    for y in (-.37, .37):
        add('lamp', cube(.03, .15, .09), CREAM, (-1.5, y, .64), bevel=.008)
    add('bumper', cube(.12, 1.04, .13), DARK, (-1.5, 0, .4), bevel=.03)
    add('stack', cyl(.04, .04, .8, 24), GOLD, (-.36, .4, 1.3), bevel=.01)
    add('tank', cyl(.13, .13, .5, 32), GOLD, (-.1, -.42, .42), (0, pi / 2, 0), bevel=.03)
    for x in (-1.08, .95, 1.5):
        for y in (-.43, .43):
            add('tyre', cyl(.25, .25, .2), TYRE, (x, y, .25), X90, bevel=.05, seg=4)
            add('hub', cyl(.11, .11, .23, 32), GOLD, (x, y, .25), X90, bevel=.02)
    for x in (-1.08, 1.225):
        add('fender', cube(.62 if x < 0 else 1.2, 1.0, .04), DARK, (x, 0, .56), bevel=.015)


# ---------- pallet
def pallet():
    for y in (-.57, 0, .57):
        add('skid', cube(1.6, .16, .035), PLUM, (0, y, .0175), bevel=.008)
        for x in (-.72, 0, .72):
            add('block', cube(.16, .16, .12), PLUM, (x, y, .095), bevel=.012)
    for x in (-.72, 0, .72):
        add('stringer', cube(.16, 1.3, .03), PLUM, (x, 0, .17), bevel=.008)
    for k in range(6):
        add('deck', cube(1.6, .18, .035), PLUM, (0, -.56 + k * .224, .2025), bevel=.008)
    z0, g = .22, .012
    for layer in range(3):
        z = z0 + layer * .37 + .18
        if layer != 1:
            for ix in range(3):
                for iy in range(2):
                    x, y = (ix - 1) * .5, (iy - .5) * .6
                    add('carton', cube(.5 - g, .6 - g, .36), CARD, (x, y, z), bevel=.014)
                    add('tape', cube(.5 - g + .002, .07, .362), TAPE, (x, y, z), bevel=.004)
        else:
            for ix in range(2):
                for iy in range(3):
                    x, y = (ix - .5) * .75, (iy - 1) * .4
                    add('carton', cube(.75 - g, .4 - g, .36), CARD, (x, y, z), bevel=.014)
                    add('tape', cube(.07, .4 - g + .002, .362), TAPE, (x, y, z), bevel=.004)


# ---------- clipboard
def clipboard():
    add('board', prism(rr(1.5, 2.05, .13), .07), PLUM, bevel=.02)
    add('paper2', prism(rr(1.26, 1.7, .015), .012), CREAM, (.012, -.04, -.115), (0, radians(-1.2), 0))
    add('paper', prism(rr(1.26, 1.7, .015), .012), CREAM, (0, -.052, -.1))
    for k, w in enumerate((.9, .98, .8, .94, .6)):
        add('line', cube(w, .004, .028), INK, (-.5 + w / 2, -.059, .45 - k * .15))
    add('sign', cube(.42, .004, .014), DARK, (.3, -.059, -.72))
    add('clip', prism(rr(.64, .24, .06), .07), GOLD, (0, -.085, .9), bevel=.02)
    add('roll', cyl(.055, .055, .5, 24), GOLD, (0, -.11, 1.0), (0, pi / 2, 0), bevel=.015)
    add('lever', prism(rr(.3, .16, .05), .03), GOLD, (0, -.13, 1.06), (radians(-25), 0, 0), bevel=.01)


# ---------- phone
def phone():
    add('body', prism(rr(1.0, 2.05, .18, 12), .12), PLUM, bevel=.045, seg=4)
    add('screen', prism(rr(.9, 1.95, .14, 12), .01), SCREEN, (0, -.061, 0))
    add('btn', cube(.02, .05, .24), PLUM, (.505, 0, .35), bevel=.008)
    add('b1', prism(rr(.54, .34, .09), .07), GOLD, (-.1, -.1, .4), bevel=.02)
    add('b1t', prism([(-.2, .0), (-.04, .0), (-.24, -.15)], .07), GOLD, (-.1, -.1, .25), bevel=.012)
    add('b2', prism(rr(.54, .34, .09), .07), CREAM, (.1, -.1, -.1), bevel=.02)
    add('b2t', prism([(.04, .0), (.2, .0), (.24, -.15)], .07), CREAM, (.1, -.1, -.25), bevel=.012)
    for k in range(3):
        add('dot', cyl(.03, .03, .012, 20), DARK, (-.22 + k * .12, -.14, .4), X90)


# ---------- padlock
def padlock():
    add('body', prism(rr(1.5, 1.15, .24, 12), .62), PLUM, (0, 0, -.38), bevel=.11, seg=5)
    pts = [(-.42, 0, 0), (-.42, 0, .5)]
    pts += [(.42 * cos(radians(a)), 0, .5 + .42 * sin(radians(a))) for a in range(172, 0, -8)]
    pts += [(.42, 0, .5), (.42, 0, 0)]
    add('shackle', tube(pts, .115, n=28), GOLD)
    add('plate', cyl(.26, .26, .07, 48), GOLD, (0, -.31, -.38), X90, bevel=.02)
    add('hole', cyl(.075, .075, .02, 32), DARK, (0, -.345, -.33), X90)
    add('slot', prism([(-.03, 0), (.03, 0), (.058, -.17), (-.058, -.17)], .02), DARK, (0, -.345, -.33))


# ---------- stopwatch
def stopwatch():
    add('body', cyl(.9, .9, .44, 96), PLUM, rot=X90, bevel=.11, seg=5)
    add('face', cyl(.74, .74, .02, 96), DARK, (0, -.215, 0), X90)
    ring = [(.76 * cos(a * 2 * pi / 96), -.215, .76 * sin(a * 2 * pi / 96)) for a in range(96)]
    add('ring', tube(ring, .055, closed=True), GOLD)
    for k in range(12):
        a = k * pi / 6
        big = k % 3 == 0
        add('tick', cube(.035 if big else .022, .012, .13 if big else .08), CREAM, (sin(a) * .6, -.228, cos(a) * .6), (0, a, 0))
    add('hand', prism([(-.035, -.14), (.035, -.14), (.012, .54), (-.012, .54)], .03), GOLD, (0, -.25, 0), (0, radians(52), 0), bevel=.008)
    add('hub', cyl(.075, .075, .06, 32), GOLD, (0, -.255, 0), X90, bevel=.015)
    add('stem', cyl(.1, .1, .24, 32), GOLD, (0, 0, .98))
    add('crown', cyl(.2, .2, .17, 48), GOLD, (0, 0, 1.16), bevel=.035)
    a = radians(38)
    add('pusher', cyl(.07, .07, .2, 24), GOLD, (sin(a) * .95, 0, cos(a) * .95), (0, a, 0), bevel=.015)


# ---------- cone
def cone():
    add('base', prism(rr(1.5, 1.5, .22), .12), PLUM, (0, 0, .06), X90, bevel=.035)
    H, r1, r2 = 1.55, .56, .15
    add('cone', cyl(r1, r2, H, 96), GOLD, (0, 0, .12 + H / 2), bevel=.05, seg=5)
    rad = lambda h: r1 - (r1 - r2) * h / H
    h0, h1 = .55, .95
    add('band', cyl(rad(h0) + .012, rad(h1) + .012, h1 - h0, 96), PLUM, (0, 0, .12 + (h0 + h1) / 2))


# ---------- pallet jack
def jack():
    for y in (-.25, .25):
        add('fork', prism(rr(1.6, .08, .03), .2), PLUM, (-.35, y, .11), bevel=.012)
        add('roller', cyl(.05, .05, .15, 24), TYRE, (-1.0, y, .05), X90, bevel=.012)
    add('head', prism(rr(.34, .34, .07), .74), PLUM, (.56, 0, .24), bevel=.035)
    add('steer', cyl(.11, .11, .26, 32), TYRE, (.68, 0, .11), X90, bevel=.03)
    add('pump', cyl(.085, .085, .5, 32), GOLD, (.6, 0, .62), bevel=.02)
    add('pole', tube([(.6, 0, .82), (.62, 0, .95), (.78, 0, 2.02)], .04), GOLD)
    loop = [(.8 + z * .15, x, 2.18 + z) for x, z in rr(.5, .3, .1, 6)]
    add('loop', tube(loop, .04, closed=True), GOLD)
    add('lever', cube(.03, .16, .03), DARK, (.795, 0, 2.14), bevel=.008)


# ---------- the mark, from the logo's own paths
P1 = "M29.5349 35.7275C32.5019 33.6502 36.5909 34.3712 38.6686 37.3379L45.9811 47.7812L35.4792 55.1367C32.5121 57.2144 31.7912 61.3033 33.8688 64.2705L43.1081 77.4658L38.5681 80.6455C35.6009 82.7231 31.511 82.0022 29.4333 79.0351L12.8806 55.3955C10.803 52.4283 11.5238 48.3384 14.4909 46.2607L29.5349 35.7275Z"
P2 = "M38.6953 65.3609C36.6176 62.3937 37.3388 58.304 40.306 56.2263L55.3492 45.6929C58.3164 43.6153 62.4061 44.3364 64.4838 47.3036L81.0363 70.943C83.1139 73.9102 82.3928 77.9999 79.4256 80.0775L64.3823 90.611C61.4151 92.6886 57.3255 91.9675 55.2478 89.0003L38.6953 65.3609Z"


def path(d, S):
    tok = re.findall(r'[MCLZ]|-?\d*\.?\d+', d)
    pts, i, cmd, p = [], 0, None, None
    m = lambda x, y: ((x - 48) * S, -(y - 64) * S)
    while i < len(tok):
        if tok[i] in 'MCLZ':
            cmd = tok[i]
            i += 1
            continue
        if cmd in 'ML':
            p = (float(tok[i]), float(tok[i + 1]))
            i += 2
            pts.append(m(*p))
        elif cmd == 'C':
            c = [float(t) for t in tok[i:i + 6]]
            i += 6
            for k in range(1, 9):
                t = k / 8
                u = 1 - t
                x = u ** 3 * p[0] + 3 * u * u * t * c[0] + 3 * u * t * t * c[2] + t ** 3 * c[4]
                y = u ** 3 * p[1] + 3 * u * u * t * c[1] + 3 * u * t * t * c[3] + t ** 3 * c[5]
                pts.append(m(x, y))
            p = (c[4], c[5])
    out = []
    for q in pts:
        if not out or (Vector(q) - Vector(out[-1])).length > 1e-4:
            out.append(q)
    if (Vector(out[0]) - Vector(out[-1])).length < 1e-4:
        out.pop()
    return out


def mark():
    S = 1.7 / 96
    add('tile', prism(rr(1.7, 1.7, .4, 14), .3), GOLD, bevel=.07, seg=5)
    add('card1', prism(path(P1, S), .1), DARK, (0, -.15, 0), bevel=.012)
    add('card2', prism(path(P2, S), .1), DARK, (0, -.15, 0), bevel=.012)


for i, (n, f) in enumerate([('truck', truck), ('pallet', pallet), ('clipboard', clipboard), ('phone', phone), ('padlock', padlock), ('stopwatch', stopwatch), ('cone', cone), ('jack', jack), ('mark', mark)]):
    f()
    finish(n, i)

os.makedirs(os.path.dirname(BLEND), exist_ok=True)
bpy.ops.wm.save_as_mainfile(filepath=BLEND)
print('DONE')
