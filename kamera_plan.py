"""Rencana gerak dan kamera untuk "Kuntilanak dan sinyal" (20 detik, 600 frame, 30 fps).
Python murni (tanpa bpy), jadi bisa dicek dengan cek_framing.py tanpa Blender.

Koordinat: jalan memanjang ke +y, kamera melihat ke +y. Pohon di (2.0, 3.6). Satuan meter.
8 adegan x 75 frame:
 0 lebar jalan | 1 papan peringatan | 2 akar pohon | 3 wajah kaget
 4 kabur (tracking samping) | 5 kuntilanak muncul | 6 cari sinyal + reaksi | 7 punchline + ajakan subscribe
"""
import math

FRAMES = 600
PER = 75
POHON = (2.0, 3.6)
X_JALAN = -1.7
Y_BERHENTI = -0.5      # tempat karakter berhenti dekat papan
Y_SEMBUNYI = -2.5      # tempat karakter setelah kabur dan kembali
PAPAN = (0.85, 1.5)    # tiang papan
A = (0.46, 3.0, 3.96)  # dahan 1 (menghadap jalan)
B = (3.04, 3.1, 4.20)  # dahan 2 (lebih tinggi, mencari sinyal)

STILLS = [40, 110, 185, 260, 335, 410, 490, 570]   # satu frame mewakili tiap adegan


def clamp(t): return max(0.0, min(1.0, t))
def ease(t): t = clamp(t); return 1 - (1 - t) ** 3
def smooth(t): t = clamp(t); return t * t * (3 - 2 * t)
def lerp(a, b, k):
    if isinstance(a, (tuple, list)):
        return tuple(x + (y - x) * k for x, y in zip(a, b))
    return a + (b - a) * k
def adegan(f): return min(int(f) // PER, 7)


def karakter(f):
    """(x, y, lompat, miring) karakter utama."""
    x, hop, lean = X_JALAN, 0.0, 0.0
    if f < 100:                                   # jalan menuju papan, melambat
        u = f / 100.0
        y = -9 + 8.5 * (1 - (1 - u) ** 2)
        hop = abs(math.sin(f * .3)) * .09 * (1 - u * .6)
    elif f < 300:                                 # berdiri
        y = Y_BERHENTI
    elif f < 340:                                 # lari menjauh (layar kanan)
        u = (f - 300) / 40.0
        y = Y_BERHENTI - 5.5 * u
        hop, lean = abs(math.sin(f * .9)) * .2, .2
    elif f < 352:                                 # beku, loncat kaget
        y = Y_BERHENTI - 5.5
        hop = math.sin((f - 340) / 12.0 * math.pi) * .25
    elif f < 375:                                 # salah arah, lari balik
        u = (f - 352) / 23.0
        y = (Y_BERHENTI - 5.5) + (Y_SEMBUNYI - (Y_BERHENTI - 5.5)) * u
        hop, lean = abs(math.sin(f * .9)) * .2, -.2
    else:
        y = Y_SEMBUNYI
    return x, y, hop, lean


def kunti(f):
    """Keadaan kuntilanak, atau None jika belum muncul."""
    if f < 375:
        return None
    if f < 455:
        p = A
    elif f < 495:
        k = smooth((f - 455) / 40.0)
        p = lerp(A, B, k)
        p = (p[0], p[1], p[2] + math.sin(k * math.pi) * .9)
    else:
        p = B
    # lengan pemegang HP (sudut putar): -.35 menggantung, -2.45 di dekat telinga, -2.8 diangkat tinggi
    if f < 380:
        hp = -.35
    elif f < 400:
        hp = lerp(-.35, -2.45, smooth((f - 380) / 20.0))
    elif f < 450:
        hp = -2.45
    elif f < 525:
        hp = -2.8 + .15 * math.sin(f * .5)
    else:
        hp = -2.4
    # lengan lain melambai di akhir
    lam = .35
    if f >= 555:
        lam = 2.4 + .4 * math.sin((f - 555) * .6)
    bicara = (390 <= f < 430) or (465 <= f < 500) or (565 <= f < 595)
    return dict(pos=p, hp=hp, lambai=lam, bicara=bicara, bob=math.sin(f * .15) * .02)


def kilau(f):
    """Cahaya biru HP yang mengintip di tajuk pohon sebelum kuntilanak muncul. Posisi dunia atau None."""
    if f < 235:
        return None
    k = kunti(f)
    if k is None:
        return (A[0] + .05, A[1], A[2] + .45)
    p = k["pos"]
    return (p[0] + .3, p[1] - .12, p[2] + .5)


def kamera(f):
    """(pos, target, lensa, f-stop, titik fokus) untuk frame f."""
    s = adegan(f)
    t = (f - s * PER) / float(PER)
    kx, ky, _, _ = karakter(f)
    kepala = (kx, ky, 1.4)
    if s == 0:
        pos = lerp((-6.5, -14.0, 3.4), (-5.5, -12.0, 3.0), smooth(t))
        return pos, (0.3, 2.0, 2.2), 30, 4.0, kepala
    if s == 1:
        pos = lerp((-3.0, -6.0, 1.7), (-2.7, -5.2, 1.7), smooth(t))
        return pos, (0.2, 1.0, 1.7), 30, 4.0, kepala
    if s == 2:
        pos = lerp((-2.6, -4.5, .55), (-2.3, -3.6, .6), smooth(t))
        return pos, (0.5, 3.0, 1.6), 28, 2.0, kepala
    if s == 3:
        pos = (-2.0, -3.6, 1.5)
        up = smooth((f - 280) / 18.0)              # tilt ke tajuk pohon di akhir adegan
        tgt = lerp((X_JALAN, Y_BERHENTI, 1.2), (0.3, 3.6, 4.2), up)
        return pos, tgt, 42, 1.8, kepala
    if s == 4:                                      # tracking dari sisi kiri jalan
        pos = (-6.5, ky, 1.3)
        return pos, (X_JALAN, ky, 1.25), 30, 2.8, kepala
    if s == 5:
        pos = lerp((-1.0, -0.2, .8), (-.8, .5, .9), smooth(t))
        k = kunti(f)
        return pos, (A[0], A[1], A[2] + .15), 30, 2.2, k["pos"]
    if s == 6:
        if f < 487:                                 # kamera pada kuntilanak
            pos = (-.5, -.5, .9)
            k = kunti(f)
            tg = lerp((A[0] + .3, A[1], A[2] + .2), (B[0] - .5, B[1], B[2] - .2), smooth((f - 450) / 40.0))
            return pos, tg, 28, 2.4, k["pos"]
        pos = (-3.5, -5.5, 1.3)                     # reaksi karakter
        return pos, (X_JALAN, Y_SEMBUNYI, 1.2), 42, 2.0, kepala
    # s == 7, lebar mundur
    pos = lerp((-5.0, -11.0, 2.6), (-6.0, -14.5, 3.2), smooth(t))
    return pos, (0.6, 1.0, 2.6), 30, 5.6, (0.6, 1.0, 2.0)
