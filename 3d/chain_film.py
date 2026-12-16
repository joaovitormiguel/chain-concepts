# Chain object film. Everything here is modelled by this script: no imported or generated meshes.
#   Blender -b --factory-startup -P chain_film.py -- still  <out_dir> <frame> [<frame> ...]   quick checks at reduced size
#   Blender -b --factory-startup -P chain_film.py -- anim   <out_dir> <first> <last>         final frames, 1920x1080
#   Blender -b --factory-startup -P chain_film.py -- cutout <out_dir>                         one transparent still per object
#   Blender -b --factory-startup -P chain_film.py -- turn   <out_dir> <steps> [crop.json] [<name> ...]   a turntable of transparent stills per object
#   Blender -b --factory-startup -P chain_film.py -- blend  <file.blend>                      save the scene
import bpy, bmesh, math, sys, os, re, random
from math import radians, sin, cos, pi
from mathutils import Vector, Matrix, Euler

ARGS = sys.argv[sys.argv.index('--') + 1:]
MODE = ARGS[0]
FPS = 30

for o in list(bpy.data.objects):
    bpy.data.objects.remove(o, do_unlink=True)
SC = bpy.context.scene.collection


def lin(c):
    return c / 12.92 if c <= .04045 else ((c + .055) / 1.055) ** 2.4


def rgb(hexc):
    return [lin(int(hexc[i:i + 2], 16) / 255) for i in (1, 3, 5)]


def mat(name, hexc, metal, rough, coat=0, emit=0):
    m = bpy.data.materials.new(name)
    try:
        m.use_nodes = True
    except Exception:
        pass
    b = next(n for n in m.node_tree.nodes if n.type == 'BSDF_PRINCIPLED')
    b.inputs['Base Color'].default_value = (*rgb(hexc), 1)
    b.inputs['Metallic'].default_value = metal
    b.inputs['Roughness'].default_value = rough
    for k, v in (('Coat Weight', coat), ('Coat Roughness', .08)):
        if k in b.inputs:
            b.inputs[k].default_value = v
    if emit:
        b.inputs['Emission Color'].default_value = (*rgb(hexc), 1)
        b.inputs['Emission Strength'].default_value = emit
    return m


PLUM = mat('plum paint', '#5a2942', 0, .32, coat=.6)
WOOD = mat('plum wood', '#4f2439', 0, .62)
DARK = mat('dark', '#24101a', 0, .4, coat=.3)
GOLD = mat('gold', '#f4a940', 1, .24)
GOLDS = mat('gold satin', '#eea43c', 1, .42)
CARD = mat('carton', '#dc9a3c', 0, .62)
TAPE = mat('tape', '#b87a26', 0, .3, coat=.5)
CREAM = mat('cream', '#fdf3e2', 0, .55)
INK = mat('ink', '#b9a88e', 0, .7)
TYRE = mat('tyre', '#17101a', 0, .72)
GLASS = mat('glass', '#0f080c', 0, .04, coat=1)
SCREEN = mat('screen', '#120810', 0, .12, coat=1)
LAMP = mat('lamp', '#fff0d0', 0, .2, emit=1.5)

cur = []
X90 = (pi / 2, 0, 0)
Y90 = (0, pi / 2, 0)
Z90 = (0, 0, pi / 2)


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
        w = o.modifiers.new('wn', 'WEIGHTED_NORMAL')
        w.keep_sharp = True
    else:
        e = o.modifiers.new('split', 'EDGE_SPLIT')
        e.split_angle = radians(40)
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


def arch(r0, r1, a0, a1, n=20):
    o = [(r1 * cos(radians(a0 + (a1 - a0) * k / n)), r1 * sin(radians(a0 + (a1 - a0) * k / n))) for k in range(n + 1)]
    i = [(r0 * cos(radians(a1 - (a1 - a0) * k / n)), r0 * sin(radians(a1 - (a1 - a0) * k / n))) for k in range(n + 1)]
    return o + i


# ------------------------------------------------------------------ truck
def wheel(x, y, side, r=.27, w=.2, face=True):
    add('tyre', cyl(r, r, w, 64), TYRE, (x, y, r), X90, bevel=.07, seg=6)
    for k in (-1, 0, 1):
        add('groove', cyl(r + .002, r + .002, .012, 64), DARK, (x, y + k * .05, r), X90)
    add('rim', cyl(r * .62, r * .62, w + .012, 48), GOLD, (x, y, r), X90, bevel=.02)
    if face:
        yo = y + side * (w / 2 + .006)
        add('dish', cyl(r * .5, r * .5, .02, 48), DARK, (x, yo, r), X90)
        add('hub', cyl(r * .3, r * .22, .1, 32), GOLD, (x, yo + side * .03, r), (pi / 2 * side, 0, 0), bevel=.012)
        for k in range(8):
            a = k * pi / 4
            add('lug', cyl(.014, .014, .03, 10), GOLD, (x + cos(a) * r * .4, yo + side * .012, r + sin(a) * r * .4), X90)


def truck():
    for y in (-.2, .2):
        add('rail', cube(3.5, .08, .12), DARK, (.1, y, .44), bevel=.012)
    for x in (-.9, -.1, .7, 1.5):
        add('cross', cube(.08, .4, .08), DARK, (x, 0, .44))
    # hood, grille, bumper
    hood = [(-1.2, .5), (-1.88, .5), (-1.9, .62), (-1.88, .93), (-1.8, 1.0), (-1.2, 1.09)]
    add('hood', prism(hood, .74), PLUM, bevel=.06, seg=5)
    add('hood ridge', cube(.6, .05, .012), PLUM, (-1.52, 0, 1.045), (0, radians(8.5), 0), bevel=.005)
    add('grille frame', prism(rr(.52, .42, .06), .05), GOLD, (-1.895, 0, .76), Z90, bevel=.014)
    add('grille back', prism(rr(.44, .34, .035), .054), DARK, (-1.897, 0, .76), Z90)
    for k in range(9):
        add('grille bar', cube(.022, .014, .33), GOLD, (-1.922, -.18 + k * .045, .76), bevel=.004)
    add('badge', prism(rr(.1, .05, .02), .02), GOLD, (-1.9, 0, .985), Z90, bevel=.006)
    add('bumper', prism(rr(1.1, .17, .06), .15), GOLD, (-1.94, 0, .42), Z90, bevel=.035, seg=4)
    add('plate', cube(.012, .3, .08), DARK, (-2.018, 0, .42), bevel=.004)
    for y in (-.4, .4):
        add('fog', cyl(.036, .036, .03, 24), LAMP, (-2.012, y, .42), Y90)
        add('fender', prism(arch(.305, .38, -8, 188), .26), PLUM, (-1.5, y * 1.0, .27), bevel=.025, seg=4)
        add('lamp house', cube(.2, .17, .16), PLUM, (-1.8, y * 1.13, .74), bevel=.04, seg=4)
        add('lamp bezel', prism(rr(.14, .12, .03), .02), GOLD, (-1.902, y * 1.13, .74), Z90, bevel=.006)
        add('lamp', prism(rr(.11, .09, .025), .024), LAMP, (-1.905, y * 1.13, .74), Z90)
    # cab
    cab = [(-1.2, .5), (-1.2, 1.09), (-1.02, 1.63), (-.96, 1.69), (-.3, 1.69), (-.3, .5)]
    add('cab', prism(cab, .98), PLUM, bevel=.05, seg=5)
    d = Vector((.18, .54)).normalized()
    nrm = Vector((-d.y, d.x))
    a, b = Vector((-1.2, 1.09)) + d * .06, Vector((-1.02, 1.63)) - d * .05
    ws = [a + nrm * .014, b + nrm * .014, b - nrm * .01, a - nrm * .01]
    add('windshield', prism([(v.x, v.y) for v in ws], .86), GLASS)
    mid = (a + b) / 2 + nrm * .018
    add('divider', cube(.018, .02, (b - a).length), PLUM, (mid.x, 0, mid.y), (0, math.atan2(d.x, d.y), 0))
    for y in (-.2, .22):
        add('wiper', tube([(a.x + nrm.x * .03, y, a.y + .02), (a.x + nrm.x * .03 + d.x * .3, y + .16, a.y + d.y * .3)], .006, n=8), DARK)
    add('visor', cube(.16, .92, .03), PLUM, (-1.07, 0, 1.675), (0, radians(-14), 0), bevel=.012)
    for k in range(5):
        add('marker', cube(.04, .05, .022), LAMP, (-.95, -.3 + k * .15, 1.7), bevel=.006)
    add('side glass', prism(rr(.46, .36, .05), 1.0), GLASS, (-.7, 0, 1.36))
    for x in (-.98, -.42):
        add('door seam', cube(.008, .986, .62), DARK, (x, 0, .86))
    add('door seam', cube(.56, .986, .008), DARK, (-.7, 0, .56))
    add('handles', cube(.1, 1.0, .026), GOLD, (-.5, 0, 1.1), bevel=.008)
    add('belt line', cube(.88, .99, .014), GOLD, (-.75, 0, 1.14), bevel=.004)
    for s in (-1, 1):
        add('mirror arm', tube([(-1.1, s * .49, 1.2), (-1.18, s * .63, 1.22), (-1.18, s * .63, 1.56), (-1.1, s * .49, 1.58)], .012, n=10), DARK)
        add('mirror', prism(rr(.11, .28, .035), .035), PLUM, (-1.18, s * .64, 1.39), Z90, bevel=.012)
        add('mirror glass', prism(rr(.085, .24, .025), .006), GLASS, (-1.16, s * .64, 1.39), Z90)
        add('tank', cyl(.155, .155, .58, 48), GOLD, (-.66, s * .4, .4), Y90, bevel=.03, seg=4)
        for x in (-.82, -.5):
            add('strap', cyl(.159, .159, .03, 48), DARK, (x, s * .4, .4), Y90)
        add('step', cube(.42, .14, .022), DARK, (-.66, s * .46, .565), bevel=.006)
        add('step', cube(.3, .12, .02), DARK, (-.74, s * .5, .3), bevel=.006)
        add('stack', cyl(.045, .045, 1.3, 32), GOLD, (-.24, s * .4, 1.2), bevel=.01)
        add('stack shield', cyl(.062, .062, .5, 32), DARK, (-.24, s * .4, 1.2), bevel=.012)
        add('toolbox', cube(.46, .2, .2), DARK, (.42, s * .4, .44), bevel=.03)
        add('toolbox latch', cube(.06, .01, .03), GOLD, (.42, s * .502, .48))
        wheel(-1.5, s * .42, s)
        for x in (1.02, 1.6):
            wheel(x, s * .44, s)
            wheel(x, s * .23, s, face=False)
        add('flap', cube(.014, .42, .32), TYRE, (1.92, s * .33, .3))
        add('tail', cube(.02, .12, .05), LAMP, (1.975, s * .42, .6), bevel=.006)
    # box body
    add('box', prism(rr(2.1, 1.26, .03), 1.06), GOLDS, (.9, 0, 1.26), bevel=.02)
    add('box sill', cube(2.13, 1.085, .06), GOLD, (.9, 0, .64), bevel=.012)
    add('box cap', cube(2.13, 1.085, .04), GOLD, (.9, 0, 1.88), bevel=.012)
    for x in (-.15, 1.95):
        for y in (-.53, .53):
            add('post', cube(.05, .05, 1.26), GOLD, (x, y, 1.26), bevel=.012)
    for k in range(7):
        add('rib', cube(.018, 1.074, 1.16), GOLDS, (.12 + k * .26, 0, 1.26), bevel=.006)
    add('front wall unit', cube(.1, .6, .4), DARK, (-.2, 0, 1.5), bevel=.03)
    add('door seam', cube(.012, .012, 1.16), DARK, (1.955, 0, 1.26))
    for y in (-.36, -.12, .12, .36):
        add('lock rod', cyl(.012, .012, 1.16, 12), DARK, (1.965, y, 1.26))
        add('rod handle', cube(.02, .09, .02), GOLD, (1.972, y + .03, 1.02))
        for z in (.72, 1.8):
            add('keeper', cube(.03, .05, .04), GOLD, (1.962, y, z), bevel=.006)
    for y in (-.52, .52):
        for z in (.85, 1.26, 1.67):
            add('hinge', cube(.03, .04, .09), GOLD, (1.958, y, z), bevel=.006)
    add('guard', cube(.045, .92, .045), DARK, (1.93, 0, .34), bevel=.01)
    for y in (-.3, .3):
        add('guard drop', cube(.045, .045, .28), DARK, (1.93, y, .47))


# ------------------------------------------------------------------ pallet
def carton(c, s, rz, rnd, label=None):
    R = Matrix.Rotation(rz, 3, 'Z')
    P = lambda off: tuple(Vector(c) + R @ Vector(off))
    sx, sy, sz = s
    add('carton', cube(sx, sy, sz), CARD, c, (0, 0, rz), bevel=.012, seg=3)
    add('flap seam', cube(sx - .02, .006, .004), TAPE, P((0, 0, sz / 2)), (0, 0, rz))
    add('tape', cube(sx + .003, .055, .003), TAPE, P((0, 0, sz / 2 + .001)), (0, 0, rz))
    for e in (-1, 1):
        add('tape end', cube(.003, .055, .09), TAPE, P((e * (sx / 2 + .001), 0, sz / 2 - .045)), (0, 0, rz))
        add('hand hole', prism(rr(.1, .03, .014), .004), DARK, P((e * (sx / 2 + .001), 0, .06)), (0, 0, rz + pi / 2))
    if label:
        f = label
        lx = rnd.uniform(-.1, .1)
        add('label', cube(.16, .004, .1), CREAM, P((lx, f * (sy / 2 + .001), -.02)), (0, 0, rz))
        for k in range(3):
            add('label ink', cube(.11 - k * .02, .005, .012), INK, P((lx - .015 * k * f, f * (sy / 2 + .0015), .01 - k * .025)), (0, 0, rz))


def pallet():
    rnd = random.Random(11)
    j = lambda a: rnd.uniform(-a, a)
    for y in (-.57, 0, .57):
        add('skid', cube(1.6 + j(.01), .15, .03), WOOD, (j(.004), y, .015), (0, 0, radians(j(.4))), bevel=.006)
        for x in (-.72, 0, .72):
            add('block', cube(.16, .15, .1), WOOD, (x + j(.004), y + j(.004), .08), (0, 0, radians(j(1.2))), bevel=.008)
    for x in (-.72, 0, .72):
        add('stringer', cube(.16, 1.3 + j(.01), .028), WOOD, (x, j(.004), .144), (0, 0, radians(j(.3))), bevel=.006)
    for k in range(7):
        add('deck', cube(1.6 + j(.012), .15, .028), WOOD, (j(.005), -.573 + k * .191, .172), (0, 0, radians(j(.5))), bevel=.006)
    z0, h, g = .186, .36, .008
    for layer in range(3):
        z = z0 + layer * (h + .003) + h / 2
        if layer != 1:
            for ix in range(3):
                for iy in range(2):
                    if layer == 2 and ix == 2 and iy == 1:
                        continue
                    add_c = ((ix - 1) * .5 + j(.004), (iy - .5) * .6 + j(.004), z)
                    carton(add_c, (.5 - g, .6 - g, h), radians(j(.9)), rnd, label=(-1 if iy == 0 else 1) if (ix + layer) % 2 == 0 else None)
        else:
            for ix in range(2):
                for iy in range(3):
                    add_c = ((ix - .5) * .75 + j(.004), (iy - 1) * .4 + j(.004), z)
                    carton(add_c, (.75 - g, .4 - g, h), radians(j(.9)), rnd, label=(-1 if iy == 0 else (1 if iy == 2 else None)))
    top = z0 + 3 * (h + .003)
    # one strap over the full row, around the long way
    y = -.3
    add('strap', cube(1.512, .035, .004), DARK, (0, y, top + .004))
    for e in (-1, 1):
        add('strap', cube(.004, .035, top - .16), DARK, (e * .756, y, (top + .16) / 2 + .004))
    add('buckle', cube(.06, .045, .012), GOLD, (.2, y, top + .008), bevel=.004)
    # shipping label on the front
    add('ship label', cube(.26, .004, .32), CREAM, (-.5, -.603, .62))
    add('ship mark', prism(rr(.06, .06, .014), .005), GOLD, (-.58, -.605, .73))
    for k in range(4):
        add('ship ink', cube(.2 - (k % 2) * .05, .005, .014), INK, (-.5 - (k % 2) * .025, -.6045, .66 - k * .035))
    for k in range(9):
        add('barcode', cube(.006 + (k % 3) * .004, .005, .07), DARK, (-.59 + k * .022, -.6045, .51))


# ------------------------------------------------------------------ clipboard
def clipboard():
    add('board', prism(rr(1.5, 2.05, .13), .07), PLUM, bevel=.022, seg=4)
    add('paper3', prism(rr(1.26, 1.7, .015), .008), CREAM, (-.014, -.038, -.118), (0, radians(1.4), 0))
    add('paper2', prism(rr(1.26, 1.7, .015), .008), CREAM, (.012, -.046, -.112), (0, radians(-1.0), 0))
    add('paper', prism(rr(1.26, 1.7, .015), .008), CREAM, (0, -.054, -.1))
    y = -.0585
    add('title', cube(.62, .004, .07), DARK, (-.2, y, .56))
    add('title mark', prism(rr(.1, .1, .025), .005), GOLD, (.46, y - .001, .56))
    for k, w in enumerate((.78, .86, .7, .82, .64, .8)):
        z = .36 - k * .15
        add('box', prism(rr(.07, .07, .012), .004), INK, (-.5, y, z))
        if k < 4:
            add('tick', tube([(-.525, y - .003, z), (-.505, y - .003, z - .022), (-.47, y - .003, z + .03)], .008, n=8), DARK)
        add('line', cube(w, .004, .026), INK, (-.4 + w / 2, y, z + .012))
        add('line', cube(w * .6, .004, .016), INK, (-.4 + w * .3, y, z - .028))
    sig = [(.08 + k * .022, y - .002, -.74 + .035 * sin(k * 1.9) * (1 - k / 22)) for k in range(20)]
    add('signature', tube(sig, .006, n=8), DARK)
    add('sign line', cube(.5, .004, .008), INK, (.3, y, -.8))
    add('clip base', prism(rr(.66, .26, .06), .06), GOLD, (0, -.08, .9), bevel=.02)
    add('clip jaw', prism(rr(.5, .1, .04), .09), GOLD, (0, -.1, .8), bevel=.015)
    add('clip roll', cyl(.055, .055, .52, 24), GOLD, (0, -.12, 1.0), Y90, bevel=.015)
    add('clip lever', prism(rr(.3, .2, .06), .028), GOLD, (0, -.15, 1.08), (radians(-28), 0, 0), bevel=.01)
    for x in (-.24, .24):
        add('rivet', cyl(.025, .025, .02, 16), GOLDS, (x, -.115, .93), X90, bevel=.006)
    # pen held under the clip side
    add('pen', cyl(.036, .036, 1.0, 24), GOLD, (.6, -.09, .2), bevel=.008)
    add('pen grip', cyl(.038, .038, .22, 24), DARK, (.6, -.09, -.2))
    add('pen tip', cyl(.004, .036, .1, 24), GOLD, (.6, -.09, -.36))
    add('pen cap', cyl(.038, .034, .06, 24), DARK, (.6, -.09, .72), bevel=.008)
    add('pen clip', cube(.012, .012, .3), GOLD, (.6, -.132, .52), bevel=.004)


# ------------------------------------------------------------------ phone
def phone():
    add('body', prism(rr(1.0, 2.05, .19, 12), .12), PLUM, bevel=.05, seg=5)
    add('frame', prism(rr(1.004, 2.054, .192, 12), .04), GOLD, bevel=.012)
    add('screen', prism(rr(.92, 1.97, .15, 12), .01), SCREEN, (0, -.061, 0))
    ys = -.068
    add('island', prism(rr(.26, .07, .035), .004), DARK, (0, ys, .88))
    add('avatar', cyl(.06, .06, .006, 32), GOLD, (-.32, ys, .7), X90)
    add('name', cube(.26, .004, .03), CREAM, (-.1, ys, .715))
    add('status', cube(.16, .004, .018), INK, (-.15, ys, .675))
    add('head rule', cube(.84, .003, .004), INK, (0, ys, .6))
    # messages: gold from Chain (left), cream from the driver (right)
    for (x, z, w, h, m, side, n) in ((-.13, .4, .56, .26, GOLD, -1, 2), (.14, .08, .5, .2, CREAM, 1, 1), (-.1, -.22, .62, .26, GOLD, -1, 2), (.2, -.5, .36, .16, CREAM, 1, 1)):
        add('bubble', prism(rr(w, h, .07), .05), m, (x, -.085, z), bevel=.018)
        add('tail', prism([(0, 0), (side * -.1, 0), (side * .04, -.07)], .05), m, (x + side * (w / 2 - .02), -.085, z - h / 2 + .015), bevel=.008)
        for k in range(n):
            lw = w - .14 - k * .12
            add('text', cube(lw, .004, .024), DARK if m is GOLD else INK, (x - (w - .14 - lw) / 2, -.112, z + (.035 if n == 2 else 0) - k * .07))
    add('input', prism(rr(.66, .13, .065), .008), PLUM, (-.1, ys, -.82))
    add('send', cyl(.065, .065, .01, 32), GOLD, (.34, ys - .002, -.82), X90)
    add('send arrow', prism([(-.03, -.02), (0, .035), (.03, -.02), (0, -.005)], .004), DARK, (.34, ys - .008, -.82))
    for z, h in ((.42, .28), (.08, .16)):
        add('button', cube(.02, .05, h), GOLD, (.508, 0, z), bevel=.008)
    add('button', cube(.02, .05, .2), GOLD, (-.508, 0, .3), bevel=.008)
    # back: camera island
    add('cam island', prism(rr(.44, .44, .12), .03), PLUM, (-.2, .07, .68), bevel=.014)
    for x, z in ((-.3, .78), (-.1, .78), (-.3, .58)):
        add('lens ring', cyl(.075, .075, .03, 32), GOLD, (x, .085, z), X90, bevel=.008)
        add('lens', cyl(.055, .055, .034, 32), GLASS, (x, .086, z), X90)
    add('flash', cyl(.03, .03, .012, 20), LAMP, (-.1, .09, .58), X90)
    add('back mark', prism(rr(.16, .16, .04), .006), GOLD, (0, .062, -.1))


# ------------------------------------------------------------------ padlock
def padlock():
    add('body', prism(rr(1.5, 1.15, .24, 12), .62), PLUM, (0, 0, -.38), bevel=.11, seg=6)
    pts = [(-.42, 0, -.1), (-.42, 0, .5)]
    pts += [(.42 * cos(radians(a)), 0, .5 + .42 * sin(radians(a))) for a in range(172, 0, -6)]
    pts += [(.42, 0, .5), (.42, 0, -.1)]
    add('shackle', tube(pts, .115, n=32), GOLD)
    for x in (-.42, .42):
        add('collar', cyl(.155, .155, .07, 40), GOLD, (x, 0, .2), bevel=.02)
        add('collar gap', cyl(.165, .165, .012, 40), DARK, (x, 0, .195))
    add('plate', cyl(.27, .27, .07, 64), GOLD, (0, -.31, -.38), X90, bevel=.022)
    add('plate ring', tube([(.2 * cos(a * pi / 24), -.348, -.38 + .2 * sin(a * pi / 24)) for a in range(48)], .008, closed=True, n=8), GOLDS)
    add('hole', cyl(.075, .075, .02, 32), DARK, (0, -.345, -.33), X90)
    add('slot', prism([(-.03, 0), (.03, 0), (.058, -.17), (-.058, -.17)], .02), DARK, (0, -.345, -.33))
    for x in (-.6, .6):
        for z in (-.8, .04):
            add('rivet', cyl(.035, .035, .03, 20), GOLD, (x, -.305, z), X90, bevel=.01)
    add('base plate', prism(rr(1.1, .3, .1), .02), GOLD, (0, 0, -.955), X90, bevel=.006)


# ------------------------------------------------------------------ stopwatch
def stopwatch():
    add('body', cyl(.9, .9, .44, 128), PLUM, rot=X90, bevel=.11, seg=6)
    add('bezel', tube([(.79 * cos(a * pi / 64), -.22, .79 * sin(a * pi / 64)) for a in range(128)], .07, closed=True, n=20), GOLD)
    add('face', cyl(.74, .74, .02, 128), CREAM, (0, -.225, 0), X90)
    yf = -.238
    for k in range(60):
        a = k * pi / 30
        big = k % 5 == 0
        add('tick', cube(.03 if big else .01, .006, .12 if big else .05), DARK, (sin(a) * (.63 if big else .665), yf, cos(a) * (.63 if big else .665)), (0, a, 0))
    add('sub ring', tube([(.17 * cos(a * pi / 24), yf, -.3 + .17 * sin(a * pi / 24)) for a in range(48)], .008, closed=True, n=8), DARK)
    for k in range(12):
        a = k * pi / 6
        add('sub tick', cube(.008, .006, .03), DARK, (sin(a) * .135, yf, -.3 + cos(a) * .135), (0, a, 0))
    add('sub hand', prism([(-.012, -.03), (.012, -.03), (.004, .13), (-.004, .13)], .008), GOLD, (0, yf - .008, -.3), (0, radians(-70), 0))
    add('brand', cube(.2, .006, .03), INK, (0, yf, .3))
    add('hand', prism([(-.03, -.16), (.03, -.16), (.008, .58), (-.008, .58)], .016), DARK, (0, yf - .02, 0), (0, radians(52), 0), bevel=.004)
    add('hub', cyl(.07, .07, .05, 32), GOLD, (0, yf - .03, 0), X90, bevel=.015)
    add('stem', cyl(.1, .1, .22, 32), GOLD, (0, 0, .98))
    add('crown', cyl(.2, .2, .17, 48), GOLD, (0, 0, 1.15), bevel=.03)
    for k in range(28):
        a = k * 2 * pi / 28
        add('knurl', cube(.022, .022, .13), GOLDS, (cos(a) * .2, sin(a) * .2, 1.15), (0, 0, a))
    add('bail', tube([(.2 * cos(a * pi / 24), 0, 1.38 + .2 * sin(a * pi / 24)) for a in range(48)], .028, closed=True, n=14), GOLD)
    for s in (-1, 1):
        a = radians(38) * s
        add('pusher stem', cyl(.045, .045, .12, 20), GOLD, (sin(a) * .93, 0, cos(a) * .93), (0, a, 0))
        add('pusher', cyl(.08, .08, .1, 28), GOLD, (sin(a) * 1.02, 0, cos(a) * 1.02), (0, a, 0), bevel=.02)
    add('back', cyl(.7, .7, .02, 96), GOLDS, (0, .225, 0), X90, bevel=.006)


# ------------------------------------------------------------------ cone
def cone():
    add('base', prism(rr(1.5, 1.5, .24), .1), PLUM, (0, 0, .08), X90, bevel=.035, seg=4)
    for x in (-.6, .6):
        for y in (-.6, .6):
            add('foot', cyl(.09, .09, .04, 24), DARK, (x, y, .02), bevel=.01)
    for k in range(8):
        a = k * pi / 4 + pi / 8
        add('base rib', cube(.2, .03, .02), DARK, (cos(a) * .62, sin(a) * .62, .135), (0, 0, a), bevel=.006)
    H, r1, r2, zb = 1.6, .56, .14, .13
    rad = lambda h: r1 - (r1 - r2) * h / H
    add('flange', cyl(.66, .58, .05, 96), GOLD, (0, 0, zb + .025), bevel=.012)
    add('cone', cyl(r1, r2, H, 128), GOLD, (0, 0, zb + H / 2), bevel=.05, seg=6)
    for h0, h1, m, e in ((.5, .95, PLUM, .012), (.44, .5, CREAM, .014), (.95, 1.01, CREAM, .014), (1.2, 1.36, PLUM, .012)):
        add('band', cyl(rad(h0) + e, rad(h1) + e, h1 - h0, 128), m, (0, 0, zb + (h0 + h1) / 2))
    add('top hole', cyl(.085, .085, .02, 32), DARK, (0, 0, zb + H + .002))


# ------------------------------------------------------------------ pallet jack
def jack():
    fork = [(-1.3, .05), (-1.16, .115), (.4, .115), (.4, .045), (-1.26, .045)]
    for y in (-.27, .27):
        add('fork', prism(fork, .2), PLUM, (0, y, 0), bevel=.014, seg=4)
        add('fork rib', cube(1.3, .05, .01), PLUM, (-.4, y, .118), bevel=.004)
        for x in (-1.0, -.88):
            add('roller', cyl(.045, .045, .12, 24), TYRE, (x, y, .045), X90, bevel=.012)
            add('roller pin', cyl(.015, .015, .21, 12), GOLD, (x, y, .045), X90)
    add('bridge', cube(.2, .74, .14), PLUM, (.34, 0, .16), bevel=.03)
    add('tower', prism([(.3, .1), (.3, .58), (.4, .66), (.56, .66), (.56, .1)], .5), PLUM, bevel=.035, seg=4)
    add('tower badge', prism(rr(.16, .16, .04), .01), GOLD, (.295, 0, .4), Z90)
    add('reservoir', cube(.26, .28, .16), DARK, (.68, 0, .26), bevel=.03)
    add('pump', cyl(.095, .095, .36, 40), GOLD, (.68, 0, .5), bevel=.02)
    add('piston', cyl(.05, .05, .3, 24), GOLDS, (.68, 0, .78))
    add('pivot', cyl(.07, .07, .2, 24), DARK, (.68, 0, .93), X90, bevel=.015)
    for y in (-.075, .075):
        add('steer', cyl(.115, .115, .08, 40), TYRE, (.7, y, .115), X90, bevel=.03)
        add('steer hub', cyl(.05, .05, .09, 20), GOLD, (.7, y, .115), X90)
    add('axle fork', cube(.06, .26, .14), DARK, (.7, 0, .2), bevel=.015)
    tp = [(.68, 0, .93), (.7, 0, 1.05), (.8, 0, 1.5), (.9, 0, 1.95)]
    add('tiller', tube(tp, .036, n=20), GOLD)
    d = (Vector(tp[-1]) - Vector(tp[-2])).normalized()
    c = Vector(tp[-1]) + d * .15
    loop = [tuple(c + Vector((0, 1, 0)) * x + d * z) for x, z in rr(.5, .3, .1, 6)]
    add('loop', tube(loop, .036, closed=True, n=20), GOLD)
    for s in (-1, 1):
        g = [tuple(c + Vector((0, 1, 0)) * (s * .25) + d * z) for z in (-.07, .07)]
        add('grip', tube(g, .048, n=20), DARK)
    lv = [tuple(c + d * -.12), tuple(c + d * -.02 + Vector((-.05, 0, 0)))]
    add('lever', tube(lv, .016, n=10), DARK)
    add('lever knob', cyl(.03, .03, .03, 16), GOLD, lv[1], Y90)


# ------------------------------------------------------------------ the mark, from the logo's own paths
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
                pts.append(m(u ** 3 * p[0] + 3 * u * u * t * c[0] + 3 * u * t * t * c[2] + t ** 3 * c[4], u ** 3 * p[1] + 3 * u * u * t * c[1] + 3 * u * t * t * c[3] + t ** 3 * c[5]))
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
    add('tile', prism(rr(1.7, 1.7, .4, 14), .3), GOLD, bevel=.07, seg=6)
    add('card1', prism(path(P1, S), .1), DARK, (0, -.15, 0), bevel=.012)
    add('card2', prism(path(P2, S), .1), DARK, (0, -.15, 0), bevel=.012)


# name, word, builder, rest yaw, size
ITEMS = [('truck', 'capacity.', truck, 42, 1.5), ('pallet', 'the count.', pallet, 38, 1.12), ('clipboard', 'the paperwork.', clipboard, -24, 1.0),
         ('phone', 'the driver.', phone, -26, 1.0), ('padlock', 'the seal.', padlock, -24, .98), ('stopwatch', 'detention.', stopwatch, -22, 1.0),
         ('cone', 'the yard.', cone, -30, 1.0), ('jack', 'the dock.', jack, 48, 1.12), ('mark', 'freight.', mark, 0, .86)]
roots = {}
for name, word, fn, yaw, size in ITEMS:
    fn()
    lo, hi = Vector((1e9,) * 3), Vector((-1e9,) * 3)
    for o in cur:
        M = Matrix.Translation(o.location) @ Euler(o.rotation_euler).to_matrix().to_4x4()
        for v in o.data.vertices:
            w = M @ v.co
            lo = Vector(map(min, lo, w))
            hi = Vector(map(max, hi, w))
    size_now = hi - lo
    k = 2 * size / max(size_now.z, math.hypot(size_now.x, size_now.y))
    root = bpy.data.objects.new(name, None)
    SC.objects.link(root)
    for o in cur:
        o.location = Vector(o.location) - Vector(((lo.x + hi.x) / 2, (lo.y + hi.y) / 2, lo.z))
        o.parent = root
        try:
            o.cycles.use_motion_blur = True
            o.cycles.motion_steps = 5
        except Exception:
            pass
    root.scale = (k, k, k)
    root.rotation_euler = (0, 0, radians(yaw))
    root['k'] = k
    root['h'] = size_now.z * k
    roots[name] = root
    cur.clear()

# ------------------------------------------------------------------ timing (shared with the type overlay: timing.json)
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
pc = lambda t, a, b: min(1, max(0, (t - a) / (b - a)))
STEP, T0, D, SPIN, DRIFT = 2.0, 1.0, .55, 180, 11
N = len(ITEMS)
END = T0 + N * STEP + 2.0
FRAMES = round(END * FPS)


def pose(t):
    on, yaw = -1, 0
    for i in range(N):
        a = T0 + i * STEP
        kin = E3(pc(t, a - D, a + D))
        kout = E3(pc(t, a + STEP - D, a + STEP + D)) if i < N - 1 else 0
        if kin > .5 and kout <= .5:
            on = i
            drift = (t - a - STEP * .4) * DRIFT if i < N - 1 else 0
            yaw = ITEMS[i][3] + drift + (kin - 1) * SPIN + kout * SPIN
    return on, yaw


# ------------------------------------------------------------------ stage
scene = bpy.context.scene
scene.render.fps = FPS
scene.frame_start, scene.frame_end = 0, FRAMES
floor_m = mat('floor', '#2a1220', 0, .55)
fb = next(n for n in floor_m.node_tree.nodes if n.type == 'BSDF_PRINCIPLED')
if 'Specular IOR Level' in fb.inputs:
    fb.inputs['Specular IOR Level'].default_value = 0
bm = bmesh.new()
bmesh.ops.create_grid(bm, x_segments=1, y_segments=1, size=60)
me = bpy.data.meshes.new('floor')
bm.to_mesh(me)
me.materials.append(floor_m)
floor = bpy.data.objects.new('floor', me)
SC.objects.link(floor)
world = bpy.data.worlds.new('w')
scene.world = world
try:
    world.use_nodes = True
except Exception:
    pass
bg = next(n for n in world.node_tree.nodes if n.type == 'BACKGROUND')
bg.inputs[0].default_value = (*rgb('#1a0b13'), 1)
bg.inputs[1].default_value = .6


def light(name, kind, loc, power, color, size=3, spot=None):
    L = bpy.data.lights.new(name, kind)
    L.energy = power
    L.color = color
    if kind == 'AREA':
        L.shape = 'DISK'
        L.size = size
    if kind == 'SPOT':
        L.spot_size = radians(spot)
        L.spot_blend = 1
        L.shadow_soft_size = size
    o = bpy.data.objects.new(name, L)
    SC.objects.link(o)
    o.location = loc
    o.rotation_euler = (Vector((0, 0, 1.0)) - Vector(loc)).to_track_quat('-Z', 'Y').to_euler()
    return o


light('key', 'AREA', (-5, -6, 6.5), 3000, (1, .93, .84), 5)
light('rim', 'AREA', (5.5, 5, 3.6), 5200, (1, .72, .4), 3)
light('rim2', 'AREA', (-6, 4.5, 2.6), 2200, (.9, .6, .75), 3)
light('fill', 'AREA', (4.5, -7, 3.5), 500, (.95, .8, .9), 6)
light('front', 'AREA', (1.5, -10, 5.5), 2600, (1, .95, .9), 9)
light('pool', 'SPOT', (0, -1, 11), 2600, (1, .8, .85), .6, spot=40)

cam_d = bpy.data.cameras.new('cam')
cam_d.lens = 85
cam_d.sensor_width = 36
cam = bpy.data.objects.new('cam', cam_d)
SC.objects.link(cam)
scene.camera = cam
target = Vector((0, 0, .72))


def place_cam(dist, height=2.3):
    cam.location = (0, -math.sqrt(dist * dist - (height - target.z) ** 2), height)
    cam.rotation_euler = (target - cam.location).to_track_quat('-Z', 'Y').to_euler()


place_cam(15.5)
cam_d.dof.use_dof = True
cam_d.dof.focus_distance = 15.4
cam_d.dof.aperture_fstop = 2.0

r = scene.render
r.engine = 'CYCLES'
scene.cycles.samples = 56
scene.cycles.use_denoising = True
try:
    prefs = bpy.context.preferences.addons['cycles'].preferences
    prefs.compute_device_type = 'METAL'
    prefs.get_devices()
    for d in prefs.devices:
        d.use = d.type != 'CPU'
    scene.cycles.device = 'GPU'
except Exception as ex:
    print('GPU setup failed', ex)
r.use_motion_blur = True
r.motion_blur_shutter = .5
r.motion_blur_position = 'START'
scene.view_settings.view_transform = 'AgX'
try:
    scene.view_settings.look = 'AgX - Punchy'
except Exception:
    pass
r.image_settings.file_format = 'PNG'
r.resolution_x, r.resolution_y = 1920, 1080

# ------------------------------------------------------------------ animation, baked every frame
def fcurves(obj):
    a = obj.animation_data.action
    try:
        return list(a.fcurves)
    except Exception:
        out = []
        for layer in a.layers:
            for strip in layer.strips:
                for cb in strip.channelbags:
                    out += list(cb.fcurves)
        return out


def animate():
    names = [i[0] for i in ITEMS]
    for f in range(-2, FRAMES + 3):
        on, yaw = pose(f / FPS)
        for i, n in enumerate(names):
            ro = roots[n]
            k = ro['k'] if i == on else 0
            ro.scale = (k, k, k)
            ro.keyframe_insert('scale', frame=f)
            # every object keeps turning on its own curve, shown or not, so the blur is right on both sides of the cut
            t, a0 = f / FPS, T0 + i * STEP
            kin = E3(pc(t, a0 - D, a0 + D))
            kout = E3(pc(t, a0 + STEP - D, a0 + STEP + D)) if i < N - 1 else 0
            drift = (t - a0 - STEP * .4) * DRIFT if i < N - 1 else min(0, (t - a0 - 1.2) * DRIFT)
            ro.rotation_euler = (0, 0, radians(ITEMS[i][3] + drift + (kin - 1) * SPIN + kout * SPIN))
            ro.keyframe_insert('rotation_euler', index=2, frame=f)
        # slow push in over the whole film
        place_cam(15.8 - 2.4 * (f / FRAMES))
        cam.keyframe_insert('location', frame=f)
        cam_d.dof.focus_distance = (cam.location - target).length - .1
        cam_d.dof.keyframe_insert('focus_distance', frame=f)
    for n in names:
        for fc in fcurves(roots[n]):
            for kp in fc.keyframe_points:
                kp.interpolation = 'CONSTANT' if fc.data_path == 'scale' else 'LINEAR'
    for fc in fcurves(cam):
        for kp in fc.keyframe_points:
            kp.interpolation = 'LINEAR'


if MODE == 'still':
    animate()
    out = ARGS[1]
    r.resolution_percentage = 50
    scene.cycles.samples = 48
    for f in ARGS[2:]:
        scene.frame_set(int(f))
        r.filepath = os.path.join(out, 's%04d.png' % int(f))
        bpy.ops.render.render(write_still=True)
elif MODE == 'anim':
    animate()
    out, a, b = ARGS[1], int(ARGS[2]), int(ARGS[3])
    for f in range(a, b + 1):
        p = os.path.join(out, 'f%04d.png' % f)
        if os.path.exists(p):
            continue
        scene.frame_set(f)
        r.filepath = p
        bpy.ops.render.render(write_still=True)
elif MODE == 'cutout':
    out = ARGS[1]
    floor.hide_render = True
    r.film_transparent = True
    r.use_motion_blur = False
    cam_d.dof.use_dof = False
    r.resolution_x = r.resolution_y = 1000
    cam_d.lens = 85
    target.z = 1.0
    place_cam(8.6, 2.2)
    for n, ro in roots.items():
        for m_, o in roots.items():
            k = o['k'] if m_ == n else 0
            o.scale = (k, k, k)
        r.filepath = os.path.join(out, n + '.png')
        bpy.ops.render.render(write_still=True)
elif MODE == 'flat':
    # objects only, transparent, fixed camera: for the inline layout on a flat colour
    animate()
    out, a, b = ARGS[1], int(ARGS[2]), int(ARGS[3])
    cam.animation_data_clear()
    cam_d.animation_data_clear()
    floor.hide_render = True
    r.film_transparent = True
    cam_d.dof.use_dof = False
    r.resolution_x = r.resolution_y = 640
    cam_d.lens = 85
    target.z = 1.0
    place_cam(8.6, 2.2)
    for f in range(a, b + 1):
        p = os.path.join(out, 'f%04d.png' % f)
        if os.path.exists(p):
            continue
        scene.frame_set(f)
        r.filepath = p
        bpy.ops.render.render(write_still=True)
elif MODE == 'turn':
    # each object alone on a turntable, transparent: <out>/<name>/t%02d.png. Step 0 is the angle of the cutout still.
    out, steps = ARGS[1], int(ARGS[2])
    crop = {}
    if len(ARGS) > 3 and ARGS[3].endswith('.json'):     # optional: per object, the square of the frame to keep and the size to render at
        import json
        crop = json.load(open(ARGS.pop(3)))
    names = ARGS[3:] or [i[0] for i in ITEMS if i[0] != 'mark']
    yaw0 = {i[0]: i[3] for i in ITEMS}
    floor.hide_render = True
    r.film_transparent = True
    r.use_motion_blur = False
    cam_d.dof.use_dof = False
    r.resolution_x = r.resolution_y = 640
    cam_d.lens = 85
    target.z = 1.0
    place_cam(8.6, 2.2)
    for n in names:
        os.makedirs(os.path.join(out, n), exist_ok=True)
        for m_, o in roots.items():
            k = o['k'] if m_ == n else 0
            o.scale = (k, k, k)
        if n in crop:
            c = crop[n]
            r.resolution_x = r.resolution_y = c['res']
            r.use_border = r.use_crop_to_border = True
            r.border_min_x, r.border_max_x, r.border_min_y, r.border_max_y = c['x0'], c['x1'], 1 - c['y1'], 1 - c['y0']
        for s_ in range(steps):
            p = os.path.join(out, n, 't%02d.png' % s_)
            if os.path.exists(p):
                continue
            roots[n].rotation_euler = (0, 0, radians(yaw0[n] + 360 * s_ / steps))
            r.filepath = p
            bpy.ops.render.render(write_still=True)
elif MODE == 'blend':
    animate()
    bpy.ops.wm.save_as_mainfile(filepath=ARGS[1])
print('TIMING', FRAMES, STEP, T0, D, END)
print('DONE')
