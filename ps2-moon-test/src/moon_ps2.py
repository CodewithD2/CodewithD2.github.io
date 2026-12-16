"""PS2-style educational Short: ليه القمر بيغير شكله؟
python3 moon_ps2.py test 10 25 40        -> stills test_XXXX.png
python3 moon_ps2.py render out.mp4 [workers]"""
import sys, os, subprocess
import numpy as np
from PIL import Image, ImageDraw, ImageFont
from ps2engine import *

HERE = os.path.dirname(os.path.abspath(__file__))
FPS = 30
DUR = 58.0

AR = ImageFont.truetype(f"{HERE}/fonts/Cairo.ttf", 50, layout_engine=ImageFont.Layout.RAQM)
AR.set_variation_by_name("Bold")
AR_BIG = ImageFont.truetype(f"{HERE}/fonts/Cairo.ttf", 96, layout_engine=ImageFont.Layout.RAQM)
AR_BIG.set_variation_by_name("Black")
AR_MID = ImageFont.truetype(f"{HERE}/fonts/Cairo.ttf", 40, layout_engine=ImageFont.Layout.RAQM)
AR_MID.set_variation_by_name("Bold")
PX = lambda s: ImageFont.truetype(f"{HERE}/fonts/PressStart.ttf", s)

MOON_TEX = moon_texture()
EARTH_TEX = earth_texture()
SPH3 = icosphere(3)
SPH2 = icosphere(2)
SPH1 = icosphere(1)
BOX = box(1, 1, 1)
CONE = cone(1, 1, 14)

# ------------------------------------------------------------------ script
LINES = [  # (start, end, text)
    (8.0, 12.9, "كل ليلة القمر بيطلع بشكل مختلف… مرة هلال، ومرة نُص، ومرة بدر كامل."),
    (12.9, 17.8, "طب هو القمر بيتغير فعلاً؟ لأ خالص! يلا نطلع الفضا ونشوف."),
    (18.4, 23.4, "الشمس دايماً منوّرة نُص القمر بس… بالظبط زي ما بتنوّر نُص الأرض."),
    (23.4, 28.6, "والقمر بيلف حوالين الأرض: دورة كاملة كل ٢٩ يوم ونُص تقريباً."),
    (28.6, 33.6, "وإحنا من الأرض بنشوف حتة مختلفة من النُص المنوّر… على حسب مكانه."),
    (33.6, 38.4, "القمر بين الأرض والشمس؟ النُص المنوّر بيبقى بعيد عننا. ده المُحاق."),
    (38.4, 43.0, "والأرض في النُص؟ بنشوف الوش المنوّر كله. ده البدر!"),
    (43.4, 51.0, "ومعلومة مهمة: ضل الأرض مش هو اللي بيعمل الأطوار. ضل الأرض بيعمل حاجة تانية خالص… الخسوف."),
    (51.4, 58.0, "يعني القمر ما بيتغيرش… إحنا اللي بنبصله من زاوية مختلفة كل ليلة."),
]

# ------------------------------------------------------------------ helpers
def moon_light_for_phase(cam, moon_pos, phase):
    """phase 0=new, 0.5=full, 1=new. returns sun direction lighting the moon"""
    V = nrm(np.asarray(cam) - moon_pos)
    R = nrm(np.cross(V, (0, 1, 0)))
    a = 2 * np.pi * abs(phase - 0.5)        # 0 at full -> pi at new
    side = 1 if phase < 0.5 else -1          # waxing: lit on the right
    return nrm(np.cos(a) * V - side * np.sin(a) * R)

def house_tex(p_obj, p_world):
    # windows on building faces
    u = p_world[:, 0] * 2.2 + p_world[:, 2] * 2.2
    v = p_world[:, 1] * 2.6
    win = ((np.floor(u) % 2 == 0) & (np.floor(v) % 2 == 0) & (p_world[:, 1] > 0.4))
    rnd = (np.sin(np.floor(u) * 12.9898 + np.floor(v) * 78.233) * 43758.5453) % 1
    lit = win & (rnd > 0.45)
    c = np.tile([0.16, 0.14, 0.26], (len(u), 1))
    c[win] = (0.10, 0.10, 0.18)
    c[lit] = np.array((1.0, 0.78, 0.38)) * 3.0   # emissive-ish (survives low light)
    return c

# ================================================================== SCENES
def scene_boot(t, r):
    r.clear_gradient((0, 0, 0), (0, 0, 0.02))
    r.camera((0, 0, 6), (0, 0, 0), 40)
    k = ease(t / 1.2)
    M = rot_y(t * 1.6) @ rot_x(0.5 + t * 0.7)
    oct_ = icosphere(0)
    r.draw(oct_, (0, 0.3, 0), M, 0.9 * k, color=(0.25, 0.5, 1.0), light=(0.4, 0.8, 0.6),
           ambient=0.3, emissive=0.25, fog=False, glow=0.6, cull=True)
    r.sprite_glow((0, 0.3, 0), 60 * k, (0.05, 0.12, 0.35), 1.0)
    # rising particles
    rng = np.random.default_rng(5)
    P = rng.uniform(-3, 3, (160, 3)); P[:, 2] *= 0.4
    P[:, 1] = (P[:, 1] + t * (0.6 + rng.random(160))) % 6 - 3
    r.points(P, (0.4, 0.6, 1.0), depth=False, alpha=0.7)
    return dict(fade=min(1, t / 0.6, (3.5 - t) / 0.4))

def scene_title(t, r):
    r.clear_gradient((0.01, 0.0, 0.06), (0.06, 0.03, 0.16))
    r.camera((0, 0, 5.2), (0, -0.25, 0), 45)
    r.stars(260, 2, t)
    r.sprite_glow((0, 0, 0), 120, (0.15, 0.14, 0.3), 0.8)
    r.draw(SPH3, (0, 0, 0), rot_y(t * 0.5) @ rot_x(0.2), 1.25, tex=MOON_TEX,
           light=(1, 0.3, 0.6), ambient=0.12, fog=False)
    return dict(fade=min(1, t / 0.5, (4.0 - t) / 0.3))

def scene_roof(t, r):
    """t local 0..10.5 ; moon phase sweeps crescent -> quarter -> gibbous -> full"""
    r.clear_gradient((0.02, 0.02, 0.10), (0.14, 0.08, 0.26))
    r.fog_col = np.array((0.12, 0.07, 0.24)); r.fog = (8, 40)
    cy = 1.6 + 0.4 * ease(t / 10)
    cam = np.array((1.3 + 0.25 * np.sin(t * 0.3), cy, 5.6 - 0.5 * ease(t / 10)))
    r.camera(cam, (0, 2.6, -10), 58)
    r.stars(380, 4, t)
    moon_pos = np.array((0.4, 13.0, -26))
    # phase steps: crescent, half, full
    ph = np.interp(t, [0, 1.5, 2.6, 3.4, 4.5, 5.8, 10], [0.12, 0.12, 0.25, 0.25, 0.5, 0.5, 0.5])
    L = moon_light_for_phase(cam, moon_pos, ph)
    r.sprite_glow(moon_pos, 38 + 40 * ph, (0.18, 0.18, 0.28), 0.9 * (0.3 + ph))
    r.draw(SPH3, moon_pos, rot_y(1.0), 2.2, tex=MOON_TEX, light=L, ambient=0.05,
           amb_col=(0.35, 0.45, 0.8), fog=False, glow=0.25)
    # skyline
    rng = np.random.default_rng(9)
    for i in range(16):
        x = -14 + i * 1.9 + rng.random() * 0.6
        z = -9 - rng.random() * 8
        h = 1.5 + rng.random() * 4.5
        w = 0.6 + rng.random() * 0.5
        r.draw(box(w, h / 2, w), (x, h / 2 - 1, z), None, 1, texfn=house_tex,
               light=nrm((0.5, 0.5, 0.7)), ambient=0.6, amb_col=(0.45, 0.4, 0.8),
               light_color=(0.35, 0.35, 0.6), fog=True)
    # rooftop floor + railing
    r.draw(box(6, 0.15, 3), (0, -0.15, 2.5), None, 1, color=(0.22, 0.18, 0.32),
           light=nrm((0.3, 1, 0.4)), ambient=0.4, amb_col=(0.5, 0.4, 0.9), light_color=(0.4, 0.4, 0.6))
    for x in np.linspace(-5, 5, 11):
        r.draw(box(0.05, 0.45, 0.05), (x, 0.45, 0.2), None, 1, color=(0.12, 0.1, 0.2),
               light=nrm((0.3, 1, 0.4)), ambient=0.6)
    r.draw(box(5.2, 0.05, 0.06), (0, 0.9, 0.2), None, 1, color=(0.14, 0.12, 0.22),
           light=nrm((0.3, 1, 0.4)), ambient=0.6)
    # kid (low-poly, from behind) looking up
    kid = (0.9, 0, 1.0)
    look = 0.25 + 0.05 * np.sin(t * 0.8)
    dark = dict(light=nrm((0.4, 0.9, -0.6)), ambient=0.35, amb_col=(0.5, 0.45, 0.9),
                light_color=(0.75, 0.75, 0.95))
    r.draw(box(0.13, 0.36, 0.13), (kid[0] - 0.14, 0.36, kid[2]), None, 1, color=(0.15, 0.17, 0.35), **dark)
    r.draw(box(0.13, 0.36, 0.13), (kid[0] + 0.14, 0.36, kid[2]), None, 1, color=(0.15, 0.17, 0.35), **dark)
    r.draw(box(0.33, 0.42, 0.2), (kid[0], 1.12, kid[2]), None, 1, color=(0.85, 0.32, 0.25), **dark)
    r.draw(SPH1, (kid[0], 1.78, kid[2] + 0.02), rot_x(-look), 0.27, color=(0.18, 0.12, 0.1), **dark)
    r.draw(box(0.1, 0.36, 0.1), (kid[0] - 0.42, 1.18, kid[2]), rot_z(-0.15), 1, color=(0.8, 0.3, 0.24), **dark)
    r.draw(box(0.1, 0.36, 0.1), (kid[0] + 0.42, 1.18, kid[2]), rot_z(0.15), 1, color=(0.8, 0.3, 0.24), **dark)
    labels = []
    names = [(0.12, "هلال"), (0.25, "تربيع أول"), (0.5, "بدر")]
    for p_, nm in names:
        if abs(ph - p_) < 0.01:
            sx, sy, _ = r.project(moon_pos[None])
            labels.append((sx[0] * SCALE, sy[0] * SCALE + 150, nm))
    return dict(labels=labels, fade=min(1, t / 0.4, (10.5 - t) / 0.3), hud="MISSION 01")

ORBIT_R = 3.3
SUN_POS = np.array((0, 0, -30.0))

def orbit_theta(t):
    """t local 0..25 (global 18..43). 0 = new moon (towards sun)."""
    keys_t = [0, 5.0, 10.6, 15.4, 16.6, 20.0, 21.0, 25]
    keys_a = [2.3, 2.3, 2.3 + 2 * np.pi, 2.3 + 2 * np.pi + 1.8, 4 * np.pi, 4 * np.pi, 5 * np.pi, 5 * np.pi]
    # piecewise eased
    for i in range(len(keys_t) - 1):
        if t <= keys_t[i + 1]:
            u = (t - keys_t[i]) / (keys_t[i + 1] - keys_t[i])
            e = u if i in (1,) else ease(u)
            return keys_a[i] + (keys_a[i + 1] - keys_a[i]) * e
    return keys_a[-1]

def moon_orbit_pos(th):
    return np.array((-np.sin(th) * ORBIT_R, 0, -np.cos(th) * ORBIT_R))

def phase_name(th):
    a = (th % (2 * np.pi)) / (2 * np.pi)
    names = [(0, "محاق"), (0.125, "هلال"), (0.25, "تربيع أول"), (0.375, "أحدب"), (0.5, "بدر"),
             (0.625, "أحدب"), (0.75, "تربيع أخير"), (0.875, "هلال"), (1.0, "محاق")]
    best = min(names, key=lambda x: abs(x[0] - a))
    return best[1]

SUN_DRAW = np.array((0, 0, -6.6))

def top_view(r, k, t, rays=True):
    cam = lerp((0, 4.0, 13.0), (0, 21.0, 4.8), k)
    r.camera(cam, lerp((0, 0, -1.0), (0, 0, 0.9), k), 50)
    r.stars(420, 6, t)
    r.draw(SPH2, SUN_DRAW, rot_y(t), 1.05, color=(1.0, 0.75, 0.3), emissive=1.2, fog=False, glow=0.8)
    r.sprite_glow(SUN_DRAW, 34, (0.6, 0.35, 0.1), 0.7)
    if rays:
        for x in np.linspace(-4.2, 4.2, 8):
            off = (t * 2.5 + x) % 1.0
            r.line3d((x, 0, -5.4 + off), (x, 0, 4.4), (1.0, 0.8, 0.35), 220, dash=6, alpha=0.3)

def scene_orbit(t, r):
    L = nrm(SUN_POS)  # sunlight comes from -z everywhere
    r.clear_gradient((0.0, 0.0, 0.03), (0.02, 0.01, 0.07))
    r.fog = (200, 400)
    k = ease(t / 2.2)
    top_view(r, k, t)
    # orbit ring
    a = np.linspace(0, 2 * np.pi, 400)
    ring = np.stack([np.cos(a) * ORBIT_R, 0 * a, np.sin(a) * ORBIT_R], 1)
    r.points(ring, (0.45, 0.6, 1.0), dash=4, alpha=0.6)
    # earth
    r.draw(SPH3, (0, 0, 0), rot_y(t * 0.9) @ rot_x(0.4), 1.0, tex=EARTH_TEX, light=nrm(SUN_POS),
           ambient=0.06, fog=False)
    r.sprite_glow((0, 0, 0), 26, (0.05, 0.12, 0.3), 0.6)
    th = orbit_theta(t)
    mp = moon_orbit_pos(th)
    r.draw(SPH2, mp, rot_y(th), 0.45, tex=MOON_TEX, light=nrm(SUN_POS), ambient=0.04, fog=False)
    # "lit half" highlight during line 2 (t 0.4..5)
    hl = np.clip(min((t - 0.8) / 0.6, (5.0 - t) / 0.5), 0, 1)
    out = dict(fade=min(1, t / 0.4, (25.0 - t) / 0.3), hud="MISSION 01")
    sx, sy, _ = r.project(mp[None])
    ex, ey, _ = r.project(np.zeros((1, 3)))
    out["moon_scr"] = (sx[0] * SCALE, sy[0] * SCALE)
    out["earth_scr"] = (ex[0] * SCALE, ey[0] * SCALE)
    out["hl"] = hl
    qx, qy, _ = r.project(SUN_DRAW[None])
    out["sun_scr"] = (qx[0] * SCALE, qy[0] * SCALE)
    if t > 5.0:
        day_new = (th % (2 * np.pi)) / (2 * np.pi) * 29.5
        out["day"] = day_new
        out["inset"] = th
        out["phase"] = phase_name(th)
    if 15.2 < t < 20.2:
        out["callout"] = ("المُحاق", (sx[0] * SCALE, sy[0] * SCALE))
    if t > 20.2:
        out["callout"] = ("البدر", (sx[0] * SCALE, sy[0] * SCALE))
    out["scale_note"] = True
    return out

def render_inset(th, t):
    """what the moon looks like from Earth (small viewport)"""
    ri = Renderer(78, 78)
    ri.jitter = 1
    ri.clear_gradient((0.02, 0.02, 0.08), (0.05, 0.04, 0.14))
    mp = moon_orbit_pos(th)
    eye = nrm(mp) * 1.0
    ri.camera(eye, mp, 30, up=(0, 1, 0))
    ri.stars(60, 8, t)
    ri.draw(SPH3, mp, rot_y(th), 0.45, tex=MOON_TEX, light=nrm(SUN_POS), ambient=0.13,
            amb_col=(0.4, 0.5, 0.9), fog=False)
    return ri.finish(bloom=0.5)

def scene_eclipse(t, r):
    L = nrm(SUN_POS)
    r.clear_gradient((0.0, 0.0, 0.03), (0.02, 0.01, 0.07))
    top_view(r, 1.0, t, rays=False)
    r.draw(SPH3, (0, 0, 0), rot_y(t * 0.9) @ rot_x(0.4), 1.0, tex=EARTH_TEX, light=L, ambient=0.06, fog=False)
    # umbra: cone pointing away from the sun (+z), screen-door transparent
    cone_m = Mesh((CONE.v * [8.0, 0.98, 0.98]) @ rot_y(-np.pi / 2).T, CONE.f)
    cone_m.n = nrm(cone_m.n)
    r.draw(cone_m, (0, 0, 0), None, 1, color=(0.22, 0.08, 0.38), fog=False, alpha=0.5, cull=False)
    a_ = np.linspace(0, 2 * np.pi, 400)
    ring = np.stack([np.cos(a_) * ORBIT_R, 0 * a_, np.sin(a_) * ORBIT_R], 1)
    r.points(ring, (0.45, 0.6, 1.0), dash=4, alpha=0.6)
    th = np.pi - 0.75 + 1.5 * ease((t - 1.0) / 5.2)
    mp = moon_orbit_pos(th)
    inside = float(np.clip(1 - abs(mp[0]) / 0.75, 0, 1))
    red = np.array((1.0, 0.35, 0.18))
    lc = lerp((1, 1, 1), red * 0.45, inside)
    r.draw(SPH2, mp, None, 0.45, tex=MOON_TEX, light=L, ambient=0.05 + 0.3 * inside,
           amb_col=red, light_color=lc, fog=False)
    sx, sy, _ = r.project(mp[None])
    out = dict(fade=min(1, t / 0.4, (7.6 - t) / 0.3), hud="BONUS")
    if inside > 0.5:
        out["callout"] = ("خسوف!", (sx[0] * SCALE, sy[0] * SCALE))
    qx, qy, _ = r.project(SUN_DRAW[None])
    out["sun_scr"] = (qx[0] * SCALE, qy[0] * SCALE)
    cx, cy, _ = r.project(np.array([[1.4, 0, 2.0]]))
    out["shadow_scr"] = (cx[0] * SCALE, cy[0] * SCALE)
    out["eclipse_lbl"] = True
    return out

def scene_end(t, r):
    r.clear_gradient((0.01, 0.0, 0.05), (0.08, 0.03, 0.18))
    r.camera((0, 0, 9), (0, 0.2, 0), 50)
    r.stars(300, 13, t)
    phases = [0.0, 0.125, 0.25, 0.375, 0.5, 0.625, 0.75, 0.875]
    out = dict(fade=min(1, t / 0.4), hud="MISSION 01", moons=[])
    for i, ph in enumerate(phases):
        a = -np.pi / 2 - i * 2 * np.pi / 8 + t * 0.15
        pos = np.array((np.cos(a) * 2.5, np.sin(a) * 2.5 + 0.9, 0))
        k = ease((t - i * 0.12) / 0.5)
        if k <= 0:
            continue
        cam = r.cp
        Lm = moon_light_for_phase(cam, pos, ph if ph > 0 else 0.0001)
        r.draw(SPH2, pos, rot_y(0.5), 0.55 * k, tex=MOON_TEX, light=Lm, ambient=0.07,
               amb_col=(0.4, 0.5, 0.9), fog=False)
    r.draw(SPH3, (0, 0.9, 0), rot_y(t * 0.8) @ rot_x(0.4), 0.95, tex=EARTH_TEX,
           light=nrm((0.3, 0.5, 1)), ambient=0.15, fog=False)
    out["complete"] = t > 3.2
    return out

SCENES = [  # (start, end, fn)
    (0.0, 3.5, scene_boot),
    (3.5, 7.5, scene_title),
    (7.5, 18.0, scene_roof),
    (18.0, 43.0, scene_orbit),
    (43.0, 50.6, scene_eclipse),
    (50.6, 58.0, scene_end),
]

# ================================================================== UI (full res)
def text_rtl(d, xy_right, txt, font, fill, shadow=(0, 0, 0), sh=4, anchor="ra"):
    x, y = xy_right
    if shadow is not None:
        d.text((x + sh, y + sh), txt, font=font, fill=shadow, direction="rtl", anchor=anchor)
    d.text((x, y), txt, font=font, fill=fill, direction="rtl", anchor=anchor)

def wrap_ar(txt, font, maxw):
    words, lines, cur = txt.split(), [], ""
    for w in words:
        cand = (cur + " " + w).strip()
        if font.getlength(cand, direction="rtl") <= maxw or not cur:
            cur = cand
        else:
            lines.append(cur); cur = w
    if cur: lines.append(cur)
    return lines

def panel(d, box_, alpha_img, title=None):
    x0, y0, x1, y1 = box_
    # gradient fill drawn on overlay image
    ov = Image.new("RGBA", (x1 - x0, y1 - y0))
    g = np.zeros((y1 - y0, x1 - x0, 4), np.uint8)
    tt = np.linspace(0, 1, y1 - y0)[:, None]
    g[..., 0] = (10 + 20 * tt).astype(np.uint8)
    g[..., 1] = (20 + 30 * tt).astype(np.uint8)
    g[..., 2] = (70 + 60 * tt).astype(np.uint8)
    g[..., 3] = 215
    ov = Image.fromarray(g, "RGBA")
    alpha_img.alpha_composite(ov, (x0, y0))
    d.rectangle(box_, outline=(230, 240, 255), width=6)
    d.rectangle((x0 + 12, y0 + 12, x1 - 12, y1 - 12), outline=(90, 140, 230), width=3)
    for cx, cy in ((x0, y0), (x1, y0), (x0, y1), (x1, y1)):
        d.rectangle((cx - 14, cy - 14, cx + 14, cy + 14), fill=(255, 210, 90), outline=(60, 30, 0), width=3)

def draw_ui(img, T, info):
    im = img.convert("RGBA")
    d = ImageDraw.Draw(im)
    px = PX(28)
    # ---- HUD
    if info.get("hud"):
        d.text((54, 64), info["hud"], font=px, fill=(0, 0, 0))
        d.text((50, 60), info["hud"], font=px, fill=(255, 220, 90))
        # tiny progress bar
        prog = T / DUR
        d.rectangle((50, 110, 410, 134), outline=(230, 240, 255), width=4)
        d.rectangle((56, 116, 56 + int(348 * prog), 128), fill=(110, 200, 255))
    if "day" in info:
        s = f"DAY {info['day']:04.1f}/29.5"
        d.text((54, 164), s, font=PX(24), fill=(0, 0, 0)); d.text((50, 160), s, font=PX(24), fill=(170, 230, 255))
    # ---- scene specific
    if info.get("scale_note"):
        text_rtl(d, (540, 1330), "* الأحجام والمسافات مش بالمقياس الحقيقي", ImageFont.truetype(f"{HERE}/fonts/Cairo.ttf", 30, layout_engine=ImageFont.Layout.RAQM), (190, 200, 230), sh=3, anchor="ma")
        # sun label
        sx, sy = info["sun_scr"]
        text_rtl(d, (sx, sy + 95), "الشمس", AR_MID, (255, 220, 120), anchor="ma")
    if info.get("hl", 0) > 0.01 and "moon_scr" in info:
        a = int(255 * info["hl"])
        mx, my = info["moon_scr"]; ex, ey = info["earth_scr"]
        for (cx, cy, rr) in ((mx, my, 60), (ex, ey, 120)):
            d.arc((cx - rr, cy - rr, cx + rr, cy + rr), 180, 360, fill=(255, 230, 120, a), width=8)
        text_rtl(d, (mx + 0, my - 130), "نُص منوّر", AR_MID, (255, 230, 130, a), anchor="ma")
        text_rtl(d, (ex, ey + 150), "نُص ضلمة", AR_MID, (150, 170, 230, a), anchor="ma")
    if "inset" in info:
        ins = render_inset(info["inset"], T)
        tile = Image.fromarray((ins * 255).astype(np.uint8)).resize((312, 312), Image.NEAREST)
        x0, y0 = 1080 - 50 - 312, 230
        im.alpha_composite(tile.convert("RGBA"), (x0, y0))
        d.rectangle((x0 - 6, y0 - 6, x0 + 318, y0 + 318), outline=(230, 240, 255), width=6)
        d.rectangle((x0 - 6, y0 + 318, x0 + 318, y0 + 386), fill=(20, 30, 90), outline=(230, 240, 255), width=6)
        text_rtl(d, (x0 + 156, y0 + 322), "من الأرض: " + info["phase"], AR_MID, (255, 230, 130), anchor="ma", sh=3)
    if "callout" in info:
        txt, (cx, cy) = info["callout"]
        blink = (int(T * 4) % 2) == 0
        d.ellipse((cx - 70, cy - 70, cx + 70, cy + 70), outline=(255, 90, 90) if blink else (255, 220, 120), width=7)
        text_rtl(d, (cx, cy + 80), txt, AR, (255, 235, 140), anchor="ma")
    if info.get("eclipse_lbl"):
        sx, sy = info["sun_scr"]
        text_rtl(d, (sx, sy + 95), "الشمس", AR_MID, (255, 220, 120), anchor="ma")
        hx, hy = info["shadow_scr"]
        text_rtl(d, (hx + 60, hy + 150), "ضل الأرض", AR_MID, (210, 180, 255), anchor="ma")
    for (lx, ly, nm) in info.get("labels", []):
        text_rtl(d, (lx, ly), nm, AR, (255, 235, 160), anchor="ma")
    # ---- title
    if info.get("title"):
        pass
    # ---- dialog
    for (s, e, txt) in LINES:
        if s <= T < e:
            box_ = (40, 1450, 1040, 1860)
            panel(d, box_, im)
            # name tag
            d.rectangle((700, 1395, 1010, 1470), fill=(200, 60, 60), outline=(255, 240, 220), width=5)
            text_rtl(d, (855, 1398), "مرشد الفضاء", AR_MID, (255, 255, 255), anchor="ma", sh=3)
            n = int(len(txt) * np.clip((T - s) / max(1.4, 0.035 * len(txt)), 0, 1))
            shown = txt[:n]
            lines = wrap_ar(txt, AR, 880)
            # reveal by characters across wrapped lines
            y = 1505; left = n
            for ln in lines:
                part = ln[:max(0, left)]
                left -= len(ln) + 1
                if part:
                    text_rtl(d, (990, y), part, AR, (255, 255, 255), sh=4)
                y += 92
            if n >= len(txt) and int(T * 3) % 2 == 0:
                d.polygon([(90, 1800), (130, 1800), (110, 1828)], fill=(255, 210, 90))
    # ---- boot / title text
    if T < 3.5:
        a = info.get("fade", 1)
        c = tuple(int(v * a) for v in (200, 220, 255))
        f = PX(46)
        tw = d.textlength("CODE WITH D", font=f)
        d.text(((1080 - tw) / 2, 1180), "CODE WITH D", font=f, fill=c)
        f2 = PX(22)
        tw = d.textlength("ENTERTAINMENT SYSTEM", font=f2)
        d.text(((1080 - tw) / 2, 1270), "ENTERTAINMENT SYSTEM", font=f2, fill=tuple(int(v * a) for v in (120, 150, 220)))
    elif T < 7.5:
        lt = T - 3.5
        text_rtl(d, (540, 330), "لغز", AR_BIG, (255, 220, 110), anchor="ma", sh=8)
        text_rtl(d, (540, 450), "أطوار القمر", AR_BIG, (255, 255, 255), anchor="ma", sh=8)
        if int(lt * 2.5) % 2 == 0 and lt < 3.0:
            f = PX(36); tw = d.textlength("PRESS START", font=f)
            d.text(((1080 - tw) / 2, 1500), "PRESS START", font=f, fill=(255, 255, 255))
        if lt >= 3.0:
            f = PX(36); tw = d.textlength("> START", font=f)
            d.text(((1080 - tw) / 2, 1500), "> START", font=f, fill=(255, 210, 90))
        f = PX(20); s = "(C) 2026 CODE WITH D"
        tw = d.textlength(s, font=f); d.text(((1080 - tw) / 2, 1800), s, font=f, fill=(150, 160, 210))
    if info.get("complete"):
        lt = T - 54.0
        k = np.clip(lt / 0.4, 0, 1)
        y = int(220 - 120 * (1 - k))
        f = PX(54); s = "MISSION COMPLETE"
        tw = d.textlength(s, font=f)
        d.text(((1080 - tw) / 2 + 6, y + 6), s, font=f, fill=(0, 0, 0))
        d.text(((1080 - tw) / 2, y), s, font=f, fill=(255, 215, 80))
        text_rtl(d, (540, y + 90), "+1 معلومة اتفتحت", AR_MID, (170, 230, 255), anchor="ma")
    return im.convert("RGB")

# ================================================================== frame
def frame(T):
    r = Renderer()
    info = {}
    for s, e, fn in SCENES:
        if s <= T < e or (fn is SCENES[-1][2] and T >= s):
            info = fn(T - s, r)
            break
    c = r.finish()
    fade = np.clip(info.get("fade", 1), 0, 1)
    c = c * fade
    big = upscale(c)
    img = Image.fromarray(big)
    return draw_ui(img, T, info)

def render_range(args):
    i0, i1, outdir = args
    for i in range(i0, i1):
        frame(i / FPS).save(f"{outdir}/f{i:05d}.png", compress_level=1)
    return i1 - i0

if __name__ == "__main__":
    if sys.argv[1] == "test":
        for s in sys.argv[2:]:
            T = float(s)
            frame(T).save(f"{HERE}/test_{int(T*10):04d}.png")
            print("wrote", T)
    elif sys.argv[1] == "render":
        out = sys.argv[2]; nw = int(sys.argv[3]) if len(sys.argv) > 3 else os.cpu_count()
        outdir = f"{HERE}/frames"; os.makedirs(outdir, exist_ok=True)
        N = int(DUR * FPS)
        from multiprocessing import Pool
        chunks = [(k, min(N, k + 30), outdir) for k in range(0, N, 30)]
        done = 0
        with Pool(nw) as p:
            for c in p.imap_unordered(render_range, chunks):
                done += c; print(f"{done}/{N}", flush=True)
        subprocess.run(["ffmpeg", "-y", "-framerate", str(FPS), "-i", f"{outdir}/f%05d.png",
                        "-c:v", "libx264", "-pix_fmt", "yuv420p", "-crf", "18", "-preset", "medium", out], check=True)
