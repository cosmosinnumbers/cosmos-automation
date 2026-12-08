"""Building blocks of the Blender scenes (runs inside bpy, Blender 5.x as a Python module: `pip install bpy`).

Everything is drawn in code, nothing downloaded: procedural planets (noise, waves, voronoi), procedural star sky.
Titles are drawn afterwards at full resolution (render3d.post), never in 3D: crisp text, and a text object costs
~0.6 s per frame in Cycles. Cycles on CPU (GitHub runners have no GPU; Eevee needs OpenGL).

  ease(p, curve)            the curves of the motion-design rules (enter / exit / move / land), cubic bezier
  setup(job)                empty scene, Cycles CPU at the job's quality, colour management, 9:16 or 16:9
  world(style, seed)        star sky (realistic), flat navy + dots (toon), soft studio (clay), black (neon)
  body(name, style, r, loc) a planet / moon / the Sun with its material in the chosen style (+ rings, clouds, glow)
  camera_path(...)          the camera moves: position + look-at + roll per frame, eased, never fully still
"""
from __future__ import annotations

import math
import random
from pathlib import Path

import bpy
from mathutils import Euler, Matrix, Vector

ROOT = Path(__file__).resolve().parents[1]
FONT = ROOT / "assets" / "fonts" / "Inter-Bold.ttf"

# brand colours (video/ytf/common.py BRAND), linear-ish floats for shaders
SRGB = {"space": (11, 16, 38), "cyan": (79, 209, 197), "amber": (246, 173, 85), "star": (247, 250, 252),
        "dust": (138, 148, 166)}


def lin(c):
    """sRGB 0-255 (or hex) -> linear RGBA for Blender colour sockets."""
    if isinstance(c, str):
        c = tuple(int(c.lstrip("#")[i:i + 2], 16) for i in (0, 2, 4))
    out = []
    for v in c[:3]:
        v = v / 255.0
        out.append(v / 12.92 if v <= 0.04045 else ((v + 0.055) / 1.055) ** 2.4)
    return (*out, 1.0)


# ---------- easing (motion-design-craft: enter, exit, move, land) ----------
CURVES = {"enter": (0.16, 1, 0.3, 1), "exit": (0.6, 0, 0.9, 0.35), "move": (0.65, 0, 0.35, 1),
          "strong": (0.83, 0, 0.17, 1), "land": (0.55, 0, 0.2, 1.12), "linear": (0, 0, 1, 1)}


def _bez(t, a, b):
    return 3 * a * t * (1 - t) ** 2 + 3 * b * t * t * (1 - t) + t ** 3


def ease(p: float, curve: str = "move") -> float:
    p = min(1.0, max(0.0, p))
    x1, y1, x2, y2 = CURVES.get(curve, CURVES["move"])
    lo, hi = 0.0, 1.0
    for _ in range(40):   # solve x(t) = p
        mid = (lo + hi) / 2
        if _bez(mid, x1, x2) < p:
            lo = mid
        else:
            hi = mid
    return _bez((lo + hi) / 2, y1, y2)


# ---------- scene ----------
QUALITY = {   # render scale of the final size, Cycles samples
    "draft": (0.34, 4), "library": (0.6, 6), "hq": (1.0, 32),   # library: ~11-18 min/clip on runners at 8
}


def setup(job: dict) -> bpy.types.Scene:
    bpy.ops.wm.read_factory_settings(use_empty=True)
    reset()
    p = job["props"]
    s = bpy.context.scene
    s.render.engine = "CYCLES"
    s.cycles.device = "CPU"
    scale, samples = QUALITY.get(p.get("quality", "library"), QUALITY["library"])
    s.render.resolution_x = int(p.get("width", 1080) * scale) // 2 * 2
    s.render.resolution_y = int(p.get("height", 1920) * scale) // 2 * 2
    s.render.resolution_percentage = 100
    s.cycles.samples = int(p.get("samples", samples))
    s.cycles.use_adaptive_sampling = True
    s.cycles.adaptive_threshold = 0.05
    s.cycles.use_denoising = True
    try:
        s.cycles.denoiser = "OPENIMAGEDENOISE"
    except TypeError:
        pass
    s.cycles.max_bounces = 3
    s.cycles.diffuse_bounces = 1
    s.cycles.glossy_bounces = 1
    s.cycles.transmission_bounces = 2
    s.cycles.transparent_max_bounces = 6
    s.cycles.volume_bounces = 0
    s.render.use_persistent_data = True
    s.render.fps = int(p.get("fps", 30))
    s.frame_start, s.frame_end = 1, int(p.get("frames", 90))
    s.render.image_settings.file_format = "PNG"
    s.render.film_transparent = False
    try:
        s.view_settings.view_transform = "AgX"
        s.view_settings.look = "AgX - Medium High Contrast" if p.get("style") != "toon" else "None"
    except TypeError:
        pass
    if p.get("style") == "toon":
        s.view_settings.view_transform = "Standard"
    return s


def _mat(name: str):
    m = bpy.data.materials.new(name)
    try:
        m.use_nodes = True
    except AttributeError:
        pass
    nt = m.node_tree
    for n in list(nt.nodes):
        nt.nodes.remove(n)
    out = nt.nodes.new("ShaderNodeOutputMaterial")
    return m, nt, out


def _ramp(nt, stops, constant=False):
    r = nt.nodes.new("ShaderNodeValToRGB")
    cr = r.color_ramp
    cr.interpolation = "CONSTANT" if constant else "LINEAR"
    while len(cr.elements) > 1:
        cr.elements.remove(cr.elements[-1])
    cr.elements[0].position = stops[0][0]
    cr.elements[0].color = lin(stops[0][1])
    for pos, col in stops[1:]:
        e = cr.elements.new(pos)
        e.color = lin(col)
    return r


def emission(name, color, strength=1.0):
    m, nt, out = _mat(name)
    e = nt.nodes.new("ShaderNodeEmission")
    e.inputs["Color"].default_value = lin(color) if not isinstance(color, tuple) or len(color) == 3 else color
    e.inputs["Strength"].default_value = strength
    nt.links.new(e.outputs[0], out.inputs["Surface"])
    return m


def world(style: str, seed: int = 0):
    w = bpy.data.worlds.new("sky")
    bpy.context.scene.world = w
    try:
        w.use_nodes = True
    except AttributeError:
        pass
    nt = w.node_tree
    for n in list(nt.nodes):
        nt.nodes.remove(n)
    out = nt.nodes.new("ShaderNodeOutputWorld")
    bg = nt.nodes.new("ShaderNodeBackground")
    nt.links.new(bg.outputs[0], out.inputs[0])
    if style == "clay":   # soft studio backdrop: navy to dusty blue, lights the matte planets gently
        tc = nt.nodes.new("ShaderNodeTexCoord")
        sep = nt.nodes.new("ShaderNodeSeparateXYZ")
        nt.links.new(tc.outputs["Generated"], sep.inputs[0])
        r = _ramp(nt, [(0.35, (34, 42, 74)), (0.75, (96, 112, 150))])
        nt.links.new(sep.outputs["Z"], r.inputs[0])
        nt.links.new(r.outputs[0], bg.inputs["Color"])
        bg.inputs["Strength"].default_value = 0.9
        w.cycles.sampling_method = "MANUAL"
        w.cycles.sample_map_resolution = 64   # the studio light is soft: a tiny map is enough
        return w
    # stars: voronoi cells on the view direction, only the cell centres light up
    tc = nt.nodes.new("ShaderNodeTexCoord")
    vor = nt.nodes.new("ShaderNodeTexVoronoi")
    vor.inputs["Scale"].default_value = 140 if style != "toon" else 60
    vor.inputs["Randomness"].default_value = 1.0
    nt.links.new(tc.outputs["Generated"], vor.inputs["Vector"])
    size = 0.06 if style == "toon" else 0.035
    r = nt.nodes.new("ShaderNodeMapRange")
    r.inputs["From Min"].default_value = size
    r.inputs["From Max"].default_value = 0.0
    nt.links.new(vor.outputs["Distance"], r.inputs["Value"])
    # only some cells have a star, with random brightness
    gate = nt.nodes.new("ShaderNodeMath")
    gate.operation = "GREATER_THAN"
    gate.inputs[1].default_value = 0.55 if style != "toon" else 0.8
    sep = nt.nodes.new("ShaderNodeSeparateColor")
    nt.links.new(vor.outputs["Color"], sep.inputs[0])
    nt.links.new(sep.outputs[0], gate.inputs[0])
    m1 = nt.nodes.new("ShaderNodeMath")
    m1.operation = "MULTIPLY"
    nt.links.new(r.outputs[0], m1.inputs[0])
    nt.links.new(gate.outputs[0], m1.inputs[1])
    base = {"toon": (20, 28, 66), "neon": (2, 2, 8)}.get(style, (2, 3, 9))
    mix = nt.nodes.new("ShaderNodeMix")
    mix.data_type = "RGBA"
    mix.inputs["A"].default_value = lin(base)
    mix.inputs["B"].default_value = lin((255, 255, 255))
    nt.links.new(m1.outputs[0], mix.inputs["Factor"])
    if style == "realistic":   # faint nebula haze in brand cyan, very low
        nz = nt.nodes.new("ShaderNodeTexNoise")
        nz.inputs["Scale"].default_value = 1.6
        nz.inputs["Detail"].default_value = 6
        nt.links.new(tc.outputs["Generated"], nz.inputs["Vector"])
        hr = _ramp(nt, [(0.55, (2, 3, 9)), (0.8, (14, 30, 48))])
        nt.links.new(nz.outputs["Fac"], hr.inputs[0])
        nt.links.new(hr.outputs[0], mix.inputs["A"])
    nt.links.new(mix.outputs["Result"], bg.inputs["Color"])
    bg.inputs["Strength"].default_value = 1.6 if style != "toon" else 1.0
    w.cycles.sampling_method = "NONE"   # the sky lights nothing: no importance map (-0.4 s per frame)
    return w


# ---------- bodies ----------
BODIES = {   # mean radius km (NASA planetary fact sheets), look
    "mercury": {"r": 2439.7, "kind": "rock", "cols": [(70, 66, 62), (150, 142, 132), (190, 184, 174)]},
    "venus": {"r": 6051.8, "kind": "cloudy", "cols": [(170, 120, 60), (222, 184, 120), (240, 220, 170)]},
    "earth": {"r": 6371.0, "kind": "earth", "cols": [(14, 52, 110), (50, 110, 60), (170, 150, 110)], "atmo": (90, 160, 255)},
    "moon": {"r": 1737.4, "kind": "rock", "cols": [(60, 60, 62), (130, 130, 128), (180, 178, 172)]},
    "mars": {"r": 3389.5, "kind": "rock", "cols": [(110, 40, 20), (180, 82, 40), (215, 140, 90)], "atmo": (230, 150, 110)},
    "jupiter": {"r": 69911, "kind": "gas", "atmo": (230, 200, 170), "cols": [(150, 100, 70), (215, 180, 145), (238, 225, 200), (185, 125, 85),
                                                      (225, 200, 170)]},
    "saturn": {"r": 58232, "kind": "gas", "rings": True, "atmo": (235, 215, 170),
               "cols": [(185, 150, 100), (215, 185, 135), (228, 205, 160), (200, 165, 115)]},
    "uranus": {"r": 25362, "kind": "ice", "cols": [(130, 200, 210), (170, 225, 230)], "atmo": (170, 230, 240)},
    "neptune": {"r": 24622, "kind": "ice", "cols": [(40, 80, 200), (70, 120, 230)], "atmo": (90, 140, 255)},
    "pluto": {"r": 1188.3, "kind": "rock", "cols": [(120, 90, 70), (200, 170, 140), (235, 220, 200)]},
    "sun": {"r": 695700, "kind": "star", "cols": [(255, 90, 10), (255, 170, 40), (255, 235, 160)]},
    "exoplanet": {"r": 9000, "kind": "gas", "cols": [(60, 40, 110), (120, 90, 200), (200, 170, 240)]},
}
TOON = {   # flat cartoon palettes, saturated
    "mercury": [(120, 110, 100), (175, 165, 150)], "venus": [(230, 170, 80), (250, 215, 140)],
    "earth": [(40, 120, 230), (90, 200, 110)], "moon": [(150, 150, 160), (210, 210, 220)],
    "mars": [(220, 90, 50), (245, 150, 90)], "jupiter": [(225, 150, 95), (250, 225, 190), (200, 110, 70)],
    "saturn": [(240, 200, 120), (255, 235, 180)], "uranus": [(120, 220, 230), (180, 245, 250)],
    "neptune": [(60, 110, 240), (110, 160, 255)], "pluto": [(200, 160, 130), (245, 225, 200)],
    "sun": [(255, 160, 30), (255, 220, 80)], "exoplanet": [(150, 90, 230), (220, 170, 255)],
}


def _coords(nt, scale=1.0):
    tc = nt.nodes.new("ShaderNodeTexCoord")
    mp = nt.nodes.new("ShaderNodeMapping")
    mp.inputs["Scale"].default_value = (scale, scale, scale)
    nt.links.new(tc.outputs["Object"], mp.inputs["Vector"])
    return mp.outputs[0]


def planet_material(name: str, style: str, seed: int = 0):
    info = BODIES.get(name, BODIES["exoplanet"])
    kind = info["kind"]
    m, nt, out = _mat(f"{name}_{style}")
    rnd = random.Random(f"{name}{seed}")
    if style == "neon":   # glowing edges only: fresnel rim in brand cyan / amber, the wireframe is a modifier
        lw = nt.nodes.new("ShaderNodeLayerWeight")
        lw.inputs["Blend"].default_value = 0.35
        e = nt.nodes.new("ShaderNodeEmission")
        e.inputs["Color"].default_value = lin(SRGB["amber"] if kind == "star" else SRGB["cyan"])
        mth = nt.nodes.new("ShaderNodeMath")
        mth.operation = "MULTIPLY"
        mth.inputs[1].default_value = 2.0
        nt.links.new(lw.outputs["Facing"], mth.inputs[0])
        nt.links.new(mth.outputs[0], e.inputs["Strength"])
        tr = nt.nodes.new("ShaderNodeBsdfDiffuse")
        tr.inputs["Color"].default_value = lin((4, 6, 14))
        add = nt.nodes.new("ShaderNodeAddShader")
        nt.links.new(e.outputs[0], add.inputs[0])
        nt.links.new(tr.outputs[0], add.inputs[1])
        nt.links.new(add.outputs[0], out.inputs["Surface"])
        return m
    vec = _coords(nt)
    if kind == "gas" or kind == "ice" or kind == "cloudy":
        tex = nt.nodes.new("ShaderNodeTexWave")
        tex.wave_type = "BANDS"
        tex.bands_direction = "Z"
        tex.inputs["Scale"].default_value = {"gas": 1.5, "ice": 1.0, "cloudy": 0.9}[kind]
        tex.inputs["Distortion"].default_value = ({"gas": 4.0, "ice": 0.8, "cloudy": 6.0}[kind]
                                                  * (0.35 if name == "saturn" else 1.0))
        tex.inputs["Detail"].default_value = 3.0
        tex.inputs["Detail Scale"].default_value = 1.4
        tex.inputs["Phase Offset"].default_value = rnd.uniform(0, 6)
        nt.links.new(vec, tex.inputs["Vector"])
        fac = tex.outputs["Fac"]
    else:
        tex = nt.nodes.new("ShaderNodeTexNoise")
        tex.inputs["Scale"].default_value = 2.2 if kind == "earth" else 3.5
        tex.inputs["Detail"].default_value = 8.0
        tex.inputs["Roughness"].default_value = 0.6
        tex.noise_dimensions = "4D"
        tex.inputs["W"].default_value = rnd.uniform(0, 10)
        nt.links.new(vec, tex.inputs["Vector"])
        fac = tex.outputs["Fac"]
    if style == "toon":
        cols = TOON.get(name, TOON["exoplanet"])
        if kind == "earth":
            stops = [(0.0, cols[0]), (0.52, cols[1])]
        else:
            stops = [(i / len(cols), c) for i, c in enumerate(cols)]
        ramp = _ramp(nt, stops, constant=True)
        nt.links.new(fac, ramp.inputs[0])
        if kind == "star":
            e = nt.nodes.new("ShaderNodeEmission")
            e.inputs["Strength"].default_value = 1.4
            nt.links.new(ramp.outputs[0], e.inputs["Color"])
            nt.links.new(e.outputs[0], out.inputs["Surface"])
            return m
        toon = nt.nodes.new("ShaderNodeBsdfToon")
        toon.inputs["Size"].default_value = 0.8
        toon.inputs["Smooth"].default_value = 0.02
        nt.links.new(ramp.outputs[0], toon.inputs["Color"])
        # flat colour fill so the night side stays a darker version of the colour, not black
        e = nt.nodes.new("ShaderNodeEmission")
        e.inputs["Strength"].default_value = 0.28
        nt.links.new(ramp.outputs[0], e.inputs["Color"])
        add = nt.nodes.new("ShaderNodeAddShader")
        nt.links.new(toon.outputs[0], add.inputs[0])
        nt.links.new(e.outputs[0], add.inputs[1])
        nt.links.new(add.outputs[0], out.inputs["Surface"])
        return m
    cols = info["cols"]
    if kind == "earth":
        stops = [(0.0, cols[0]), (0.49, cols[0]), (0.505, cols[2]), (0.56, cols[1]), (0.72, cols[2])]
    else:
        stops = [(0.18 + 0.64 * i / max(1, len(cols) - 1), c) for i, c in enumerate(cols)]
    ramp = _ramp(nt, stops)
    nt.links.new(fac, ramp.inputs[0])
    if kind == "star":
        e = nt.nodes.new("ShaderNodeEmission")
        e.inputs["Strength"].default_value = 6.0
        nt.links.new(ramp.outputs[0], e.inputs["Color"])
        nt.links.new(e.outputs[0], out.inputs["Surface"])
        return m
    bsdf = nt.nodes.new("ShaderNodeBsdfPrincipled")
    nt.links.new(ramp.outputs[0], bsdf.inputs["Base Color"])
    bsdf.inputs["Roughness"].default_value = 0.95 if style == "clay" else (0.55 if kind == "earth" else 0.8)
    if style == "clay":   # matte pastel: lift the colours towards white, soft sheen
        mix = nt.nodes.new("ShaderNodeMix")
        mix.data_type = "RGBA"
        mix.inputs["Factor"].default_value = 0.18
        mix.inputs["B"].default_value = lin((255, 226, 200))
        nt.links.new(ramp.outputs[0], mix.inputs["A"])
        nt.links.new(mix.outputs["Result"], bsdf.inputs["Base Color"])
        if "Sheen Weight" in bsdf.inputs:
            bsdf.inputs["Sheen Weight"].default_value = 0.4
    if kind == "rock":   # craters / relief: voronoi + noise bump
        vor = nt.nodes.new("ShaderNodeTexVoronoi")
        vor.inputs["Scale"].default_value = 9.0
        nt.links.new(vec, vor.inputs["Vector"])
        bump = nt.nodes.new("ShaderNodeBump")
        bump.inputs["Strength"].default_value = 0.35 if style != "clay" else 0.15
        nt.links.new(vor.outputs["Distance"], bump.inputs["Height"])
        nt.links.new(bump.outputs[0], bsdf.inputs["Normal"])
    nt.links.new(bsdf.outputs[0], out.inputs["Surface"])
    return m


def _sphere(name, r, loc, seg=96):
    bpy.ops.mesh.primitive_uv_sphere_add(segments=seg, ring_count=seg // 2, radius=r, location=loc)
    o = bpy.context.object
    o.name = name
    bpy.ops.object.shade_smooth()
    return o


def atmosphere(parent, r, color, style, strength_k: bool = False):
    """Thin glowing shell: fresnel emission (rim light), transparent in the middle."""
    o = _sphere(parent.name + "_atmo", r * 1.035, parent.location, seg=64)
    m, nt, out = _mat(parent.name + "_atmo")
    lw = nt.nodes.new("ShaderNodeLayerWeight")
    lw.inputs["Blend"].default_value = 0.25
    pw = nt.nodes.new("ShaderNodeMath")
    pw.operation = "POWER"
    pw.inputs[1].default_value = 2.5
    nt.links.new(lw.outputs["Facing"], pw.inputs[0])
    e = nt.nodes.new("ShaderNodeEmission")
    e.inputs["Color"].default_value = lin(color)
    e.inputs["Strength"].default_value = (2.5 if style == "realistic" else 1.5) * (0.45 if strength_k else 1.0)
    tr = nt.nodes.new("ShaderNodeBsdfTransparent")
    mix = nt.nodes.new("ShaderNodeMixShader")
    nt.links.new(pw.outputs[0], mix.inputs["Fac"])
    nt.links.new(tr.outputs[0], mix.inputs[1])
    nt.links.new(e.outputs[0], mix.inputs[2])
    nt.links.new(mix.outputs[0], out.inputs["Surface"])
    o.data.materials.append(m)
    o.visible_shadow = False
    o.parent = parent
    o.location = (0, 0, 0)
    o.matrix_parent_inverse = Matrix()
    return o


def clouds(parent, r, style):
    o = _sphere(parent.name + "_clouds", r * 1.012, parent.location, seg=64)
    m, nt, out = _mat(parent.name + "_clouds")
    vec = _coords(nt)
    nz = nt.nodes.new("ShaderNodeTexNoise")
    nz.inputs["Scale"].default_value = 7.0
    nz.inputs["Detail"].default_value = 8
    nt.links.new(vec, nz.inputs["Vector"])
    ramp = _ramp(nt, [(0.54, (0, 0, 0)), (0.66, (255, 255, 255))], constant=(style == "toon"))
    nt.links.new(nz.outputs["Fac"], ramp.inputs[0])
    if style == "toon":   # flat white cartoon clouds
        d = nt.nodes.new("ShaderNodeEmission")
        d.inputs["Strength"].default_value = 0.9
    else:
        d = nt.nodes.new("ShaderNodeBsdfDiffuse")
    d.inputs["Color"].default_value = lin((250, 250, 255))
    tr = nt.nodes.new("ShaderNodeBsdfTransparent")
    mix = nt.nodes.new("ShaderNodeMixShader")
    nt.links.new(ramp.outputs[0], mix.inputs["Fac"])
    nt.links.new(tr.outputs[0], mix.inputs[1])
    nt.links.new(d.outputs[0], mix.inputs[2])
    nt.links.new(mix.outputs[0], out.inputs["Surface"])
    o.data.materials.append(m)
    o.parent = parent
    o.location = (0, 0, 0)
    o.matrix_parent_inverse = Matrix()
    return o


def rings(parent, r, style):
    """Saturn's rings: a flat annulus 1.24-2.27 planet radii with radial bands (gradient + noise), tilted."""
    n, r0, r1 = 192, r * 1.24, r * 2.27
    verts = [(rr * math.cos(2 * math.pi * k / n), rr * math.sin(2 * math.pi * k / n), 0) for rr in (r0, r1) for k in range(n)]
    faces = [(k, (k + 1) % n, n + (k + 1) % n, n + k) for k in range(n)]
    me = bpy.data.meshes.new(parent.name + "_rings")
    me.from_pydata(verts, [], faces)
    o = bpy.data.objects.new(parent.name + "_rings", me)
    bpy.context.collection.objects.link(o)
    m, nt, out = _mat(parent.name + "_rings")
    tc = nt.nodes.new("ShaderNodeTexCoord")
    ln = nt.nodes.new("ShaderNodeVectorMath")
    ln.operation = "LENGTH"
    nt.links.new(tc.outputs["Object"], ln.inputs[0])
    grad = nt.nodes.new("ShaderNodeMapRange")   # 0 at the inner edge (1.24 r), 1 at the outer edge (2.27 r)
    grad.inputs["From Min"].default_value = r0
    grad.inputs["From Max"].default_value = r1
    nt.links.new(ln.outputs["Value"], grad.inputs["Value"])
    wave = nt.nodes.new("ShaderNodeTexWave")
    wave.wave_type = "RINGS"
    wave.inputs["Scale"].default_value = 30 / r
    wave.inputs["Distortion"].default_value = 2
    nt.links.new(tc.outputs["Object"], wave.inputs["Vector"])
    cols = TOON["saturn"] if style == "toon" else BODIES["saturn"]["cols"]
    ramp = _ramp(nt, [(0.0, cols[0]), (0.5, cols[1]), (1.0, cols[-1])], constant=(style == "toon"))
    nt.links.new(wave.outputs["Fac"], ramp.inputs[0])
    alpha = _ramp(nt, [(0.0, (60, 60, 60)), (0.2, (150, 150, 150)), (0.3, (240, 240, 240)), (0.62, (235, 235, 235)),
                       (0.64, (70, 70, 70)), (0.665, (70, 70, 70)), (0.68, (200, 200, 200)), (0.97, (160, 160, 160)),
                       (1.0, (0, 0, 0))])   # C ring, B ring, Cassini division, A ring
    nt.links.new(grad.outputs["Result"], alpha.inputs[0])
    if style == "neon":
        sh = nt.nodes.new("ShaderNodeEmission")
        sh.inputs["Color"].default_value = lin(SRGB["amber"])
        sh.inputs["Strength"].default_value = 2.0
    else:
        sh = nt.nodes.new("ShaderNodeBsdfDiffuse")
        nt.links.new(ramp.outputs[0], sh.inputs["Color"])
    tr = nt.nodes.new("ShaderNodeBsdfTransparent")
    mix = nt.nodes.new("ShaderNodeMixShader")
    nt.links.new(wave.outputs["Fac"] if style == "neon" else alpha.outputs[0], mix.inputs["Fac"])
    nt.links.new(tr.outputs[0], mix.inputs[1])
    nt.links.new(sh.outputs[0], mix.inputs[2])
    nt.links.new(mix.outputs[0], out.inputs["Surface"])
    o.data.materials.append(m)
    o.parent = parent
    o.location = (0, 0, 0)
    o.matrix_parent_inverse = Matrix()
    return o


def body(name: str, style: str, r: float, loc=(0, 0, 0), seed: int = 0, tilt: float | None = None, spin: float = 0.0,
         frames: int = 90):
    """A sphere with the material of `name` (+ clouds/atmosphere/rings), tilted, spinning `spin` turns over frames."""
    name = name if name in BODIES else "exoplanet"
    info = BODIES[name]
    o = _sphere(name, r, loc, seg=28 if style == "neon" else 96)
    o.data.materials.append(planet_material(name, style, seed))
    if style == "neon":
        wf = o.modifiers.new("wire", "WIREFRAME")
        wf.thickness = r * 0.006
        wf.use_replace = False
        o.data.materials.append(emission(name + "_wire", SRGB["amber"] if info["kind"] == "star" else SRGB["cyan"], 1.6))
        wf.material_offset = 1
    if style == "realistic" and info.get("atmo"):
        atmosphere(o, r, info["atmo"], style, strength_k=info["kind"] == "gas")
    if style in ("realistic", "toon") and name == "earth":
        clouds(o, r, style)
    if info.get("rings"):
        rings(o, r, style)
    if name == "sun" and style != "neon":
        atmosphere(o, r * 1.02, (255, 160, 60), "realistic")
    o.rotation_euler = Euler((math.radians(tilt if tilt is not None else (26.7 if name == "saturn" else 12)), 0, 0))
    if spin:
        o.rotation_euler.z = 0
        o.keyframe_insert("rotation_euler", index=2, frame=1)
        o.rotation_euler.z = spin * 2 * math.pi
        o.keyframe_insert("rotation_euler", index=2, frame=frames)
        _linear(o)
    if style == "toon":   # ink outline on the silhouette
        outline(o, r * 0.035)
    return o


def _linear(o):
    ad = o.animation_data
    if not ad or not ad.action:
        return
    try:
        curves = ad.action.fcurves
    except AttributeError:   # Blender 5 layered actions
        curves = [fc for layer in ad.action.layers for strip in layer.strips
                  for bag in strip.channelbags for fc in bag.fcurves]
    for fc in curves:
        for k in fc.keyframe_points:
            k.interpolation = "LINEAR"


_INK = None


def reset():
    global _INK
    _INK = None


def outline(o, thickness: float):
    """Cartoon ink line on the silhouette: inverted hull (solidify, flipped normals) with a shader that is black
    where the hull faces the camera's back and transparent elsewhere. Works in Cycles, far lighter than Freestyle."""
    global _INK
    if _INK is None:
        m, nt, out = _mat("ink")
        geo = nt.nodes.new("ShaderNodeNewGeometry")
        e = nt.nodes.new("ShaderNodeEmission")
        e.inputs["Color"].default_value = lin((8, 10, 24))
        tr = nt.nodes.new("ShaderNodeBsdfTransparent")
        lp = nt.nodes.new("ShaderNodeLightPath")   # only camera rays see the ink: no shadows, no reflections
        notcam = nt.nodes.new("ShaderNodeMath")
        notcam.operation = "SUBTRACT"
        notcam.inputs[0].default_value = 1.0
        nt.links.new(lp.outputs["Is Camera Ray"], notcam.inputs[1])
        mx = nt.nodes.new("ShaderNodeMath")
        mx.operation = "MAXIMUM"
        nt.links.new(geo.outputs["Backfacing"], mx.inputs[0])
        nt.links.new(notcam.outputs[0], mx.inputs[1])
        mix = nt.nodes.new("ShaderNodeMixShader")
        nt.links.new(mx.outputs[0], mix.inputs["Fac"])
        nt.links.new(e.outputs[0], mix.inputs[1])
        nt.links.new(tr.outputs[0], mix.inputs[2])
        nt.links.new(mix.outputs[0], out.inputs["Surface"])
        _INK = m
    o.data.materials.append(_INK)
    sol = o.modifiers.new("ink", "SOLIDIFY")
    sol.thickness = thickness
    sol.offset = 1.0
    sol.use_flip_normals = True
    sol.use_rim = False
    sol.material_offset = len(o.data.materials) - 1
    sol.material_offset_rim = len(o.data.materials) - 1


def sun_light(direction=None, strength=4.0, style="realistic", seed: int = 0):
    """Key light from the side and a bit in front: a lit face with a terminator (3/4 lit to half lit, per seed)."""
    if direction is None:
        rnd = random.Random(seed * 7 + 1)
        direction = (rnd.choice((-1.0, 1.0)), -rnd.uniform(0.05, 0.6), rnd.uniform(0.15, 0.4))
    bpy.ops.object.light_add(type="SUN")
    lt = bpy.context.object
    lt.data.energy = {"toon": 1.3, "clay": 2.4, "neon": 0.4}.get(style, strength)
    lt.data.angle = math.radians(0.6 if style == "realistic" else 6)
    d = Vector(direction).normalized()
    lt.rotation_euler = (-d).to_track_quat("-Z", "Y").to_euler()
    if style == "clay":   # soft fill from the other side
        bpy.ops.object.light_add(type="SUN")
        f = bpy.context.object
        f.data.energy = 0.25
        f.rotation_euler = d.to_track_quat("-Z", "Y").to_euler()
    return lt


# ---------- camera ----------
def camera(lens=35.0):
    bpy.ops.object.camera_add()
    cam = bpy.context.object
    cam.data.lens = lens
    cam.data.clip_start = 0.01
    cam.data.clip_end = 1e5
    bpy.context.scene.camera = cam
    return cam


def look(cam, pos, target, roll_deg=0.0):
    cam.location = pos
    d = Vector(target) - Vector(pos)
    q = d.to_track_quat("-Z", "Y")
    cam.rotation_mode = "XYZ"
    e = q.to_euler()
    m = e.to_matrix().to_4x4() @ Matrix.Rotation(math.radians(roll_deg), 4, "Z")
    cam.rotation_euler = m.to_euler()


def sph(target, dist, az, el):
    """Point at `dist` from target, azimuth/elevation in degrees (az 0 = -Y, looking towards +Y)."""
    a, e = math.radians(az), math.radians(el)
    t = Vector(target)
    return t + Vector((dist * math.cos(e) * math.sin(a), -dist * math.cos(e) * math.cos(a), dist * math.sin(e)))


MOVES = ("dolly_in", "orbit", "crane", "dutch_push", "whip_settle", "pullback")


def camera_path(cam, move: str, target, dist: float, frames: int, seed: int = 0, el0: float = 8.0):
    """Keyframes a camera move, every frame (linear between frames, the easing is computed here).
    After the move the camera keeps a slow drift: no frame is fully still."""
    rnd = random.Random(seed)
    side = rnd.choice((-1, 1))
    az0 = rnd.uniform(-20, 20)
    for f in range(1, frames + 1):
        p = (f - 1) / max(1, frames - 1)
        drift = 2.0 * p   # degrees of ambient drift over the scene
        roll = 0.0
        if move == "dolly_in":
            q = ease(p, "move")
            d, az, el = dist * (1.25 - 0.45 * q), az0 + side * (6 * q + drift), el0 + 3 * q
        elif move == "orbit":
            q = ease(p, "move")
            d, az, el = dist, az0 + side * 55 * q, el0 + 10 * q
        elif move == "crane":
            q = ease(p, "strong")
            d, az, el = dist * (1.15 - 0.25 * q), az0 + side * (10 * q + drift), 72 - (72 - el0) * q
        elif move == "dutch_push":
            q = ease(p, "move")
            d, az, el = dist * (1.2 - 0.35 * q), az0 + side * drift * 3, el0
            roll = side * 14 * ease(min(1, p * 1.6), "enter")
        elif move == "whip_settle":   # arrives fast from the side, lands sharp, then breathes
            q = ease(min(1.0, p / 0.35), "land")
            d, az, el = dist * (1.08 - 0.08 * q), az0 + side * (48 * (1 - q) + drift), el0 + 6 * (1 - q)
        elif move == "pullback":
            q = ease(p, "strong")
            d, az, el = dist * (0.4 + 0.75 * q), az0 + side * (8 * q), el0 + 8 * q
        else:
            d, az, el = dist, az0 + drift, el0
        # hand-held breathing on top of the move (+-0.4 deg): no frame is ever fully still
        ph = seed * 0.37
        az += 0.4 * math.sin(f * 0.05 + ph)
        el += 0.3 * math.sin(f * 0.037 + 2 * ph)
        roll += 0.3 * math.sin(f * 0.043 + 3 * ph)
        look(cam, sph(target, d, az, el), target, roll)
        cam.keyframe_insert("location", frame=f)
        cam.keyframe_insert("rotation_euler", frame=f)
    _linear(cam)


# ---------- motion design in 3D (owner 08/12/2026: "motion graphics come un vero developer grafico") ----------
def pop_in(o, start: int, dur: int = 16, from_s: float = 0.92, curve: str = "land", frames: int = 120):
    """The object settles in: from `from_s` of its size to 1 with a small overshoot (never from 0, never popping
    out of nothing). Keyed every frame from `start`; before it, the object holds at from_s."""
    base = tuple(o.scale)
    for f in range(1, min(frames, start + dur) + 1):
        q = ease((f - start) / dur, curve) if f >= start else 0.0
        k = from_s + (1 - from_s) * q
        o.scale = tuple(b * k for b in base)
        o.keyframe_insert("scale", frame=f)
    _linear(o)


def draw_on(o, start: int, dur: int = 18, frames: int = 120):
    """A curve (orbit ring, measuring bar) draws itself from 0 to 100% with the entry curve."""
    for f in (1, start) + tuple(range(start, start + dur + 1)):
        o.data.bevel_factor_end = ease((f - start) / dur, "enter") if f >= start else 0.0
        o.data.keyframe_insert("bevel_factor_end", frame=f)
    try:
        _linear(o.data)
    except AttributeError:
        pass


def bar(x0, x1, z, y=0.0, color=SRGB["amber"], width=0.01, name="bar"):
    """A thin glowing measuring line from x0 to x1 (with end ticks), to be drawn on."""
    cu = bpy.data.curves.new(name, "CURVE")
    cu.dimensions = "3D"
    cu.bevel_depth = width
    sp = cu.splines.new("POLY")
    t = width * 6
    pts = [(x0, y, z + t), (x0, y, z), (x1, y, z), (x1, y, z + t)]
    sp.points.add(len(pts) - 1)
    for p, c in zip(sp.points, pts):
        p.co = (*c, 1)
    o = bpy.data.objects.new(name, cu)
    bpy.context.collection.objects.link(o)
    o.data.materials.append(emission(name, color, 2.0))
    o.visible_shadow = False
    return o


def set_track(o, r: float):
    """The subject the 2D callouts follow (render3d writes its screen position per frame next to the clip)."""
    s = bpy.context.scene
    s["track_obj"] = o.name
    s["track_r"] = float(r)
