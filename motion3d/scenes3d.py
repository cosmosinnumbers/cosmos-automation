"""The parametric 3D scenes. Each builder takes the job props and returns nothing: it fills the current scene.

  planet   hero shot of one body (Earth, Mars, Jupiter, Saturn, the Sun...), camera move of the job, title + sub
  scale    bodies side by side at their REAL relative radii, the camera pulls back from the smallest to reveal the largest
  orbits   the Sun and the planets on their orbits (distances compressed, order and relative periods real), crane move
  galaxy   a spiral galaxy of 40k points (arms, bulge, dust colours), slow orbit + tilt
  warp     stars stretch into streaks while the camera rushes forward, then the destination body appears

Common props: style (realistic | toon | clay | neon), camera (lib3d.MOVES), title, sub, accent, seed, frames.
"""
from __future__ import annotations

import math
import random

import bpy
import numpy as np
from mathutils import Vector

import lib3d as L

ORDER = ["mercury", "venus", "earth", "mars", "jupiter", "saturn", "uranus", "neptune"]
PERIOD_Y = {"mercury": 0.241, "venus": 0.615, "earth": 1.0, "mars": 1.881, "jupiter": 11.86, "saturn": 29.46,
            "uranus": 84.01, "neptune": 164.8}


def planet(p: dict):
    frames, style, seed = int(p["frames"]), p.get("style", "realistic"), int(p.get("seed", 0))
    name = p.get("body", "earth")
    L.world(style, seed)
    o = L.body(name, style, 1.0, (0, 0, 0), seed, spin=0.04 if name != "sun" else 0.02, frames=frames)
    L.pop_in(o, 1, 20, 0.94, "land", frames)   # settles while the camera arrives: cause and effect, not a block
    L.set_track(o, 1.0)
    L.sun_light(style=style, seed=seed)
    cam = L.camera(lens=50 if p.get("height", 1920) > p.get("width", 1080) else 40)
    dist = 5.6 if not L.BODIES.get(name, {}).get("rings") else 8.0
    # portrait: the planet sits in the lower part of the frame, the title above it
    target = Vector((0, 0, 0.45 if p.get("height", 1920) > p.get("width", 1080) else 0.0))
    L.camera_path(cam, p.get("camera", "dolly_in"), target, dist, frames, seed)


def scale(p: dict):
    """Real relative radii. Bodies sit on a line, touching-ish, the largest last; the camera starts framed on the
    first and pulls back + trucks until the largest fits."""
    frames, style, seed = int(p["frames"]), p.get("style", "realistic"), int(p.get("seed", 0))
    names = [n for n in p.get("bodies", ["moon", "earth"]) if n in L.BODIES] or ["moon", "earth"]
    names = sorted(dict.fromkeys(names), key=lambda n: L.BODIES[n]["r"])
    L.world(style, seed)
    L.sun_light(direction=(-0.5, -0.8, 0.3), style=style)
    rs = [L.BODIES[n]["r"] / L.BODIES[names[-1]]["r"] * 3.0 for n in names]   # largest = radius 3
    xs, x = [], 0.0
    for k, r in enumerate(rs):
        x += (rs[k - 1] if k else 0) + r + (0.15 * r if k else 0)
        xs.append(x)
    bar_col = L.SRGB["amber"] if style != "neon" else L.SRGB["cyan"]
    for k, (n, r, xx) in enumerate(zip(names, rs, xs)):
        o = L.body(n, style, r, (xx, 0, r - rs[-1]), seed, spin=0.03, frames=frames)   # bottoms aligned
        # each body settles in turn (stagger 8 frames), then its diameter is measured by a line drawn under it
        L.pop_in(o, 1 + 8 * k, 18, 0.9, "land", frames)
        b = L.bar(xx - r, xx + r, -rs[-1] - 0.06 * rs[-1], y=-r * 0.2, color=bar_col, width=0.006 * rs[-1],
                  name=f"bar_{n}")
        L.draw_on(b, 10 + 14 * k + int(frames * 0.35 * k / max(1, len(names) - 1)), 20, frames)
        if k == len(names) - 1:
            L.set_track(o, r)
    cam = L.camera(lens=35)
    portrait = p.get("height", 1920) > p.get("width", 1080)
    fov_fit = 2.4 if portrait else 1.5
    for f in range(1, frames + 1):
        q = L.ease((f - 1) / max(1, frames - 1), "strong")
        # from the first body to the whole line
        cx = xs[0] + (xs[-1] - xs[0]) * 0.5 * q + (xs[-1] - xs[0]) * 0.5 * L.ease(q, "move") * 0.3
        cx = xs[0] * (1 - q) + ((xs[0] - rs[0] + xs[-1] + rs[-1]) / 2) * q
        span = rs[0] * 2 * (1 - q) + (xs[-1] + rs[-1] - xs[0] + rs[0]) * q
        d = span * fov_fit
        tz = (rs[0] - rs[-1]) * (1 - q) + 0.0 * q + (rs[-1] * 0.6 if portrait else 0) * q
        tgt = Vector((cx, 0, tz))
        pos = tgt + Vector((d * math.sin(math.radians(-8 + 4 * q)), -d, d * 0.12))
        L.look(cam, pos, tgt, 0)
        cam.keyframe_insert("location", frame=f)
        cam.keyframe_insert("rotation_euler", frame=f)
    L._linear(cam)


def orbits(p: dict):
    frames, style, seed = int(p["frames"]), p.get("style", "realistic"), int(p.get("seed", 0))
    L.world(style, seed)
    hi = p.get("body", "")
    sun = L.body("sun", style, 0.9, (0, 0, 0), seed, frames=frames)
    bpy.ops.object.light_add(type="POINT", location=(0, 0, 0))
    lt = bpy.context.object
    lt.data.energy = 9000 if style != "neon" else 1500
    lt.data.shadow_soft_size = 0.9
    sun.visible_shadow = False
    rnd = random.Random(seed)
    for k, n in enumerate(ORDER):
        a = 1.8 + k * 1.05   # compressed distances, real order
        r = 0.42 if n in ("jupiter", "saturn") else (0.28 if n in ("uranus", "neptune") else 0.16)
        if n == hi:
            r *= 1.35
        ring_col = L.SRGB["amber"] if n == hi else (L.SRGB["cyan"] if style == "neon" else L.SRGB["dust"])
        bpy.ops.curve.primitive_bezier_circle_add(radius=a)
        c = bpy.context.object
        c.data.bevel_depth = 0.008 if n != hi else 0.016
        c.data.materials.append(L.emission("orbit_" + n, ring_col, 1.2 if style != "toon" else 0.9))
        c.visible_shadow = False
        L.draw_on(c, 1 + 3 * k, 22, frames)   # rings draw themselves from the inside out, 3 frames apart
        ang0 = rnd.uniform(0, 2 * math.pi)
        turns = 0.9 / PERIOD_Y[n] ** 0.5 * frames / 90   # real ordering of speeds, compressed
        o = L.body(n, style, r, (a * math.cos(ang0), a * math.sin(ang0), 0), seed, spin=0.2, frames=frames)
        for f in (1, frames):
            ang = ang0 + turns * 2 * math.pi * 0.15 * (f - 1) / max(1, frames - 1)
            o.location = (a * math.cos(ang), a * math.sin(ang), 0)
            o.keyframe_insert("location", frame=f)
        # circular motion: more keys
        for f in range(1, frames + 1, 3):
            ang = ang0 + turns * 2 * math.pi * 0.15 * (f - 1) / max(1, frames - 1)
            o.location = (a * math.cos(ang), a * math.sin(ang), 0)
            o.keyframe_insert("location", frame=f)
        L._linear(o)
        L.pop_in(o, 8 + 3 * k, 14, 0.85, "land", frames)   # the planet lands on its ring once it is drawn
        if n == hi or (not hi and n == "earth"):
            L.set_track(o, r)
    cam = L.camera(lens=30)
    portrait = p.get("height", 1920) > p.get("width", 1080)
    L.camera_path(cam, p.get("camera", "crane"), Vector((0, 0, 0)), 15.0 if portrait else 11.0, frames, seed, el0=18)


def galaxy(p: dict):
    frames, style, seed = int(p["frames"]), p.get("style", "realistic"), int(p.get("seed", 0))
    L.world(style if style != "clay" else "realistic", seed)
    rng = np.random.default_rng(seed)
    n_arm, n_bulge, arms = 60000, 14000, 2 + int(rng.integers(0, 3))
    t = rng.uniform(0.05, 1.0, n_arm) ** 0.8
    arm = rng.integers(0, arms, n_arm)
    theta = t * 2.4 * math.pi + arm * 2 * math.pi / arms + rng.normal(0, 0.32, n_arm) * (0.6 + t)
    rad = t * 6.0 + rng.normal(0, 0.18, n_arm)
    xa, ya = rad * np.cos(theta), rad * np.sin(theta)
    za = rng.normal(0, 0.12, n_arm) * (1.2 - t)
    rb = np.abs(rng.normal(0, 0.9, n_bulge))
    phb = rng.uniform(0, 2 * math.pi, n_bulge)
    cb = rng.uniform(-1, 1, n_bulge)
    xb = rb * np.sqrt(1 - cb ** 2) * np.cos(phb)
    yb = rb * np.sqrt(1 - cb ** 2) * np.sin(phb)
    zb = rb * cb * 0.55
    xyz = np.concatenate([np.stack([xa, ya, za], 1), np.stack([xb, yb, zb], 1)])
    # colours: blue-white arms, amber core, a few pink star-forming knots (toon / neon: brand palette)
    if style == "neon":
        pal_arm, pal_core = L.SRGB["cyan"], L.SRGB["amber"]
    elif style == "toon":
        pal_arm, pal_core = (140, 190, 255), (255, 210, 120)
    else:
        pal_arm, pal_core = (170, 200, 255), (255, 214, 150)
    col = np.zeros((len(xyz), 4), np.float32)
    w_core = np.concatenate([np.clip(1 - t * 1.6, 0, 1), np.ones(n_bulge)])
    for i in range(3):
        col[:, i] = (np.array(L.lin(pal_core))[i] * w_core + np.array(L.lin(pal_arm))[i] * (1 - w_core))
    pink = np.concatenate([rng.random(n_arm) < 0.03, np.zeros(n_bulge, bool)])
    col[pink, :3] = np.array(L.lin((255, 120, 170))[:3])
    col[:, 3] = 1
    me = bpy.data.meshes.new("galaxy")
    me.vertices.add(len(xyz))
    me.vertices.foreach_set("co", xyz.astype(np.float32).ravel())
    attr = me.color_attributes.new("col", "FLOAT_COLOR", "POINT")
    attr.data.foreach_set("color", col.ravel())
    o = bpy.data.objects.new("galaxy", me)
    bpy.context.collection.objects.link(o)
    # geometry nodes: mesh -> points (Cycles renders points natively, cheap)
    ng = bpy.data.node_groups.new("pts", "GeometryNodeTree")
    ng.interface.new_socket("Geometry", in_out="INPUT", socket_type="NodeSocketGeometry")
    ng.interface.new_socket("Geometry", in_out="OUTPUT", socket_type="NodeSocketGeometry")
    gi, go = ng.nodes.new("NodeGroupInput"), ng.nodes.new("NodeGroupOutput")
    mp = ng.nodes.new("GeometryNodeMeshToPoints")
    mp.inputs["Radius"].default_value = 0.008 if style != "toon" else 0.016
    sm = ng.nodes.new("GeometryNodeSetMaterial")
    ng.links.new(gi.outputs[0], mp.inputs["Mesh"])
    ng.links.new(mp.outputs[0], sm.inputs["Geometry"])
    ng.links.new(sm.outputs[0], go.inputs[0])
    m, nt, out = L._mat("stars")
    at = nt.nodes.new("ShaderNodeAttribute")
    at.attribute_name = "col"
    e = nt.nodes.new("ShaderNodeEmission")
    e.inputs["Strength"].default_value = 2.2 if style != "toon" else 1.3
    nt.links.new(at.outputs["Color"], e.inputs["Color"])
    nt.links.new(e.outputs[0], out.inputs["Surface"])
    sm.inputs["Material"].default_value = m
    mod = o.modifiers.new("pts", "NODES")
    mod.node_group = ng
    L.set_track(o, 1.2)
    o.rotation_euler.z = 0
    o.keyframe_insert("rotation_euler", index=2, frame=1)
    o.rotation_euler.z = -0.25
    o.keyframe_insert("rotation_euler", index=2, frame=frames)
    L._linear(o)
    cam = L.camera(lens=30)
    portrait = p.get("height", 1920) > p.get("width", 1080)
    L.camera_path(cam, p.get("camera", "crane"), Vector((0, 0, 0)), 17.0 if portrait else 12.0, frames, seed, el0=24)


def warp(p: dict):
    frames, style, seed = int(p["frames"]), p.get("style", "realistic"), int(p.get("seed", 0))
    L.world("neon" if style == "neon" else ("toon" if style == "toon" else "realistic"), seed)
    rng = np.random.default_rng(seed)
    n = 2500
    # stars in a long tube ahead of the camera, as thin boxes along Y (the travel axis)
    ang = rng.uniform(0, 2 * math.pi, n)
    rad = rng.uniform(0.6, 9.0, n)
    ys = rng.uniform(0, 560, n)   # the tube goes past the arrival: the frame never empties
    me = bpy.data.meshes.new("streaks")
    verts, faces = [], []
    w = 0.007
    for k in range(n):
        x, z, y = rad[k] * math.cos(ang[k]), rad[k] * math.sin(ang[k]), ys[k]
        b = len(verts)
        verts += [(x - w, y, z - w), (x + w, y, z - w), (x + w, y, z + w), (x - w, y, z + w),
                  (x - w, y + 0.05, z - w), (x + w, y + 0.05, z - w), (x + w, y + 0.05, z + w), (x - w, y + 0.05, z + w)]
        faces += [(b, b + 1, b + 2, b + 3), (b + 4, b + 7, b + 6, b + 5), (b, b + 4, b + 5, b + 1),
                  (b + 1, b + 5, b + 6, b + 2), (b + 2, b + 6, b + 7, b + 3), (b + 3, b + 7, b + 4, b)]
    me.from_pydata(verts, [], faces)
    o = bpy.data.objects.new("streaks", me)
    bpy.context.collection.objects.link(o)
    col = L.SRGB["cyan"] if style == "neon" else (200, 220, 255)
    o.data.materials.append(L.emission("streak", col, 5.0))
    dest = p.get("body", "")
    if dest:
        L.set_track(L.body(dest, style, 6.0, (0, 470, 0), seed, frames=frames), 6.0)
    else:   # no destination body: we arrive at a star
        dest_o = L.body("sun", style, 2.2, (0, 480, 0), seed, frames=frames)
        L.set_track(dest_o, 2.2)
        L.sun_light(direction=(-0.7, 0.3, 0.4), style=style)
    cam = L.camera(lens=28)
    # stretch: the streak length grows (scale along Y about each star would need per-star pivots: we scale
    # the box depth by moving the back faces with a shape key), speed ramps up then brakes at the destination
    sk0 = o.shape_key_add(name="base")
    sk1 = o.shape_key_add(name="long")
    for k in range(n):
        for j in range(4, 8):
            v = sk1.data[k * 8 + j].co
            v.y -= 9.0
    keys = o.data.shape_keys.key_blocks["long"]
    for f in range(1, frames + 1):
        p_ = (f - 1) / max(1, frames - 1)
        stretch = math.sin(math.pi * min(1.0, p_ / 0.8)) ** 1.5 if p_ < 0.8 else 0.0
        keys.value = stretch
        keys.keyframe_insert("value", frame=f)
        yy = 425 * L.ease(min(1.0, p_ / 0.82), "strong") + 30 * max(0.0, p_ - 0.82)
        L.look(cam, (0, yy, 0), (0, yy + 50, 0), 6 * math.sin(p_ * math.pi))
        cam.keyframe_insert("location", frame=f)
        cam.keyframe_insert("rotation_euler", frame=f)
    L._linear(cam)
    L._linear(o.data.shape_keys)


BUILDERS = {"planet": planet, "scale": scale, "orbits": orbits, "galaxy": galaxy, "warp": warp}
