"""
Bird Trend Explorer: procedural 3D birds for Blender (tested on Blender 5.3).

Builds, colours, rigs and animates six Indian bird species from code, and exports
each one as an animated glTF binary (.glb) with vertex colours.

How to run
  Blender > Scripting tab > open this file > Run Script
  or headless:  blender --background --python bird_builder.py -- OUT_DIR
Output: OUT_DIR/<species>.glb  (default: a "models" folder next to this script)

During the project the same code was sent to Blender through the Blender MCP add-on.
"""
import bpy, bmesh, math, base64, os, tempfile
from mathutils import Vector, Matrix

TAU = math.pi * 2

def lin(h):
    h = h.lstrip('#')
    return [((int(h[i:i+2], 16) / 255.0) ** 2.2) for i in (0, 2, 4)]

def mix(a, b, t):
    t = max(0.0, min(1.0, t))
    return [a[i] + (b[i] - a[i]) * t for i in range(3)]

def ss(e0, e1, x):
    t = max(0.0, min(1.0, (x - e0) / (e1 - e0 + 1e-9)))
    return t * t * (3 - 2 * t)

def nz(x, y, z, f=9.0):
    return (math.sin(x * f + 1.3) * math.sin(y * f * 1.7 + 0.4) + math.sin(z * f * 1.3 + y * f * 0.6 + 2.1)) * 0.25

def shade(c, k):
    return [max(0.0, min(1.0, v * (1 + k))) for v in c]

def clear():
    for o in list(bpy.data.objects):
        bpy.data.objects.remove(o, do_unlink=True)
    for coll in (bpy.data.meshes, bpy.data.materials, bpy.data.actions):
        for d in list(coll):
            coll.remove(d)

def make_mat(name, rough, sheen=0.0):
    m = bpy.data.materials.new(name)
    m.use_nodes = True
    nt = m.node_tree
    b = nt.nodes.get('Principled BSDF')
    ca = nt.nodes.new('ShaderNodeVertexColor')
    ca.layer_name = 'Col'
    nt.links.new(ca.outputs['Color'], b.inputs['Base Color'])
    b.inputs['Roughness'].default_value = rough
    return m

class Builder:
    """Accumulates geometry into one bmesh with a per-vertex colour layer."""
    def __init__(self):
        self.bm = bmesh.new()
        self.col = self.bm.verts.layers.float_color.new('Col')

    def rings(self, rings, colfn, cap0=True, cap1=True):
        bm = self.bm
        vr = []
        for ri, ring in enumerate(rings):
            row = []
            for vi, p in enumerate(ring):
                v = bm.verts.new(p)
                c = colfn(ri / max(1, len(rings) - 1), vi / len(ring), Vector(p))
                v[self.col] = (c[0], c[1], c[2], 1.0)
                row.append(v)
            vr.append(row)
        n = len(rings[0])
        for a, b in zip(vr, vr[1:]):
            for i in range(n):
                j = (i + 1) % n
                bm.faces.new((a[i], a[j], b[j], b[i]))
        for flag, row, ring in ((cap0, vr[0], rings[0]), (cap1, vr[-1], rings[-1])):
            if flag:
                cen = sum((Vector(p) for p in ring), Vector()) / n
                cv = bm.verts.new(cen)
                cv[self.col] = row[0][self.col]
                for i in range(n):
                    bm.faces.new((row[i], row[(i + 1) % n], cv))

    def finish(self, name, mat, subsurf=0, parent=None, origin=(0, 0, 0)):
        bm = self.bm
        bmesh.ops.recalc_face_normals(bm, faces=bm.faces[:])
        me = bpy.data.meshes.new(name)
        bm.to_mesh(me)
        bm.free()
        for p in me.polygons:
            p.use_smooth = True
        ob = bpy.data.objects.new(name, me)
        bpy.context.scene.collection.objects.link(ob)
        ob.data.materials.append(mat)
        if subsurf:
            md = ob.modifiers.new('S', 'SUBSURF')
            md.levels = subsurf
            md.render_levels = subsurf
        if parent:
            ob.parent = parent
        ob.location = origin
        return ob

def loft_rings(st, n=20):
    """st: list of (px,py,pz,rx,rz) - ring perpendicular to Y."""
    out = []
    for (px, py, pz, rx, rz) in st:
        out.append([(px + rx * math.cos(TAU * i / n), py, pz + rz * math.sin(TAU * i / n)) for i in range(n)])
    return out

def interp_profile(keys, steps):
    """keys: list of (y, z, rx, rz). Catmull-like smooth interpolation by cosine."""
    pts = []
    for k in range(len(keys) - 1):
        a, b = keys[k], keys[k + 1]
        for s in range(steps):
            t = s / steps
            u = (1 - math.cos(math.pi * t)) / 2
            pts.append(tuple(a[i] + (b[i] - a[i]) * u for i in range(4)))
    pts.append(keys[-1])
    return pts

def feather(B, base, yaw, pitch, length, width, thick, colfn, roll=0.0, n=8, st=10, curl=0.0, tip=0.25):
    """Flat tapered feather built along local -Y, then rotated (yaw about Z, pitch about X) and moved to base."""
    M = Matrix.Translation(Vector(base)) @ Matrix.Rotation(yaw, 4, 'Z') @ Matrix.Rotation(pitch, 4, 'X') @ Matrix.Rotation(roll, 4, 'Y')
    rings = []
    for s in range(st + 1):
        t = s / st
        w = width * (0.55 + 0.45 * math.sin(math.pi * min(1, t * 0.9 + 0.1)))
        if t > 1 - tip:
            w *= max(0.05, math.cos((t - (1 - tip)) / tip * math.pi / 2))
        y = -length * t
        z = curl * length * t * t
        ring = []
        for i in range(n):
            a = TAU * i / n
            ring.append(tuple(M @ Vector((w * math.cos(a), y, z + thick * math.sin(a) * (1 - 0.6 * t)))))
        rings.append(ring)
    B.rings(rings, lambda r, v, p: colfn(r, v, p))

def wing_part(B, s0, s1, span, le, chord, thick, colfn, serr, nS=26, nC=7, sign=1, off=Vector((0, 0, 0)), sweep=0.0, lift=0.0):
    """Airfoil loft along X from span fraction s0..s1. le(s): leading edge y. chord(s). serr(s): trailing serration depth."""
    rings = []
    for k in range(nS + 1):
        s = s0 + (s1 - s0) * k / nS
        x = s * span
        c = chord(s)
        d = serr(s)
        if d > 0:
            c *= 1 - d * (0.5 + 0.5 * math.cos(TAU * s * 22))
        y0 = le(s) - sweep * s * s
        th = thick * (1 - 0.75 * s)
        zc = lift * s * s
        ring = []
        cs = [0.5 - 0.5 * math.cos(math.pi * i / nC) for i in range(nC + 1)]
        top = [(c_, 1) for c_ in cs]
        bot = [(c_, -1) for c_ in reversed(cs[1:-1])]
        for (cc, sd) in top + bot:
            y = y0 - cc * c
            z = zc + (th * 4 * cc * (1 - cc) * (1.0 if sd > 0 else -0.35)) + 0.06 * c * math.sin(math.pi * cc)
            ring.append((sign * x - off.x * 0 + 0, y, z))
        rings.append(ring)
    # shift so object origin is at off (passed as world root of this part)
    rings = [[(p[0] - off.x, p[1] - off.y, p[2] - off.z) for p in r] for r in rings]
    B.rings(rings, lambda r, v, p: colfn(s0 + (s1 - s0) * r, v, p + off))


def build_bird(sp):
    clear()
    sc = bpy.context.scene
    sc.render.fps = 24
    sc.frame_start = 1
    sc.frame_end = 24
    m_f = make_mat('feather', sp.get('rough', 0.72))
    m_b = make_mat('keratin', 0.32)
    m_e = make_mat('eye', 0.05)

    root = bpy.data.objects.new('Bird', None)
    sc.collection.objects.link(root)

    # ---------- body + head (one smooth loft) ----------
    B = Builder()
    prof = interp_profile(sp['body'], 4)
    st = [(0, y, z, rx, rz) for (y, z, rx, rz) in prof]
    B.rings(loft_rings(st, 22), lambda r, v, p: sp['bodycol'](p))
    body = B.finish('Body', m_f, subsurf=1, parent=root)

    # legs (trailing, part of body colour scheme)
    if sp.get('legs'):
        L = Builder()
        for sx in (-1, 1):
            lg = sp['legs']
            pts = interp_profile([(y, z, r, r) for (y, z, r) in lg['path']], 3)
            L.rings(loft_rings([(sx * lg['x'], y, z, rx, rz) for (y, z, rx, rz) in pts], 8), lambda r, v, p: lin(lg['col']))
        L.finish('Legs', m_b, parent=root)

    # beak
    K = Builder()
    bk = interp_profile(sp['beak'], 4)
    K.rings(loft_rings([(0, y, z, rx, rz) for (y, z, rx, rz) in bk], 12), lambda r, v, p: sp['beakcol'](r, p), cap1=True)
    K.finish('Beak', m_b, parent=root)

    # eyes
    E = Builder()
    ex, ey, ez, er = sp['eye']
    for sx in (-1, 1):
        rings = []
        for k in range(1, 8):
            phi = math.pi * k / 8
            rr = er * math.sin(phi)
            rings.append([(sx * ex + rr * math.cos(TAU * i / 10), ey + er * math.cos(phi), ez + rr * math.sin(TAU * i / 10)) for i in range(10)])
        E.rings(rings, lambda r, v, p: lin(sp.get('eyecol', '#0a0705')))
    E.finish('Eyes', m_e, parent=root)

    # crest (peafowl)
    if sp.get('crest'):
        C = Builder()
        cx, cy, cz, n_, ln = sp['crest']
        for i in range(n_):
            a = (i / (n_ - 1) - 0.5) * 0.9
            feather(C, (cx + a * 0.05, cy, cz), a * 0.4, -1.9 + 0.0, ln, 0.006, 0.004, lambda r, v, p: lin('#1d4fb8') if r > 0.8 else lin('#20323a'), st=6, tip=0.35)
        C.finish('Crest', m_f, parent=root)

    # ---------- tail ----------
    T = Builder()
    tb = Vector(sp['tailbase'])
    for (yaw, length, width, colfn, pitch) in sp['tail']:
        feather(T, (0, 0, 0), yaw, pitch, length, width, 0.012, colfn, st=12, curl=sp.get('tailcurl', 0.0))
    tail = T.finish('Tail', m_f, parent=root, origin=tb)

    # ---------- wings (inner + outer per side) ----------
    W = sp['wing']
    span = W['span']
    parts = {}
    for side, sgn in (('L', 1), ('R', -1)):
        sh = Vector((sgn * W['root_x'], W['root_y'], W['root_z']))
        A = Builder()
        wing_part(A, 0.0, W['wrist'], span, W['le'], W['chord'], W['thick'], W['col'], W['serr'], nS=14, sign=sgn, off=Vector((0, 0, 0)), sweep=W.get('sweep', 0), lift=W.get('lift', 0))
        inner = A.finish('WingIn' + side, m_f, parent=root, origin=sh)
        wx = W['wrist'] * span
        wy = W['le'](W['wrist']) - W.get('sweep', 0) * W['wrist'] ** 2
        wz = W.get('lift', 0) * W['wrist'] ** 2
        wr = Vector((sgn * wx, 0, wz))
        Bo = Builder()
        wing_part(Bo, W['wrist'], 1.0, span, W['le'], W['chord'], W['thick'], W['col'], W['serr'], nS=22, sign=sgn, off=wr, sweep=W.get('sweep', 0), lift=W.get('lift', 0))
        # separated primaries ("fingers")
        fg = W.get('fingers')
        if fg:
            for i in range(fg['n']):
                u = i / max(1, fg['n'] - 1)
                s = 1.0 - fg['inset'] * (1 - u)
                yb = W['le'](s) - W.get('sweep', 0) * s * s - W['chord'](s) * 0.35
                base = Vector((sgn * (s * span) - wr.x, yb - wr.y, W.get('lift', 0) * s * s - wr.z))
                yaw = sgn * (math.pi / 2 - (0.05 + (1 - u) * fg['spread']))
                feather(Bo, base, yaw, 0.0, fg['len'] * (0.8 + 0.2 * math.sin(math.pi * (0.2 + 0.8 * u))), fg['w'], 0.006,
                        lambda r, v, p: fg['col'](r), st=8, curl=fg.get('curl', 0.08))
        outer = Bo.finish('WingOut' + side, m_f, parent=inner, origin=wr)
        parts[side] = (inner, outer)

    # ---------- animation ----------
    A_ = math.radians(sp['flap'])
    bias = math.radians(sp.get('bias', 8))
    hand = sp.get('hand', 0.55)
    frames = 24
    for f in range(frames + 1):
        t = f / frames
        ph = TAU * t
        a = A_ * math.sin(ph) + bias
        b = A_ * hand * math.sin(ph - 0.7) + math.radians(sp.get('handbias', 4))
        tw = math.radians(sp.get('twist', 8)) * math.cos(ph)
        fr = f + 1
        for side, sgn in (('L', 1), ('R', -1)):
            inner, outer = parts[side]
            inner.rotation_euler = (tw, -sgn * a, 0)
            inner.keyframe_insert('rotation_euler', frame=fr)
            outer.rotation_euler = (tw * 0.6, -sgn * b, -sgn * math.radians(6) * math.sin(ph))
            outer.keyframe_insert('rotation_euler', frame=fr)
        root.location = (0, 0, -0.045 * math.sin(ph + 0.4) * sp.get('bob', 1.0))
        root.keyframe_insert('location', frame=fr)
        tail.rotation_euler = (math.radians(3) * math.sin(ph + 1.2), 0, 0)
        tail.keyframe_insert('rotation_euler', frame=fr)
    for ac in bpy.data.actions:
        try:
            for fc in ac.fcurves:
                for kp in fc.keyframe_points:
                    kp.interpolation = 'LINEAR'
        except Exception:
            pass
    sc.frame_set(1)
    return root

def export_glb(name):
    path = os.path.join(tempfile.gettempdir(), name + '.glb')
    kw = dict(filepath=path, export_format='GLB', export_apply=True, export_animations=True,
              export_animation_mode='SCENE', export_force_sampling=True, export_yup=True,
              export_vertex_color='ACTIVE', export_normals=True, export_texcoords=False,
              export_cameras=False, export_lights=False)
    for _ in range(6):
        try:
            bpy.ops.export_scene.gltf(**kw)
            break
        except TypeError as e:
            msg = str(e)
            bad = [k for k in list(kw) if k in msg and k != 'filepath']
            if not bad:
                raise
            for k in bad:
                kw.pop(k)
    with open(path, 'rb') as fh:
        data = fh.read()
    return data

def render_preview(name, angle=(60, 0, 30), dist=4.2):
    sc = bpy.context.scene
    for o in [o for o in bpy.data.objects if o.type in ('CAMERA', 'LIGHT')]:
        bpy.data.objects.remove(o, do_unlink=True)
    cam_d = bpy.data.cameras.new('Cam'); cam_d.lens = 50
    cam = bpy.data.objects.new('Cam', cam_d); sc.collection.objects.link(cam)
    el, _, az = [math.radians(v) for v in angle]
    cam.location = (dist * math.sin(az) * math.cos(math.radians(90) - el), -dist * math.cos(az) * math.sin(el) * -1, dist * math.cos(el))
    cam.location = Vector((dist * math.sin(az), dist * math.cos(az), 0)) * math.sin(el) + Vector((0, 0, dist * math.cos(el)))
    d = Vector((0, 0, 0)) - cam.location
    cam.rotation_euler = d.to_track_quat('-Z', 'Y').to_euler()
    sc.camera = cam
    for (loc, en) in (((3, -3, 5), 900), ((-4, 2, 2), 300)):
        ld = bpy.data.lights.new('L', 'AREA'); ld.energy = en; ld.size = 4
        lo = bpy.data.objects.new('L', ld); lo.location = loc; sc.collection.objects.link(lo)
        lo.rotation_euler = (Vector((0, 0, 0)) - Vector(loc)).to_track_quat('-Z', 'Y').to_euler()
    sc.render.engine = 'BLENDER_EEVEE_NEXT' if 'BLENDER_EEVEE_NEXT' in [e.identifier for e in bpy.types.RenderSettings.bl_rna.properties['engine'].enum_items] else 'BLENDER_EEVEE'
    sc.render.resolution_x = 900; sc.render.resolution_y = 600; sc.render.resolution_percentage = 100
    if sc.world is None:
        sc.world = bpy.data.worlds.new('W')
    sc.world.use_nodes = True
    bg = sc.world.node_tree.nodes.get('Background')
    if bg:
        bg.inputs[0].default_value = (0.55, 0.62, 0.68, 1); bg.inputs[1].default_value = 0.8
    path = os.path.join(tempfile.gettempdir(), name + '_prev.png')
    sc.render.filepath = path
    bpy.ops.render.render(write_still=True)
    with open(path, 'rb') as fh:
        return base64.b64encode(fh.read()).decode()


# ---------------------------------------------------------------------------
# Species definitions
# ---------------------------------------------------------------------------

def cc_of(v):
    return v * 2 if v <= 0.5 else (1 - v) * 2

def under(v):
    return v > 0.5

def dors(p, zc=0.0):
    return ss(zc - 0.03, zc + 0.05, p.z)

def grain(c, p, amt=0.18, f=40.0):
    return shade(c, nz(p.x, p.y, p.z, f) * amt)

# ---------------------------------------------------------------- Indian Roller
def roller_body(p):
    back = lin('#6e6a44'); breast = lin('#a5654d'); belly = lin('#86c3d8'); crown = lin('#5a97a6'); throat = lin('#bb7f73')
    d = dors(p, 0.02)
    c = mix(breast, back, d)
    c = mix(c, belly, ss(0.02, -0.18, p.y) * (1 - d))
    c = mix(c, crown, ss(0.27, 0.36, p.y) * ss(0.06, 0.13, p.z))
    c = mix(c, throat, ss(0.33, 0.42, p.y) * (1 - ss(0.04, 0.1, p.z)))
    streak = 0.5 + 0.5 * math.sin(p.x * 160 + p.z * 40)
    if p.y > 0.28 and p.z < 0.08:
        c = mix(c, lin('#e8d6cf'), 0.35 * streak * ss(0.28, 0.4, p.y))
    c = mix(c, lin('#4f8fa8'), ss(-0.25, -0.42, p.y))
    return grain(c, p)

def roller_wing(s, v, p):
    cc = cc_of(v)
    cov = lin('#3fa3cf'); deep = lin('#1b3f93'); navy = lin('#121f57'); band = lin('#8fdcec'); under_ = lin('#6fb9dc')
    c = mix(cov, deep, ss(0.25, 0.55, cc))
    if s > 0.42:
        c = mix(c, navy, ss(0.45, 0.6, s))
        bnd = ss(0.52, 0.6, s) * (1 - ss(0.72, 0.8, s))
        c = mix(c, band, bnd * ss(0.1, 0.35, cc))
        c = mix(c, navy, ss(0.86, 0.95, s))
    if under(v):
        c = mix(c, under_, 0.45 * (1 - ss(0.5, 0.8, cc)))
    return grain(c, p, 0.12, 60)

def roller_tail(r, v, p):
    c = mix(lin('#3c9fbe'), lin('#62c1d6'), r)
    c = mix(c, lin('#1b3a86'), ss(0.72, 0.8, r))
    return grain(c, p, 0.1)

ROLLER = dict(
    name='roller', flap=36, bias=6, hand=0.55,
    body=[(-0.48, 0.0, 0.02, 0.02), (-0.36, 0.01, 0.08, 0.065), (-0.14, 0.0, 0.15, 0.14), (0.08, 0.01, 0.16, 0.16),
          (0.25, 0.05, 0.115, 0.12), (0.37, 0.09, 0.105, 0.105), (0.49, 0.085, 0.065, 0.065), (0.54, 0.08, 0.03, 0.03)],
    bodycol=roller_body,
    beak=[(0.50, 0.08, 0.04, 0.035), (0.6, 0.072, 0.024, 0.024), (0.68, 0.06, 0.004, 0.004)],
    beakcol=lambda r, p: lin('#1c1a18'),
    eye=(0.07, 0.43, 0.115, 0.018), eyecol='#1a120c',
    tailbase=(0, -0.38, 0.01),
    tail=[(a * 0.06, 0.4 - abs(a) * 0.004, 0.05, roller_tail, -0.05) for a in range(-4, 5)],
    wing=dict(span=0.95, wrist=0.42, root_x=0.1, root_y=0.14, root_z=0.06, thick=0.035,
              le=lambda s: 0.12 + 0.03 * math.sin(math.pi * s), chord=lambda s: 0.38 * (1 - 0.45 * s) * (1 - 0.7 * ss(0.82, 1.0, s)) + 0.01,
              serr=lambda s: 0.1 if s > 0.4 else 0.04, col=roller_wing, sweep=0.06, lift=0.02),
)

# ---------------------------------------------------------------- Greater Flamingo
def flam_body(p):
    c = mix(lin('#f3cfd0'), lin('#efb7bc'), ss(0.0, 0.6, p.y))
    c = mix(c, lin('#f6e0df'), ss(0.2, -0.3, p.y) * (1 - dors(p, 0.0)))
    return grain(c, p, 0.08)

def flam_wing(s, v, p):
    cc = cc_of(v)
    c = mix(lin('#e9677d'), lin('#f08a96'), ss(0.0, 0.4, s))
    c = mix(c, lin('#101010'), ss(0.38, 0.55, cc))
    c = mix(c, lin('#0c0c0c'), ss(0.48, 0.58, s))
    if under(v):
        c = mix(c, lin('#ee5f78'), 0.5 * (1 - ss(0.3, 0.55, cc)) * (1 - ss(0.45, 0.6, s)))
    return grain(c, p, 0.08, 50)

FLAMINGO = dict(
    name='flamingo', flap=28, bias=4, hand=0.5, bob=0.6, rough=0.8,
    body=[(-0.46, 0.0, 0.02, 0.02), (-0.34, 0.01, 0.09, 0.07), (-0.1, 0.0, 0.14, 0.13), (0.12, 0.02, 0.13, 0.13),
          (0.26, 0.04, 0.06, 0.06), (0.46, 0.05, 0.034, 0.034), (0.8, 0.05, 0.03, 0.03), (1.05, 0.06, 0.033, 0.033),
          (1.15, 0.07, 0.055, 0.05), (1.22, 0.07, 0.04, 0.035)],
    bodycol=flam_body,
    beak=[(1.21, 0.07, 0.036, 0.032), (1.29, 0.066, 0.031, 0.027), (1.35, 0.045, 0.023, 0.02), (1.39, 0.015, 0.013, 0.012), (1.41, -0.005, 0.003, 0.003)],
    beakcol=lambda r, p: mix(lin('#f1b9c0'), lin('#121212'), ss(0.45, 0.55, r)),
    eye=(0.045, 1.16, 0.085, 0.009), eyecol='#d9c35a',
    legs=dict(x=0.035, col='#e8768f', path=[(-0.1, -0.08, 0.013), (-0.5, -0.1, 0.012), (-0.56, -0.1, 0.019), (-1.0, -0.12, 0.01), (-1.1, -0.125, 0.026), (-1.16, -0.125, 0.004)]),
    tailbase=(0, -0.36, 0.01),
    tail=[(a * 0.06, 0.18, 0.045, lambda r, v, p: lin('#f1c0c4'), -0.05) for a in range(-3, 4)],
    wing=dict(span=0.92, wrist=0.42, root_x=0.1, root_y=0.12, root_z=0.05, thick=0.03,
              le=lambda s: 0.12 + 0.02 * math.sin(math.pi * s), chord=lambda s: 0.34 * (1 - 0.5 * s) * (1 - 0.6 * ss(0.85, 1, s)) + 0.01,
              serr=lambda s: 0.08, col=flam_wing, sweep=0.08, lift=0.02),
)

# ---------------------------------------------------------------- Black Kite
def kite_body(p):
    c = mix(lin('#4b3526'), lin('#5c4330'), 1 - dors(p, 0.0))
    c = mix(c, lin('#8c7258'), ss(0.26, 0.4, p.y))
    st = 0.5 + 0.5 * math.sin(p.y * 120 + p.x * 30)
    c = mix(c, lin('#7a5d44'), 0.3 * st * (1 - dors(p, 0.0)))
    return grain(c, p, 0.15)

def kite_wing(s, v, p):
    cc = cc_of(v)
    c = mix(lin('#5a4130'), lin('#3a2a1f'), ss(0.3, 0.7, cc))
    c = mix(c, lin('#24190f'), ss(0.5, 0.75, s))
    if not under(v):
        c = mix(c, lin('#9a7c5c'), 0.45 * (1 - ss(0.1, 0.4, cc)) * (1 - ss(0.25, 0.5, s)) * ss(0.05, 0.2, s))
    else:
        c = mix(c, lin('#a8957c'), 0.55 * ss(0.5, 0.58, s) * (1 - ss(0.7, 0.78, s)))
    bars = 0.5 + 0.5 * math.sin(p.x * 90)
    c = shade(c, -0.12 * bars * ss(0.35, 0.9, cc))
    return grain(c, p, 0.12, 60)

def kite_tail(r, v, p):
    c = mix(lin('#6a4e38'), lin('#4a3626'), r)
    return shade(c, -0.15 * (0.5 + 0.5 * math.sin(r * 60)))

KITE = dict(
    name='kite', flap=20, bias=9, hand=0.5, bob=0.5,
    body=[(-0.5, 0.0, 0.02, 0.02), (-0.36, 0.01, 0.08, 0.065), (-0.12, 0.0, 0.14, 0.13), (0.1, 0.02, 0.145, 0.14),
          (0.27, 0.06, 0.1, 0.105), (0.39, 0.09, 0.09, 0.09), (0.49, 0.085, 0.06, 0.06), (0.53, 0.08, 0.03, 0.03)],
    bodycol=kite_body,
    beak=[(0.49, 0.085, 0.04, 0.035), (0.56, 0.085, 0.028, 0.03), (0.61, 0.07, 0.016, 0.02), (0.635, 0.045, 0.004, 0.006)],
    beakcol=lambda r, p: mix(lin('#d9b13d'), lin('#151210'), ss(0.25, 0.4, r)),
    eye=(0.06, 0.44, 0.105, 0.016), eyecol='#2a1a0c',
    tailbase=(0, -0.36, 0.01),
    tail=[(a * 0.045, 0.44 + abs(a) * 0.018, 0.05, kite_tail, -0.04) for a in range(-4, 5)],
    wing=dict(span=1.28, wrist=0.4, root_x=0.1, root_y=0.15, root_z=0.06, thick=0.03,
              le=lambda s: 0.13 + 0.05 * math.sin(math.pi * s * 0.85), chord=lambda s: 0.38 * (1 - 0.2 * s) * (1 - 0.75 * ss(0.72, 0.95, s)) + 0.01,
              serr=lambda s: 0.06, col=kite_wing, sweep=0.1, lift=0.05,
              fingers=dict(n=6, len=0.3, w=0.024, spread=0.7, inset=0.2, curl=0.12, col=lambda r: mix(lin('#2a1d14'), lin('#120c08'), r))),
)

# ---------------------------------------------------------------- Asian Koel (male)
def koel_body(p):
    c = lin('#121419')
    sheen = 0.5 + 0.5 * math.sin(p.y * 25 + p.z * 30)
    c = mix(c, lin('#1d2a48'), 0.4 * sheen * dors(p, 0.0))
    return grain(c, p, 0.25)

def koel_wing(s, v, p):
    c = mix(lin('#14171e'), lin('#1c2540'), 0.35 * (0.5 + 0.5 * math.sin(s * 20 + cc_of(v) * 6)))
    return grain(c, p, 0.25, 50)

KOEL = dict(
    name='koel', flap=34, bias=6, hand=0.6, rough=0.42,
    body=[(-0.46, 0.0, 0.02, 0.02), (-0.34, 0.01, 0.07, 0.06), (-0.12, 0.0, 0.13, 0.12), (0.08, 0.01, 0.135, 0.135),
          (0.24, 0.05, 0.095, 0.1), (0.35, 0.08, 0.085, 0.085), (0.45, 0.075, 0.055, 0.055), (0.5, 0.07, 0.025, 0.025)],
    bodycol=koel_body,
    beak=[(0.46, 0.074, 0.032, 0.03), (0.54, 0.072, 0.022, 0.022), (0.6, 0.06, 0.004, 0.004)],
    beakcol=lambda r, p: lin('#b9c58f'),
    eye=(0.06, 0.4, 0.1, 0.016), eyecol='#c2241b',
    tailbase=(0, -0.34, 0.01),
    tail=[(a * 0.04, 0.62 - abs(a) * 0.035, 0.045, lambda r, v, p: grain(lin('#14171d'), p, 0.2), -0.02) for a in range(-4, 5)],
    wing=dict(span=0.9, wrist=0.38, root_x=0.09, root_y=0.12, root_z=0.05, thick=0.03,
              le=lambda s: 0.11 + 0.02 * math.sin(math.pi * s), chord=lambda s: 0.32 * (1 - 0.55 * s) * (1 - 0.6 * ss(0.8, 1, s)) + 0.01,
              serr=lambda s: 0.07, col=koel_wing, sweep=0.22, lift=0.02),
)

# ---------------------------------------------------------------- House Sparrow (male)
def sparrow_body(p):
    d = dors(p, 0.02)
    c = mix(lin('#c9c6bd'), lin('#8a5b33'), d)
    st = 0.5 + 0.5 * math.sin(p.x * 110 + p.y * 35)
    c = mix(c, lin('#2a1c12'), 0.45 * st * d * (1 - ss(0.2, 0.3, p.y)))
    c = mix(c, lin('#7b7e80'), ss(0.28, 0.36, p.y) * ss(0.09, 0.15, p.z))
    c = mix(c, lin('#8b4a24'), ss(0.24, 0.3, p.y) * ss(0.04, 0.1, p.z) * (1 - ss(0.13, 0.16, p.z)) * ss(0.05, 0.09, abs(p.x)))
    c = mix(c, lin('#dcd9cf'), ss(0.32, 0.38, p.y) * ss(0.07, 0.1, abs(p.x)) * (1 - ss(0.11, 0.14, p.z)) * ss(0.0, 0.05, p.z))
    bib = ss(0.14, 0.24, p.y) * (1 - dors(p, 0.05)) * (1 - ss(0.05, 0.1, abs(p.x)) * 0.6)
    bib += ss(0.36, 0.42, p.y) * (1 - ss(-0.0, 0.05, p.z)) * 0.8
    c = mix(c, lin('#1a1816'), min(1.0, bib))
    return grain(c, p, 0.12)

def sparrow_wing(s, v, p):
    cc = cc_of(v)
    c = mix(lin('#8c4c25'), lin('#3c2b1e'), ss(0.35, 0.6, cc))
    c = mix(c, lin('#f0ebdf'), (1 - ss(0.0, 0.08, abs(cc - 0.28))) * (1 - ss(0.35, 0.45, s)) * (0 if under(v) else 1))
    c = mix(c, lin('#2e2218'), ss(0.45, 0.6, s) * ss(0.2, 0.4, cc))
    edge = 0.5 + 0.5 * math.sin(s * 70)
    c = mix(c, lin('#b48a5a'), 0.25 * edge * ss(0.6, 0.9, cc))
    if under(v):
        c = mix(c, lin('#b9b2a5'), 0.5)
    return grain(c, p, 0.1, 70)

SPARROW = dict(
    name='sparrow', flap=52, bias=2, hand=0.6, bob=1.3,
    body=[(-0.42, 0.0, 0.02, 0.02), (-0.32, 0.01, 0.09, 0.075), (-0.12, 0.0, 0.17, 0.16), (0.08, 0.02, 0.18, 0.18),
          (0.22, 0.06, 0.15, 0.15), (0.32, 0.09, 0.14, 0.135), (0.42, 0.085, 0.09, 0.085), (0.47, 0.08, 0.04, 0.04)],
    bodycol=sparrow_body,
    beak=[(0.43, 0.08, 0.045, 0.045), (0.5, 0.076, 0.026, 0.026), (0.56, 0.07, 0.004, 0.004)],
    beakcol=lambda r, p: lin('#1a1a1c'),
    eye=(0.085, 0.38, 0.12, 0.018), eyecol='#120c08',
    tailbase=(0, -0.32, 0.015),
    tail=[(a * 0.05, 0.3 + abs(a) * 0.008, 0.05, lambda r, v, p: grain(mix(lin('#5a4030'), lin('#3a2a1e'), r), p, 0.1), 0.02) for a in range(-4, 5)],
    wing=dict(span=0.78, wrist=0.4, root_x=0.12, root_y=0.12, root_z=0.07, thick=0.04,
              le=lambda s: 0.11 + 0.03 * math.sin(math.pi * s), chord=lambda s: 0.36 * (1 - 0.4 * s) * (1 - 0.65 * ss(0.8, 1, s)) + 0.01,
              serr=lambda s: 0.1 if s > 0.4 else 0.05, col=sparrow_wing, sweep=0.05, lift=0.02),
)

# ---------------------------------------------------------------- Indian Peafowl (male)
def pea_body(p):
    blue = lin('#1c4fb0'); blue2 = lin('#2b67c4'); green = lin('#2f6b45'); dark = lin('#141c24')
    d = dors(p, 0.02)
    c = mix(blue, blue2, 0.5 + 0.5 * math.sin(p.y * 30 + p.z * 20))
    back = ss(0.12, -0.05, p.y) * d
    sc_ = 0.5 + 0.5 * math.sin(p.x * 120) * math.sin(p.y * 120)
    c = mix(c, mix(green, lin('#c8a23c'), 0.35 * sc_), back)
    c = mix(c, dark, ss(0.0, -0.2, p.y) * (1 - d))
    face = ss(0.42, 0.48, p.y) * ss(0.05, 0.08, abs(p.x))
    c = mix(c, lin('#f2f2ee'), 0.7 * face * (1 - ss(0.1, 0.14, p.z)))
    return grain(c, p, 0.12)

def pea_wing(s, v, p):
    cc = cc_of(v)
    bars = 0.5 + 0.5 * math.sin(p.y * 140 + p.x * 20)
    c = mix(lin('#cdb58a'), lin('#2a2219'), bars * 0.85)
    c = mix(c, lin('#1f3d6e'), ss(0.2, 0.4, cc) * (1 - ss(0.4, 0.55, s)))
    c = mix(c, lin('#a4532a'), ss(0.42, 0.55, s))
    c = mix(c, lin('#7a3b1d'), ss(0.85, 1.0, s) * ss(0.4, 0.8, cc))
    return grain(c, p, 0.1, 50)

def pea_train(r, v, p):
    lat = math.cos(2 * math.pi * v)
    d = math.hypot((r - 0.86) / 0.075, lat / 0.95)
    base = mix(lin('#3d6e2f'), lin('#8a8a35'), 0.5 + 0.5 * math.sin(r * 90))
    base = mix(lin('#4a5e2a'), base, ss(0.0, 0.3, r))
    if d < 1.2:
        if d < 0.32:
            c = lin('#0b1a5e')
        elif d < 0.5:
            c = mix(lin('#1a8f9a'), lin('#2b6fb0'), (d - 0.32) / 0.18)
        elif d < 0.72:
            c = mix(lin('#b27c34'), lin('#d9a74a'), (d - 0.5) / 0.22)
        elif d < 0.95:
            c = mix(lin('#3f8a44'), lin('#6d9a3a'), (d - 0.72) / 0.23)
        else:
            c = mix(lin('#8a6a2a'), base, (d - 0.95) / 0.25)
        return c
    return grain(base, p, 0.12, 80)

PEAFOWL = dict(
    name='peafowl', flap=40, bias=8, hand=0.55, bob=1.0, tailcurl=-0.05,
    body=[(-0.5, -0.01, 0.03, 0.03), (-0.36, 0.0, 0.11, 0.09), (-0.12, 0.0, 0.18, 0.17), (0.12, 0.03, 0.16, 0.16),
          (0.28, 0.08, 0.075, 0.08), (0.44, 0.12, 0.05, 0.055), (0.52, 0.13, 0.06, 0.06), (0.6, 0.125, 0.04, 0.04), (0.64, 0.12, 0.02, 0.02)],
    bodycol=pea_body,
    beak=[(0.6, 0.12, 0.03, 0.025), (0.67, 0.115, 0.018, 0.016), (0.72, 0.105, 0.003, 0.003)],
    beakcol=lambda r, p: lin('#bfae98'),
    eye=(0.045, 0.56, 0.145, 0.012), eyecol='#120c08',
    crest=(0.0, 0.55, 0.175, 9, 0.1),
    tailbase=(0, -0.4, 0.02),
    tail=[(a * 0.035, 1.55 - abs(a) * 0.07 + (a % 3) * 0.06, 0.055, pea_train, 0.06) for a in range(-7, 8)] +
         [(a * 0.05, 1.15 - abs(a) * 0.05, 0.05, pea_train, 0.1) for a in range(-5, 6)],
    wing=dict(span=0.95, wrist=0.42, root_x=0.12, root_y=0.16, root_z=0.07, thick=0.04,
              le=lambda s: 0.14 + 0.03 * math.sin(math.pi * s), chord=lambda s: 0.42 * (1 - 0.35 * s) * (1 - 0.6 * ss(0.82, 1, s)) + 0.01,
              serr=lambda s: 0.08, col=pea_wing, sweep=0.04, lift=0.02),
)

SPECIES = dict(roller=ROLLER, flamingo=FLAMINGO, kite=KITE, koel=KOEL, sparrow=SPARROW, peafowl=PEAFOWL)


# ---------------------------------------------------------------------------
# Final model details (applied on top of the base builder)
# ---------------------------------------------------------------------------

# 1. Layered flight feathers: a thinner wing "slab" plus individual secondaries
#    (inner wing) and primaries (outer wing) along the trailing edge.
_wing_part_base = wing_part

def wing_part(B, s0, s1, span, le, chord, thick, colfn, serr, nS=26, nC=7, sign=1, off=Vector((0, 0, 0)), sweep=0.0, lift=0.0):
    _wing_part_base(B, s0, s1, span, le, lambda s: chord(s) * 0.6, thick, colfn, lambda s: 0, nS, nC, sign, off, sweep, lift)
    kind = 'sec' if s0 < 1e-6 else 'prim'
    n = 13 if kind == 'sec' else 10
    for i in range(n):
        u = (i + 0.5) / n
        s = s0 + (s1 - s0) * u
        c = chord(s)
        yb = le(s) - sweep * s * s - c * 0.42
        base = Vector((sign * s * span, yb, lift * s * s + (0.003 if i % 2 else -0.003))) - off
        sp_ = (s1 - s0) * span / n
        if kind == 'sec':
            yaw = sign * 0.06 * u; L = c * 0.62; w = sp_ * 0.62
        else:
            yaw = sign * (0.12 + 1.0 * u ** 1.5); L = span * (0.17 + 0.1 * math.sin(math.pi * min(1.0, u * 1.15))); w = sp_ * 0.6
        feather(B, base, yaw, 0.03, L, w, 0.005, (lambda r, v, p, sv=s: colfn(sv, 0.28 + 0.22 * r, p)), st=8, curl=0.02, tip=0.4)

# 2. Peacock train: round eye-spots ("ocelli") where each feather is widest.
def pea_train(r, v, p):
    lat = math.cos(2 * math.pi * v)
    d = math.hypot((r - 0.84) / 0.05, lat / 0.95)
    base = mix(lin('#3e6f33'), lin('#6f8a3a'), 0.5 + 0.5 * math.sin(r * 40))
    base = mix(lin('#4d5f2c'), base, ss(0.0, 0.3, r))
    if d < 1.3:
        if d < 0.36: return lin('#0a1450')
        if d < 0.55: return mix(lin('#13909c'), lin('#2a6fbd'), (d - 0.36) / 0.19)
        if d < 0.76: return mix(lin('#c08a36'), lin('#e2b450'), (d - 0.55) / 0.21)
        if d < 1.0: return mix(lin('#3c9046'), lin('#79a83c'), (d - 0.76) / 0.24)
        return mix(lin('#8a6a2a'), base, (d - 1.0) / 0.3)
    return grain(base, p, 0.1, 80)

# 3. Peacock train: 38 feathers of staggered length so eye-spots spread over the train.
def _peafowl_train():
    tail = []
    N = 38
    for i in range(N):
        u = i / (N - 1)
        L = 1.62 - 1.0 * ((i * 7) % N) / (N - 1)
        yaw = (u - 0.5) * 0.62 * (0.55 + 0.45 * L / 1.62)
        pitch = 0.035 + 0.07 * (L / 1.62)
        tail.append((yaw, L, 0.085, pea_train, pitch))
    tail.sort(key=lambda t: -t[1])
    return tail
PEAFOWL['tail'] = _peafowl_train()

# 4. Higher feather resolution for the train only.
_feather_base = feather

def feather(B, base, yaw, pitch, length, width, thick, colfn, **kw):
    if colfn is pea_train:
        kw['st'] = 56; kw['n'] = 12; kw['tip'] = 0.1
    return _feather_base(B, base, yaw, pitch, length, width, thick, colfn, **kw)

# 5. Make "Col" the active colour attribute so the glTF exporter writes the real
#    vertex colours (without this the exported COLOR_0 is plain white).
def fixcols():
    for o in bpy.data.objects:
        if o.type != 'MESH':
            continue
        ca = o.data.color_attributes
        if 'Col' in ca:
            ca.active_color = ca['Col']
            idx = list(ca).index(ca['Col'])
            for attr in ('render_color_index', 'active_color_index'):
                try:
                    setattr(ca, attr, idx)
                except Exception:
                    pass


def export_glb_to(name, out_dir):
    data = export_glb(name)
    path = os.path.join(out_dir, name + '.glb')
    with open(path, 'wb') as fh:
        fh.write(data)
    return path, len(data)


def main():
    import sys
    argv = sys.argv[sys.argv.index('--') + 1:] if '--' in sys.argv else []
    here = os.path.dirname(os.path.abspath(__file__)) if '__file__' in globals() else os.getcwd()
    out_dir = argv[0] if argv else os.path.join(here, 'models')
    os.makedirs(out_dir, exist_ok=True)
    for name, sp in SPECIES.items():
        build_bird(sp)
        fixcols()
        path, size = export_glb_to(name, out_dir)
        print(f'{name}: {size:,} bytes -> {path}')


if __name__ == '__main__':
    main()
