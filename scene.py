"""Adegan uji 10 detik: jalan desa, pohon besar, rumput, karakter 2D. Blender (bpy 4.5) + Cycles CPU."""
import argparse, math, os, random
import bpy
from mathutils import Vector

ap = argparse.ArgumentParser()
ap.add_argument("--mode", default="stills", choices=["stills", "video"])
ap.add_argument("--res", type=int, default=720)
ap.add_argument("--samples", type=int, default=24)
ap.add_argument("--shard", type=int, default=0)
ap.add_argument("--shards", type=int, default=1)
ap.add_argument("--out", default="out")
a = ap.parse_args()

random.seed(7)
bpy.ops.wm.read_factory_settings(use_empty=True)
S = bpy.context.scene
FRAMES = 300

# ---------- alat bantu ----------
def lin(h):
    c = [int(h[i:i+2], 16) / 255 for i in (0, 2, 4)]
    return [x / 12.92 if x <= 0.04045 else ((x + 0.055) / 1.055) ** 2.4 for x in c] + [1]

def mat(name, c1, c2=None, scale=5.0, rough=0.8, bump=0.0, metal=0.0, emit=0.0):
    m = bpy.data.materials.new(name); m.use_nodes = True
    N, L = m.node_tree.nodes, m.node_tree.links
    p = N["Principled BSDF"]
    p.inputs["Base Color"].default_value = lin(c1)
    p.inputs["Roughness"].default_value = rough
    p.inputs["Metallic"].default_value = metal
    if emit:
        p.inputs["Emission Color"].default_value = lin(c1)
        p.inputs["Emission Strength"].default_value = emit
    if c2:
        tc = N.new("ShaderNodeNewGeometry")
        nz = N.new("ShaderNodeTexNoise"); nz.inputs["Scale"].default_value = scale
        nz.inputs["Detail"].default_value = 8
        rp = N.new("ShaderNodeValToRGB")
        e = rp.color_ramp.elements
        e[0].position, e[0].color = 0.38, lin(c1)
        e[1].position, e[1].color = 0.64, lin(c2)
        L.new(tc.outputs["Position"], nz.inputs["Vector"])
        L.new(nz.outputs["Fac"], rp.inputs["Fac"])
        L.new(rp.outputs["Color"], p.inputs["Base Color"])
        if bump:
            b = N.new("ShaderNodeBump")
            b.inputs["Strength"].default_value = bump
            b.inputs["Distance"].default_value = 0.05
            L.new(nz.outputs["Fac"], b.inputs["Height"])
            L.new(b.outputs["Normal"], p.inputs["Normal"])
    return m

def flat(h):
    """Warna datar untuk karakter 2D (tidak terpengaruh cahaya)."""
    key = "flat_" + h
    if key in bpy.data.materials:
        return bpy.data.materials[key]
    m = bpy.data.materials.new(key); m.use_nodes = True
    N, L = m.node_tree.nodes, m.node_tree.links
    N.remove(N["Principled BSDF"])
    e = N.new("ShaderNodeEmission"); e.inputs["Color"].default_value = lin(h)
    L.new(e.outputs[0], N["Material Output"].inputs["Surface"])
    return m

def mesh(name, verts, faces, m=None):
    d = bpy.data.meshes.new(name); d.from_pydata(verts, [], faces); d.update()
    if m: d.materials.append(m)
    return d

def obj(name, data, loc=(0, 0, 0), parent=None):
    o = bpy.data.objects.new(name, data); S.collection.objects.link(o)
    o.location = loc
    if parent: o.parent = parent
    return o

def box(x, y, z, sx, sy, sz, m, bevel=0.0):
    v = [(i*sx/2, j*sy/2, k*sz/2) for i in (-1, 1) for j in (-1, 1) for k in (-1, 1)]
    f = [(0,1,3,2), (4,6,7,5), (0,4,5,1), (2,3,7,6), (0,2,6,4), (1,5,7,3)]
    o = obj("box", mesh("box", v, f, m), (x, y, z))
    if bevel:
        md = o.modifiers.new("b", "BEVEL"); md.width = bevel; md.segments = 3
    return o

# ---------- tanah dan jalan ----------
def plane(x0, x1, y0, y1, z, m):
    obj("plane", mesh("plane", [(x0,y0,z), (x1,y0,z), (x1,y1,z), (x0,y1,z)], [(0,1,2,3)], m))

plane(-150, 150, -30, 250, -0.03, mat("ladang", "7d8f2a", "c9a94a", 0.25, 0.95, 0.6))
plane(-4.5, -0.25, -30, 250, -0.01, mat("kerikil", "6f6254", "b7a58a", 28, 0.95, 1.0))
plane(-4.1, -0.7, -30, 250, 0.0, mat("aspal", "33363c", "4b4e55", 45, 0.75, 0.7))
putih, kuning = mat("cat_putih", "e8e6dc", rough=0.6), mat("cat_kuning", "f2b714", rough=0.6)
for x, m in [(-3.95, putih), (-0.88, putih), (-2.46, kuning), (-2.32, kuning)]:
    plane(x - 0.035, x + 0.035, -30, 250, 0.004, m)

# ---------- rumput (instansi, hemat memori) ----------
def clump(m):
    v, f = [], []
    for _ in range(38):
        cx, cy = random.gauss(0, .09), random.gauss(0, .09)
        ang, h = random.uniform(0, 6.28), random.uniform(.16, .42)
        dx, dy = math.cos(ang) * .012, math.sin(ang) * .012
        lx, ly = random.uniform(-.13, .13), random.uniform(-.13, .13)
        n = len(v)
        v += [(cx-dx, cy-dy, 0), (cx+dx, cy+dy, 0),
              (cx+lx*.4+dx*.7, cy+ly*.4+dy*.7, h*.65), (cx+lx*.4-dx*.7, cy+ly*.4-dy*.7, h*.65),
              (cx+lx, cy+ly, h)]
        f += [(n, n+1, n+2, n+3), (n+3, n+2, n+4)]
    return mesh("rumput", v, f, m)

rumput = [clump(mat(f"r{i}", c, rough=.65)) for i, c in enumerate(["4f8c1f", "6cab27", "8fbf35", "b4b83f"])]
def sebar(n, x0, x1, y0, y1, s=1.0):
    for _ in range(n):
        o = obj("g", random.choice(rumput), (random.uniform(x0, x1), random.triangular(y0, y1, y0), 0))
        o.rotation_euler.z = random.uniform(0, 6.28)
        o.scale = [s * random.uniform(.7, 1.3)] * 3
sebar(5200, -0.2, 7, -7, 28)
sebar(1800, -10, -4.55, -3, 35)
sebar(1500, 7, 25, 5, 70, 1.6)

# ---------- pohon ----------
kulit = mat("kulit", "4a3220", "8a6644", 9, .95, 1.0)
def dahan(p0, p1, r0, r1, sisi=14):
    d = (p1 - p0).normalized()
    u = d.orthogonal().normalized(); w = d.cross(u)
    v, f, seg = [], [], 8
    for k in range(seg + 1):
        t = k / seg
        c = p0.lerp(p1, t) + u * math.sin(t * 3.1) * r0 * .35
        r = r0 + (r1 - r0) * t
        for i in range(sisi):
            g = i / sisi * 6.283
            rr = r * random.uniform(.86, 1.14)
            v.append(c + (u * math.cos(g) + w * math.sin(g)) * rr)
    for k in range(seg):
        for i in range(sisi):
            b = k * sisi
            f.append((b+i, b+(i+1)%sisi, b+sisi+(i+1)%sisi, b+sisi+i))
    obj("dahan", mesh("dahan", v, f, kulit))

def gerombol(m):
    v, f = [], []
    for _ in range(420):
        while True:
            c = Vector((random.uniform(-1, 1), random.uniform(-1, 1), random.uniform(-1, 1)))
            if c.length <= 1: break
        c *= .55
        u = Vector((random.gauss(0,1), random.gauss(0,1), random.gauss(0,.5))).normalized()
        w = u.orthogonal().normalized()
        n = len(v)
        v += [c + u*.085, c + w*.045, c - u*.085, c - w*.045]
        f.append((n, n+1, n+2, n+3))
    return mesh("daun", v, f, m)

daun = [gerombol(mat(f"d{i}", c, rough=.55)) for i, c in enumerate(["2f6b1c", "4b8f22", "77ad2c"])]
def daunkan(pusat, jari, n, s=1.0):
    for _ in range(n):
        p = Vector(pusat) + Vector((random.gauss(0, jari[0]), random.gauss(0, jari[1]), random.gauss(0, jari[2])))
        o = obj("k", random.choice(daun), p)
        o.rotation_euler = [random.uniform(0, 6.28) for _ in range(3)]
        o.scale = [s * random.uniform(.6, 1.15)] * 3

pangkal = Vector((2.0, 3.6, 0)); cabang = Vector((1.75, 3.7, 2.7))
dahan(pangkal, cabang, .52, .34)
for ujung, r in [((-.4, 3.2, 4.6), .2), ((1.3, 4.2, 5.8), .24), ((3.9, 3.4, 5.0), .2), ((2.6, 5.0, 4.4), .16)]:
    dahan(cabang, Vector(ujung), r, .06)
    daunkan(ujung, (.55, .5, .38), 38)
daunkan((1.6, 4.1, 5.5), (1.2, .7, .55), 80)
for i in range(7):   # akar
    g = i / 7 * 6.283
    dahan(pangkal + Vector((0, 0, .45)), pangkal + Vector((math.cos(g)*.95, math.sin(g)*.95, -.05)), .2, .03, 8)
for _ in range(90):  # pepohonan jauh
    x = random.choice([-1, 1]) * random.uniform(6, 60); y = random.uniform(45, 110)
    daunkan((x, y, 1.0), (.8, .8, .4), 5, 2.4)

# ---------- properti ----------
kayu = mat("kayu", "5b4028", "9a7650", 14, .9, .8)
kawat = mat("kawat", "555555", rough=.4, metal=1)
for i in range(30):
    y = -4 + i * 2.2
    box(3.6, y, .5, .11, .11, 1.0, kayu, .015)
for z in (.45, .8):
    box(3.6, 28, z, .012, 64, .012, kawat)
box(.85, 1.5, .75, .09, .09, 1.5, kayu, .012)
box(.85, 1.46, 1.75, 1.05, .08, .72, mat("papan", "f4c21f", "ffd84d", 6, .5), .045)
def tulis(isi, loc, size):
    c = bpy.data.curves.new("t", "FONT"); c.body = isi; c.size = size
    c.align_x = c.align_y = "CENTER"; c.offset = size * .018
    c.materials.append(mat("tinta", "17120d", rough=.6))
    o = obj("t", c, loc); o.rotation_euler.x = math.pi / 2
tulis("AWAS\nPOHON!", (.85, 1.41, 1.75), .24)

# ---------- karakter 2D ----------
INK = "15110f"
root = obj("karakter", None)

def poli(pts, warna, lapis, parent):
    v = [(x, -lapis * .0025, z) for x, z in pts]
    return obj("p", mesh("p", v, [tuple(range(len(v)))], flat(warna)), parent=parent)

def oval(cx, cz, rx, rz, n=40):
    return [(cx + rx*math.cos(i/n*6.283), cz + rz*math.sin(i/n*6.283)) for i in range(n)]

def bulat(cx, cz, rx, rz, warna, lapis, parent=root, garis=.028):
    if garis: poli(oval(cx, cz, rx+garis, rz+garis), INK, lapis, parent)
    return poli(oval(cx, cz, rx, rz), warna, lapis + 1, parent)

def garis(p0, p1, tebal, warna, lapis, parent=root):
    d = Vector((p1[0]-p0[0], p1[1]-p0[1])).normalized(); n = Vector((-d.y, d.x)) * tebal / 2
    poli([(p0[0]+n.x, p0[1]+n.y), (p0[0]-n.x, p0[1]-n.y), (p1[0]-n.x, p1[1]-n.y), (p1[0]+n.x, p1[1]+n.y)], warna, lapis, parent)
    for p in (p0, p1):
        poli(oval(p[0], p[1], tebal/2, tebal/2, 16), warna, lapis, parent)

# kaki
for s in (-1, 1):
    garis((s*.09, .55), (s*.13, .05), .055, INK, 1)
    bulat(s*.17, .05, .09, .045, "2b2320", 2)
# badan
poli([(-.25,.48), (.25,.48), (.19,1.02), (-.19,1.02)], INK, 4, root)
poli([(-.22,.51), (.22,.51), (.165,.99), (-.165,.99)], "e4572e", 5, root)
for z in (.64, .76, .88):
    bulat(0, z, .018, .018, "ffe8a3", 6, garis=.006)
# tangan kiri diam
garis((-.17, .94), (-.36, .62), .055, INK, 7)
bulat(-.37, .6, .045, .045, "ffffff", 8)
# tangan kanan bisa menunjuk
lengan = obj("lengan", None, (.17, -.03, .94), root)
garis((0, 0), (.17, -.33), .055, INK, 9, lengan)
bulat(.19, -.36, .048, .048, "ffffff", 10, lengan)
# kepala
bulat(0, 1.38, .36, .34, "fbfaf6", 12)
# topi caping
poli([(-.53,1.6), (.53,1.6), (0,1.99)], INK, 20, root)
poli([(-.47,1.625), (.47,1.625), (0,1.945)], "d9a441", 21, root)
for x in (-.25, 0, .25):
    garis((0, 1.92), (x, 1.65), .012, "a87924", 22)
# wajah
mata = []
for s in (-1, 1):
    m = obj("mata", None, (s*.12, 0, 1.42), root); mata.append(m)
    bulat(0, 0, .036, .052, INK, 24, m, 0)
    bulat(.011, .018, .011, .013, "ffffff", 26, m, 0)
alis = []
for s in (-1, 1):
    b = obj("alis", None, (s*.12, 0, 1.52), root); alis.append(b)
    garis((-.06, 0), (.06, 0), .026, INK, 24, b)
mulut = obj("mulut", None, (0, 0, 1.26), root)
bulat(0, 0, .075, .045, "6d1f1f", 24, mulut, .014)

# ---------- langit, cahaya, kamera ----------
w = bpy.data.worlds.new("langit"); S.world = w; w.use_nodes = True
N, L = w.node_tree.nodes, w.node_tree.links
tc = N.new("ShaderNodeTexCoord")
sep = N.new("ShaderNodeSeparateXYZ"); L.new(tc.outputs["Generated"], sep.inputs[0])
g = N.new("ShaderNodeValToRGB"); e = g.color_ramp.elements
e[0].position, e[0].color = 0.0, lin("cfe8f7")
e[1].position, e[1].color = 0.55, lin("2f74d0")
L.new(sep.outputs["Z"], g.inputs["Fac"])
mp = N.new("ShaderNodeMapping"); mp.inputs["Scale"].default_value = (1, 1, 3)
L.new(tc.outputs["Generated"], mp.inputs["Vector"])
nz = N.new("ShaderNodeTexNoise"); nz.inputs["Scale"].default_value = 2.6; nz.inputs["Detail"].default_value = 10
nz.inputs["Roughness"].default_value = .62
L.new(mp.outputs["Vector"], nz.inputs["Vector"])
cr = N.new("ShaderNodeValToRGB"); e = cr.color_ramp.elements
e[0].position, e[1].position = 0.50, 0.68
L.new(nz.outputs["Fac"], cr.inputs["Fac"])
mx = N.new("ShaderNodeMix"); mx.data_type = "RGBA"
L.new(cr.outputs["Color"], mx.inputs[0])
L.new(g.outputs["Color"], mx.inputs[6])
mx.inputs[7].default_value = lin("fff8ee")
L.new(mx.outputs[2], N["Background"].inputs["Color"])
N["Background"].inputs["Strength"].default_value = 0.85

sun = bpy.data.lights.new("matahari", "SUN")
sun.energy = 4.2; sun.color = (1.0, .86, .66); sun.angle = math.radians(1.5)
so = obj("matahari", sun)
so.rotation_euler = Vector((.55, .45, -.7)).to_track_quat("-Z", "Y").to_euler()

cam = bpy.data.cameras.new("kamera"); cam.sensor_fit = "VERTICAL"; cam.sensor_height = 36
co = obj("kamera", cam); S.camera = co
cam.dof.use_dof = True

def ease(t):
    t = max(0, min(1, t)); return 1 - (1 - t) ** 3

def pose(f):
    # karakter masuk sambil melompat-lompat
    t = ease(f / 70)
    x = 1.7 - 1.55 * t
    hop = abs(math.sin(f * .28)) * .11 * (1 - t)
    root.location = (x, -.8, hop)
    root.scale = (1, 1, 1 + math.sin(f * .2) * .012)
    kaget = f >= 150
    lengan.rotation_euler.y = -2.0 * ease((f - 85) / 10)
    kedip = f % 73 < 4
    for m in mata:
        m.scale.z = .12 if kedip else (1.3 if kaget else 1)
    for s, b in zip((-1, 1), alis):
        b.location.z = 1.56 if kaget else 1.515
        b.rotation_euler.y = 0 if kaget else s * -.16
    bicara = 85 < f < 285
    mulut.scale.z = (.35 + abs(math.sin(f * .75))) if bicara else .25
    # tiga sudut kamera
    if f < 150:      # lebar, mendorong masuk
        k = ease(f / 110)
        pos = Vector((-.7, -9.6, 2.5)).lerp(Vector((-.15, -7.3, 1.75)), k)
        tgt, lens = Vector((.25, .5, 1.9)), 32
    elif f < 225:    # dekat, sudut rendah
        k = ease((f - 150) / 14)
        pos = Vector((-.55, -4.1, .75)).lerp(Vector((-.3, -3.3, .85)), k)
        tgt, lens = Vector((.15, -.8, 1.4)), 42
    else:            # tinggi, memperlihatkan jalan dan pohon
        k = ease((f - 225) / 60)
        pos = Vector((-3.0, -7.0, 3.6)).lerp(Vector((-2.3, -8.4, 4.4)), k)
        tgt, lens = Vector((.6, 1.5, 1.8)), 30
    co.location = pos; cam.lens = lens
    co.rotation_euler = (tgt - pos).to_track_quat("-Z", "Y").to_euler()
    cam.dof.focus_distance = (Vector((x, -.8, 1.3)) - pos).length
    cam.dof.aperture_fstop = 1.6 if 150 <= f < 225 else 2.8
    # kartu selalu menghadap kamera
    root.rotation_euler.z = math.atan2(pos.x - x, -(pos.y + .8))

# ---------- render ----------
S.render.engine = "CYCLES"
S.cycles.device = "CPU"
S.cycles.samples = a.samples
S.cycles.use_adaptive_sampling = True
S.cycles.adaptive_threshold = .03
S.cycles.use_denoising = True
S.cycles.denoiser = "OPENIMAGEDENOISE"
S.cycles.max_bounces = 4
S.render.use_persistent_data = True
S.render.resolution_x, S.render.resolution_y = a.res, a.res * 16 // 9
S.render.image_settings.file_format = "PNG"
S.view_settings.view_transform = "Standard"

frames = [40, 175, 265] if a.mode == "stills" else list(range(FRAMES))[a.shard::a.shards]
os.makedirs(a.out, exist_ok=True)
for f in frames:
    pose(f)
    S.render.filepath = os.path.abspath(f"{a.out}/f{f:04d}.png")
    bpy.ops.render.render(write_still=True)
    print("SELESAI frame", f, flush=True)
