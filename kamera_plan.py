"""Rencana gerak dan kamera "Ulang Tahun di Bawah Pohon Angker" (60 detik, 1800 frame, 30 fps).
Python murni (tanpa bpy), bisa dicek dengan cek_framing.py. Waktu disinkronkan dengan audio narasi:
"Satu... dua... tiga" mulai 35 d, "SELAMAT ULANG TAHUN" 40 d, "Pantesan..." 56 d.

Koordinat: jalan memanjang ke +y, kamera melihat ke +y. Pohon di (2.0, 3.6). Satuan meter.
Adegan: 0 jalan pulang | 1 bisikan | 2 pocong | 3 kuntilanak turun | 4 tuyul menghadang
        5 lampu padam | 6 pesta | 7 twist | 8 bayangan hilang + lilin | 9 punchline, jalan terus
"""
import math

FPS = 30
FRAMES = 1800
def fr(s): return int(round(s * FPS))

DETIK = [0.0, 5.2, 11.8, 18.0, 26.7, 32.0, 37.7, 43.0, 51.4, 56.2]
BATAS = [fr(x) for x in DETIK] + [FRAMES]

POHON = (2.0, 3.6)
PAPAN = (0.85, 1.5)
X_B = -1.3                 # jalur Bayu
Y_STOP, Y_MUNDUR = 0.9, 0.1
MEJA = (-1.3, 1.7)
POS_KUNTI = (-3.0, 1.0, .95)     # berdiri di tanah (pinggul .95 m)
POS_POCONG = (-0.2, 0.9)
POS_TUYUL = (-0.5, -0.1)
SKALA_POCONG = 1.2       # pocong tinggi: kepalanya menyembul di atas papan
VINE_ATAS = (-0.45, 3.12, 4.55)  # akar gantung tempat kuntilanak menggantung
KUNTI_XY = (-0.45, 3.0)

STILLS = [90, 270, 450, 640, 870, 1000, 1090, 1230, 1330, 1500, 1620, 1750]

# (siapa, mulai detik, selesai detik) dari jeda audio; "semua" = semua hantu
BICARA = [("pocong", 14.85, 16.02), ("bayu", 16.34, 17.79), ("kunti", 18.18, 22.17),
          ("bayu", 22.5, 24.5), ("kunti", 22.5, 26.47), ("tuyul", 28.0, 31.6),
          ("kunti", 35.32, 37.51), ("semua", 40.0, 42.6), ("bayu", 45.0, 46.5),
          ("kunti", 46.9, 51.07), ("bayu", 56.29, 59.85)]


def clamp(t): return max(0.0, min(1.0, t))
def ease(t): t = clamp(t); return 1 - (1 - t) ** 3
def smooth(t): t = clamp(t); return t * t * (3 - 2 * t)
def lerp(a, b, k):
    if isinstance(a, (tuple, list)):
        return tuple(x + (y - x) * k for x, y in zip(a, b))
    return a + (b - a) * k

def adegan(f):
    i = 0
    while i < 9 and f >= BATAS[i + 1]:
        i += 1
    return i

def bicara(f, siapa):
    t = f / float(FPS)
    for w, a, b in BICARA:
        if a <= t < b and (w == siapa or (w == "semua" and siapa != "bayu")):
            return True
    return False


# ---------- cahaya ----------
def lampu(f):
    """Lampu jalan: berkedip lalu padam 32 d, menyala lagi saat pesta."""
    a, b = fr(31.4), fr(32.05)
    if f < a or f >= BATAS[6]: return 1.0
    if f < b: return 1.0 if (f // 3) % 2 == 0 else .15
    return 0.0

def gelap(f):
    """1 = terang, 0 = gelap total."""
    if f < fr(32.05) or f >= BATAS[6]: return 1.0
    return 1 - smooth((f - fr(32.05)) / 4.0)

def pesta(f): return f >= BATAS[6]
def api(f): return 1.0 if f < 1625 else 0.0          # api lilin berkedip, lalu diam
def bayangan(f): return 1 - smooth((f - 1548) / 20.0)   # bayangan Bayu lenyap saat "Bayu menunduk"

def gemetar(f):
    t = f / float(FPS)
    if 22.5 <= t < 26.5: return .03
    if 18.0 <= t < 43.0: return .02
    if 43.0 <= t < 56.2: return .012
    if 7.6 <= t < 11.8: return .008
    return 0.0


# ---------- pemain ----------
def bayu(f):
    """(x, y, lompat, miring)"""
    x, hop = X_B, 0.0
    if f < 156:                                   # jalan pulang
        y = -9.5 + 6.0 * (f / 156.0)
        hop = abs(math.sin(f * .3)) * .09
    elif f < 246:                                 # berhenti dekat papan
        u = (f - 156) / 90.0
        y = -3.5 + (Y_STOP + 3.5) * smooth(u)
        hop = abs(math.sin(f * .3)) * .07 * (1 - u)
    elif f < 805:
        y = Y_STOP
    elif f < 850:                                 # mundur dari tuyul
        y = Y_STOP - (Y_STOP - Y_MUNDUR) * smooth((f - 805) / 45.0)
    elif f < 1720:
        y = Y_MUNDUR
    else:                                         # jalan terus, lewat kiri meja
        y = Y_MUNDUR + (f - 1720) * .09
        x = X_B - .8 * smooth((f - 1720) / 20.0)
        hop = abs(math.sin(f * .3)) * .08
    return x, y, hop, 0.0


def kunti(f):
    """Kuntilanak: menggantung terbalik (545-832) lalu berdiri di tanah (>=1050)."""
    if 545 <= f < 832:
        if f < 665: hips = lerp(4.1, 2.25, ease((f - 545) / 120.0))
        elif f < 790: hips = 2.25 + math.sin((f - 665) * .09) * .05
        else: hips = lerp(2.25, 4.3, smooth((f - 790) / 40.0))
        return dict(mode="gantung", pos=(KUNTI_XY[0], KUNTI_XY[1], hips), sway=math.sin(f * .1) * .1,
                    hp=-.35, lambai=.35, bicara=bicara(f, "kunti"), glow=False)
    if f >= 1050:
        x, y, z = POS_KUNTI
        dalam_gelap = fr(32.05) <= f < BATAS[6]
        hp, lam = -.35, .35
        if dalam_gelap: hp = -2.45
        elif 1200 <= f < 1285: hp, lam = -2.8 + .1 * math.sin(f * .7), 2.7 + .15 * math.sin(f * .7)
        elif f >= 1735: lam = 2.4 + .4 * math.sin((f - 1735) * .5)
        return dict(mode="tanah", pos=(x, y, z + math.sin(f * .12) * .03), sway=0.0, hp=hp, lambai=lam,
                    bicara=bicara(f, "kunti"), glow=dalam_gelap)
    return None


def pocong(f):
    if 354 <= f < 560:                            # mengintip di balik papan
        if f < 435: z = -2.4 * (1 - smooth((f - 360) / 75.0))
        elif f < 520: z = 0.0
        else: z = -2.4 * smooth((f - 520) / 20.0)
        return dict(pos=(PAPAN[0], PAPAN[1] + .45, z))
    if f >= 960:
        sorak = 1200 <= f < 1285 or f >= 1735
        z = abs(math.sin(f * .35)) * .35 if sorak else 0.0
        return dict(pos=(POS_POCONG[0], POS_POCONG[1], z))
    return None


def tuyul(f):
    if f < 801: return None
    if f < 840:                                   # lari menghadang
        u = smooth((f - 801) / 39.0)
        return dict(pos=(lerp(1.4, -1.3, u), lerp(2.4, 1.5, u), abs(math.sin(f * .8)) * .15 * (1 - u)))
    if f < 962:
        return dict(pos=(-1.3, 1.5, abs(math.sin(f * .25)) * .04))
    sorak = 1200 <= f < 1285 or f >= 1735
    z = abs(math.sin(f * .4)) * .3 if sorak else 0.0
    return dict(pos=(POS_TUYUL[0], POS_TUYUL[1], z))


# ---------- kamera ----------
def kamera(f):
    """(pos, target, lensa, f-stop, titik fokus)"""
    s = adegan(f)
    t = (f - BATAS[s]) / float(BATAS[s + 1] - BATAS[s])
    bx, by, _, _ = bayu(f)
    kepala = (bx, by, 1.4)
    if s == 0:
        return lerp((-6.5, -14.0, 3.4), (-5.5, -12.0, 3.0), smooth(t)), (0.3, 2.0, 2.2), 30, 4.0, kepala
    if s == 1:
        return lerp((-3.4, -5.5, 1.7), (-3.0, -4.3, 1.7), smooth(t)), (0.0, 1.5, 1.7), 30, 4.0, kepala
    if s == 2:
        return lerp((-2.8, -2.8, 1.5), (-2.4, -1.8, 1.6), smooth(t)), (0.5, 1.8, 1.9), 30, 3.0, (PAPAN[0], PAPAN[1], 1.7)
    if s == 3:
        pos = lerp((-5.1, -1.4, 1.4), (-4.5, -1.0, 1.4), smooth(t))
        return pos, (-0.9, 1.9, 1.6), 27, 2.4, (-.8, 2.0, 1.6)
    if s == 4:
        return (-3.4, -1.8, .6), (-1.2, 1.0, 1.0), 34, 2.4, (-1.3, 1.5, .5)
    if s == 5:
        if f < 1040:                                 # lampu berkedip lalu padam, kamera lebar
            return (-6.5, -5.5, 2.0), (-1.8, 0.8, 2.6), 30, 4.0, (-4.1, -1.5, 3.0)
        return (0.8, -3.0, 1.4), (-2.0, 0.8, 1.3), 30, 2.4, (POS_KUNTI[0], POS_KUNTI[1], 1.3)
    if s == 6:
        return lerp((-4.8, -6.0, 2.0), (-5.8, -8.0, 2.4), smooth(t)), (-1.3, 1.5, 1.9), 28, 5.0, (-1.3, 1.2, 1.2)
    if s == 7:
        if f < 1380:                                 # Bayu bingung
            return (-3.4, -3.2, 1.4), (X_B, Y_MUNDUR, 1.25), 40, 2.0, kepala
        if f < 1470:                                 # dua orang: Bayu dan kuntilanak
            return (-5.8, -1.0, 1.5), (-2.0, 0.6, 1.5), 34, 3.0, (POS_KUNTI[0], POS_KUNTI[1], 1.3)
        return (-1.6, -3.4, 1.2), (0.3, 1.5, 1.3), 30, 3.5, (PAPAN[0], PAPAN[1], 1.5)   # papan "POHON ANGKER"
    if s == 8:
        if f < 1600:                                 # turun ke kaki, tidak ada bayangan
            return (-2.6, -2.4, .55), (X_B, Y_MUNDUR, .45), 36, 2.4, (X_B, Y_MUNDUR, .3)
        return (-2.6, -1.6, 1.6), (-1.3, 1.4, 1.2), 30, 2.4, (MEJA[0], MEJA[1], 1.0)       # tiup lilin, dari belakang bahu Bayu
    return lerp((-5.0, -11.0, 2.6), (-6.0, -14.5, 3.2), smooth(t)), (-0.5, 1.5, 2.4), 30, 5.6, (-0.5, 1.5, 2.0)
