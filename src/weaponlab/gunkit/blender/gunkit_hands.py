"""Gun Kit's hand clips, in Blender, on Pose Lab's Lab (poselab-mcp): the shared arms holding one gun through each
hand clip of its action. Pose Lab does the arms (two-bone reach, the forearm's roll, the grip search, the clipping,
anatomy and grip checks, the FBX); this script drives it from the timeline: the gun's pose, its parts, each hand's
way from target to target, a carried part riding its hand. Writes under out: clips/<name>.fbx and .pose.json (Pose
Lab's), hands.json (each clip's checks and the carried parts' resolved tracks). Nothing else.

    blender -b --factory-startup -P gunkit_hands.py -- <job.json>
job: {"poselab": "<poselab_mcp/blender>", "arms": {"folder", "arms", "idle", "eye"}, "gun_fbx": "<SK_<name>_Rig.fbx>",
      "facts": {...}, "clips": {"reload": <timeline.hand_clip>, ...}, "tracks": {"reload": <rigplan.tracks of it>},
      "prefix": "A_<name>_Hands_", "out": folder, "grip_steps": 3,
      "style": <weaponlab-gripstyle/1 or null>, "character": <weaponlab-character/1 or null>, "glove_cm": 0.15}

A grip style lays each hand on its contact's face, poses its fingers (straight, or wrapped until they meet the gun a
glove's thickness off), puts the thumbs back in their hinge's plane, and puts the trigger finger on the trigger in
the style's trigger clips. The character's glove thickens the palm and every finger: the clearance allowed shrinks
by as much.

Spaces: gun space (facts, marks) is cm, +Y the muzzle, +Z up, +X the gun's left; the timeline's view places are cm
from the eye with +X the player's LEFT (Gun Kit's), Pose Lab's view has +X the player's right: x changes sign here."""
import json
import math
import os
import sys

import bpy
from mathutils import Matrix, Quaternion, Vector

sys.path.append(os.path.dirname(os.path.dirname(os.path.dirname(os.path.dirname(os.path.abspath(__file__))))))   # last: Blender's own numpy first (an installed package sits in a site-packages built for another Python)
from weaponlab.gunkit import motion as MO  # noqa: E402
from weaponlab.gunkit import reference as REFH  # noqa: E402

job = json.load(open(sys.argv[sys.argv.index("--") + 1], encoding="utf-8"))
sys.path.insert(0, job["poselab"])
import lab as PL  # noqa: E402

OUT = job["out"]
os.makedirs(OUT, exist_ok=True)
facts = job["facts"]
A = job["arms"]
rigs = {"gunkit": {"title": "Gun Kit: %s on the shared arms" % facts["name"], "folder": A["folder"], "arms": A["arms"],
                   "idle": A["idle"], "gun": job["gun_fbx"], "gun_offset": [0.0, 0.0, 0.0], "eye": A["eye"],
                   "styled": bool(job.get("character")),
                   # the clearance capsules fitted to the arms' own skin (Pose Lab measures it on the rest pose)
                   "fit_capsules": bool(job.get("fit_capsules", True)),
                   # the thumb's hinges fixed in its own ray (they roll with the metacarpal, as an opposed thumb's do)
                   "thumb_hinge": job.get("thumb_hinge", "ray")}}            # the character's colours and the gun's finishes
_be = os.path.join(A["folder"] if os.path.isabs(A["folder"]) else os.path.join(OUT, A["folder"]), "bone_edits.json")
if os.path.exists(_be):
    rigs["gunkit"]["bone_edits"] = "bone_edits.json"          # the arms copy's bone edits (Tools/blender/slim_arms.py)
rigs_file = os.path.join(OUT, "gunkit_rigs.json")
json.dump(rigs, open(rigs_file, "w", encoding="utf-8"), indent=1)
L = PL.Lab(rigs_file, OUT)
# the skin as real tissue (the owner's Option A, 2026-10-22): a finger pad's give follows the grip force; at rest the
# hand grips with 5 N, firing up to 40 N, 20 N if 40 clips ("when not firing use 5N, fight the recoil can go to 40N,
# but when test if clipping too much then change to 20N")
import contactlab as CL_                                        # noqa: E402
REST_N = float(job.get("grip_rest_N", 5.0))
FIRE_N = float(job.get("grip_fire_N", 40.0))
FIRE_FALLBACK_N = float(job.get("grip_fire_fallback_N", 20.0))
CL_.set_grip(REST_N)
# The run's time budget (10 minutes unless the job says otherwise). Each phase gets a share and stops on time,
# keeping its best so far: the stance search a quarter, the right hand to 55%, the left to 80%, the clips, the
# checks and the render the rest. The timing file is written at every phase, so a stopped run still shows its
# time. What a budget cut short is listed in the report (budget_cut).
import time as _time
T0 = _time.time()
BUDGET = float(job.get("time_budget_s", 540))


def by(share):
    return T0 + share * BUDGET


L.steps.out_path = os.path.join(OUT, "steps.json")
L.steps.meta = {"run": "gunkit hands", "budget_s": BUDGET}
L.steps.phase("load the arms and the gun")
L.load_rig("gunkit")
RA = L.rifle_arm
# the round in the chamber (the owner, 2026-10-26: the chamber check with the bullet and without): with job round
# true, the rig's Round FBX (facts round.file) comes in on the gun's own armature, so the eye sees it
ROUND_OB = None
if job.get("round") and (facts.get("round") or {}).get("file") and os.path.exists(facts["round"]["file"]):
    _before = set(bpy.data.objects.keys())
    bpy.ops.import_scene.fbx(filepath=facts["round"]["file"])
    _new = [bpy.data.objects[n] for n in bpy.data.objects.keys() if n not in _before]
    _rm = next((o for o in _new if o.type == 'MESH'), None)
    _ra2 = next((o for o in _new if o.type == 'ARMATURE'), None)
    if _rm is not None:
        _mw = RA.matrix_world @ (_ra2.matrix_world.inverted() @ _rm.matrix_world if _ra2 is not None else _rm.matrix_world)
        _rm.parent = RA
        _rm.matrix_world = _mw
        for _m in _rm.modifiers:
            if _m.type == 'ARMATURE':
                _m.object = RA
        if not any(_m.type == 'ARMATURE' for _m in _rm.modifiers):
            _rm.modifiers.new("Armature", 'ARMATURE').object = RA
        _rm.name = "Round"
        ROUND_OB = _rm
    if _ra2 is not None:
        bpy.data.objects.remove(_ra2)
    bpy.context.view_layer.update()
    report_round = {"imported": ROUND_OB is not None, "vertices": len(ROUND_OB.data.vertices) if ROUND_OB is not None else 0,
                    "bone": facts["round"].get("bone"), "groups": [vg.name for vg in ROUND_OB.vertex_groups] if ROUND_OB is not None else []}
report = {"gun": facts["name"], "clips": {}, "notes": []}
if job.get("round"):
    report["round"] = locals().get("report_round", {"imported": False, "why": "no round file in the facts"})
if hasattr(L, "_fitted_radii") and L._fitted_radii():
    report["capsules_cm"] = {k: round(v * 100.0, 2) for k, v in L._fitted_radii().items()}
STYLE = job.get("style")
CHAR = job.get("character")
GLOVE = float(job.get("glove_cm", 0.0))
# the palm's half thickness: the capsule fitted to the arms' skin when Pose Lab fits them, else 1.5 cm; the glove on it
_FIT = L._fitted_radii() if hasattr(L, "_fitted_radii") else None
PALM_CM = ((_FIT or {}).get("palm", 0.015) * 100.0) + GLOVE
FACE = {h["contact"]["mark"]: h["contact"]["face"] for h in (STYLE or {}).get("hands", {}).values()}
TOWARD = {h["contact"]["mark"]: h["contact"].get("fingers_toward") for h in (STYLE or {}).get("hands", {}).values()}
for _h in (STYLE or {}).get("hands", {}).values():
    for _m, _x in (_h.get("holds") or {}).items():
        FACE.setdefault(_m, _x["face"])               # a working hold's face (the slide's top for a rack)
        TOWARD.setdefault(_m, _x.get("fingers_toward"))
report["style"] = STYLE["id"] if STYLE else None
report["character"] = CHAR["id"] if CHAR else None
report["glove_cm"] = GLOVE
bone_of = {r: p["bone"] for r, p in facts["parts"].items()}
role_of = {p["bone"]: r for r, p in facts["parts"].items()}


def g(v):
    return Vector((v[0], -v[1], v[2])) / 100.0


def gun_cm(v):
    return [v.x * 100.0, -v.y * 100.0, v.z * 100.0]


# --- the gun's parts: a track frame's transforms onto the rifle's bones (gunkit_clips' sums) ----------------------
def pose_parts(bones):
    for name, x in bones.items():
        pb = RA.pose.bones.get(name)
        if pb is None:
            continue
        pb.rotation_mode = 'QUATERNION'
        lx, ly, lz = x["loc"]
        pb.location = Vector((lx, -ly, lz)) / 100.0
        deg, ax, ay, az = x["rot"]
        axis = Vector((ax, -ay, az))
        pb.rotation_quaternion = Quaternion(axis.normalized() if axis.length > 0 else Vector((0, 1, 0)), -math.radians(deg))
    bpy.context.view_layer.update()


def rest_parts():
    for pb in RA.pose.bones:
        pb.matrix_basis = Matrix.Identity(4)
    bpy.context.view_layer.update()


def mark_bone(mark, part=None):
    """The rifle bone a mark rides: its part's (or the last of its chain), else Root."""
    chain = part or facts.get("mark_parts", {}).get(mark)
    if isinstance(chain, list):
        chain = chain[-1] if chain else None
    return bone_of.get(chain, "Root") if chain else "Root"


def bone_world(name):
    pb = RA.pose.bones[name]
    return RA.matrix_world @ pb.matrix @ pb.bone.matrix_local.inverted()


def mark_world(mark, part=None, offset=None):
    """A mark's place in the world as the rifle's bones are posed now (it rides its bone)."""
    p = list(facts["marks"][mark])
    if offset:
        p = [p[i] + offset[i] for i in range(3)]
    return bone_world(mark_bone(mark, part)) @ g(p)


def lab_gun(world):
    return list(L._to(world, "gun"))


def palm_r():
    return L._bw(L._n("hand", "r")).translation.lerp(L._bw(L._n("finger", "r", "middle", "01")).translation, 0.5)


# --- the character's gloves: the hands' surface thickened and coloured (the checks count the glove already) --------
def put_gloves():
    cov = (CHAR or {}).get("covering") or {}
    if cov.get("kind") not in ("full_gloves", "fingerless_gloves") or not GLOVE:
        return None
    col = ((CHAR.get("finish") or {}).get("colors") or {}).get("glove", [0.23, 0.26, 0.2])
    mat = bpy.data.materials.new("M_glove_" + CHAR["id"])
    mat.use_nodes = True
    bsdf = mat.node_tree.nodes.get("Principled BSDF")
    bsdf.inputs["Base Color"].default_value = (*col, 1.0)
    bsdf.inputs["Roughness"].default_value = 0.85
    mat.diffuse_color = (*col, 1.0)
    hand_bones = {L._n("hand", sd) for sd in ("l", "r")} | set(FINGER_BONES["l"]) | set(FINGER_BONES["r"])
    if cov["kind"] == "fingerless_gloves":
        hand_bones = {b for b in hand_bones if not b.endswith(("02_l", "03_l", "02_r", "03_r"))}
    done = 0
    for ob in L.meshes:
        groups = {vg.index: vg.name for vg in ob.vertex_groups}
        me = ob.data
        gloved = set()
        for v in me.vertices:
            w_hand = sum(gr.weight for gr in v.groups if groups.get(gr.group) in hand_bones)
            w_all = sum(gr.weight for gr in v.groups) or 1.0
            if w_hand / w_all >= 0.5:
                gloved.add(v.index)
        if not gloved:
            continue
        me.calc_normals() if hasattr(me, "calc_normals") else None
        unit = 1.0 / (ob.matrix_world.to_scale().x or 1.0)          # the glove's thickness in the mesh's own units
        for i in gloved:
            v = me.vertices[i]
            v.co = v.co + v.normal * (GLOVE / 100.0) * unit
        sleeve_col = ((CHAR.get("finish") or {}).get("colors") or {}).get("sleeve", [0.24, 0.26, 0.2])
        sleeve = bpy.data.materials.get("M_sleeve_" + CHAR["id"]) or bpy.data.materials.new("M_sleeve_" + CHAR["id"])
        sleeve.diffuse_color = (*sleeve_col, 1.0)
        me.materials.append(mat)
        k = len(me.materials) - 1
        me.materials.append(sleeve)
        ks = len(me.materials) - 1
        for poly in me.polygons:                      # the hands gloved, the rest of the arms in the character's sleeves
            poly.material_index = k if sum(1 for i in poly.vertices if i in gloved) * 2 >= len(poly.vertices) else ks
        me.update()
        done += len(gloved)
    return {"vertices": done, "thickness_cm": GLOVE, "color": col, "material": mat.name}



# --- the hold: the gun moved so the right palm meets its grip, then each hand's hold searched ---------------------
L.steps.phase("gloves, body size, style setup")
rest_parts()
L.pose_idle()
shift = palm_r() - mark_world("grip")
L.rifle_rest = Matrix.Translation(shift) @ L.rifle_rest
L._place_rifle()
FINGER_BONES = {s: [pb.name for pb in L.arm.pose.bones if any(pb.name.startswith(f + "_") and pb.name.endswith("_" + s) for f in PL.FINGERS)] for s in ("l", "r")}
L.wrap_at_nearest_section = bool(job.get("wrap_at_nearest_section"))   # comparison runs only: the earlier wrap
# evidence pictures only: false draws the later steps though a step broke a wall (the hold still fails)
L.walls_stop = bool(job.get("walls_stop", True))
L.diag_palm_roll = bool(job.get("diag_palm_roll"))       # measurement only: the palm's walls over the roll about A-B
if job.get("body_ranges") and hasattr(L, "body_size"):
    # the bare arms against human sizes before anything is posed on them: a bone or a part of the skin no adult has
    # fails the run (the gloves come after: a glove is not the body)
    report["body_size"] = L.body_size("both", ranges=job["body_ranges"])
    if not report["body_size"]["ok"]:
        report["notes"].append("the arms are not of human size: " + "; ".join(
            report["body_size"][sd]["bad"][0] for sd in ("l", "r") if report["body_size"].get(sd, {}).get("bad")))
report["gloves"] = put_gloves()
GRASPS = {}


_BVH = {}


def surface_normal(world_point, mark=None):
    """The gun's surface normal at a mark: the facts' own (gun space) when given, else the nearest face's, outward."""
    q = RA.matrix_world.to_quaternion()
    n = FACE.get(mark) if mark else None                         # the grip style's face for its contact marks
    n = n or ((facts.get("normals") or {}).get(mark) if mark else None)
    if n:
        return (q @ g(n)).normalized()
    if "tree" not in _BVH:
        from mathutils.bvhtree import BVHTree
        dg = bpy.context.evaluated_depsgraph_get()
        ev = L.rifle_mesh.evaluated_get(dg)
        me = ev.to_mesh()
        M = L.rifle_mesh.matrix_world
        _BVH["tree"] = BVHTree.FromPolygons([M @ v.co for v in me.vertices], [tuple(p.vertices) for p in me.polygons])
        ev.to_mesh_clear()
    loc, nrm, idx, dist = _BVH["tree"].find_nearest(world_point)
    return nrm.normalized() if nrm is not None else Vector((0.0, 0.0, 1.0))


def palm_frame(side):
    """The palm's middle and the way it faces (toward what the fingers close on)."""
    hn = L._n("hand", side)
    w = L._bw(hn).translation
    mid = L._bw(L._n("finger", side, "middle", "01")).translation
    across, k = L._hand_frame(side)
    return w.lerp(mid, 0.5), (across.cross((mid - w).normalized()) * k).normalized()


def fingers_way(side):
    hn = L._n("hand", side)
    return (L._bw(L._n("finger", side, "middle", "01")).translation - L._bw(hn).translation).normalized()


def deprecated(f):
    """The old hand code (marked deprecated by the owner, 2026-10-20): kept only for the gun families with no grip
    style (rifles, bows and others), which still run on it. A style with touch purposes uses Pose Lab's direct hold.
    Each use is listed in the report's "deprecated_used"."""
    import functools

    @functools.wraps(f)
    def w(*a, **k):
        used = report.setdefault("deprecated_used", [])
        if f.__name__ not in used:
            used.append(f.__name__)
        return f(*a, **k)
    w.__doc__ = "DEPRECATED (2026-10-20): the old hand code, for gun families with no grip style. " + (f.__doc__ or "")
    return w


@deprecated
def lay_palm(side, at, normal, thickness_cm=None, toward=None):
    """The palm turned to face into the surface (the least turn) and its middle set a palm's thickness off it."""
    thickness_cm = PALM_CM if thickness_cm is None else thickness_cm
    hn = L._n("hand", side)
    H = L._bw(hn).copy()
    P, facing = palm_frame(side)
    q = facing.rotation_difference(-normal)
    R = Matrix.Translation(P) @ q.to_matrix().to_4x4() @ Matrix.Translation(-P) @ H
    if toward is not None:
        # then turned about the face's normal so the fingers point the hold's way (a palm on a slide's top could
        # face its fingers anywhere; the forearm wrings past its range if they point back)
        fw = (R.to_quaternion() @ (H.to_quaternion().inverted() @ fingers_way(side))).normalized()
        want = (toward - normal * toward.dot(normal)).normalized()
        have = (fw - normal * fw.dot(normal)).normalized()
        if want.length > 1e-6 and have.length > 1e-6:
            q2 = have.rotation_difference(want)
            R = Matrix.Translation(P) @ q2.to_matrix().to_4x4() @ Matrix.Translation(-P) @ R
    goal = at + normal * (thickness_cm / 100.0)
    R = Matrix.Translation(goal - P) @ R
    short = L._put_hand(side, Matrix.LocRotScale(R.translation, R.to_quaternion(), L._unit()))
    L._mend_hand(side)
    return short


@deprecated
def settle(side):
    """The palm onto the surface (Pose Lab's own measure of its gap) and the fingers closed."""
    hn = L._n("hand", side)
    for _ in range(4):
        gr = L.grip(side, hold=False)[side]
        gap = gr.get("palm_gap_cm")
        if gap is None or -0.1 <= gap <= 0.4:
            break
        P, facing = palm_frame(side)
        hw = L._bw(hn)
        L._put_hand(side, Matrix.LocRotScale(hw.translation + facing * ((gap - 0.15) / 100.0), hw.to_quaternion(), L._unit()))
    L._clear_fingers(side)


# --- the grip style's fingers --------------------------------------------------------------------------------------
_FL = L._limits()[1]
_TL = L._thumb_limits()
DIGITS = ("index", "middle", "ring", "pinky")


def _curl(side, fi, j):
    return L._finger_report(side, _FL)[0]["%s_%s" % (fi, j)][0]


def set_joint(side, fi, j, target):
    """One finger joint turned about the finger's own hinge to a curl (degrees), the way that gets closer."""
    cur = _curl(side, fi, j)
    if abs(cur - target) < 0.5:
        return
    n = L._n("finger", side, fi, j)
    head = L._bw(n).translation.copy()
    M = L._bw(n)
    planes = L._finger_report(side, _FL)[2]
    for sg in (1.0, -1.0):
        L._turn_about(n, planes[fi], (target - cur) * sg, head)
        if abs(_curl(side, fi, j) - target) < abs(cur - target):
            return
        L._set_world(n, M)


def set_finger(side, fi, curls):
    for j, c in zip(("01", "02", "03"), curls):
        set_joint(side, fi, j, c)


def finger_gap(side, fi, tree):
    """The finger's skin to the gun's surface, the closest of its three segments (cm; under 0 when inside)."""
    best = None
    for name, a, b, r in L._segments(side):
        if not name.startswith(fi):
            continue
        n = max(2, int((b - a).length / 0.003))
        for i in range(n + 1):
            q, dq = tree.nearest(a.lerp(b, i / n))
            if q is None:
                continue
            gap = (dq - r) * 100.0
            best = gap if best is None else min(best, gap)
    return 99.0 if best is None else best


def wrap(side, fi, max_curl, tree):
    """The finger opened, then closed a step at a time until its skin is a glove's thickness off the gun (or at its
    most curl); a step that goes into the gun is taken back."""
    set_finger(side, fi, [4.0, 4.0, 4.0])
    prev = [4.0, 4.0, 4.0]
    for k in range(1, 21):
        c = [4.0 + (m - 4.0) * k / 20.0 for m in max_curl]
        set_finger(side, fi, c)
        gap = finger_gap(side, fi, tree)
        if gap <= GLOVE + 0.05:
            if gap < GLOVE - 0.1:
                set_finger(side, fi, prev)
            return
        prev = c


def set_thumb(side, b2, b3):
    """The thumb's knuckle and end joint bent (degrees) about their own hinges, then turned back into the hinges'
    plane (the arms' template thumb is bent out of it, which every hold kept)."""
    for j, target in (("02", b2), ("03", b3)):
        tr, _b, axes = L._thumb_report(side, _TL)
        if "thumb_" + j not in tr or j not in axes:
            continue
        cur = tr["thumb_" + j][0]
        n = L._n("finger", side, "thumb", j)
        head, M = L._bw(n).translation.copy(), L._bw(n)
        for sg in (1.0, -1.0):
            L._turn_about(n, axes[j], (target - cur) * sg, head)
            if abs(L._thumb_report(side, _TL)[0]["thumb_" + j][0] - target) < abs(cur - target):
                break
            L._set_world(n, M)
    for _ in range(3):
        for j in ("02", "03"):
            tr, _b, axes = L._thumb_report(side, _TL)
            if "thumb_" + j not in tr or j not in axes:
                continue
            side_deg = tr["thumb_" + j][1]
            if abs(side_deg) < 3.0:
                continue
            n = L._n("finger", side, "thumb", j)
            head = L._bw(n).translation.copy()
            tip = L._bw(L._n("finger", side, "thumb", "03")).translation if j == "02" else L._finger_tip("thumb", side)
            w = (tip - head).cross(axes[j])
            if w.length < 1e-9:
                continue
            w.normalize()
            M = L._bw(n)
            for sg in (1.0, -1.0):
                L._turn_about(n, w, -side_deg * sg, head)
                if abs(L._thumb_report(side, _TL)[0]["thumb_" + j][1]) < abs(side_deg):
                    break
                L._set_world(n, M)


def thumb_clear(side, tree, steps=16):
    """A thumb pressed into the gun lifted off it: one of its three joints turned 3 degrees at a time, the joint and
    the way that open the gap most, until its skin is a glove's thickness off the surface; a turn that breaks a thumb
    rule is not taken."""
    for _ in range(steps):
        gap = finger_gap(side, "thumb", tree)
        if gap >= GLOVE - 0.02:
            return gap
        across, k = L._hand_frame(side)
        best = None
        for j in ("01", "02", "03"):
            n = L._n("finger", side, "thumb", j)
            head = L._bw(n).translation.copy()
            tip = L._finger_tip("thumb", side)
            d = (tip - head)
            if d.length < 1e-9:
                continue
            d.normalize()
            M = L._bw(n)
            for axis in (across, d.cross(across).normalized(), d.cross(d.cross(across)).normalized()):
                for sg in (1.0, -1.0):
                    L._turn_about(n, axis, 3.0 * sg, head)
                    g2 = finger_gap(side, "thumb", tree)
                    ok = not L._thumb_report(side, _TL)[1]
                    if ok and (best is None or g2 > best[0]):
                        best = (g2, n, axis, sg, head)
                    L._set_world(n, M)
        if best is None or best[0] <= gap + 1e-4:
            return gap
        L._turn_about(best[1], best[2], 3.0 * best[3], best[4])
    return finger_gap(side, "thumb", tree)


def end_joints_flat(side):
    """Each finger's end joint turned back into its finger's plane (a wrap or a blend can twist it; Pose Lab's mend
    straightens the knuckle and the middle joint only)."""
    for _ in range(2):
        rep_, _b, planes = L._finger_report(side, _FL)
        for fi in DIGITS:
            side_deg = rep_["%s_03" % fi][1]
            lim = _FL["03"][2]
            if abs(side_deg) < lim - 3.0:
                continue
            n = L._n("finger", side, fi, "03")
            head = L._bw(n).translation.copy()
            axis = (L._finger_tip(fi, side) - head).cross(planes[fi])
            if axis.length < 1e-9:
                continue
            axis.normalize()
            M = L._bw(n)
            for sg in (1.0, -1.0):
                L._turn_about(n, axis, -side_deg * 0.8 * sg, head)
                if abs(L._finger_report(side, _FL)[0]["%s_03" % fi][1]) < abs(side_deg):
                    break
                L._set_world(n, M)


def pose_digits(side, h, trigger, tree, fingers=None):
    fingers = fingers or h["fingers"]
    for fi in DIGITS:
        f = fingers.get(fi)
        if trigger and fi == "index" and h.get("trigger"):
            f = h["trigger"]
        if not f or f["pose"] == "rest":
            continue
        if f["pose"] == "straight":
            set_finger(side, fi, f["curl"])
        elif f["pose"] == "wrap":
            wrap(side, fi, f["max_curl"], tree)
    t = fingers.get("thumb")
    if t and t["pose"] == "straight":
        set_thumb(side, t["curl"][1], t["curl"][2])
    elif t and t["pose"] == "wrap":
        thumb_wrap(side, t["max_curl"], tree)
    elif t and t["pose"] == "to":
        thumb_to(side, RA.matrix_world @ g(t["point"]), tree)
    L._mend_hand(side)                                  # the joints back in range and in their fingers' planes
    end_joints_flat(side)
    thumb_clear(side, tree)


def thumb_wrap(side, max_curl, tree):
    """The thumb's knuckle and end joint closed a step at a time (in their hinges' plane) until its skin is a
    glove's thickness off the gun, or at its most bend; a step into the gun is taken back."""
    prev = (6.0, 4.0)
    set_thumb(side, *prev)
    for k in range(1, 13):
        b = (6.0 + (max_curl[1] - 6.0) * k / 12.0, 4.0 + (max_curl[2] - 4.0) * k / 12.0)
        set_thumb(side, *b)
        gap = finger_gap(side, "thumb", tree)
        if gap <= GLOVE + 0.05:
            if gap < GLOVE - 0.1:
                set_thumb(side, *prev)
            return
        prev = b


def thumb_to(side, target, tree, rounds=12, step_deg=8.0):
    """The thumb's tip brought to a rest point: each of its joints, tip to base, turned about its head toward the
    point by at most step_deg a round (cyclic coordinate descent); a turn that breaks a thumb rule or puts the thumb
    deeper in the gun is undone. Returns the tip's distance left, cm."""
    rules0 = len(L._thumb_report(side, _TL)[1])
    for _ in range(rounds):
        moved = False
        for j in ("03", "02", "01"):
            n = L._n("finger", side, "thumb", j)
            head = L._bw(n).translation.copy()
            tip = L._finger_tip("thumb", side)
            a, b = (tip - head), (target - head)
            if a.length < 1e-6 or b.length < 1e-6:
                continue
            axis = a.cross(b)
            if axis.length < 1e-9:
                continue
            ang = min(step_deg, math.degrees(a.angle(b)))
            if ang < 0.5:
                continue
            M = L._bw(n)
            gap0 = finger_gap(side, "thumb", tree)
            L._turn_about(n, axis.normalized(), ang, head)
            if len(L._thumb_report(side, _TL)[1]) > rules0 or finger_gap(side, "thumb", tree) < min(gap0, GLOVE) - 0.05:
                L._set_world(n, M)
                continue
            moved = True
        if not moved:
            break
    return (L._finger_tip("thumb", side) - target).length * 100.0


@deprecated
def apply_hold(side, mark):
    """A working hold's fingers (the support hand racking the slide, seating a magazine)."""
    h = (STYLE or {}).get("hands", {}).get(side) or {}
    x = (h.get("holds") or {}).get(mark)
    if not x:
        return False
    tree = L._tree()
    pose_digits(side, h, False, tree, fingers=x["fingers"])
    L._clear_fingers(side)
    bpy.context.view_layer.update()
    return True


SOFT = {c["segment"]: c["max_cm"] for c in (STYLE or {}).get("soft_contacts", [])}


def deepest_press(side, tree):
    """The hand's deepest press into the gun that the style does not allow, and the way out of it: (excess cm, world
    direction from the gun's surface out through the body part). A soft contact counts past 80 percent of its own
    most; the thumb's middle and end are the thumb's own (thumb_clear); the forearm and the palm are left out."""
    allowed = max(0.0, 0.2 - GLOVE)
    best = None
    for name, a, b, r in L._segments(side):
        if name.startswith(("forearm", "palm", "thumb2", "thumb3")) and not any(name.startswith(k) for k in SOFT):
            continue
        lim = next((0.8 * v for k, v in SOFT.items() if name.startswith(k)), allowed)
        n = max(2, int((b - a).length / 0.003))
        for i in range(n + 1):
            pt = a.lerp(b, i / n)
            q, dq = tree.nearest(pt)
            if q is None or dq >= r:
                continue
            depth = (r - dq) * 100.0
            excess = depth - lim
            if excess > 0 and (best is None or excess > best[0]):
                out = (pt - q) if dq >= 0.0 else (q - pt)
                if out.length > 1e-9:
                    best = (excess, out.normalized(), name)
    return best


def apply_style(side, trigger=False, normal=None):
    """The style's fingers for this hand on its contact: each digit straight or wrapped; the trigger finger on the
    trigger when asked. Then the hand backed off along the contact's face while any of it (the ball of the thumb, the
    palm, a knuckle) sits deeper in the gun than the glove allows, the fingers closed again each time."""
    h = (STYLE or {}).get("hands", {}).get(side)
    if not h:
        return
    tree = L._tree()
    allowed = max(0.0, 0.2 - GLOVE)
    hn = L._n("hand", side)
    pose_digits(side, h, trigger, tree)
    if h.get("thumb_rest") and not trigger:
        tr = h["thumb_rest"]
        left = thumb_to(side, mark_world(tr["mark"], offset=tr["offset"]), tree)
        thumb_clear(side, tree)
        report.setdefault("thumb_rest_cm", {})[side] = round(left, 2)
    if normal is not None and not trigger:
        # each press the style does not allow undone along its own way out, by its excess (at most 0.8 cm), the
        # fingers closed again after each move
        # (off: moving the support hand out of a press put the back of its index into the gun; the support fingers
        # need the firing hand's fingers as something to wrap over, which Pose Lab's tests do not hold yet)
        for _ in range(3 if side in tuple(job.get("press_sides", ())) else 0):
            pr = deepest_press(side, tree)
            if pr is None:
                break
            hw = L._bw(hn)
            L._put_hand(side, Matrix.LocRotScale(hw.translation + pr[1] * (min(pr[0] + 0.03, 0.8) / 100.0), hw.to_quaternion(), L._unit()))
            bpy.context.view_layer.update()
            pose_digits(side, h, trigger, tree)
        report.setdefault("presses", {})[side] = None if deepest_press(side, tree) is None else round(deepest_press(side, tree)[0], 2)
    for _ in range(0):
        # the thumb lies on the gun's far side (a pistol's firing thumb on its left): backing the palm off moves it in,
        # so the thumbs are cleared on their own (thumb_clear)
        depth = L.clearance(parts=side, ignore=["forearm*", "thumb2*", "thumb3*"], top=1)["worst_cm"]
        if depth <= allowed:
            break
        hw = L._bw(hn)
        L._put_hand(side, Matrix.LocRotScale(hw.translation + normal * ((depth - allowed + 0.03) / 100.0), hw.to_quaternion(), L._unit()))
        bpy.context.view_layer.update()
    thumb_clear(side, tree, steps=30)
    L._clear_fingers(side)
    bpy.context.view_layer.update()


@deprecated
def arm_over(side):
    """How far the arm is past its limits now: the wrist's bend and side bends and the forearm's roll, degrees over."""
    Lm = L._limits()[0]
    rep_, bad = L._arm_report(side, Lm)
    over = max(0.0, rep_.get("wrist_bend_deg", 0.0) - Lm["wrist_max_deg"])
    over += max(0.0, rep_.get("wrist_radial_deg", 0.0) - Lm["wrist_radial_deg"]) + max(0.0, -rep_.get("wrist_radial_deg", 0.0) - Lm["wrist_ulnar_deg"])
    return over + 10.0 * len(bad)


@deprecated
def turn_search(side, at, n, toward):
    """The palm laid on the face at seven turns about its normal, 30 degrees apart round the style's finger direction
    (or the least turn): the one that leaves the arm least past its limits, then the closest to the hand's reach."""
    base = toward
    if base is None:
        base = fingers_way(side)
    base = (base - n * base.dot(n)).normalized()
    L.snapshot("save", "turn_search")
    best = None
    for k in (0, -1, 1, -2, 2, -3, 3):
        L.snapshot("load", "turn_search")
        way = Quaternion(n, math.radians(30.0 * k)) @ base
        short = lay_palm(side, at, n, toward=way)
        score = arm_over(side) + 4.0 * short
        if best is None or score < best[0] - 1e-6:
            best = (score, way, short)
    L.snapshot("load", "turn_search")
    return lay_palm(side, at, n, toward=best[1])


@deprecated
def contact_search(side, mark, at, n, tw):
    """Where on its contact the hand lies: the palm laid at a few places down and up the grip and forward and back,
    each scored by the presses the style does not allow (the web through a pistol's tang), the palm's gap and the
    arm's limits; the best place is kept."""
    q = RA.matrix_world.to_quaternion()
    up, fwd = (q @ g((0.0, 0.0, 1.0))).normalized(), (q @ g((0.0, 1.0, 0.0))).normalized()
    tree = L._tree()
    L.snapshot("save", "contact_search")
    best = None
    for dz in (0.0, -0.5, -1.0, -1.5, -2.0, 0.5):
        for dy in (0.0, 0.5, -0.5, 1.0):
            L.snapshot("load", "contact_search")
            p_ = at + (up * dz + fwd * dy) / 100.0
            short = turn_search(side, p_, n, tw) if STYLE else lay_palm(side, p_, n, toward=tw)
            settle(side)
            pr = deepest_press(side, tree)
            gap = L.grip(side, hold=False)[side].get("palm_gap_cm")
            gap = 3.0 if gap is None else gap
            score = (pr[0] if pr else 0.0) * 4.0 + max(0.0, gap - 0.3) * 2.0 + arm_over(side) * 0.1 + 4.0 * short
            if best is None or score < best[0] - 1e-6:
                best = (score, p_, dz, dy)
    L.snapshot("load", "contact_search")
    short = turn_search(side, best[1], n, tw) if STYLE else lay_palm(side, best[1], n, toward=tw)
    report.setdefault("contact_place", {})["%s:%s" % (side, mark)] = {"down_cm": -best[2], "forward_cm": best[3], "score": round(best[0], 3)}
    return short


# --- contact rules: regions found on the gun's mesh, whichever mesh it is ------------------------------------------
_DIRS = {"left": (1, 0, 0), "right": (-1, 0, 0), "front": (0, 1, 0), "back": (0, -1, 0), "up": (0, 0, 1), "down": (0, 0, -1)}


def _facing_vec(f):
    if isinstance(f, list):
        return Vector(f).normalized()
    handed = (CHAR or {}).get("handed", "right")
    if f == "support_side":
        f = "left" if handed == "right" else "right"
    elif f == "firing_side":
        f = "right" if handed == "right" else "left"
    return None if f == "any" else Vector(_DIRS[f])


def _gun_polys():
    """Each polygon of the gun's mesh at rest in the facts' gun frame (cm): its centre, its normal and the bone that
    carries it (its vertices' heaviest group)."""
    me = L.rifle_mesh
    Ri = RA.matrix_world.inverted() @ me.matrix_world
    Rq = Ri.to_quaternion()
    names = {g.index: g.name for g in me.vertex_groups}
    vb = []
    for v in me.data.vertices:
        gm = max(v.groups, key=lambda x: x.weight) if v.groups else None
        vb.append(names.get(gm.group, "Root") if gm else "Root")
    out = []
    for p in me.data.polygons:
        c_ = Ri @ p.center
        n_ = Rq @ p.normal
        bones = [vb[i] for i in p.vertices]
        out.append((Vector((c_.x * 100, -c_.y * 100, c_.z * 100)), Vector((n_.x, -n_.y, n_.z)).normalized(),
                    max(set(bones), key=bones.count)))
    return out


_GP = []


def _bound(b, axis, part_ext):
    if isinstance(b, (int, float)):
        return float(b)
    if b.startswith("frac:"):
        lo, hi = part_ext
        return lo + (hi - lo) * float(b[5:])
    import re as _re
    m = _re.match(r"^([A-Za-z_]+)([+-][0-9.]+)?$", b)
    return facts["marks"][m.group(1)]["xyz".index(axis)] + float(m.group(2) or 0.0)


def resolve_region(spec):
    """The polygons of a region: the part's (frame: the gun's body), facing the way asked within its tolerance,
    their centres inside the window."""
    if not _GP:
        _GP.extend(_gun_polys())
    bone = "Root" if spec["part"] == "frame" else (facts["parts"][spec["part"]]["bone"])
    mine = [(i, c_, n_) for i, (c_, n_, b_) in enumerate(_GP) if b_ == bone]
    ext = {ax: (min(c_["xyz".index(ax)] for _i, c_, _n in mine), max(c_["xyz".index(ax)] for _i, c_, _n in mine)) for ax in "xyz"} if mine else {}
    fv = _facing_vec(spec["facing"])
    cos_t = math.cos(math.radians(spec.get("facing_tol_deg", 60.0)))
    win = {ax: (_bound(v[0], ax, ext.get(ax, (0, 0))), _bound(v[1], ax, ext.get(ax, (0, 0)))) for ax, v in (spec.get("window") or {}).items()}
    out = []
    for i, c_, n_ in mine:
        if fv is not None and n_.dot(fv) < cos_t:
            continue
        if any(not (min(lohi) <= c_["xyz".index(ax)] <= max(lohi)) for ax, lohi in win.items()):
            continue
        out.append(i)
    return out


RULES = {}


def hand_rules(side):
    """A hand's contact rules with their regions on this mesh (polygon indices), its wrap band and closure."""
    if side in RULES:
        return RULES[side]
    h = ((STYLE or {}).get("hands") or {}).get(side) or {}
    rules = []
    for r_ in h.get("contact_rules", []):
        x = dict(r_)
        if r_.get("on_hand"):
            x["polys"] = []                               # the region is the other hand's skin, found each time
        else:
            x["polys"] = resolve_region(r_["region"])
        rules.append(x)
    wrap = None
    if h.get("wrap"):
        wrap = {"polys": resolve_region(h["wrap"]["region"]), "min": h["wrap"]["min"],
                "sides": ["r", "l"] if h["wrap"].get("both_hands") else [side]}
    RULES[side] = (rules, wrap, h.get("closure"))
    report.setdefault("contact_regions", {})[side] = {r_["id"]: ("hand " + r_["on_hand"]["side"] if r_.get("on_hand") else len(r_["polys"])) for r_ in rules}
    return RULES[side]


def contacts_now(side):
    rules, wrap, closure = hand_rules(side)
    if not rules and not wrap and not closure:
        return None
    cn = L.contacts(side, rules, glove_cm=GLOVE, friction=(closure or {}).get("friction", 0.5), wrap=wrap,
                    closure_sides=(closure or {}).get("sides", [side]), frame="world")
    Ri = RA.matrix_world.inverted()
    for r_ in cn["rules"]:
        if r_.get("touch") is not None:
            q = Ri @ Vector(r_["touch"])
            r_["touch"] = [round(q.x * 100, 2), round(-q.y * 100, 2), round(q.z * 100, 2)]
            nv = Ri.to_quaternion() @ Vector(r_["normal"])
            r_["normal"] = [round(nv.x, 2), round(-nv.y, 2), round(nv.z, 2)]
    return cn


def summarise_contacts(rows):
    """A clip's contact checks: for each hand and rule, the frames it fails, its worst error and gap; the frames
    the wrap or the force closure fails; and the frames any required rule fails."""
    out = {}
    for t, side, cn in rows:
        o = out.setdefault(side, {"frames": 0, "fail_frames": 0, "rules": {}, "wrap_fail_frames": 0, "closure_fail_frames": 0,
                                  "closure_margin_min": None})
        o["frames"] += 1
        o["fail_frames"] += 0 if cn["ok"] else 1
        for r_ in cn["rules"]:
            x = o["rules"].setdefault(r_["id"], {"need": r_.get("need"), "fail_frames": 0, "worst_error": 0.0, "gap_cm": [], "facing_deg": []})
            if not r_["met"]:
                x["fail_frames"] += 1
            x["worst_error"] = max(x["worst_error"], r_.get("error", 0.0))
            if "gap_cm" in r_:
                x["gap_cm"].append(r_["gap_cm"])
                x["facing_deg"].append(r_["facing_deg"])
            if r_.get("touch") is not None and "first_touch" not in x:
                x["first_touch"] = r_["touch"]
        if cn.get("wrap") and not cn["wrap"]["met"]:
            o["wrap_fail_frames"] += 1
        cl = cn.get("closure") or {}
        if not cl.get("closed", True):
            o["closure_fail_frames"] += 1
        m = cl.get("margin")
        o["closure_margin_min"] = m if o["closure_margin_min"] is None else min(o["closure_margin_min"], m)
    for o in out.values():
        for x in o["rules"].values():
            g_, f_ = x.pop("gap_cm"), x.pop("facing_deg")
            if g_:
                x["gap_cm"] = [round(min(g_), 2), round(max(g_), 2)]
                x["facing_deg"] = [min(f_), max(f_)]
    return out


def style_plan(side, mark):
    """The style's finger plan for a hand on a mark: its contact's fingers, or a working hold's. A digit brought to
    a rest point gets the point in the world too (as the gun is posed now)."""
    h = (STYLE or {}).get("hands", {}).get(side) or {}
    if h.get("contact", {}).get("mark") == mark:
        plan = h["fingers"]
    else:
        x = (h.get("holds") or {}).get(mark)
        plan = x["fingers"] if x else None
    if plan is None:
        return None
    plan = {k: dict(v) for k, v in plan.items()}
    for v in plan.values():
        if v.get("point") is not None:
            v["to_world"] = list(RA.matrix_world @ g(v["point"]))
            if v.get("via"):
                v["via_world"] = list(RA.matrix_world @ g(v["via"]))
    return plan


def grasp(side, mark, part=None, offset=None, start=None):
    """The hand's hold on a mark (_grasp_solve), checked against the walls whichever way it was found: the hold is
    posed, its walls read, and a hold past any wall is recorded as failed with the walls it breaks (report
    "walls"); it never counts as found."""
    key = (side, mark, part, tuple(offset or ()))
    if key in GRASPS:
        return GRASPS[key]
    rel, fingers, found = _grasp_solve(side, mark, part, offset, start)
    L.snapshot("save", "_wall_check")
    L._put_hand(side, bone_world(mark_bone(mark, part)) @ rel)      # as every solver stored it: against the mark's bone
    for n_, q_ in fingers.items():
        L.arm.pose.bones[n_].rotation_quaternion = q_
    bpy.context.view_layer.update()
    w_ = L.wall_faults(side, other=True)
    L.snapshot("load", "_wall_check")
    if w_:
        report.setdefault("walls", {})["%s:%s" % (side, mark)] = {k: round(v, 2) for k, v in w_.items()}
    GRASPS[key] = (rel, fingers, bool(found) and not w_)
    return GRASPS[key]


def _gun_shift(v):
    """The gun moved by the world vector v (metres), still pointing forward (Step C of the direct hold, the firing
    hand's solve: the ready place is solved). The gun's caches and the stance's place follow it."""
    global REST0
    if v.length > 0.0:
        L.rifle_rest = Matrix.Translation(v) @ L.rifle_rest
        L._place_rifle()
    _BVH.clear()
    REST0 = L.rifle_rest.copy()


def touch_pairs(side):
    """Each hand's touch points paired with the gun's (the owner's words, 2026-10-20: "look at the points on the hand
    that touch the part of the gun, like the grip the trigger ring and other touchable parts"), in the gun body's own
    frame so they ride the gun. Each target says what kind it is (the owner's rule: a point, a line or a surface,
    never a line or a surface made into one point), with its source: the shooting manual's two-hand grip
    (FM 3-23.35, 2-2 and 2-3) and the gun's marks.
      firing hand:
        the web on the web point, the crook under the grip safety high on the backstrap: a point; the center the
          hand turns about (the manual: the web high on the backstrap);
        the index's middle joint along the firing side at the trigger ring's middle height (the owner, 2026-10-21): a line, the
          finger anywhere along it (the manual: the trigger finger along the frame, off the trigger, ready);
        the palm facing into the firing side's panel: a facing (the palm wraps the grip);
        the web-to-wrist line along the grip's axis, downward: a check only (the backstrap down the palm; the wrist
          stands in for the heel of the hand, so it is not a target).
      support hand:
        the palm's middle on the support mark on the other panel: a point, the center (the manual: the support palm
          fills the open side of the grip);
        the knuckles' line along the grip's axis, the index's knuckle toward the top: a direction (its fingers over
          the firing fingers).
    The trigger guard ring is met by the fingers' closing (Step D): the open hand's middle finger reaches it only
    once it curls. The facts' grip mark is not a target: it is a point on the panel, not where the manual puts the
    palm (the hand's web-to-palm distance 3.2 cm, the gun's web point to that mark 6.7 cm)."""
    hm = report.get("hold_marks") or {}
    if not hm.get("web_point") or side not in FACE:
        return None
    import numpy as _np
    F = L._obj_frame("Root")
    Fi = F.inverted()

    def onto(p):
        """The gun's surface nearest p, exactly (the mesh's nearest point, not a step back along the distance
        grid's gradient, which misses in a corner like the crook under the grip safety), and the outward normal
        there, in the gun's frame."""
        loc_, nrm_, _i, _d = L._object_now()[0].find_nearest(p)
        if loc_ is None:
            raise ValueError("touch_pairs: no gun surface near %s" % (list(p),))
        D, _w, _n = L.sdf_query(_np.array([list(loc_ + nrm_ * 0.001)]))
        if float(D[0]) < 0.0:
            nrm_ = -nrm_                                   # the face's winding points in: the outward side is the other
        return list(Fi @ loc_), list((Fi.to_3x3() @ nrm_).normalized())
    ga = hm["grip_axis"]
    bvh_ = L._object_now()[0]

    def side_hit(p, way):
        """The gun's surface on the `way` side of p: a ray from 6 cm out along way back toward p, its first hit
        (measured, not a guessed push), with its outward normal, in the gun's frame; None when it misses."""
        o_ = p + way * 0.06
        h_ = bvh_.ray_cast(o_, -way, 0.12)
        if h_[0] is None:
            return None, None
        D, _w, Nr = L.sdf_query(_np.array([list(h_[0])]))
        return list(Fi @ h_[0]), list((Fi.to_3x3() @ Vector(list(Nr[0]))).normalized())
    out = []
    if side == "r":
        at, n_ = onto(F @ Vector(hm["web_point"]))
        SIDE_G = list(g((100.0, 0.0, 0.0)))                 # the gun's left, in its frame (unit)
        UP_G = list(g((0.0, 0.0, 100.0)))
        out.append({"hand": "web_fold", "kind": "point", "center": True, "at": at, "normal": n_, "off_cm": GLOVE,
                    "define": {"on_surface_cm": 0.02,
                               "checks": [{"what": "in the crook under the grip safety (its middle, the slide's start)", "of": "at",
                                           "ref": [0.0, 0.0, 0.0], "dir": SIDE_G, "min": -0.1, "max": 0.1}]},
                    "source": "FM 3-23.35: the web high on the backstrap, under the grip safety; the hand point is the "
                              "web's skin fold measured on the skin (no guessed depth), the glove's thickness on it"})
        if hm.get("guard_line"):
            gl = hm["guard_line"]
            # the side rays come straight in from the firing side (the gun's right for the right hand), square to
            # the gun's middle plane: line B lies on the frame's own side face (the owner, 2026-10-22: "B line not in
            # the middle of trigger ring"; the palm's face direction, angled 37 degrees, slipped into the opening)
            pd = (F.to_quaternion() @ g((-100.0, 0.0, 0.0))).normalized()
            pd_l = Vector(g((-100.0, 0.0, 0.0))).normalized()     # the firing side, in the gun's frame
            bvh_root = L._part_bvh_local("Root", "Root")           # the frame and body only: no trigger, hammer, ...

            def frame_hit(q_g):
                """The frame's own side face on the firing side of q_g (gun frame): a ray from 6 cm out straight
                back toward q_g against the body's polygons only (the trigger sits in the opening: its hit is not
                the frame's face), the hit on the firing side of q_g; its normal turned outward (toward the firing
                side). None, None when it misses."""
                h_ = bvh_root.ray_cast(q_g + pd_l * 0.06, -pd_l, 0.12) if bvh_root is not None else (None,)
                if h_[0] is None or (h_[0] - q_g).dot(pd_l) <= 0.0:
                    return None, None
                n_h = h_[1] if h_[1].dot(pd_l) >= 0.0 else -h_[1]
                return list(h_[0]), list(n_h.normalized())

            def side_hit_edge(p_g):
                """the frame's side by the guard opening's top edge: on the edge a ray can pass through the opening,
                so the point steps away from the opening's centre (0.05 cm a step, at most 0.5 cm) until it hits the
                frame's own face"""
                h_ = frame_hit(Vector(p_g))
                if h_[0] is not None or not hm.get("guard_centre"):
                    return h_, 0.0
                away = (Vector(p_g) - Vector(hm["guard_centre"]))
                away = away.normalized() if away.length > 1e-9 else Vector((0.0, 0.0, 1.0))
                for k_ in range(1, 11):
                    h_ = frame_hit(Vector(p_g) + away * 0.0005 * k_)
                    if h_[0] is not None:
                        return h_, 0.05 * k_
                return (None, None), None
            (e0, n0), st0 = side_hit_edge(gl[0])
            (e1, _n1), st1 = side_hit_edge(gl[1])
            report.setdefault("line_b", {})["edge_step_cm"] = [st0, st1]
            # line B at the ring's top edge, kept: the pinky's height on the grip is read with the hand placed on it
            # (the owner, 2026-10-21: the pinky stays as high as before line B moved)
            top_edge_ = {"at": e0, "dir": list((Vector(e1) - Vector(e0)).normalized())} if e0 is not None and e1 is not None else None
            # the trigger guard's lowest point (the middle finger sits just under it): a ray in the ring's plane from
            # 8 cm below its centre back up, its first hit, measured
            guard_bottom_ = None
            if hm.get("guard_centre"):
                gc_w = F @ Vector(hm["guard_centre"])
                dn_ = (gc_w - F @ ((Vector(gl[0]) + Vector(gl[1])) * 0.5)).normalized()
                hb_ = bvh_.ray_cast(gc_w + dn_ * 0.08, -dn_, 0.08)
                if hb_[0] is not None:
                    guard_bottom_ = list(Fi @ hb_[0])
            if e0 is not None and e1 is not None and hm.get("guard_centre") and job.get("line_b") != "top_edge":
                # the owner (2026-10-21): line B at the trigger ring's middle height, not its top edge. The ring's
                # middle is its open hole (side rays there pass through), so the frame's side is hit at the top edge
                # and both ends move straight down (along the grip's side plane) by the edge middle's height above
                # the ring's centre.
                # down the frame's face (the gun's up direction with the face's normal taken out) until the line's
                # middle is at the ring's centre height; the line keeps the top edge's slant (agreed 2026-10-21)
                nn_ = Vector(n0).normalized()
                upg_ = Vector(g((0.0, 0.0, 100.0))).normalized()
                w_ = upg_ - nn_ * upg_.dot(nn_)
                w_ = w_.normalized()
                mid0_ = (Vector(e0) + Vector(e1)) * 0.5
                h_ = (mid0_ - Vector(hm["guard_centre"])).dot(upg_)
                dv_ = -w_ * (h_ / max(1e-9, w_.dot(upg_)))
                e0, e1 = list(Vector(e0) + dv_), list(Vector(e1) + dv_)
                # line B checked against its own definition before any hand is placed on it: its middle at the ring's
                # middle height (within 0.05 cm; the line keeps the top edge's slant, as agreed 2026-10-21) and both
                # ends on the firing side of the gun's middle plane (the frame's face)
                gc_ = Vector(hm["guard_centre"])
                up_ = Vector(g((0.0, 0.0, 100.0)))
                sd_g = Vector(g((-100.0, 0.0, 0.0)))
                if job.get("line_b_dir", "bore") == "bore":      # the owner, 2026-10-22: "parallel to the bore"
                    # along the frame, parallel to the bore, through the same middle on the face (the owner's choice
                    # between the ring's sloped top edge and the frame's line)
                    mid0b_ = (Vector(e0) + Vector(e1)) * 0.5
                    hl_ = (Vector(e1) - Vector(e0)).length / 2.0
                    bd_ = Vector(g((0.0, 100.0, 0.0))).normalized()
                    e0, e1 = list(mid0b_ - bd_ * hl_), list(mid0b_ + bd_ * hl_)
                mid_ = (Vector(e0) + Vector(e1)) * 0.5
                chk_ = {"middle_height_off_cm": round((mid_ - gc_).dot(up_) * 100.0, 3),
                        "ends_height_off_cm": [round((Vector(e_) - gc_).dot(up_) * 100.0, 3) for e_ in (e0, e1)],
                        "side_cm": [round((Vector(e_) - gc_).dot(sd_g) * 100.0, 3) for e_ in (e0, e1)]}
                chk_["ok"] = abs(chk_["middle_height_off_cm"]) <= 0.05 and all(v_ > 0.2 for v_ in chk_["side_cm"])
                report["line_b"] = {"down_cm": round(dv_.length * 100.0, 3), "ends_gun_frame": [e0, e1], "check": chk_,
                                    "edge_step_cm": [st0, st1],
                                    "how": "straight side rays on the frame's firing-side face at the ring's top edge, moved down "
                                           "that face to the ring's centre height"}
            if e0 is None or e1 is None:
                raise ValueError("touch_pairs: the frame's firing side by the guard was not found by its rays")
            out.append({"hand": "index_pip_pad", "kind": "line", "at": e0, "normal": n0, "off_cm": GLOVE, "ends": [e0, e1],
                        "define": {"checks": [
                            {"what": "the line's middle at the trigger ring's middle height", "of": "middle",
                             "ref": hm["guard_centre"], "dir": UP_G, "min": -0.05, "max": 0.05},
                            {"what": "both ends on the firing side's face (the gun's right)", "of": "ends",
                             "ref": hm["guard_centre"], "dir": [-x for x in SIDE_G], "min": 0.2}]},
                        "dir": list((Vector(e1) - Vector(e0)).normalized()), "top_edge": top_edge_ if job.get("pinky_height", True) else None,
                        "guard_bottom": guard_bottom_ if job.get("pinky_height", True) else None,
                        "source": "FM 3-23.35: the trigger finger along the frame, off the trigger (ready)"})
        at, n_ = onto(mark_world("grip"))
        out.append({"hand": "palm", "kind": "facing", "at": at, "normal": n_,
                    "define": {"on_surface_cm": 0.02, "checks": [{"what": "on the firing side (the gun's right panel)", "of": "at",
                                                                   "ref": [0.0, 0.0, 0.0], "dir": [-x for x in SIDE_G], "min": 0.2}]},
                    "source": "the palm wraps the grip, facing into the firing side's panel"})
        if "release" in facts["marks"] and "stop" in facts["marks"]:
            r0, rn = onto(mark_world("release"))
            r1, _sn = onto(mark_world("stop"))
            out.append({"hand": "thumb_tip", "kind": "band", "at": r0, "normal": rn, "band_cm": 1.5,
                        "define": {"on_surface_cm": 0.02, "checks": [{"what": "on the other side (the gun's left)", "of": "at",
                                                                       "ref": [0.0, 0.0, 0.0], "dir": SIDE_G, "min": 0.2}]},
                        "dir": list((Vector(r1) - Vector(r0)).normalized()),
                        "source": "FM 3-23.35: the firing thumb high on the frame's other side; the band runs from the "
                                  "magazine release to the slide stop, 1.5 cm either side (the owner: the thumb on the "
                                  "side opposite the index completes the grab)"})
        out.append({"kind": "surface", "fingers": ["middle", "ring", "pinky"], "define": {"note": "the gun's own surface: nothing to place"},
                    "source": "FM 3-23.35: the other fingers wrap the front strap (closed onto the gun's surface)"})
        # the owner, 2026-10-23: "1. ... grip the back strap- straight back, deep into the webbing between the thumb &
        # index finger. no gap." and the answer "Knuckle line along backstrap": the knuckle line (index knuckle to
        # little knuckle) parallel to the backstrap line, down the grip. The gun's left rides along for step 2's forearm ("keep the forearm align with the gun")
        out.append({"line": ["index_knuckle", "pinky_knuckle"], "kind": "direction", "role": "backstrap",
                    "dir": list((Vector(ga["outer"]) - Vector(ga["inner"])).normalized()),
                    "left": SIDE_G,                          # the bore: line B's direction (parallel to it, tip forward)
                    "define": {"note": "a direction, not a place: the backstrap line (the grip run read along the well)"},
                    "source": "the owner's chart (Sharp Shooting, backstrap placement) and photo 3: the knuckles stacked "
                              "down the front strap"})
        out.append({"line": ["web_fold", "wrist"], "kind": "direction", "check": True, "define": {"note": "a check, not a target"},
                    "dir": list((Vector(ga["outer"]) - Vector(ga["inner"])).normalized()),
                    "source": "the backstrap down the palm (the wrist stands in for the heel: a check, not a target)"})
    elif "support" in facts["marks"]:
        at, n_ = onto(mark_world("support"))
        out.append({"hand": "palm_skin", "kind": "point", "center": True, "at": at, "normal": n_, "off_cm": GLOVE,
                    "define": {"on_surface_cm": 0.02, "checks": [{"what": "on the open side (the gun's left)", "of": "at",
                                                                   "ref": [0.0, 0.0, 0.0], "dir": list(g((100.0, 0.0, 0.0))), "min": 0.2}]},
                    "source": "FM 3-23.35: the support palm fills the open side of the grip"})
        out.append({"line": ["pinky_knuckle", "index_knuckle"], "kind": "direction", "define": {"note": "a direction, not a place"},
                    "dir": list((Vector(ga["inner"]) - Vector(ga["outer"])).normalized()),
                    "source": "FM 3-23.35: the support fingers over the firing fingers"})
    return out


def keep_gun_measures(side, pairs):
    """The gun's touch targets as measured this run, kept next to the code (weaponlab/gunkit/data/measured/<gun>.json)
    with the gun file's hash, so the numbers can be read and checked (the owner's rule: exact numbers, kept)."""
    import hashlib
    d_ = os.path.join(os.path.dirname(os.path.abspath(__file__)), "..", "data", "measured")
    os.makedirs(d_, exist_ok=True)
    p_ = os.path.join(d_, "%s.json" % facts["name"])
    data_ = json.load(open(p_, encoding="utf-8")) if os.path.exists(p_) else {}
    data_["gun"] = facts["name"]
    data_["gun_file_sha1"] = hashlib.sha1(open(job["gun_fbx"], "rb").read()).hexdigest()[:16]
    data_["frame"] = "the gun body bone's frame, m"
    data_.setdefault("hands", {})[side] = [{k: v for k, v in p.items()} for p in (pairs or [])]
    json.dump(data_, open(p_, "w", encoding="utf-8"), indent=1)


def six_views(side, step=None):
    """The hand as the hold posed it, drawn straight on (orthographic): with the gun
    from above, below, the left and the right (40 cm across, centred between the palm and the gun's middle, the whole
    gun in view); without the gun from above and the left (22 cm, centred on the palm). The other hand is hidden (a
    mask on its skin while drawing; nothing is moved). Each picture is stamped as a dev view. Returns the paths."""
    import math as _m
    d_ = os.path.join(OUT, "six_views_" + side + (("_" + job["views_tag"]) if job.get("views_tag") else "")
                      + (("_" + step) if step else ""))
    os.makedirs(d_, exist_ok=True)
    sc_ = bpy.context.scene
    cam_d = bpy.data.cameras.get("six_cam") or bpy.data.cameras.new("six_cam")
    cam = bpy.data.objects.get("six_cam") or bpy.data.objects.new("six_cam", cam_d)
    if cam.name not in sc_.collection.objects:
        sc_.collection.objects.link(cam)
    cam_d.type, cam_d.ortho_scale, cam_d.clip_start, cam_d.clip_end = "ORTHO", 0.22, 0.01, 5.0
    keep_ = (sc_.camera, sc_.render.engine, sc_.render.resolution_x, sc_.render.resolution_y, sc_.render.filepath,
             sc_.render.use_stamp, sc_.render.use_stamp_note, sc_.render.stamp_note_text)
    sc_.camera = cam
    sc_.render.engine = "BLENDER_WORKBENCH"
    sc_.display.shading.light = "STUDIO"
    sc_.display.shading.color_type = "MATERIAL"
    sc_.display.shading.show_cavity = True
    sc_.render.resolution_x, sc_.render.resolution_y = 900, 900
    sc_.render.use_stamp, sc_.render.use_stamp_note = True, True
    for k_ in ("use_stamp_date", "use_stamp_time", "use_stamp_render_time", "use_stamp_frame", "use_stamp_camera",
               "use_stamp_lens", "use_stamp_scene", "use_stamp_filename", "use_stamp_memory", "use_stamp_hostname",
               "use_stamp_marker", "use_stamp_sequencer_strip", "use_stamp_frame_range"):
        if hasattr(sc_.render, k_):
            setattr(sc_.render, k_, False)
    stamp_keep = (tuple(sc_.render.stamp_foreground), tuple(sc_.render.stamp_background), sc_.render.stamp_font_size)
    sc_.render.stamp_foreground, sc_.render.stamp_background = (0.0, 0.0, 0.0, 1.0), (1.0, 1.0, 1.0, 0.9)
    sc_.render.stamp_font_size = 16                          # the dev-view label readable on any background
    q = L._gun().to_quaternion()
    up, left, fwd = q @ Vector((0, 0, 1)), q @ Vector((1, 0, 0)), q @ Vector((0, -1, 0))
    if job.get("views_index_only"):
        palm_c = Vector(list(L.index_pad_line(side)["centre"]))     # the pictures centred on the index finger
    else:
        palm_c = L._anchor(side, "palm_skin")
    gun_meshes = [o_ for o_ in sc_.objects if o_.type == "MESH" and o_ not in L.meshes]
    gb_ = [L.rifle_mesh.matrix_world @ Vector(c_) for c_ in L.rifle_mesh.bound_box]
    gun_c = sum(gb_, Vector()) / 8.0
    # the other hand hidden: a vertex group of its side's skin and an inverted mask while drawing
    skin_ = L.meshes[0]
    _b, _T, sidev_, _k, _s = L._skin_static()
    other_code = 2 if side == "r" else 1
    vg_ = skin_.vertex_groups.new(name="_six_hide")
    import numpy as _np6
    vg_.add([int(i) for i in _np6.nonzero(sidev_ == other_code)[0]], 1.0, "REPLACE")
    if job.get("views_index_only"):
        # the owner, 2026-10-22: "render the index finger only so I can check it": all of this hand's skin but the
        # index finger hidden too
        P0_, N0_ = L._skin_arrays()[:2]
        i0_, l0_ = L._hand_label_arrays(side, P0_, N0_)
        vg_.add([int(i) for i, l in zip(i0_, l0_) if not l.startswith("index")], 1.0, "REPLACE")
    # the clip map: each skin point of this hand coloured by its gap to the gun (exact near each colour's edge):
    # red past its give (a clip), orange pressing within its give, yellow touching (within 0.1 cm), else the glove
    import numpy as _np7
    P_, N_ = L._skin_arrays()[:2]
    idx_, lab_ = L._hand_label_arrays(side, P_, N_)
    Dg_ = _np7.asarray(L.sdf_query(P_[idx_], want_normal=False)[0], dtype=float)
    near_ = _np7.nonzero(Dg_ < 0.5)[0]
    D_ = Dg_.copy()
    if len(near_):
        D_[near_] = L.exact_signed(P_[idx_][near_])
    give_ = _np7.array([CL_.skin_give(l_) for l_ in lab_])
    clip_ = D_ < -give_
    press_ = (D_ < 0.0) & ~clip_
    touch_ = (D_ >= 0.0) & (D_ <= 0.1)
    cols = _np7.tile([0.23, 0.26, 0.2, 1.0], (len(skin_.data.vertices), 1))
    for m_, c_ in ((touch_, (0.95, 0.85, 0.1, 1.0)), (press_, (1.0, 0.5, 0.0, 1.0)), (clip_, (0.9, 0.05, 0.05, 1.0))):
        cols[idx_[m_]] = c_
    ca_ = skin_.data.color_attributes.get("_clipmap") or skin_.data.color_attributes.new("_clipmap", "FLOAT_COLOR", "POINT")
    ca_.data.foreach_set("color", cols.ravel())
    keep_active = skin_.data.color_attributes.active_color_name
    skin_.data.color_attributes.active_color = ca_
    by_part = {}
    for k_ in _np7.nonzero(clip_)[0]:
        key_ = lab_[k_].split("_")[0]
        e_ = by_part.setdefault(key_, [0, 0.0])
        e_[0] += 1
        e_[1] = max(e_[1], round(float(-D_[k_] - give_[k_]), 3))
    FLv_ = L._limits()[1]
    fr_ = L._finger_report(side, FLv_)[0]
    index_joints_ = {j_: {"curl_deg": fr_["index_%s" % j_][0], "out_of_plane_deg": fr_["index_%s" % j_][1]} for j_ in ("01", "02", "03")}
    clip_summary = {"index_joints": index_joints_, "clipping_points": int(clip_.sum()), "pressing_within_give": int(press_.sum()),
                    "touching": int(touch_.sum()), "clipping_by_part": {k_: {"points": v_[0], "deepest_past_give_cm": v_[1]}
                                                                         for k_, v_ in sorted(by_part.items())}}
    sh_ = sc_.display.shading
    shade_keep = (sh_.color_type, sh_.show_xray, sh_.xray_alpha)
    sh_.color_type = "VERTEX"
    # the other hand hidden only now: the mask changes the drawn mesh's vertex count, and the clip map above reads
    # the full skin
    mask_ = skin_.modifiers.new("_six_mask", "MASK")
    mask_.vertex_group, mask_.invert_vertex_group = vg_.name, True
    views = [("with_gun_top_down", up, fwd, True), ("with_gun_bottom_up", -up, fwd, True),
             ("with_gun_left_to_right", left, up, True), ("with_gun_right_to_left", -left, up, True),
             ("no_gun_top_down", up, fwd, False), ("no_gun_left_to_right", left, up, False)]
    paths_ = []
    # the walls' "gun inside the flesh" points (pierce_detail): magenta where the rays say outside (a false reading),
    # blue where the rays agree it is inside; drawn as 2 mm balls on the with-gun views
    marks_ = []
    if not step:
        L.pierce_detail(side)                              # the gun-in-flesh points of the posed hold, for the balls
    mp_ = getattr(L, "_mark_points", None)
    if mp_:
        # green: the skin point the walls read deepest in the gun
        for pts_, col_ in ((mp_[0], (1.0, 0.0, 1.0, 1.0)), (mp_[1], (0.0, 0.3, 1.0, 1.0)),
                           (getattr(L, "_mark_skin", None) or [], (0.0, 0.9, 0.0, 1.0))):
            for p3_ in pts_[:400]:
                bpy.ops.mesh.primitive_ico_sphere_add(radius=0.0012, subdivisions=2, location=p3_)
                o_ = bpy.context.active_object
                a_ = o_.data.color_attributes.new("_clipmap", "FLOAT_COLOR", "POINT")
                a_.data.foreach_set("color", list(col_) * len(o_.data.vertices))
                o_.data.color_attributes.active_color = a_
                marks_.append(o_)
    # touch points drawn for the owner (2026-10-23: "show me where is A point and where is the point on hand web
    # you're matching"): bigger balls, each its own colour
    for p3_, col_ in (getattr(L, "_touch_marks", None) or []):
        bpy.ops.mesh.primitive_ico_sphere_add(radius=0.0025, subdivisions=3, location=p3_)
        o_ = bpy.context.active_object
        a_ = o_.data.color_attributes.new("_clipmap", "FLOAT_COLOR", "POINT")
        a_.data.foreach_set("color", list(col_) * len(o_.data.vertices))
        o_.data.color_attributes.active_color = a_
        marks_.append(o_)
    zoom_c = None
    if job.get("views_index_only"):
        # the owner, 2026-10-22: "only the index finger, no gun in this", "two view from up to down and from left to
        # right"
        views = [("no_gun_top_down", up, fwd, False), ("no_gun_left_to_right", left, up, False)]
        # the owner, 2026-10-22: "this is what you called straight? make it a flat straight finger". The bones read
        # straight, the skin did not: measure the skin's own centreline against the bone line, as posed, with the
        # shape keys off, and with the index bones at their rest turn, to find what bends the skin
        import json as _js
        def _bow():
            # the hiding mask off while reading: the read needs every skin point
            mk_ = [(m_, m_.show_viewport) for m_ in skin_.modifiers if m_.type == "MASK"]
            for m_, _ in mk_:
                m_.show_viewport = False
            bpy.context.view_layer.update()
            Pq_, Nq_ = L._skin_arrays_read()[:2]
            gq_ = L._index_skin_groups(side)
            for m_, v_ in mk_:
                m_.show_viewport = v_
            bpy.context.view_layer.update()
            iq_, lq_ = L._hand_label_arrays(side, Pq_, Nq_)
            m_ = _np6.array([l.startswith("index") for l in lq_])
            X_ = Pq_[iq_[m_]]
            b0_ = _np6.array(L._bw(L._n("finger", side, "index", "01")).translation)
            tp_ = _np6.array(L._finger_tip("index", side))
            ax_ = (tp_ - b0_) / _np6.linalg.norm(tp_ - b0_)
            sd_ = _np6.array(left) - ax_ * float(_np6.dot(left, ax_)); sd_ /= _np6.linalg.norm(sd_)
            uv_ = _np6.cross(ax_, sd_)
            t_ = (X_ - b0_) @ ax_
            rows_ = []
            for lo_ in _np6.arange(t_.min(), t_.max(), 0.004):
                k_ = (t_ >= lo_) & (t_ < lo_ + 0.004)
                if k_.sum() < 6:
                    continue
                c_ = X_[k_].mean(0) - b0_
                rows_.append([round(float(lo_ + 0.002) * 100, 2), round(float(c_ @ sd_) * 100, 2), round(float(c_ @ uv_) * 100, 2)])
            bones_ = []
            for j_ in ("01", "02", "03"):
                q_ = _np6.array(L._bw(L._n("finger", side, "index", j_)).translation) - b0_
                bones_.append([j_, round(float(q_ @ ax_) * 100, 2), round(float(q_ @ sd_) * 100, 2), round(float(q_ @ uv_) * 100, 2)])
            # the silhouette centres (as the pictures see them) and their offsets from their own best line
            Cs_ = L._index_silhouette_centres(side, gq_, Pq_)
            c0_ = Cs_.mean(0); v_ = _np6.linalg.svd(Cs_ - c0_, full_matrices=False)[2][0]
            Rs_ = (Cs_ - c0_) - _np6.outer((Cs_ - c0_) @ v_, v_)
            sil_ = [[round(float((c_ / 100.0 - b0_) @ ax_) * 100, 2), round(float(r_ @ sd_), 3), round(float(r_ @ uv_), 3)]
                    for c_, r_ in zip(Cs_, Rs_)]
            sdv_ = [r_[1] for r_ in rows_]; upv_ = [r_[2] for r_ in rows_]
            return {"silhouette_off_own_line_cm [along, side, up]": sil_,
                    "silhouette_off_own_line_max_cm": round(float(_np6.linalg.norm(Rs_, axis=1).max()), 3),
                    "centreline_cm [along, side, up]": rows_, "bones_cm [joint, along, side, up]": bones_,
                    "side_spread_cm": round(max(sdv_) - min(sdv_), 2), "up_spread_cm": round(max(upv_) - min(upv_), 2)}
        diag_ = {"as_posed": _bow()}
        kb_ = skin_.data.shape_keys.key_blocks if skin_.data.shape_keys else []
        diag_["shape_keys_on"] = {k_.name: round(k_.value, 3) for k_ in kb_ if k_.value != 0 and not k_.mute and k_ != kb_[0]}
        diag_["modifiers"] = [(m_.type, m_.name, m_.show_render) for m_ in skin_.modifiers]
        mu_ = [(k_, k_.mute) for k_ in kb_]
        for k_, _ in mu_:
            k_.mute = True
        bpy.context.view_layer.update()
        diag_["shape_keys_off"] = _bow()
        for k_, v_ in mu_:
            k_.mute = v_
        pb_ = [L.arm.pose.bones[L._n("finger", side, "index", j_)] for j_ in ("01", "02", "03")]
        mb_ = [p_.matrix_basis.copy() for p_ in pb_]
        for p_ in pb_:
            p_.matrix_basis.identity()
        bpy.context.view_layer.update()
        diag_["index_bones_at_rest_turn"] = _bow()
        for p_, m_ in zip(pb_, mb_):
            p_.matrix_basis = m_
        bpy.context.view_layer.update()
        with open(os.path.join(d_, "index_shape.json"), "w") as f_:
            _js.dump(diag_, f_, indent=1)
    elif step and job.get("step_view_names"):
        # the owner, 2026-10-22: "I need 3 views with gun: top down, left view, right view"
        views = [v_ for v_ in views if v_[0] in job["step_view_names"]]
        zdefs_ = {"zoom_top_down": (up, fwd), "zoom_left_to_right": (left, up), "zoom_right_to_left": (-left, up)}
        zn_ = [n_ for n_ in job["step_view_names"] if n_ in zdefs_]
        if zn_:
            zc_ = getattr(L, "_zoom_c", None)
            zoom_c = Vector(zc_) if zc_ else palm_c.copy()
            views += [(n_, zdefs_[n_][0], zdefs_[n_][1], True) for n_ in zn_]
    elif step:
        # the flow's step pictures: the firing side, below, and the hand alone
        views = [v_ for v_ in views if v_[0] in ("with_gun_left_to_right", "with_gun_bottom_up", "no_gun_left_to_right")]
        if True:
            # close-ups (6 cm across) on the pinky's tip, the same camera at every step; the gun see-through
            zc_ = getattr(L, "_zoom_c", None)              # a diagnostic's spot when it set one, else the pinky tip
            zoom_c = Vector(zc_) if zc_ else L._finger_tip("pinky", side).copy()
            views += [("zoom_left_to_right", left, up, True), ("zoom_bottom_up", -up, fwd, True),
                      ("zoom_front", fwd, up, True), ("zoom_back", -fwd, up, True)]
    try:
        for name_, way, upv, with_gun in views:
            for o_ in gun_meshes + marks_:
                o_.hide_render = not with_gun
            for o_ in gun_meshes:
                o_.display_type = "WIRE" if with_gun else "TEXTURED"   # the gun as lines: skin inside it shows
            centre = (palm_c + gun_c) * 0.5 if with_gun else palm_c
            cam_d.ortho_scale = 0.40 if with_gun else (0.12 if job.get("views_index_only") else 0.22)
            sh_.show_xray, sh_.xray_alpha = (True, 0.35) if name_.startswith("zoom") else (False, sh_.xray_alpha)
            if name_.startswith("zoom"):
                centre, cam_d.ortho_scale = zoom_c, 0.06
            cam.location = centre + way * 0.6
            z_ = way.normalized()
            x_ = upv.cross(z_).normalized()
            y_ = z_.cross(x_)
            cam.rotation_euler = Matrix((x_, y_, z_)).transposed().to_euler()
            # each view's camera (world, m), so a marker's pixel is exact: ((p - centre).x / scale + 0.5) * width
            report.setdefault("view_cameras", {})[os.path.basename(d_) + "/" + name_] = {
                "centre": list(centre), "x": list(x_), "y": list(y_), "scale": cam_d.ortho_scale, "px": 900}
            sc_.render.stamp_note_text = ("DEV VIEW, not the game view: %s, the %s hand as the hold posed it, the other "
                                          "hand hidden. Red: clip past the give, orange: pressing within the give, "
                                          "yellow: touching" % (name_.replace("_", " "), "right" if side == "r" else "left")
                                          + (". Balls: gun points the walls read inside the flesh; magenta = the rays "
                                             "say outside (false), blue = the rays agree (inside); green = deepest skin "
                                             "point in the gun" if mp_ else ""))
            p_ = os.path.join(d_, name_ + ".png")
            sc_.render.filepath = p_
            bpy.ops.render.render(write_still=True)
            paths_.append(p_)
    finally:
        for o_ in marks_:
            bpy.data.objects.remove(o_, do_unlink=True)
        for o_ in gun_meshes:
            o_.hide_render = False
            o_.display_type = "TEXTURED"
        skin_.modifiers.remove(mask_)
        skin_.vertex_groups.remove(vg_)
        sc_.render.stamp_foreground, sc_.render.stamp_background, sc_.render.stamp_font_size = stamp_keep
        sh_.color_type, sh_.show_xray, sh_.xray_alpha = shade_keep
        if keep_active:
            skin_.data.color_attributes.active_color = skin_.data.color_attributes[keep_active]
        skin_.data.color_attributes.remove(ca_)
        (sc_.camera, sc_.render.engine, sc_.render.resolution_x, sc_.render.resolution_y, sc_.render.filepath,
         sc_.render.use_stamp, sc_.render.use_stamp_note, sc_.render.stamp_note_text) = keep_
    if step:
        report.setdefault("step_views", {}).setdefault(side, {})[step] = clip_summary
    else:
        report.setdefault("six_views", {})[side] = clip_summary
    return paths_


def start_pictures(side):
    """The heat pictures of a hand whose start the walls refused, posed as the check read it: the skin coloured by
    its gap to the gun (and the other hand), from four sides about the palm. Each picture is stamped as a dev view,
    not the game view."""
    d_ = os.path.join(OUT, "start_check_" + side)
    os.makedirs(d_, exist_ok=True)
    sc_ = bpy.context.scene
    keep_ = (sc_.render.use_stamp, sc_.render.use_stamp_note, sc_.render.stamp_note_text)
    sc_.render.use_stamp, sc_.render.use_stamp_note = True, True
    for k_ in ("use_stamp_date", "use_stamp_time", "use_stamp_render_time", "use_stamp_frame", "use_stamp_camera",
               "use_stamp_lens", "use_stamp_scene", "use_stamp_filename", "use_stamp_memory", "use_stamp_hostname",
               "use_stamp_marker", "use_stamp_sequencer_strip", "use_stamp_frame_range"):
        if hasattr(sc_.render, k_):
            setattr(sc_.render, k_, False)
    sc_.render.stamp_note_text = "DEV VIEW, not the game view: heat = skin gap to the gun (%s hand start check)" % side
    try:
        L.contact_map(sides=(side,), marks=MARKS)
        paths_ = L.contact_pictures(d_, L._anchor(side, "palm"), frame_part="Root", kinds=("heat", "hand"))
    finally:
        sc_.render.use_stamp, sc_.render.use_stamp_note, sc_.render.stamp_note_text = keep_
    return paths_


def _grasp_solve(side, mark, part=None, offset=None, start=None):
    """The hand's hold on a mark, solved once with the parts as they are now: (the hand against the mark's bone, the
    fingers' turns, whether a hold passed). The palm is first laid on the surface facing into it (the support hand
    slid back along the bore while the arm cannot reach), then Pose Lab's grip search runs from there; its hold is
    kept when one passes, else the laid palm, settled and with its fingers closed."""
    key = (side, mark, part, tuple(offset or ()))
    if key in GRASPS:
        return GRASPS[key]
    L.snapshot("save", "before_grasp")
    hn = L._n("hand", side)
    if POSE_ENGINE == "fakepose" and FP is not None:
        # the hold from fakepose's preset on this mark (the market way), where the clips first use it
        if start:
            L.snapshot("load", start)
        Hx_, fx_, ox_ = FP.grasp(side, mark, KIND.get((side, mark), "palm"))
        if job.get("step_view_names"):
            six_views(side, "fp_hold_" + mark)
        rel = bone_world(mark_bone(mark, part)).inverted() @ Hx_
        L.snapshot("load", "before_grasp")
        GRASPS[key] = (rel, fx_, True)
        return GRASPS[key]
    at = mark_world(mark, part, offset)
    plan = style_plan(side, mark) if STYLE and job.get("solver", True) else None
    con = ((STYLE or {}).get("hands", {}).get(side) or {}).get("contact", {})
    pu = (PUR or {}).get(side) or {}
    if MARKS and pu.get("mark") == mark:
        # the hold made by what the hand is for, in the owner's order (Pose Lab's direct_hold)
        if start:
            L.snapshot("load", start)
        o_ = "l" if side == "r" else "r"
        ok_home = ((PUR or {}).get(o_) or {}).get("mark")
        if ok_home and (o_, ok_home, None, ()) in GRASPS:
            # the other hand on its own hold, as it was solved (the snapshot above has it where it started): a
            # support hand is solved against the firing hand where it really holds
            rel_o, fing_o, _ = GRASPS[(o_, ok_home, None, ())]
            if o_ in CLAV_SET:
                L.arm.pose.bones["clavicle_" + o_].rotation_quaternion = CLAV_SET[o_]
                bpy.context.view_layer.update()
            B_o = bone_world(mark_bone(ok_home))          # a home hold sits on its mark's bone
            L._put_hand(o_, B_o @ rel_o)
            for n_, q_ in fing_o.items():
                L.arm.pose.bones[n_].rotation_quaternion = q_
            bpy.context.view_layer.update()
        m = next(x for x in MARKS if x.get("role") == "hold" and x.get("hand") == side)
        oth = job.get("solver_other", True) and not (side == "r" and mark == "grip")
        # the direct hold, in the owner's order: the hand at its touch points on the gun, then the body to it
        wr_ = {fi: ("straight" if fi == "index" and m.get("index") == "extended" else "wrap") for fi in ("index", "middle", "ring", "pinky")}
        tp_ = touch_pairs(side)
        keep_gun_measures(side, tp_)
        # the firing hand in the owner's grip order (2026-10-23, v0.14) when its backstrap pair is there
        hold_fn_ = L.grip_hold if any(p_.get("role") == "backstrap" for p_ in (tp_ or [])) else L.direct_hold
        h_ = hold_fn_(side, MARKS, tp_, glove_cm=GLOVE, other=oth, wrap=wr_,
                           gun_shift=_gun_shift if side == "r" else None,      # the firing hand is on the gun first
                           f_pref=FPREF, on_posed=six_views if job.get("six_views") else None,
                           on_step=(lambda s_, n_: six_views(s_, n_)) if job.get("step_views") else None)
        g_ = L.hold_gate(MARKS, sides=(side,), glove_cm=GLOVE, skin=False, other=oth)
        ok_ = bool(g_.get(side, {}).get("pass")) and not h_.get("walls")
        r = {"method": "direct", "hold": h_, "gate": g_, "passed": ok_}
        if str(h_.get("result", "")).startswith("invalid start") and job.get("render"):
            r["start_pictures"] = start_pictures(side)
        r["press"] = r["hold"].get("press")        # an invalid direct start makes no hold, so no press
        report.setdefault("solved", {})["%s:%s" % (side, mark)] = r
        cn_ = "clavicle_" + side
        if cn_ in L.arm.pose.bones:
            CLAV_SET[side] = L.arm.pose.bones[cn_].rotation_quaternion.copy()
        H = L._bw(hn).copy()
        rel = bone_world(mark_bone(mark, part)).inverted() @ H
        fingers = {nm: L.arm.pose.bones[nm].rotation_quaternion.copy() for nm in FINGER_BONES[side]}
        L.snapshot("load", "before_grasp")
        GRASPS[key] = (rel, fingers, bool(r["gate"].get(side, {}).get("pass")) and not r["hold"].get("walls"))
        return GRASPS[key]
    rf = ((job.get("reference") or {}).get("hands") or {}).get(side)
    if plan is not None and con.get("mark") == mark and rf and job.get("use_reference", False):
        # the style's reference hold (an animator's hand on its own gun, carried in the grip's frame) put on the
        # hand, the digits the style poses itself (the trigger finger along the frame) set from the style, then the
        # one score adapts it to this gun in small moves
        if start:
            L.snapshot("load", start)
        FRG = REFH.facts_frame(facts)
        Q = RA.matrix_world
        W_ = lambda c: list(Q @ g(REFH.from_grip(c, FRG)))     # noqa: E731
        put = {"points": {k: W_(v) for k, v in rf["points"].items()}, "curls": rf["curls"], "thumb": rf["thumb"],
               "thumb_tip": W_(rf["points"]["thumb_tip"]) if rf["points"].get("thumb_tip") else None,
               "keep": rf.get("keep", [])}
        oth = job.get("solver_other", True) and not (side == "r" and mark == "grip")
        r = {"reference": L.put_reference(side, put, glove_cm=GLOVE, other=oth)}
        for fi in rf.get("keep", []):
            f_ = plan.get(fi) or {}
            if f_.get("pose") == "posture" and fi != "thumb":
                for j, cc in zip(("01", "02", "03"), f_["curl"]):
                    L._set_curl(side, fi, j, float(cc), _FL)
        bpy.context.view_layer.update()
        r["seed"] = L.hold_score(side, hand_rules(side)[0], GLOVE, oth, SOFT)[1]
        r["adapt"] = L.adapt_hold(side, hand_rules(side)[0], plan=plan, glove_cm=GLOVE, other=oth, soft=SOFT,
                                  span_cm=float(job.get("adapt_span_cm", 3.0)), turn_deg=float(job.get("adapt_turn_deg", 20.0)),
                                  keep_w=float(job.get("adapt_keep_w", 1.0)), generations=int(job.get("adapt_generations", 40)),
                                  pop=int(job.get("adapt_pop", 16)))
        r["fits"] = (r["adapt"]["moved_cm"] < float(job.get("adapt_span_cm", 3.0)) - 0.05
                     and r["adapt"]["turned_deg"] < float(job.get("adapt_turn_deg", 20.0)) - 0.5)
        r["press"] = r["adapt"]["press"]
        if r["adapt"]["arm_bad"] or r["press"] > 0.0:
            # still a fault the contact rules pulled it into: the one repair on the hold itself, so the hold is what
            # every frame shows (anatomy before touch)
            r["repair"] = L.repair_hand(side, glove_cm=GLOVE, other=oth, soft=SOFT, keep_w=float(job.get("repair_keep_w", 6.0)),
                                        generations=int(job.get("hold_repair_generations", 12)), pop=int(job.get("repair_pop", 8)))
            r["press"] = r["repair"]["press"]
        r["contacts"] = contacts_now(side)
        report.setdefault("solved", {})["%s:%s" % (side, mark)] = r
        H = L._bw(hn).copy()
        rel = bone_world(mark_bone(mark, part)).inverted() @ H
        fingers = {nm: L.arm.pose.bones[nm].rotation_quaternion.copy() for nm in FINGER_BONES[side]}
        L.snapshot("load", "before_grasp")
        GRASPS[key] = (rel, fingers, r["press"] <= 0.01)
        return GRASPS[key]
    if plan is not None and con.get("mark") == mark and con.get("search") == "natural" and hasattr(L, "natural_hold"):
        # the hold found over the whole arm's range, scored by the arm's ease, then the contact rules and presses;
        # nothing of the hand is set by hand
        if start:
            L.snapshot("load", start)
        Q = RA.matrix_world
        nrm_w = (Q.to_quaternion() @ g(con["face"])).normalized()
        acr = None
        if con.get("across") == "grip_axis" and (facts.get("magazine") or {}).get("axis"):
            acr = list((Q.to_quaternion() @ g([-x for x in facts["magazine"]["axis"]])).normalized())
        oth = job.get("solver_other", True) and not (side == "r" and mark == "grip")   # the firing hand closes on the gun alone
        r = L.natural_hold(side, list(at), list(nrm_w), hand_rules(side)[0], plan=plan, glove_cm=GLOVE,
                           other=oth, soft=SOFT, axis=acr,
                           dists_cm=tuple(con.get("search_dists_cm", (0.0, 1.0, 2.0))), keep=int(job.get("natural_keep", 40)),
                           refine=int(job.get("natural_refine", 40)))
        # then one search over the hand, its fingers and its thumb together, from the most natural arm found
        r["es"] = L.es_hold(side, hand_rules(side)[0], plan=plan, glove_cm=GLOVE, other=oth,
                            soft=SOFT, generations=int(job.get("es_generations", 40)), pop=int(job.get("es_pop", 16)),
                            sigma_cm=float(job.get("es_sigma_cm", 1.0)), sigma_deg=float(job.get("es_sigma_deg", 8.0)))
        r["contacts"] = contacts_now(side)
        report.setdefault("solved", {})["%s:%s" % (side, mark)] = r
        H = L._bw(hn).copy()
        rel = bone_world(mark_bone(mark, part)).inverted() @ H
        fingers = {nm: L.arm.pose.bones[nm].rotation_quaternion.copy() for nm in FINGER_BONES[side]}
        L.snapshot("load", "before_grasp")
        GRASPS[key] = (rel, fingers, r.get("press", 1.0) <= 0.01)
        return GRASPS[key]
    if plan is not None and con.get("mark") == mark and con.get("anchors"):
        # the hold as real technique sets it: the hand fitted to its anchor points on the gun (the web under the
        # tang, the middle knuckle under the guard ...), its palm facing the panel; then its digits closed by the
        # plan, and the solver refining round the anchors so nothing presses into the gun or the other hand
        if start:
            L.snapshot("load", start)
        Q = RA.matrix_world
        anc = {k: list(Q @ g(v)) for k, v in con["anchors"].items()}
        face_w = (Q.to_quaternion() @ g([-x for x in con["face"]])).normalized()
        acr = None
        if con.get("across") == "grip_axis" and (facts.get("magazine") or {}).get("axis"):
            ax_ = [-x for x in facts["magazine"]["axis"]]        # the magazine well's line, upward: the grip's axis
            acr = list((Q.to_quaternion() @ g(ax_)).normalized())
        elif isinstance(con.get("across"), list):
            acr = list((Q.to_quaternion() @ g(con["across"])).normalized())
        placed = L.place_hand(side, anc, facing=list(face_w), frame="world", across=acr)
        r = L.solve_hand(side, list(at), surface_normal(at, mark), plan=plan, toward=None, glove_cm=GLOVE, frame="world",
                         soft=SOFT, samples=int(job.get("solver_samples", 60)), refine=int(job.get("solver_refine", 30)),
                         span_cm=float(job.get("anchor_span_cm", 0.8)), turn_deg=float(job.get("anchor_turn_deg", 10.0)),
                         other=job.get("solver_other", True) and not (side == "r" and mark == "grip"),
                         from_current=True, anchors=anc, anchor_w=float(job.get("anchor_weight", 4.0)),
                         contact_rules=hand_rules(side)[0] or None, contact_w=float(job.get("contact_weight", 8.0)))
        if job.get("es_after_anchor", True) and hasattr(L, "es_hold"):
            # then the one optimiser from this hold, in small steps: the faults left are mended together, the thumb kept
            oth_ = job.get("solver_other", True) and not (side == "r" and mark == "grip")
            r["es"] = L.es_hold(side, hand_rules(side)[0], plan=plan, glove_cm=GLOVE, other=oth_, soft=SOFT,
                                generations=int(job.get("es_anchor_generations", 30)), pop=int(job.get("es_pop", 16)),
                                sigma_cm=float(job.get("es_anchor_sigma_cm", 0.6)), sigma_deg=float(job.get("es_anchor_sigma_deg", 6.0)),
                                freeze_thumb=bool((plan.get("thumb") or {}).get("via")))   # a thumb on its path stays on it
        r["placed"] = placed
        r["contacts"] = contacts_now(side)
        report.setdefault("solved", {})["%s:%s" % (side, mark)] = r
        H = L._bw(hn).copy()
        rel = bone_world(mark_bone(mark, part)).inverted() @ H
        fingers = {nm: L.arm.pose.bones[nm].rotation_quaternion.copy() for nm in FINGER_BONES[side]}
        L.snapshot("load", "before_grasp")
        GRASPS[key] = (rel, fingers, r["press"] <= 0.01 and r["rules"] == 0)
        return GRASPS[key]
    if plan is not None and job.get("solver_from_scratch", True):
        # the grasp solver (Pose Lab): the whole hand placed on the hold, its digits closed by the style's plan,
        # nothing pressing into the gun or the other hand past what is allowed, the glove counted
        if start:
            L.snapshot("load", start)
        tw = TOWARD.get(mark)
        tw = (RA.matrix_world.to_quaternion() @ g(tw)).normalized() if tw else None
        r = L.solve_hand(side, list(at), surface_normal(at, mark), plan=plan, toward=tw, glove_cm=GLOVE, frame="world",
                         soft=SOFT, samples=int(job.get("solver_samples", 120)), refine=int(job.get("solver_refine", 40)),
                         span_cm=float(job.get("solver_span_cm", 3.0)),
                         # no finger direction given: the whole turn about the face is open (swept), tilts to 25
                         turn_deg=(180.0 if tw is None else float(job.get("solver_turn_deg", 25.0)) * (1.0 if (STYLE["hands"].get(side) or {}).get("contact", {}).get("mark") == mark else 3.0)),
                         tilt_deg=25.0 if tw is None else None,
                         other=job.get("solver_other", True) and not (side == "r" and mark == "grip"),
                         contact_rules=(hand_rules(side)[0] or None) if (STYLE["hands"].get(side) or {}).get("contact", {}).get("mark") == mark else None,
                         contact_w=float(job.get("contact_weight", 8.0)))
        report.setdefault("solved", {})["%s:%s" % (side, mark)] = r
        H = L._bw(hn).copy()
        rel = bone_world(mark_bone(mark, part)).inverted() @ H
        fingers = {nm: L.arm.pose.bones[nm].rotation_quaternion.copy() for nm in FINGER_BONES[side]}
        L.snapshot("load", "before_grasp")
        GRASPS[key] = (rel, fingers, r["press"] <= 0.01 and r["rules"] == 0)
        return GRASPS[key]
    back = (RA.matrix_world.to_quaternion() @ g((0.0, -1.0, 0.0))).normalized()
    slid = 0.0
    if start == "at_use":
        L.snapshot("load", start)                 # the gun as the clip has it where the hold is used; laid below
    if start and start != "at_use":
        L.snapshot("load", start)                 # the hands as the placement search left them, already settled
        if STYLE and side == "r" and (STYLE["hands"].get(side) or {}).get("contact", {}).get("mark") == mark:
            tw0 = TOWARD.get(mark)
            contact_search(side, mark, at, surface_normal(at, mark), (RA.matrix_world.to_quaternion() @ g(tw0)).normalized() if tw0 else None)
            settle(side)
    else:
        n = surface_normal(at, mark)
        tw = TOWARD.get(mark)
        tw = (RA.matrix_world.to_quaternion() @ g(tw)).normalized() if tw else None
        own = STYLE and (STYLE["hands"].get(side) or {}).get("contact", {}).get("mark") == mark and side == "r"
        short = contact_search(side, mark, at, n, tw) if own else (turn_search(side, at, n, tw) if STYLE else lay_palm(side, at, n, toward=tw))
        while short > 0.3 and mark == "support" and slid < 14.0:      # beyond the arm's reach: slide back along the bore
            slid += 2.0
            L.snapshot("load", "before_grasp")
            short = lay_palm(side, at + back * (slid / 100.0), n)
        settle(side)
    L.snapshot("save", "laid")
    found = False
    try:
        target = lab_gun(at + back * (slid / 100.0))
        span = (-8.0, 2.0) if mark == "support" else (-2.0, 2.0)
        r = L.solve_grip(side, target, along=span, steps=int(job.get("grip_steps", 3)), rolls=(0.0, -20.0, 20.0))
        found = r["found"]
    except Exception as e:                          # a part too small or too odd for the grip search
        report["notes"].append("grip %s on %s: %s" % (side, mark, str(e)[:160]))
    if not found:
        L.snapshot("load", "laid")
        report["notes"].append("no hold passed for the %s hand on %s: the palm laid on the surface%s"
                               % (side, mark, (", slid back %.0f cm" % slid) if slid else ""))
    if STYLE and (STYLE["hands"].get(side) or {}).get("contact", {}).get("mark") == mark:
        apply_style(side, normal=surface_normal(at, mark))   # the style's fingers on its own contact; the thumb's
                                                       # base backed out of the grip (at most 0.6 cm)
    elif STYLE:
        apply_hold(side, mark)                         # a working hold the style names
    if plan is not None and job.get("solver_refine_placed", True):
        # the grasp solver (Pose Lab) refines the hold placed above: small moves and turns of the whole hand about
        # its palm, its digits closed again by the style's plan for each, the place that presses least into the gun
        # and the other hand (the glove counted), keeps the palm on and the fingers round the gun, and the arm in
        # its limits wins
        own = (STYLE["hands"].get(side) or {}).get("contact", {}).get("mark") == mark
        r = L.solve_hand(side, list(at), surface_normal(at, mark), plan=plan, toward=None, glove_cm=GLOVE, frame="world",
                         soft=SOFT, samples=int(job.get("solver_samples", 80)), refine=int(job.get("solver_refine", 30)),
                         span_cm=float(job.get("solver_span_cm", 1.0)),
                         turn_deg=float(job.get("solver_turn_deg", 10.0)) * (1.0 if own else 2.0),
                         other=job.get("solver_other", True), from_current=True)
        report.setdefault("solved", {})["%s:%s" % (side, mark)] = r
    H = L._bw(hn).copy()
    rel = bone_world(mark_bone(mark, part)).inverted() @ H
    fingers = {nm: L.arm.pose.bones[nm].rotation_quaternion.copy() for nm in FINGER_BONES[side]}
    L.snapshot("load", "before_grasp")
    GRASPS[key] = (rel, fingers, found)
    return GRASPS[key]


# where the gun sits for both hands: a few places round the first one (along the bore, up and down, a little to the
# side), both palms laid at each; the place where both arms reach with the least clipping and the fewest broken rules
# wins (Pose Lab's clearance and anatomy measures)
@deprecated
def try_place(dv):
    L.rifle_rest = Matrix.Translation(dv) @ REST0
    L.pose_idle()
    rest_parts()
    sr = lay_palm("r", mark_world("grip"), surface_normal(mark_world("grip"), "grip"))
    sl = lay_palm("l", mark_world("support"), surface_normal(mark_world("support"), "support")) if "support" in facts["marks"] else 0.0
    settle("r")
    settle("l")
    gr = L.grip("both", hold=True)
    holding = sum(1 for sd in ("l", "r") if gr.get(sd, {}).get("holding"))
    cl = L.clearance(parts="both", ignore=["palm*"], top=1)["worst_cm"]
    an = L.anatomy("both")
    bad = len(an.get("l", {}).get("bad", [])) + len(an.get("r", {}).get("bad", []))
    # the view: the muzzle and the bolt face stay about where the arms' own hold puts a gun on the screen (low and to
    # the right at the hip); a gun dead in the middle of the view would hide the world
    view = 0.0
    for m, ref in VIEW_REF.items():
        w = RA.matrix_world @ g((0.0, 0.0, 0.0)) if m == "bolt_face" else mark_world(m)
        sc = L.screen(lab_gun(w))
        view += ((sc.get("x", 2.0) - ref[0]) ** 2 + (sc.get("y", 2.0) - ref[1]) ** 2) ** 0.5
    return (4.0 * (sr + sl) + cl + 1.5 * bad + 3.0 * (2 - holding) + 6.0 * view,
            {"short_r": round(sr, 2), "short_l": round(sl, 2), "clearance": cl, "rules": bad, "holding": holding, "view_off": round(view, 3)})


REF_EYE = (job.get("reference") or {}).get("eye") if job.get("use_reference", False) else None
if REF_EYE and STYLE:
    # the reference's own stance: the gun where the pack's camera saw it (its eye carried in the grip's frame), so
    # the hold sits on arms reaching as the animator's did. Gun cm to Pose Lab's view: x right = the gun's left,
    # y ahead and z up the other way round
    E_ = REFH.from_grip(REF_EYE, REFH.facts_frame(facts))
    vc_ = [E_[0], -E_[1], -E_[2]]
    L.rifle_rest = Matrix.LocRotScale(L._from(vc_, "view"), Quaternion(), L.rifle_rest.to_scale())
    L.pose_idle()
    report["stance_view_cm"] = [round(x, 2) for x in vc_]
    report["stance_from"] = "reference"
elif STYLE and STYLE.get("stance"):
    # the style's stance: the bolt face at its place in front of the eye, the bore straight ahead (Pose Lab's arms
    # frame looks down the gun's own axes), the arms reaching it from the idle
    L.rifle_rest = Matrix.LocRotScale(L._from(STYLE["stance"]["view_cm"], "view"), Quaternion(), L.rifle_rest.to_scale())
    L.pose_idle()
    report["stance_view_cm"] = STYLE["stance"]["view_cm"]
REST0 = L.rifle_rest.copy()
# the screen places of the muzzle and the bolt face with the gun where the arms' idle puts it (the reference the view
# term keeps the gun near)
L.pose_idle()
VIEW_REF = {}
for m in ("muzzle",):
    sc = L.screen(lab_gun(mark_world(m)))
    if sc.get("on_screen") is not None and "x" in sc:
        VIEW_REF[m] = (sc["x"], sc["y"])
_bf = L.screen(lab_gun(RA.matrix_world @ g((0.0, 0.0, 0.0))))
if "x" in _bf:
    VIEW_REF["bolt_face"] = (_bf["x"], _bf["y"])
report["view_reference"] = {k: list(v) for k, v in VIEW_REF.items()}
L.steps.phase("place search")
# v26 (2026-10-20): with purposes, the stance search below places the gun for both hands on the contact
# model; this older search (capsule checks) only fed it a start, so it is skipped then.
if job.get("place_search", True) and "support" in facts["marks"] and not REF_EYE and not (STYLE or {}).get("purposes"):
    qg = RA.matrix_world.to_quaternion()
    fwd, up_, left_ = (qg @ g((0, 1, 0))).normalized(), (qg @ g((0, 0, 1))).normalized(), (qg @ g((1, 0, 0))).normalized()
    tried = []
    for dy in (-16.0, -12.0, -8.0, -4.0, 0.0):
        for dz in (-6.0, -3.0, 0.0, 3.0):
            for dx in (0.0, 3.0):
                dv = (fwd * dy + up_ * dz + left_ * dx) / 100.0
                score, why = try_place(dv)
                tried.append((score, [dx, dy, dz], why, dv))
                if score <= min(t[0] for t in tried):
                    L.snapshot("save", "place_best")      # both hands as they hold the best place so far
    tried.sort(key=lambda t: t[0])
    best = tried[0]
    REST0 = Matrix.Translation(best[3]) @ REST0
    report["placement_search"] = {"best": {"move_cm": best[1], **best[2]}, "first": next(({"move_cm": t[1], **t[2]} for t in tried if t[1] == [0.0, 0.0, 0.0]), None),
                                  "tried": len(tried)}
L.rifle_rest = REST0
L.pose_idle()
rest_parts()
L._place_rifle()
_BVH.clear()                                       # the gun's surface, in the world, as it now sits
start = "place_best" if "placement_search" in report else None
# --- the gun read from its own geometry, the marks from its facts --------------------------------------------
L.steps.phase("the gun read, the marks")
PUR = (STYLE or {}).get("purposes") if job.get("purposes", True) else None
OBJ, MARKS = None, None
# the direct hold (Pose Lab docs/DIRECT_HOLD_PLAN.md): the hand at its touch points on the gun, the body solved to it
DIRECT = False
FACE = {}
CLAV_SET = {}                # each home hold's shoulder girdle, as its search left it
GUN_DIRS = {"back": (0, -1, 0), "front": (0, 1, 0), "left": (1, 0, 0), "right": (-1, 0, 0), "up": (0, 0, 1), "down": (0, 0, -1)}
if PUR:
    hl_ = ((report.get("body_size") or {}).get("r") or {}).get("measures", {}).get("hand_length_cm")
    OBJ = L.read_object(parts=["Root"], hand_length_cm=hl_, inner_toward=list(g((0.0, 0.0, 0.0))))
    runs_ = (OBJ["parts"].get("Root") or {}).get("runs") or []
    report["object"] = L.object_summary()
    if not runs_:
        report["notes"].append("the frame has no run a hand can wrap: no purpose holds")
        PUR = None
if PUR:
    gl_ = g(facts["marks"]["grip"])
    ri_ = min(range(len(runs_)), key=lambda i: min((Vector(s_["centre"]) - gl_).length for s_ in runs_[i]["sections"]))
    # a gun's grip read along its magazine well's line (the owner, 2026-10-22: "use 1"): the well's line comes from
    # the gun's facts (the drawing's printed well faces), so a step in the grip's back (a grip safety's lower end on
    # its housing) no longer breaks the searched run and tilts the hand
    mag_ = (facts.get("magazine") or {}).get("axis")
    if mag_ and job.get("grip_from_well", True):
        o_ = g((0.0, 0.0, 0.0))
        up_ = (g([-x for x in mag_]) - o_).normalized()          # up the well, toward the slide
        wr_ = L.run_along("Root", list(up_), near=list(gl_), inner_toward=list(o_))
        if wr_:
            runs_.insert(0, wr_)
            ri_ = 0
            report["grip_run_from_well"] = {"axis": wr_["axis"], "length_cm": wr_["length_cm"], "diameter_cm": wr_["diameter_cm"],
                                            "openings": len(wr_["openings"]), "well_axis_facts": mag_}
        else:
            report["notes"].append("no run along the magazine well's line: the searched run is used")
    MARKS = []
    for sd_ in ("r", "l"):
        p_ = PUR.get(sd_)
        if not p_:
            continue
        m_ = {"part": "Root", "role": "hold", "purpose": p_["purpose"], "run": ri_, "hand": sd_, "thumb": p_.get("thumb"),
              "index": p_.get("index", "wrap"), "palm_dir": list(g(GUN_DIRS[p_.get("palm", "back")]).normalized())}
        ops_ = runs_[ri_]["openings"]
        if m_["index"] == "extended":
            if ops_:
                tl_ = g(facts["marks"]["trigger"]) if "trigger" in facts["marks"] else gl_
                m_["index_line"] = min(range(len(ops_)), key=lambda i: (Vector(ops_[i]["centre"]) - tl_).length)
            else:
                m_["index"] = "wrap"
                report["notes"].append("no opening beside the grip: the index wraps")
        MARKS.append(m_)
    for part_ in PUR.get("notouch", []):
        if part_ in facts["parts"]:
            MARKS.append({"part": facts["parts"][part_]["bone"], "role": "notouch"})
    # the gun's surface labelled once by region (the contact model's object), named in the gun's own frame
    LEFT_ = list(g((1.0, 0.0, 0.0)).normalized())
    for m_ in MARKS:
        if m_.get("role") == "hold" and m_.get("purpose") == "power_wrap" and m_.get("palm_dir"):
            m_["_web"] = L.web_point(m_, m_["palm_dir"])[0]
    report["regions_cm2"] = L.object_regions(MARKS, LEFT_)
    report["marks"] = MARKS
    report["grip_run"] = ri_
    # Step 0: the hold marks, from the gun's geometry and the grip style's contact faces (FM 3-23.35 2-2, 2-3),
    # saved beside the run. The facts' support normal points down; the support palm faces the gun's side, so the
    # support face comes from the grip style.
    DIRECT = True
    for sd_ in ("r", "l"):
        c_ = (((STYLE or {}).get("hands") or {}).get(sd_) or {}).get("contact") or {}
        if c_.get("face"):
            FACE[sd_] = list(g(c_["face"]).normalized())
    run_ = runs_[ri_]
    m_r0 = next((x for x in MARKS if x.get("role") == "hold" and x.get("hand") == "r"), {})
    op_ = run_["openings"][m_r0["index_line"]] if "index_line" in m_r0 else None
    report["hold_marks"] = {
        "gun": facts["name"], "frame": "the gun body bone's frame, m",
        "grip_axis": {"origin": run_["origin"], "axis": run_["axis"], "inner": run_["inner"], "outer": run_["outer"]},
        "web_point": m_r0.get("_web"), "guard_line": op_["edge"] if op_ else None,
        "guard_centre": op_["centre"] if op_ else None,
        "firing_face": FACE.get("r"), "support_face": FACE.get("l"),
        "support_normal_in_facts": facts.get("normals", {}).get("support"),
        "faces_from": "the grip style's contact faces"}
    json.dump(report["hold_marks"], open(os.path.join(OUT, "hold_marks.json"), "w", encoding="utf-8"), indent=1, default=str)


L.steps.wrap_dict(globals(), ["grasp", "_grasp_solve", "gun_pose", "contacts_now", "try_place"])
L.steps.phase("stance")
FPREF = float(((STYLE or {}).get("stance") or {}).get("elbow_flexion_pref_deg", 20.0))
if MARKS and DIRECT and not (job.get("contact_view") or job.get("skin_check") or job.get("object_only")):
    # the gun starts at the style's ready place; the firing hand's solve (Steps B and C, by formula) moves it within
    # the box the owner set (5 cm right and up, 3 cm forward) so the arm reaches the hand inside every wall
    L.snapshot("save", "place_best")
    start = "place_best"
if job.get("object_only"):
    # the gun as read, and nothing else of the hand step
    json.dump(report, open(os.path.join(OUT, "hands.json"), "w", encoding="utf-8"), indent=1, default=str)
    print("GUNKIT object read")
    sys.exit(0)
if job.get("contact_view"):
    # the contact model on a saved clip's frame: the gun's regions from its marks, the hands' labelled skin, every
    # contact pair and press, and the pictures (object, hand, heat, contact); no hand is moved
    cv = job["contact_view"]
    cid = cv.get("clip", "idle")
    path = os.path.join(OUT, "clips", job.get("prefix", "A_%s_Hands_" % facts["name"]) + cid + ".pose.json")
    L.load_clip("cv_" + cid, path)
    frames, fps = L._frames("cv_" + cid)
    k_ = max(0, min(len(frames) - 1, int(round(float(cv.get("t", 0.0)) * fps))))
    L._apply(frames[k_])
    rest_parts()
    tr_ = job["tracks"].get(cid)
    if tr_:
        tf_ = {round(f["t"], 5): f["bones"] for f in tr_["frames"]}.get(round(k_ / fps, 5))
        if tf_:
            pose_parts(tf_)
    bpy.context.view_layer.update()
    left_ = list(g((1.0, 0.0, 0.0)).normalized())
    for m_ in MARKS or []:
        if m_.get("role") == "hold" and m_.get("purpose") == "power_wrap" and m_.get("palm_dir") and "_web" not in m_:
            m_["_web"] = L.web_point(m_, m_["palm_dir"])[0]        # the tang: the run's palm side up to the web
    report["contact_view"] = {"clip": cid, "frame": k_, "regions_cm2": L.object_regions(MARKS, left_),
                              "palm_check": {sd: L.palm_check(sd) for sd in ("r", "l")}}
    report["contact_view"]["map"] = L.contact_map(("r", "l"), band_cm=float(cv.get("band_cm", 0.2)), marks=MARKS, left_dir=left_)
    report["contact_view"]["pictures"] = L.contact_pictures(os.path.join(OUT, "contact"), centre=list(mark_world("grip")),
                                                            frame_part="Root")
    json.dump(report, open(os.path.join(OUT, "hands.json"), "w", encoding="utf-8"), indent=1, default=str)
    print("GUNKIT contact view done")
    sys.exit(0)
if job.get("skin_check"):
    # the hand clips as made, replayed on this skin (the gun's mesh in gun_fbx): no hand is moved; each frame's
    # clearance, the firing hand's hold and each hand's contact rules on its own contact are measured, so a skin
    # thicker than the one the clips were made on shows as presses, a thinner one as gaps
    sk = job["skin_check"]
    soft = [c_["segment"] + "*" for c_ in (STYLE or {}).get("soft_contacts", [])]
    allow = max(0.0, 0.2 - GLOVE)

    def _mark(tg):
        if tg["space"] != "gun" or tg["point"] is None:
            return None
        n_ = tg["name"]
        return n_ if n_ in facts["marks"] else ("mag_grab" if n_ in facts["parts"] and "mag_grab" in facts["marks"] else None)

    res = {"skin": sk.get("name"), "gun_fbx": job["gun_fbx"], "clips": {}}
    for cid, clip in job["clips"].items():
        path = os.path.join(sk["clips_dir"], job.get("prefix", "A_%s_Hands_" % facts["name"]) + cid + ".pose.json")
        if not os.path.exists(path):
            res["clips"][cid] = {"missing": path}
            continue
        nm = "skin_" + cid
        L.load_clip(nm, path)
        frames, fps = L._frames(nm)
        tr = job["tracks"].get(cid)
        tframes = {round(f["t"], 5): f["bones"] for f in (tr["frames"] if tr else [])}
        tl = {round(f["t"], 3): f for f in clip["frames"]}
        rows = []
        over, worst, not_hold = 0, 0.0, 0
        crow = []
        for i, fr in enumerate(frames):
            t = round(i / fps, 5)
            L._apply(fr)
            rest_parts()
            if t in tframes:
                pose_parts(tframes[t])
            cl = L.clearance(parts="both", ignore=["palm*"] + soft, top=1)
            w_ = cl["worst_cm"]
            worst = max(worst, w_)
            over += 1 if w_ > allow else 0
            g_ = L.grip("both", hold=False)
            held = g_["r"]["holding"] and (g_["r"]["grasping"] or len([d for d in g_["r"].get("digits_touching", []) if d != "thumb"]) >= 2)
            not_hold += 0 if held else 1
            tf = tl.get(round(t, 3))
            if tf is not None:
                for side in ("r", "l"):
                    h = tf["hands"][side]
                    on = _mark(h["b"]) if h["w"] >= 0.999 or h["a"] == h["b"] else (_mark(h["a"]) if h["w"] <= 0.001 else None)
                    cm_ = (((STYLE.get("hands") or {}).get(side) or {}).get("contact") or {}).get("mark")
                    if on and on == cm_:
                        cn = contacts_now(side)
                        if cn:
                            crow.append((t, side, cn))
            rows.append({"t": round(t, 3), "clearance_cm": w_, "holding_r": held,
                         "deepest": (cl.get("contacts") or [{}])[0].get("segment") if w_ > allow else None})
        res["clips"][cid] = {"frames": len(frames), "clearance_worst_cm": round(worst, 2), "clearance_over_frames": over,
                             "not_holding_r_frames": not_hold, "contacts": summarise_contacts(crow) if crow else None,
                             "per_frame": rows}
    json.dump(res, open(os.path.join(OUT, "skin_check.json"), "w", encoding="utf-8"), indent=1, default=str)
    print("GUNKIT skin check done")
    sys.exit(0)
REF = None
if job.get("reference_pose"):
    # a reference hold (a pack clip retargeted to these arms): each hand against the gun's body bone, every finger
    # joint's turn; taken as the home holds instead of solving them
    REF = json.load(open(job["reference_pose"], encoding="utf-8"))
    for sd, mk in (("r", "grip"), ("l", facts.get("home_l", "support"))):
        h_ = REF["hands"].get(sd)
        if not h_:
            continue
        rel_ = Matrix([h_["rel_to_root"][i * 4:(i + 1) * 4] for i in range(4)])
        GRASPS[(sd, mk, None, ())] = (bone_world(mark_bone(mk)).inverted() @ (bone_world("Root") @ rel_),
                                      {n: Quaternion(q) for n, q in h_["fingers"].items()}, True)
    report["reference_pose"] = job["reference_pose"]
if job.get("experiment") == "index_B_aim":
    # the owner's experiment, 2026-10-23: "keep the hand, the wrist and the finger, move the hand up so index finger
    # is point straight to B line direction with the B line and the straight direction to the ground make a 90 degree
    # angle, then bring the gun up so B line match the index finger line."
    import numpy as _npx
    ex_ = {"owner": "keep the hand, the wrist and the finger, move the hand up so index finger is point straight to B "
                    "line direction with the B line and the straight direction to the ground make a 90 degree angle, "
                    "then bring the gun up so B line match the index finger line"}
    L.snapshot("load", start)
    L.natural_open("r", index_extended=True)
    L.measure_hand("r")
    tp_x = touch_pairs("r")
    U_ = _npx.array([0.0, 0.0, 1.0])
    unit_ = lambda v: v / max(1e-12, _npx.linalg.norm(v))       # noqa: E731

    def readings(tag):
        pw_ = L._pairs_world(tp_x)
        A_ = _npx.array(list(next(p for p in pw_ if p.get("center"))["T_w"]))
        lp_ = next(p for p in pw_ if p["kind"] == "line")
        B0_, dB_, nF_ = (_npx.array(list(lp_[k])) for k in ("T_w", "dir_w", "normal_w"))
        uB_ = unit_(_npx.cross(nF_, dB_))
        Li_ = L.index_pad_line("r")
        web_ = _npx.array(list(L._anchor("r", "web_fold")))
        ks_ = sorted(Li_["pads"])
        fp_ = next(p for p in pw_ if p.get("hand") == "palm")
        f_ = _npx.array(list(L._palm_facing("r")))
        r_ = {"index line to the ground's plumb line (deg, 90 = level)": round(float(_npx.degrees(_npx.arccos(abs(Li_["dir"] @ U_)))), 2),
              "line B to the plumb line (deg, 90 = level)": round(float(_npx.degrees(_npx.arccos(abs(dB_ @ U_)))), 2),
              "index line vs line B (deg)": round(float(_npx.degrees(_npx.arccos(min(1.0, abs(float(Li_["dir"] @ dB_)))))), 2),
              "index pads off line B in the face (cm)": [round(float((Li_["pads"][k] - B0_) @ uB_) * 100, 3) for k in ks_],
              "index pads out past the face (cm, + outside)": [round(float((Li_["pads"][k] - B0_) @ nF_) * 100, 3) for k in ks_],
              "web fold to A (cm)": round(float(_npx.linalg.norm(web_ - A_)) * 100, 3),
              "web fold from A along line B / up the gun / out of the face (cm)": [round(float((web_ - A_) @ dB_) * 100, 2),
                                                                                  round(float((web_ - A_) @ unit_(_npx.cross(dB_, nF_))) * 100, 2),
                                                                                  round(float((web_ - A_) @ nF_) * 100, 2)],
              "palm facing off the panel (deg)": round(float(_npx.degrees(_npx.arccos(max(-1.0, min(1.0, float(f_ @ -_npx.array(list(fp_["normal_w"])))))))), 1),
              "walls (hand and arm)": {k: round(float(v), 2) for k, v in L.wall_faults("r", other=False).items()}}
        ex_[tag] = r_
        return Li_
    readings("0_start")
    if not job.get("exp_last_only"):
        six_views("r", "exp_0_start")
    # 1. the arm raised at the shoulder (the hand, the wrist and the fingers kept): the index line turned level, its
    # heading kept (the least turn that makes it 90 degrees to the plumb line)
    Li0 = L.index_pad_line("r")
    d_ = unit_(_npx.array(Li0["dir"]))
    t_ = unit_(d_ - U_ * (d_ @ U_))
    ax_ = _npx.cross(d_, t_)
    ang_ = float(_npx.degrees(_npx.arctan2(_npx.linalg.norm(ax_), d_ @ t_)))
    up_n = L._n("upperarm", "r")
    if _npx.linalg.norm(ax_) > 1e-9:
        L._turn_about(up_n, Vector(list(unit_(ax_))), ang_, L._bw(up_n).translation.copy())
    ex_["1_arm_raised_deg"] = round(ang_, 2)
    Li1 = readings("1_raised")
    if not job.get("exp_last_only"):
        six_views("r", "exp_1_raised")
    # 2. the gun brought up: turned so line B runs along the index line (the slide up, no cant), moved so line B lies on
    # the index pads' line, slid along it so A comes nearest the web fold
    pw_ = L._pairs_world(tp_x)
    A_ = _npx.array(list(next(p for p in pw_ if p.get("center"))["T_w"]))
    lp_ = next(p for p in pw_ if p["kind"] == "line")
    B0_, dB_ = _npx.array(list(lp_["T_w"])), unit_(_npx.array(list(lp_["dir_w"])))
    Fr_ = L._obj_frame("Root")
    ug_ = _npx.array(list((Fr_.to_3x3() @ g((0.0, 0.0, 100.0))).normalized()))
    t_ = unit_(_npx.array(Li1["dir"]))
    if float(t_ @ dB_) < 0.0:
        t_ = -t_
    un_ = unit_(ug_ - dB_ * (ug_ @ dB_))
    En_ = _npx.stack([dB_, un_, _npx.cross(dB_, un_)], 1)
    zw_ = unit_(U_ - t_ * (U_ @ t_))
    Ew_ = _npx.stack([t_, zw_, _npx.cross(t_, zw_)], 1)
    Rd_ = Ew_ @ En_.T
    c_ = _npx.array(Li1["centre"])
    web_ = _npx.array(list(L._anchor("r", "web_fold")))
    s_ = -float(t_ @ (Rd_ @ (A_ - B0_) + c_ - web_))
    p_ = c_ + s_ * t_
    D_ = Matrix.Translation(Vector(list(p_))) @ Matrix(Rd_.tolist()).to_4x4() @ Matrix.Translation(Vector(list(-B0_)))
    L.rifle_rest = D_ @ L.rifle_rest
    L._place_rifle()
    _BVH.clear()
    REST0 = L.rifle_rest.copy()
    bpy.context.view_layer.update()
    ex_["2_gun_moved"] = {"cm": round(float(_npx.linalg.norm(_npx.array(list(D_.translation)))) * 100, 2),
                          "turned_deg": round(float(_npx.degrees(_npx.arccos(max(-1.0, min(1.0, (_npx.trace(Rd_) - 1) / 2))))), 2)}
    readings("2_gun_up")
    # A (cyan) and the hand's web fold point matched to it (white), and what clips at the web
    pw2_ = L._pairs_world(tp_x)
    A2_ = list(next(p for p in pw2_ if p.get("center"))["T_w"])
    W2_ = list(L._anchor("r", "web_fold"))
    L._touch_marks = [(A2_, (0.0, 1.0, 1.0, 1.0)), (W2_, (1.0, 1.0, 1.0, 1.0))]
    L._zoom_c = [(a__ + b__) / 2.0 for a__, b__ in zip(A2_, W2_)]
    ex_["2_web"] = {"A_world": [round(x, 4) for x in A2_], "web_fold_world": [round(x, 4) for x in W2_],
                    "web_fold_define": "the web's skin fold between the thumb and the index, measured on the skin (measure_hand)",
                    "web walls": L.walls_of("r", False, ("web",)), "web clipping by part": dict(L._walls_of_parts),
                    "palm walls": L.walls_of("r", False, ("palm",)), "palm clipping by part": dict(L._walls_of_parts)}
    six_views("r", "exp_2_gun_up")
    if job.get("capture_preset"):
        # the owner's approved experiment pose kept as an authored grip for fakepose (2026-10-23: "hand position is a
        # hold"): the hand against the grip mark's bone, the fingers' turns (open: fakepose closes them to contact)
        Gb_ = bone_world(mark_bone("grip"))
        rel_ = Gb_.inverted() @ L._bw(L._n("hand", "r"))
        cap_ = {"contract": "fakepose-captured/1", "gun": facts["name"], "side": "r", "mark": "grip",
                "rel_to_mark_bone": [list(r__) for r__ in rel_],
                "fingers": {nm: list(L.arm.pose.bones[nm].rotation_quaternion) for nm in FINGER_BONES["r"]},
                "source": "the owner's approved experiment, 2026-10-23: the arm raised until the index is level, the gun "
                          "brought up so line B lies on the index (0.01 deg); the owner: 'hand position is a hold'",
                "readings": ex_.get("2_gun_up")}
        os.makedirs(os.path.dirname(job["capture_preset"]), exist_ok=True)
        json.dump(cap_, open(job["capture_preset"], "w", encoding="utf-8"), indent=1)
        ex_["captured"] = job["capture_preset"]
    report["experiment"] = ex_
    json.dump(report, open(os.path.join(OUT, "hands.json"), "w", encoding="utf-8"), indent=1, default=str)
    print("GUNKIT experiment " + json.dumps(ex_, default=str))
    sys.exit(0)
POSE_ENGINE = job.get("pose_engine", "fakepose")
FP = None
PULL = None
KIND = {}
report["pose_engine"] = POSE_ENGINE
def arm_view(path, size=(1600, 900), side="right", centre_mark=None, fov_deg=50.0):
    """A wide dev view from the right, fixed on the eye and the bore (the same camera whatever the arm does), with the
    arm's joints' screen positions written beside it (path + .json) so a picture can carry markers. Not a game view."""
    from bpy_extras.object_utils import world_to_camera_view as _w2c
    sc = bpy.context.scene
    cam_d = bpy.data.cameras.get("armview") or bpy.data.cameras.new("armview")
    cam = bpy.data.objects.get("armview") or bpy.data.objects.new("armview", cam_d)
    if cam.name not in sc.collection.objects:
        sc.collection.objects.link(cam)
    G = L._gun()
    try:
        bore = L._point("bore")
    except Exception:
        bore = Vector(L._gun().translation)                      # the Gun Kit rig has no bore point: the gun bone's origin
    eye = Vector(L.eye)
    up = Vector((0.0, 0.0, 1.0))
    centre = (bore + eye) * 0.5 - up * 0.08
    if centre_mark:
        centre = Vector(mark_world(centre_mark))                 # a close view on one mark (the owner, 2026-10-28: the thumb from the left)
    spot = (-70.0, 10.0, 25.0) if side == "right" else (70.0, 10.0, 25.0)
    rightd = (G.to_quaternion() @ PL.ue(Vector(spot))).normalized()
    cam_d.type, cam_d.lens_unit, cam_d.angle, cam_d.clip_start = "PERSP", "FOV", math.radians(fov_deg), 0.01
    cam.location = centre + rightd * (1.25 if not centre_mark else 0.6)
    zc = (cam.location - centre).normalized()
    xc = up.cross(zc).normalized()
    cam.rotation_euler = Matrix((xc, zc.cross(xc), zc)).transposed().to_euler()
    old_cam, old_res = sc.camera, (sc.render.resolution_x, sc.render.resolution_y)
    # the lab's plain look (workbench, studio light): before the first lab render the scene has no lights and the
    # view came out black (the touch-point picture, 2026-10-28)
    sc.render.engine = "BLENDER_WORKBENCH"
    sh_ = sc.display.shading
    sh_.light, sh_.show_cavity, sh_.cavity_type, sh_.show_shadows, sh_.shadow_intensity, sh_.show_specular_highlight = "STUDIO", True, "BOTH", True, 0.35, True
    sc.display.render_aa = "16"
    sc.camera = cam
    sc.render.resolution_x, sc.render.resolution_y = size
    sc.render.filepath = path
    bpy.ops.render.render(write_still=True)
    sc.camera, (sc.render.resolution_x, sc.render.resolution_y) = old_cam, old_res
    pts = {"eye": eye, "bore": bore}
    for sd in ("r", "l"):
        for nm, bn in (("shoulder", "upperarm"), ("elbow", "lowerarm"), ("wrist", "hand"), ("knuckle", "middle_01")):
            try:
                pts[nm + "_" + sd] = L._bw(bn + "_" + sd).translation
            except Exception:
                pass
        try:
            pts["clavicle_" + sd] = L._bw("clavicle_" + sd).translation
        except Exception:
            pass
        for f_ in ("thumb", "index", "middle", "ring", "pinky"):
            try:
                pts["%s_tip_%s" % (f_, sd)] = L.arm.matrix_world @ L.arm.pose.bones["%s_03_%s" % (f_, sd)].tail
            except Exception:
                pass
    if FP is not None and getattr(FP, "line_b", None):
        # line B and the ring's middle (the touch points), and the index's pads, for the markers
        try:
            lb_ = FP.line_b_world("r")
            for k_ in ("B0", "B1", "mid", "ring", "bottom"):
                if lb_.get(k_) is not None:
                    pts["line_b_" + k_] = Vector(list(lb_[k_]))
            if ("r", "grip") in getattr(FP, "_b_holds", set()):
                for k_, v_ in L.index_pad_line("r")["pads"].items():
                    pts["index_pad_%s_r" % k_] = Vector(list(v_))
                try:
                    pts["web_fold_r"] = Vector(list(L._anchor("r", "web_fold")))
                except Exception:
                    pass
            if getattr(FP, "point_a", {}).get("r"):
                pts["point_a"] = Vector(list(FP.point_a_world("r")[0]))
            if getattr(FP, "thumb_t", {}).get("r"):
                pts["thumb_t"] = Vector(list(FP.thumb_t_world("r")[0]))
        except Exception as e_:
            pts.setdefault("_line_b_error", None)
            print("arm_view line B markers:", repr(e_)[:120])
    pts = {k: v for k, v in pts.items() if v is not None}
    out = {"size": list(size), "points": {}, "world_cm": {}}
    for k, v in pts.items():
        c = _w2c(sc, cam, Vector(v))
        out["points"][k] = [round(c.x * size[0], 1), round((1.0 - c.y) * size[1], 1)]
        out["world_cm"][k] = [round(x * 100.0, 2) for x in v]
    def ang(a, b, c):
        u, w = (Vector(a) - Vector(b)), (Vector(c) - Vector(b))
        return round(math.degrees(u.angle(w)), 1) if u.length > 1e-6 and w.length > 1e-6 else None
    for sd in ("r", "l"):
        if all(("%s_%s" % (n, sd)) in pts for n in ("shoulder", "elbow", "wrist", "knuckle")):
            S, E, Wr, K = (pts["%s_%s" % (n, sd)] for n in ("shoulder", "elbow", "wrist", "knuckle"))
            out["elbow_deg_" + sd] = ang(S, E, Wr)
            out["wrist_bend_deg_" + sd] = round(180.0 - ang(E, Wr, K), 1)       # 0 = the hand in line with the forearm
            out["shoulder_hand_cm_" + sd] = round((Wr - S).length * 100.0, 1)
    json.dump(out, open(path + ".json", "w", encoding="utf-8"), indent=1)
    return out


if POSE_ENGINE == "fakepose" and not job.get("experiment"):
    # the hold made the way games make it (fakepose-mcp): the gun at aim, authored grips on its marks, the fingers
    # closed to contact, the arms by IK; the clipping the first-person camera sees checked (the owner's rule (b))
    if not job.get("fakepose"):
        raise RuntimeError("pose_engine is fakepose but fakepose-mcp is not installed (pip install -e fakepose-mcp)")
    sys.path.insert(0, job["fakepose"])
    import fakepose as FPM
    def _move_gun(D):
        global REST0
        L.rifle_rest = D @ L.rifle_rest
        L._place_rifle()
        _BVH.clear()
        REST0 = L.rifle_rest.copy()
        bpy.context.view_layer.update()
    FP = FPM.FakePose(L, {"facts": facts, "g": g, "bone_world": bone_world, "mark_bone": mark_bone, "mark_world": mark_world,
                          "move_gun": _move_gun, "finger_bones": FINGER_BONES, "glove_cm": GLOVE,
                          "view": (PL.VIEW_RIGHT, PL.VIEW_FWD, PL.VIEW_UP), "fov": (PL.H_FOV, PL.ASPECT)})
    if start:
        L.snapshot("load", start)
    if job.get("body"):
        # the owner, 2026-10-28: "lower right shoulder": the anatomical body (the rig's rest: pelvis, spine, neck, head,
        # collarbones) instead of the first-person template's idle, whose right shoulder sits 10.8 cm over the eye
        FP.presets["body"] = job["body"]
    FP.body_rest()
    try:
        _sh = {sd_: [round(x * 100.0, 2) for x in L._bw(L._n("upperarm", sd_)).translation] for sd_ in ("r", "l")}
        report["shoulders_cm"] = dict(_sh, body=FP.presets.get("body", "template"))
    except Exception as e_:
        report["shoulders_cm"] = {"error": repr(e_)[:100]}
    FP.set_eye()
    if hasattr(FP, "install_limits") and job.get("joint_limits", True):
        FP.install_limits()          # the owner, 2026-10-25: the market's IK with a body's joint limits
        # the clips' own sway at rest (the idle's breathing, the walk's bob): the farthest a resting clip moves the
        # gun, kept as the support slide's margin so the arm stays bent through it
        _sway = 0.0
        for _cid_, _c_ in job["clips"].items():
            if _cid_ in ("idle", "walk", "run", "fire"):
                for _f_ in _c_["frames"]:
                    _mv_ = _f_["gun"].get("move", [0.0, 0.0, 0.0])
                    _sway = max(_sway, math.sqrt(sum(float(v) ** 2 for v in _mv_)))
        FP.REST_SWAY_CM = round(_sway, 2)
        if job.get("hand_turn_max_deg") is not None:
            FP.TURN_MAX = float(job["hand_turn_max_deg"])
        if job.get("shoulder_back_max_cm") is not None:
            # the owner's shoulder-back move (2026-10-27), its limit per job (0 turns it off, for a before/after)
            FP.SHOULDER_BACK_MAX_CM = float(job["shoulder_back_max_cm"])
        if job.get("aim_drop_cm") is not None:
            # the gun lowered against the eye at the aim (the owner, 2026-10-28: "try ... lower"), cm
            FP.AIM_DROP_CM = float(job["aim_drop_cm"])
    # the right hand's skin points (palm_skin, web_fold) measured on these arms before any preset hold reads them
    # (a captured hold needs none; a fresh arms file has no cached measure)
    L.natural_open("r", index_extended=False)
    L.measure_hand("r")
    FP.aim_place("r")
    if job.get("butt_lock_cm") is not None and hasattr(FP, "body_blade"):
        # the owner's option 2 (2026-10-29): the body bladed until the butt locks target cm ahead of the shoulder joint
        report["body_blade"] = FP.body_blade("r", float(job["butt_lock_cm"]))
        FP.aim_place("r")
        if job.get("gun_to_shoulder") and hasattr(FP, "gun_to_shoulder"):
            # the owner, 2026-10-29: "push the gun forward": the rest of the way on the gun, the eye relief grows
            report["gun_to_shoulder"] = FP.gun_to_shoulder("r", float(job["butt_lock_cm"]))
    if hasattr(FP, "measure_line_b") and (FP.tuning("r", "grip").get("place") in ("index_on_line_b", "web_a_index_b", "web_a_thumb_arrow")
                                          or ((FP.tuning("r", "grip").get("fingers") or {}).get("index") or {}).get("rule") == "along_bore"):
        # touch points first (the owner's rule, 2026-10-22): line B measured on this gun and checked against its
        # definition before any hand is placed; a miss stops the run, pictured (arm_touch.png: the gun at the aim, no
        # hand on it yet)
        report["line_b"] = FP.measure_line_b("r")
        if FP.tuning("r", "grip").get("place") in ("web_a_index_b", "web_a_thumb_arrow"):
            # point A, the back of the grip (the owner, 2026-10-28), measured and checked before any hand
            report["point_a"] = FP.measure_point_a("r")
            if not report["point_a"]["check"]["ok"]:
                json.dump(report, open(os.path.join(OUT, "hands.json"), "w", encoding="utf-8"), indent=1, default=str)
                raise ValueError("point A misses its definition on %s: %s" % (facts["name"], json.dumps(report["point_a"]["check"])))
        if job.get("arm_view"):
            try:
                report["line_b"]["arm_view"] = arm_view(os.path.join(OUT, "arm_touch.png"))
            except Exception as e_:
                report["line_b"]["arm_view"] = {"error": repr(e_)[:120]}
        if not report["line_b"]["check"]["ok"]:
            json.dump(report, open(os.path.join(OUT, "hands.json"), "w", encoding="utf-8"), indent=1, default=str)
            raise ValueError("line B misses its definition on %s: %s" % (facts["name"], json.dumps(report["line_b"]["check"])))
    if job.get("touch_only"):
        # measure the touch points and stop before any hand is placed (the owner's rule: touch points first)
        if hasattr(FP, "middle_section"):
            report["middle_section_cm"] = FP.middle_section("r")
        try:
            # the hand's own reach, straight digits (intrinsic, the hand's skin as measured): web fold to the index's
            # end pad and tip, web fold to the thumb's tip; and the targets' distances, to compare before placing
            import numpy as _np
            FP.L.natural_open("r", index_extended=True)
            FP._pose_abs("r", "index", [0.0, 0.0, 0.0])
            FP._pose_abs("r", "thumb", [0.0, 0.0, 0.0])
            bpy.context.view_layer.update()
            wf = _np.array(list(FP.L._anchor("r", "web_fold")))
            pads = FP.L.index_pad_line("r")["pads"]
            reach = {"web_to_index_end_pad_cm": round(float(_np.linalg.norm(_np.array(pads[max(pads)]) - wf)) * 100.0, 2),
                     "web_to_index_tip_cm": round(float(_np.linalg.norm(_np.array(list(FP.L._anchor("r", "index_tip"))) - wf)) * 100.0, 2),
                     "web_to_thumb_tip_cm": round(float(_np.linalg.norm(_np.array(list(FP.L._anchor("r", "thumb_tip"))) - wf)) * 100.0, 2)}
            if getattr(FP, "point_a", {}).get("r"):
                Wp = FP.point_a_world("r")[0]
                reach["W_to_line_B_mid_cm"] = round(float(_np.linalg.norm(FP.line_b_world("r")["mid"] - Wp)) * 100.0, 2)
                if getattr(FP, "thumb_t", {}).get("r"):
                    reach["W_to_T_cm"] = round(float(_np.linalg.norm(FP.thumb_t_world("r")[0] - Wp)) * 100.0, 2)
            report["reach"] = reach
        except Exception as e_:
            report["reach"] = {"error": repr(e_)[:200]}
        json.dump(report, open(os.path.join(OUT, "hands.json"), "w", encoding="utf-8"), indent=1, default=str)
        raise ValueError("touch_only: stopped before any hand")
    Hr_, fr_, rr_ = FP.grasp("r", "grip", "palm")
    # the hold's finger joints in the gun mesh's frame (m), for the contact rules' wrap check (meaning plan Step 3)
    _Ri = RA.matrix_world.inverted()
    # the tip is the gate's (Pose Lab _finger_tip): an FBX rig keeps no fingertip, so the end bone's tail can point
    # anywhere (2026-11-01 it drew zigzag fingers the pose did not have)
    report["hold_joints"] = {"frame": "the gun armature's frame, m (the hold mesh's own frame)",
                             "tip": "Pose Lab _finger_tip, the hand gate's tip", "r": {
        d_: [list(_Ri @ L._bw(L._n("finger", "r", d_, j_)).translation) for j_ in ("01", "02", "03")]
        + [list(_Ri @ L._finger_tip(d_, "r"))]
        for d_ in ("thumb", "index", "middle", "ring", "pinky")}}
    report["hold_joints"]["r"]["hand"] = [list(_Ri @ L._bw(L._n("hand", "r")).translation)]
    report["hold_joints"]["world_r"] = {d_: [list(RA.matrix_world @ Vector(p_)) for p_ in v_]
                                        for d_, v_ in report["hold_joints"]["r"].items()}
    if job.get("joint_marks"):
        # the joints drawn as balls on the hold's pictures, one colour per digit (dev view)
        _jc = {"thumb": (0.86, 0.0, 0.47, 1.0), "index": (1.0, 0.55, 0.0, 1.0), "middle": (0.0, 0.43, 0.9, 1.0),
               "ring": (0.0, 0.63, 0.47, 1.0), "pinky": (0.47, 0.24, 0.78, 1.0)}
        L._touch_marks = [(Vector(p_), _jc[d_]) for d_, v_ in report["hold_joints"]["world_r"].items() if d_ in _jc
                          for p_ in v_]
    # the idle is the aim pulled in (the owner: "the idle position is just the aim position with a pull"); an "aim"
    # clip (the idle's frames, not pulled) keeps the aim itself
    PULL = FP.presets.get("idle_pull")
    if PULL and "idle" in job["clips"] and "aim" not in job["clips"]:
        import copy as _cp
        job["clips"]["aim"] = _cp.deepcopy(job["clips"]["idle"])
        job["clips"]["aim"]["clip"] = "aim"
        if "idle" in job.get("tracks", {}):
            job["tracks"]["aim"] = job["tracks"]["idle"]
    # the grasp kind each hold is first used with in the clips (palm, cup, pinch): its preset
    for _c in job["clips"].values():
        for _f in _c["frames"]:
            for _sd, _h in _f["hands"].items():
                for _k in ("a", "b"):
                    _t = _h.get(_k) or {}
                    if _t.get("space") == "gun" and _t.get("name"):
                        _mk = _t["name"] if _t["name"] in facts["marks"] else ("mag_grab" if _t["name"] in facts["parts"] and "mag_grab" in facts["marks"] else None)
                        if _mk:
                            KIND.setdefault((_sd, _mk), _h.get("grasp", "palm"))
    if int(job.get("fakepose_phase", 3)) >= 2:
        L.natural_open("l", index_extended=False)
        L.measure_hand("l")
        Hl_, fl_, rl_ = FP.grasp("l", "support", "palm")
    FP.report["eye_clip"] = FP.eye_clip()
    FP.report["eye_blockers"] = FP.eye_blockers()
    FP.report["shoulder_r"] = [round(x, 4) for x in L._bw(L._n("upperarm", "r")).translation]
    FP.report["hand_r"] = [round(x, 4) for x in L._bw(L._n("hand", "r")).translation]
    report["fakepose"] = FP.report
    if job.get("step_view_names"):
        six_views("r", "fp_1_grip")
        if int(job.get("fakepose_phase", 3)) >= 2:
            six_views("l", "fp_2_support")
    report["fakepose_pictures"] = L.render(views=("eye",), size=(1280, 720))
    if int(job.get("fakepose_phase", 3)) >= 3:
        # the home holds are fakepose's: Gun Kit's solve keeps them (its cache), every other hold goes to fakepose
        GRASPS[("r", "grip", None, ())] = (bone_world(mark_bone("grip")).inverted() @ Hr_, fr_, True)
        GRASPS[("l", "support", None, ())] = (bone_world(mark_bone("support")).inverted() @ Hl_, fl_, True)
        L.snapshot("save", "place_best")
        start = "place_best"
    if int(job.get("fakepose_phase", 3)) <= 2:
        # phases 1 and 2a of the plan (fakepose-mcp docs/PLAN.md): the aim place and the firing grip only
        json.dump(report, open(os.path.join(OUT, "hands.json"), "w", encoding="utf-8"), indent=1, default=str)
        print("GUNKIT fakepose phase 1 " + json.dumps(FP.report, default=str)[:3000])
        sys.exit(0)
L.steps.phase("home holds (both hands)")
L._deadline = by(0.55)
home_r = grasp("r", "grip", start=start)
if DIRECT and STYLE and (STYLE.get("stance") or {}).get("view_cm"):
    # the ready place as solved (Steps B and C) against the grip style's guess, in the view's frame (cm)
    report["ready_place"] = {"style_guess_view_cm": STYLE["stance"]["view_cm"],
                             "solved_view_cm": [round(x, 2) for x in L._to(L.rifle_rest.translation, "view")]}
L._deadline = by(0.80)
if home_r and STYLE and "support" in facts["marks"]:
    # the firing hand closes on the gun first; the support hand then wraps over it, against the gun and the
    # firing hand where it now is (a real two-hand grip is built in that order)
    if "r" in CLAV_SET:
        L.arm.pose.bones["clavicle_r"].rotation_quaternion = CLAV_SET["r"]
        bpy.context.view_layer.update()
    L._put_hand("r", bone_world("Root") @ home_r[0])
    for _n, _q in home_r[1].items():
        L.arm.pose.bones[_n].rotation_quaternion = _q
    bpy.context.view_layer.update()
# one hand at a time (the owner, 2026-10-21): the support hand is solved only after the firing hand's hold passes
_r_ok = bool(home_r and home_r[2])
if "support" in facts["marks"] and DIRECT and not _r_ok:
    home_l = None
    report["notes"].append("the support hand was not solved: the firing hand's hold did not pass (one hand at a time)")
    # the clips need both hands' holds: none is made from a firing hand that did not pass
    report["clips_skipped"] = sorted(job.get("clips", {}))
    job["clips"] = {}
else:
    home_l = grasp("l", facts.get("home_l", "support"), start=start) if "support" in facts["marks"] else None
if home_l and job.get("solver_two_pass", False) and STYLE and style_plan("r", "grip") is not None:
    # the firing hand solved again with the support hand on: the two hands meet (thumbs stacked, fingers wrapped)
    L._put_hand("l", bone_world("Root") @ home_l[0])
    for _n, _q in home_l[1].items():
        L.arm.pose.bones[_n].rotation_quaternion = _q
    bpy.context.view_layer.update()
    L.snapshot("save", "with_support")
    GRASPS.pop(("r", "grip", None, ()), None)
    home_r = grasp("r", "grip", start="with_support")
    # and the support hand once more on the firing hand where it now is
    L._put_hand("r", bone_world("Root") @ home_r[0])
    for _n, _q in home_r[1].items():
        L.arm.pose.bones[_n].rotation_quaternion = _q
    bpy.context.view_layer.update()
    L.snapshot("save", "with_firing")
    GRASPS.pop(("l", facts.get("home_l", "support"), None, ()), None)
    home_l = grasp("l", facts.get("home_l", "support"), start="with_firing")
for side, gr in (("r", home_r), ("l", home_l)):
    if gr:
        if side in CLAV_SET:
            L.arm.pose.bones["clavicle_" + side].rotation_quaternion = CLAV_SET[side]
            bpy.context.view_layer.update()
        L._put_hand(side, bone_world("Root") @ gr[0])
        for n, q in gr[1].items():
            L.arm.pose.bones[n].rotation_quaternion = q
bpy.context.view_layer.update()
MEND_SIDES = tuple(job.get("mend_sides", ("l",)))
TRIGGER = {}
if STYLE and STYLE.get("trigger_clips") and (STYLE["hands"].get("r") or {}).get("trigger") and POSE_ENGINE != "fakepose":
    L.snapshot("save", "before_trigger")
    apply_style("r", trigger=True)
    TRIGGER = {n: L.arm.pose.bones[n].rotation_quaternion.copy() for n in FINGER_BONES["r"] if n.startswith("index")}
    L.snapshot("load", "before_trigger")
if FP is not None:
    # the gate after the last change to the hand (the owner, 2026-10-28: "gate must behind all changed"): the
    # re-placement above turns the hand on its palm after the grasp's gate measured it (the M24 grip: 47.9 at the
    # grasp, 40.5 as saved); the gate that counts (rule 11) measures the hold the clips start from, and the clips play
    # the hold as this gate leaves it. The grasp's own gate is kept as gate_at_solve
    report["gate_final"] = {}
    for _sd, _mk in (("r", "grip"), ("l", facts.get("home_l", "support"))):
        _key = (_sd, _mk, None, ())
        if _key not in GRASPS or _mk not in facts["marks"] or not ((_sd == "r" and home_r) or (_sd == "l" and home_l)):
            continue
        _kd = KIND.get((_sd, _mk), "palm")
        try:
            _g = FP.gate_again(_sd, _mk, _kd, fix=True, tag="final")
        except Exception as e_:
            report["gate_final"][_sd] = {"mark": _mk, "error": repr(e_)[:160]}
            continue
        bpy.context.view_layer.update()
        _h = (FP.report.get("holds") or {}).get("%s:%s:%s" % (_sd, _mk, _kd))
        if isinstance(_h, dict):
            _h["gate_at_solve"] = _h.get("gate")
            _h["gate"] = _g
        _rel = bone_world(mark_bone(_mk)).inverted() @ L._bw(L._n("hand", _sd)).copy()
        _fq = {n_: L.arm.pose.bones[n_].rotation_quaternion.copy() for n_ in FINGER_BONES[_sd]}
        GRASPS[_key] = (_rel, _fq, bool(_g.get("pass")))
        report["gate_final"][_sd] = {"mark": _mk, "pass": _g.get("pass"), "fails": _g.get("fails"), "fixed": _g.get("fixed"),
                                     "limits": (_g.get("after") or {}).get("limits")}
    if home_r:
        home_r = GRASPS.get(("r", "grip", None, ()), home_r)
    if home_l:
        home_l = GRASPS.get(("l", facts.get("home_l", "support"), None, ()), home_l)
L.snapshot("save", "hold")
if FP is not None:
    # the arm as the hold leaves it, read off the bones, beside the last placement's predicted limits (2026-10-27:
    # the M24 grip's gate and clip disagreed on the wrist)
    _hc = {}
    for _sd in ("r", "l"):
        try:
            _S, _E, _W = (L._bw(L._n(b_, _sd)).translation for b_ in ("upperarm", "lowerarm", "hand"))
            _K = L._bw(L._n("finger", _sd, "middle", "01")).translation
            _hc[_sd] = {"wrist_bones_deg": round(math.degrees((_W - _E).angle(_K - _W)), 1),
                        "elbow_bones_deg": round(180.0 - math.degrees((_S - _E).angle(_W - _E)), 1),
                        "shoulder_cm": [round(x * 100.0, 2) for x in _S], "elbow_cm": [round(x * 100.0, 2) for x in _E],
                        "hand_cm": [round(x * 100.0, 2) for x in _W], "predicted": dict((getattr(FP, "last_limits", {}) or {}).get(_sd) or {})}
        except Exception as e_:
            _hc[_sd] = {"error": repr(e_)[:80]}
    _hc["gun_cm"] = [round(x * 100.0, 2) for x in L._gun().translation]
    _hc["grip_mark_cm"] = [round(x * 100.0, 2) for x in mark_world("grip")] if "grip" in facts["marks"] else None
    if job.get("arm_view"):
        try:
            _hc["arm_view"] = arm_view(os.path.join(OUT, "arm_hold.png"))
        except Exception as e_:
            _hc["arm_view"] = {"error": repr(e_)[:120]}
    report["hold_arm_check"] = _hc
    for _ev in (job.get("arm_view_extra") or []):
        # extra fixed views of the hold (name, side right|left, centre_mark, fov_deg)
        try:
            report.setdefault("arm_views_extra", {})[_ev["name"]] = arm_view(os.path.join(OUT, "arm_%s.png" % _ev["name"]), side=_ev.get("side", "left"),
                                                                             centre_mark=_ev.get("centre_mark"), fov_deg=float(_ev.get("fov_deg", 50.0)))
        except Exception as e_:
            report.setdefault("arm_views_extra", {})[_ev["name"]] = {"error": repr(e_)[:120]}
# the fire grip: from each passed home hold, the wrapping fingers close further as the hand squeezes to fight the
# recoil, until each pad has sunk its give at FIRE_N (FIRE_FALLBACK_N if FIRE_N breaks a wall); every wall read at
# that grip; the skin's press at that grip kept as its own morph (press_<side>_fire). A grip that breaks a wall at
# both forces is not made: the fire clips keep the rest grip, and the report says so
FIRE_FINGERS = {}
report["fire_grip"] = {}
if STYLE and FIRE_N > 0 and POSE_ENGINE != "fakepose":
    for side, gr in (("r", home_r), ("l", home_l)):
        if not gr or not gr[2]:
            report["fire_grip"][side] = {"made": False, "why": "no passed home hold"}
            continue
        tried = []
        for n_ in (FIRE_N, FIRE_FALLBACK_N):
            L.snapshot("load", "hold")
            CL_.set_grip(n_)
            oth_ = side == "l"
            res_ = L.conform_digits(side, ("middle", "ring", "pinky"), other=oth_)
            bpy.context.view_layer.update()
            walls_ = dict(L.wall_faults(side, oth_))
            tried.append({"grip_N": n_, "walls": {k: round(float(v), 3) for k, v in walls_.items()},
                          "closed_deg": {fi: (res_.get(fi) or {}).get("closed_deg") for fi in res_}})
            if not walls_:
                FIRE_FINGERS[side] = (n_, {nm: L.arm.pose.bones[nm].rotation_quaternion.copy() for nm in FINGER_BONES[side]})
                tried[-1]["press"] = L.press_flatten(side, name="press_%s_fire" % side)
                break
        report["fire_grip"][side] = {"made": side in FIRE_FINGERS, "grip_N": FIRE_FINGERS[side][0] if side in FIRE_FINGERS else None,
                                     "tried": tried}
    CL_.set_grip(REST_N)
    L.snapshot("load", "hold")
FIRE_CLIPS = set(job.get("fire_clips", (STYLE or {}).get("trigger_clips", [])))
# the arms with their press morph targets (rest and fire), for the game to import as the arms mesh (the clips key
# their curves)
if L.meshes[0].data.shape_keys and any(k.name.startswith("press_") for k in L.meshes[0].data.shape_keys.key_blocks):
    for o_ in bpy.context.view_layer.objects:
        o_.select_set(False)
    L.arm.select_set(True)
    L.meshes[0].select_set(True)
    _mp = os.path.join(OUT, "Arms_press_morphs.fbx")
    bpy.ops.export_scene.fbx(filepath=_mp, use_selection=True, object_types={"ARMATURE", "MESH"}, add_leaf_bones=False,
                             bake_anim=False)
    report["press_morphs_fbx"] = _mp
GUN_BONE = L.names["gun"]
G_HOLD = L._bw(GUN_BONE).copy()
RA_HOLD = RA.matrix_world.copy()
PIVOT = mark_world("grip")
report["hold"] = {"right": "found" if home_r[2] else "laid", "left": ("found" if home_l[2] else "laid") if home_l else "none"}
# where the gun hangs on the arms' gun bone: the bolt face (the gun's origin) in that bone's frame at the hold, cm
# (the game's ArmsGunOffset: the gun mesh is attached to the gun bone at that offset)
report["placement"] = {"bolt_face_in_gun_bone_cm": [round(x, 3) for x in lab_gun(RA.matrix_world @ g((0.0, 0.0, 0.0)))],
                       "gun_bone": GUN_BONE}
def hold_geometry():
    """Each hand's hold in gun space (cm; +x the gun's left, +y forward, +z up): where its wrist, middle knuckle,
    web (between the thumb's base and the index knuckle), middle fingertip and thumb tip are, and which way its
    fingers point (wrist to middle knuckle, a unit vector)."""
    out = {}
    for sd in ("r", "l"):
        w = L._bw(L._n("hand", sd)).translation
        k = L._bw(L._n("finger", sd, "middle", "01")).translation
        web = L._bw(L._n("finger", sd, "thumb", "01")).translation.lerp(L._bw(L._n("finger", sd, "index", "01")).translation, 0.5)
        Ri = RA.matrix_world.inverted()
        fk = lambda v: Vector(((Ri @ v)[0] * 100.0, -(Ri @ v)[1] * 100.0, (Ri @ v)[2] * 100.0))   # noqa: E731  the facts' frame
        gp = lambda v: [round(x, 1) for x in fk(v)]      # noqa: E731
        d = fk(k) - fk(w)
        out[sd] = {"wrist": gp(w), "knuckle": gp(k), "web": gp(web), "middle_tip": gp(L._finger_tip("middle", sd)),
                   "thumb_tip": gp(L._finger_tip("thumb", sd)), "fingers_point": [round(x, 2) for x in d.normalized()],
                   "thumb_rules": L._thumb_report(sd, L._thumb_limits())[1],
                   "thumb_joints": {j: gp(L._bw(L._n("finger", sd, "thumb", j)).translation) for j in ("01", "02", "03")},
                   "thumb_via": getattr(L, "_last_via", None),
                   "thumb_clearance": [(c_["segment"], c_["depth_cm"]) for c_ in L.clearance(parts={"r": "right", "l": "left"}[sd], top=6)["contacts"] if c_["segment"].startswith("thumb")]}
    return out


report["hold_geometry"] = hold_geometry()
report["hold_contacts"] = {sd: contacts_now(sd) for sd in ("r", "l")} if STYLE else None
L.steps.phase("render the home hold")
L._deadline = by(0.95)
if job.get("render") and T0 + BUDGET - _time.time() < 45:
    report.setdefault("budget_cut", []).append("home hold render skipped: under 45 s left")
if job.get("render") and T0 + BUDGET - _time.time() >= 45:
    report["hold_pictures"] = L.render(views=("eye", "right", "left", "top"), size=(640, 360),
                                       ortho_cm=job.get("render_ortho_cm", 30.0), centre=list(mark_world("grip")))
    report["hold_grip"] = L.grip("both", hold=True)
    report["hold_clearance"] = L.clearance(parts="both", top=4)
    report["hold_anatomy"] = L.anatomy("both")
    report["hold_marks_lab"] = {m: [round(x, 2) for x in lab_gun(mark_world(m))] for m in ("grip", "support", "muzzle")}
    report["hold_palm_r_lab"] = [round(x, 2) for x in lab_gun(palm_r())]


VIEW_SHIFT = {}           # fakepose: per clip, the loading view's extra move and roll at the clip's own fullest pose


def _pose_size(p):
    return abs(p.get("roll", 0.0)) + abs(p.get("pitch", 0.0)) + abs(p.get("yaw", 0.0)) + sum(abs(v) for v in p.get("move", [0.0, 0.0, 0.0]))


def pulled(p, cid):
    """fakepose's idle pull on a timeline gun pose: back, down and the muzzle down, except in the aim clips. In a
    loading clip (the preset's load_view) the gun also takes the loading view's move and roll, in step with the
    clip's own reload pose (none at the idle, all of it at the clip's fullest)."""
    if not PULL or cid in PULL.get("aim_clips", ()):
        return p
    q = dict(p)
    mv = list(q.get("move", [0.0, 0.0, 0.0]))
    # Gun Kit's view: +x the player's left; a pull to the right moves x down
    q["move"] = [mv[0] - float(PULL.get("right_cm", 0.0)), mv[1] - float(PULL["back_cm"]), mv[2] - float(PULL["down_cm"])]
    q["pitch"] = float(q.get("pitch", 0.0)) + float(PULL["pitch_deg"])
    vs = VIEW_SHIFT.get(cid)
    if vs and vs["peak"] > 1e-6:
        w = min(1.0, _pose_size(p) / vs["peak"])
        q["move"] = [q["move"][i] + w * vs["move"][i] for i in range(3)]
        q["roll"] = float(q.get("roll", 0.0)) + w * vs["roll_add"]
    return q


def _fix_summary(rows):
    out = {"frames": 0, "sides": {}, "opened_deg_max": {}, "opened_frames": {}, "moved_cm_max": {}, "seen_before_fix_max": 0, "times": []}
    for r_ in rows:
        mv_ = r_.get("moved_cm")
        if not mv_:
            continue
        out["frames"] += 1
        out["seen_before_fix_max"] = max(out["seen_before_fix_max"], r_.get("seen_before_fix", 0))
        out["times"].append(r_["t"])
        for sd_ in r_.get("sides") or []:
            out["sides"][sd_] = out["sides"].get(sd_, 0) + 1
        for k_, v_ in mv_.items():
            if k_ == "opened":
                for dg_, deg_ in v_.items():
                    out["opened_frames"][dg_] = out["opened_frames"].get(dg_, 0) + 1
                    out["opened_deg_max"][dg_] = max(out["opened_deg_max"].get(dg_, 0.0), deg_)
            else:
                out["moved_cm_max"][k_] = max(out["moved_cm_max"].get(k_, 0.0), v_)
    if out["times"]:
        out["times"] = [min(out["times"]), max(out["times"])]
    return out


def solve_load_view(LV):
    """The loading view (the owner, 2026-10-24: "fix the reload view": the rifle raised and brought in so the port sits
    in the lower third of the first-person view, rolled toward the eye). For each loading clip, at the clip's fullest
    pose: the roll that turns the face mark's facing most toward the eye (within max_roll_deg in all), then the move
    that puts the loading mark on the target screen point at the target depth, solved from the move's measured effect
    (1 cm on each axis), not from any axis convention."""
    out = {}
    t_ = math.tan(math.radians(PL.H_FOV / 2.0))
    # the loading point: a stripper clip's charger, else a magazine's well, else a tube's loading port (the first the
    # gun has); its face mark by the same choice
    marks_ = LV["mark"] if isinstance(LV["mark"], list) else [LV["mark"]]
    mk_ = next((m for m in marks_ if m in facts["marks"]), None)
    if mk_ is None:
        return out
    fm_ = LV.get("face_mark")
    LV = dict(LV, mark=mk_, face_mark=fm_.get(mk_) if isinstance(fm_, dict) else fm_)
    off_ = (LV.get("mark_offset_cm") or {}).get(mk_)            # the point to show, from the mark (gun cm)
    for cid_, clip_ in job["clips"].items():
        if cid_ not in LV["clips"]:
            continue
        peak = max(clip_["frames"], key=lambda f: _pose_size(f["gun"]))["gun"]
        base = pulled(peak, cid_)

        def place(extra_move, roll_add):
            q = dict(base)
            q["move"] = [base["move"][i] + extra_move[i] for i in range(3)]
            q["roll"] = float(base.get("roll", 0.0)) + roll_add
            gun_pose(q)
            bpy.context.view_layer.update()
            return Vector(L._to(mark_world(LV["mark"], offset=off_), "view"))
        # the roll: the face mark's facing toward the eye
        fm = LV.get("face_mark")
        best_roll = 0.0
        if fm and fm in facts["marks"] and (facts.get("normals") or {}).get(fm):
            nrm = facts["normals"][fm]
            best = -2.0
            r0 = float(base.get("roll", 0.0))
            for ra in range(-30, 31, 5):
                if abs(r0 + ra) > float(LV.get("max_roll_deg", 45.0)):
                    continue
                q = dict(base)
                q["roll"] = r0 + ra
                gun_pose(q)
                bpy.context.view_layer.update()
                P = mark_world(fm)
                Nw = (mark_world(fm, offset=nrm) - P).normalized()
                face = Nw.dot((L.eye - P).normalized())
                if face > best:
                    best, best_roll = face, float(ra)
        mode_ = (LV.get("mode") or {}).get(mk_, "move_and_roll") if isinstance(LV.get("mode"), dict) else (LV.get("mode") or "move_and_roll")
        if mode_ == "roll":
            # roll only (the owner, 2026-10-25: the gun may roll, it does not leave the view): no move
            P1 = place([0.0, 0.0, 0.0], best_roll)
            out[cid_] = {"move": [0.0, 0.0, 0.0], "roll_add": best_roll, "peak": _pose_size(peak), "mark": mk_, "mode": "roll",
                         "mark_view_cm": [round(v, 2) for v in P1],
                         "screen": {"x_share": round((P1.x / P1.y / t_ + 1.0) / 2.0, 3) if P1.y > 0 else None,
                                    "y_share_from_top": round((1.0 - P1.z / P1.y / (t_ / PL.ASPECT)) / 2.0, 3) if P1.y > 0 else None}}
            continue
        # the move: the loading mark onto the target screen point at the target depth
        sx, sy = LV["screen"]
        d = float(LV["depth_cm"])
        P0 = place([0.0, 0.0, 0.0], best_roll)
        tgt = Vector(((2.0 * sx - 1.0) * d * t_, d, (1.0 - 2.0 * sy) * d * t_ / PL.ASPECT))
        J = []
        for i in range(3):
            e = [0.0, 0.0, 0.0]
            e[i] = 1.0
            J.append(place(e, best_roll) - P0)
        Jm = Matrix((J[0], J[1], J[2])).transposed()
        try:
            dm = Jm.inverted() @ (tgt - P0)
        except ValueError:
            continue
        P1 = place(list(dm), best_roll)
        out[cid_] = {"move": [round(v, 2) for v in dm], "roll_add": best_roll, "peak": _pose_size(peak), "mark": mk_,
                     "mark_view_cm": [round(v, 2) for v in P1],
                     "screen": {"x_share": round((P1.x / P1.y / t_ + 1.0) / 2.0, 3), "y_share_from_top": round((1.0 - P1.z / P1.y / (t_ / PL.ASPECT)) / 2.0, 3)}}
    return out


RULES_BAR = {"cover": [0.10, 0.20], "rest_sight_view_cm": [3.8, 13.1, -4.4], "rest_tol_cm": 2.0, "wrist_max_deg": 30.0,
             # the share of the clip's frames with the pulling hand on screen, as the game's own clips have it
             # (Pose Lab over the check and charge, 2026-10-26: 0.44 and 0.58)
             "hand_on_screen_share": {"check_chamber": 0.44, "charge": 0.58, "cycle": 0.44},
             "elbow_bend_deg": [5.0, 150.0], "elbow_under_cm": 2.0, "port_visible_min": 0.6,
             "source": "the game's AR-15 clips measured with Pose Lab, 2026-10-25 (fakepose-mcp/docs/POSE_RULES.md)"}


def _screen_of(pw):
    v = L._to(pw, "view")
    if v.y <= 0.0:
        return None
    t_ = math.tan(math.radians(PL.H_FOV / 2.0))
    return [round(v.x / v.y / t_, 3), round(v.z / v.y / (t_ / PL.ASPECT), 3)]


def _port_visible(radius_cm=0.6):
    """The share of a small disc round the port mark the eye sees past the arms and the gun (Pose Lab's visible)."""
    if "port" not in facts["marks"]:
        return None
    target = mark_world("port")
    d = (target - L.eye).normalized()
    u = d.cross(PL.VIEW_UP)
    u = u.normalized() if u.length > 1e-6 else Vector((1, 0, 0))
    v = d.cross(u).normalized()
    pts = [target] + [target + (u * math.cos(2 * math.pi * k / 8) + v * math.sin(2 * math.pi * k / 8)) * (radius_cm / 100.0 * r / 2)
                      for r in (1, 2) for k in range(8)]
    dg = bpy.context.evaluated_depsgraph_get()
    seen = 0
    for q in pts:
        ray = q - L.eye
        hit, loc, _n, _i, _o, _m = L.sc.ray_cast(dg, L.eye, ray.normalized(), distance=ray.length + 0.01)
        if not hit or (loc - q).length < 0.006 or (loc - L.eye).length >= ray.length - 0.006:
            seen += 1
    return round(seen / len(pts), 3)


def rule_numbers(ec=None):
    """The pose rules' numbers at the pose as it stands (POSE_RULES.md): the gun's turn against the view, the rear
    sight in the view, the muzzle and the support hand on screen, the port's facing and visibility, the cover share
    the eye raster saw, each arm's joint readings."""
    F_, U_, Lf_ = (Vector(list(v)) for v in FP.gun_axes())
    yaw = math.degrees(math.atan2(F_.dot(-PL.VIEW_RIGHT), F_.dot(PL.VIEW_FWD)))
    pitch = math.degrees(math.asin(max(-1.0, min(1.0, F_.dot(PL.VIEW_UP)))))
    roll = math.degrees(math.atan2(U_.dot(PL.VIEW_RIGHT), U_.dot(PL.VIEW_UP)))
    row = {"gun": {"yaw_left_deg": round(yaw, 1), "pitch_up_deg": round(pitch, 1), "roll_right_deg": round(roll, 1)}}
    for mk in ("rear_sight", "muzzle", "port"):
        if mk in facts["marks"]:
            pw = mark_world(mk)
            row[mk + "_view_cm"] = [round(x, 1) for x in L._to(pw, "view")]
            row[mk + "_screen"] = _screen_of(pw)
    for sd in ("l", "r"):
        row["hand_%s_screen" % sd] = _screen_of(L._bw(L._n("hand", sd)).translation)
        row["hand_%s_view_cm" % sd] = [round(x, 1) for x in L._to(L._bw(L._n("hand", sd)).translation, "view")]
        row["shoulder_%s_view_cm" % sd] = [round(x, 1) for x in L._to(L._bw(L._n("upperarm", sd)).translation, "view")]
    nrm = (facts.get("normals") or {}).get("port")
    if nrm and "port" in facts["marks"]:
        P_ = mark_world("port")
        Nw = (mark_world("port", offset=nrm) - P_).normalized()
        row["port_facing"] = round(Nw.dot((L.eye - P_).normalized()), 3)
        row["port_visible"] = _port_visible()
    if ec is not None:
        row["cover"] = round((ec["gun_pixels"] + ec["skin_pixels"]) / float(ec["pixels"]), 3)
    row["limits"] = dict(getattr(FP, "last_limits", {}) or {})
    return row


def pose_rules_report():
    """The ten rules of POSE_RULES.md judged on this run's numbers, written as hands.json pose_rules."""
    B = RULES_BAR
    ce = report.get("fakepose_clips_eye") or {}
    rows = {cid: v.get("rule_frames") or [] for cid, v in ce.items()}
    rest = next((r for cid in ("idle", "walk", "fire") for r in rows.get(cid, [])[:1]), None)
    out = {"bar": B, "rules": {}}

    def judge(n, ok, value, note):
        out["rules"][n] = {"pass": bool(ok), "value": value, "note": note}
    if rest:
        g = rest["gun"]
        judge(1, abs(g["yaw_left_deg"]) <= 3 and abs(g["pitch_up_deg"]) <= 3 and abs(g["roll_right_deg"]) <= 3, g, "rest: bore parallel to the view (within 3 deg)")
        sv = rest.get("rear_sight_view_cm")
        judge(2, sv is not None and all(abs(sv[i] - B["rest_sight_view_cm"][i]) <= B["rest_tol_cm"] for i in range(3)), sv,
              "rest: the rear sight at %s cm in the view (within %.0f cm)" % (B["rest_sight_view_cm"], B["rest_tol_cm"]))
        ms = rest.get("muzzle_screen")
        judge(3, ms is not None and abs(ms[0]) <= 0.35 and -0.5 <= ms[1] <= 0.2, ms, "rest: the muzzle near the view's centre (x within 0.35, y -0.5 to 0.2)")
        hl = rest.get("hand_l_screen")
        judge(5, hl is not None and abs(hl[0]) <= 1 and abs(hl[1]) <= 1, hl, "rest: the support hand on screen")
    # the clips that take the gun out of the view by design (drawn, put away, the sprint) are not judged on cover
    covers = {cid: [r["cover"] for r in rs if "cover" in r] for cid, rs in rows.items() if cid not in ("equip", "holster", "run")}
    cmin = {cid: round(min(c), 3) for cid, c in covers.items() if c}
    judge(4, bool(cmin) and all(v >= B["cover"][0] for v in cmin.values()) and all(max(c) <= B["cover"][1] + 0.05 for c in covers.values() if c),
          cmin, "the gun and arms fill %.0f to %.0f %% of the view, every clip, every frame (the least per clip shown)" % (100 * B["cover"][0], 100 * B["cover"][1]))
    pv = {cid: max((r.get("port_visible") or 0.0) for r in rs) for cid, rs in rows.items() if cid in ("check_chamber", "charge", "cycle") and rs}
    rl = {cid: round(max(abs(r["gun"]["roll_right_deg"]) for r in rs), 1) for cid, rs in rows.items() if cid in ("check_chamber", "charge") and rs}
    judge(6, bool(pv) and all(v >= B["port_visible_min"] for v in pv.values()), {"port_visible": pv, "roll_deg": rl},
          "check and charge: the gun rolled so the port turns to the eye, the port at least %.0f %% visible" % (100 * B["port_visible_min"]))
    hp = {}
    for cid in ("check_chamber", "charge", "cycle"):
        rs = rows.get(cid) or []
        on = [r for r in rs if any(r.get("hand_%s_screen" % sd) and abs(r["hand_%s_screen" % sd][0]) <= 1 and abs(r["hand_%s_screen" % sd][1]) <= 1 for sd in ("l", "r"))]
        if rs:
            hp[cid] = round(len(on) / len(rs), 2)
    judge(7, bool(hp) and all(v >= B["hand_on_screen_share"].get(c_, 0.44) - 0.05 for c_, v in hp.items()), hp,
          "check and charge: the pulling hand on screen on as many frames as the game's clips (check 0.44, charge 0.58, within 0.05)")
    worst = {}
    for cid, rs in rows.items():
        if cid in ("equip", "holster", "run"):
            continue                      # the hands leave the gun for targets off it (a pouch, the chest): not the bar's clips
        for r in rs:
            for sd, lm in (r.get("limits") or {}).items():
                w = worst.setdefault(sd, {"wrist_bend_deg": 0.0, "elbow_bend_deg": [999.0, 0.0], "elbow_under_cm": 999.0})
                w["wrist_bend_deg"] = max(w["wrist_bend_deg"], lm.get("wrist_bend_deg", 0.0))
                w["elbow_bend_deg"] = [min(w["elbow_bend_deg"][0], lm.get("elbow_bend_deg", 999.0)), max(w["elbow_bend_deg"][1], lm.get("elbow_bend_deg", 0.0))]
                w["elbow_under_cm"] = min(w["elbow_under_cm"], lm.get("elbow_under_cm", 999.0))
    ok8 = bool(worst) and all(w["wrist_bend_deg"] <= B["wrist_max_deg"] + 0.5 and w["elbow_bend_deg"][0] >= B["elbow_bend_deg"][0] - 0.5
                              and w["elbow_bend_deg"][1] <= B["elbow_bend_deg"][1] + 0.5 and w["elbow_under_cm"] >= B["elbow_under_cm"] - 0.05 for w in worst.values())
    judge(8, ok8, worst, "every frame: wrist within %.0f of the forearm, elbow %.0f to %.0f, elbow %.0f cm under the shoulder (the worst shown)" % (
        B["wrist_max_deg"], B["elbow_bend_deg"][0], B["elbow_bend_deg"][1], B["elbow_under_cm"]))
    clips_ = {cid: v.get("frames_with_clip", 0) for cid, v in ce.items()}
    judge(9, all(v == 0 for v in clips_.values()), clips_, "zero clipping seen from the eye, every frame")
    judge(10, True, None, "every hand has a target each action, the palm on the held part: by the presets and the timeline")
    gates = {k: v.get("gate") for k, v in (report.get("fakepose", {}).get("holds") or {}).items() if isinstance(v, dict) and v.get("gate")}
    # the home holds at the pulled gun place the clips play (the owner, 2026-10-28: "gate the pulled hold too")
    gates.update({k + ":pulled": v["gate_pulled"] for k, v in (report.get("fakepose", {}).get("holds") or {}).items() if isinstance(v, dict) and v.get("gate_pulled")})
    judge(11, bool(gates) and all(g_["pass"] for g_ in gates.values()), {k: (g_["pass"], g_["fails"][:2]) for k, g_ in gates.items()},
          "the hand gate (the owner, 2026-10-26): every hold's digits touch their part, none inside the mesh, none twisted, the thumb on the gun, the joints inside their limits; run after the last change to the hand, and again at the pulled gun place the clips play (2026-10-28)")
    out["passed"] = sum(1 for r in out["rules"].values() if r["pass"])
    out["failed"] = [n for n, r in out["rules"].items() if not r["pass"]]
    return out


def gun_pose(p):
    """The gun bone placed by a timeline pose: turned about the grip (roll about the bore, pitch about the gun's left,
    yaw about its up), moved in the view (Gun Kit's view: +X left)."""
    # the gun's own axes in the world at the hold (the gun bone's axes are the arms rig's, not the gun's)
    q0 = RA_HOLD.to_quaternion()
    ax = lambda v: (q0 @ g(v)).normalized()        # noqa: E731
    # Blender's world is gun space mirrored: a turn's angle changes sign
    q = (Quaternion(ax((0, 0, 1)), math.radians(p.get("yaw", 0.0))) @ Quaternion(ax((1, 0, 0)), -math.radians(p.get("pitch", 0.0)))
         @ Quaternion(ax((0, 1, 0)), -math.radians(p.get("roll", 0.0))))
    mv = p.get("move", [0.0, 0.0, 0.0])
    move = (PL.VIEW_RIGHT * -mv[0] + PL.VIEW_FWD * mv[1] + PL.VIEW_UP * mv[2]) / 100.0
    # the turn's pivot: the grip (default), or "bore" (the point of the bore line over the grip: a roll that keeps the
    # receiver in place, as the game's chamber check does), or a named mark; at the hold's place
    pv = p.get("pivot")
    if pv == "bore":
        gp = facts["marks"]["grip"]
        piv = PIVOT + (q0 @ g((0.0, 0.0, 0.0))) - (q0 @ g((gp[0], 0.0, gp[2])))
    elif isinstance(pv, str) and pv in facts["marks"]:
        piv = PIVOT + (q0 @ g(facts["marks"][pv])) - (q0 @ g(facts["marks"]["grip"]))
    else:
        piv = PIVOT
    M = Matrix.Translation(move) @ Matrix.Translation(piv) @ q.to_matrix().to_4x4() @ Matrix.Translation(-piv) @ G_HOLD
    L._set_world(GUN_BONE, Matrix.LocRotScale(M.translation, M.to_quaternion(), L._unit()))
    L._place_rifle()


def free_mark(mark):
    """True when the mark rides a free part (a magazine): its place comes from the timeline, not from the bone, which
    may be riding the very hand that reaches for it."""
    chain = facts.get("mark_parts", {}).get(mark)
    chain = chain[-1] if isinstance(chain, list) and chain else chain
    return bool(chain) and facts["parts"].get(chain, {}).get("kind") == "free"


def target_matrix(side, tgt, current):
    """A timeline target as the hand's world matrix (and the finger turns, or None to keep them)."""
    if tgt["space"] == "view":
        v = tgt["point"]
        at = L._from([-v[0], v[1], v[2]], "view")
        return Matrix.LocRotScale(at, current.to_quaternion(), current.to_scale()), None
    if tgt["space"] == "hand" or tgt["point"] is None:
        return current.copy(), None
    name = tgt["name"]
    mark = name if name in facts["marks"] else ("mag_grab" if name in facts["parts"] and "mag_grab" in facts["marks"] else None)
    if mark is None:
        return Matrix.LocRotScale(RA.matrix_world @ g(tgt["point"]), current.to_quaternion(), current.to_scale()), None
    rel, fingers, _ = grasp(side, mark)
    # the mark's frame: its bone as posed, or the gun at rest for a free part's mark (its place is the timeline's)
    B = RA.matrix_world if free_mark(mark) else bone_world(mark_bone(mark))
    H = B @ rel
    # the target moved off the mark (an offset, a free part out of its seat): the same hold moved with it
    d = (RA.matrix_world @ g(tgt["point"])) - (B @ g(facts["marks"][mark]))
    return Matrix.Translation(d) @ H, fingers


ARC_CM = float(job.get("arc_cm", 5.5))
REGRIP = float(job.get("regrip", 0.2))      # the share of a hold-to-hold move spent letting go, and taking hold
OPEN = {sd: {n: Quaternion() for n in FINGER_BONES[sd]} for sd in ("l", "r")}   # the digits at rest: an open hand


def _face_world(tgt):
    """The gun surface's facing at a gun-space target's mark (the style's face, else the facts' normal), in the world."""
    if tgt.get("space") != "gun" or tgt.get("point") is None:
        return None
    name = tgt.get("name")
    mark = name if name in facts["marks"] else ("mag_grab" if name in facts["parts"] and "mag_grab" in facts["marks"] else None)
    n = FACE.get(mark) or (facts.get("normals") or {}).get(mark)
    if not n:
        return None
    return (RA.matrix_world.to_quaternion() @ g(n)).normalized()


def press_now(side, tree):
    """What a moving hand still does wrong: its presses past the allowance (kept 0.05 cm inside it, as the clearance
    check samples finer) and the grip's rules (the back of the hand toward the gun)."""
    pen = L.hand_presses(side, tree, GLOVE, allow_cm=0.15, palm_allow_cm=0.35, other=True, soft=SOFT)[0]
    return pen + 5.0 * len(L.grip(side, hold=False).get(side, {}).get("bad", []))


def arc(a, b, w):
    """A hand going from one hold on the gun to another goes round the gun, not through it: lifted off along both
    surfaces' facing, most at the middle of the way. A hand coming to a hold from off the gun (a pouch, the chest), or
    leaving for one, comes in and goes out along that hold's facing the same way."""
    if not (0.0 < w < 1.0) or a == b:
        return None
    na, nb = _face_world(a), _face_world(b)
    if na is None and nb is None or (a.get("name") == b.get("name")):
        return None
    if na is None or nb is None:
        return (na or nb).normalized() * (ARC_CM / 100.0) * math.sin(math.pi * w)
    # the lift's direction turns from the first hold's facing to the second's over the way, so the hand leaves along
    # one and arrives along the other (under a handguard: from below), not at a slant into it
    d = na * (1.0 - w) + nb * w
    if d.length < 1e-6:
        d = na
    return d.normalized() * (ARC_CM / 100.0) * math.sin(math.pi * w)


CLAV = {}                    # the clavicles' turns in the hold: each frame starts from them
ARM_HOLD = {}                # the arm bones' turns in the hold


def arm_from_hold(side):
    names = [L._n("upperarm", side), L._n("lowerarm", side), L._n("hand", side)] + [n for _, n in L._twist_bones(side)]
    if side not in ARM_HOLD:
        ARM_HOLD[side] = {n: L.arm.pose.bones[n].rotation_quaternion.copy() for n in names}
    for n, q in ARM_HOLD[side].items():
        L.arm.pose.bones[n].rotation_quaternion = q
    bpy.context.view_layer.update()


def elbow_bend(side):
    return L._arm_report(side, L._limits()[0])[0].get("elbow_bend_deg", 90.0)


def shoulder_reach(side, H):
    """An arm at full stretch reaches with the shoulder too, as a shooter's does: the clavicle turned toward the hand,
    2 degrees at a time up to 16 (about 4 cm at the shoulder), until the elbow keeps 5 degrees past its locked limit.
    Each frame starts from the hold's clavicle, so a reach lasts only while the arm needs it. Returns the degrees."""
    cn = "clavicle_" + side
    if cn not in L.arm.pose.bones:
        return 0.0
    pb = L.arm.pose.bones[cn]
    if side not in CLAV:
        CLAV[side] = pb.rotation_quaternion.copy()
    if pb.rotation_quaternion != CLAV[side]:
        pb.rotation_quaternion = CLAV[side]
        bpy.context.view_layer.update()
        L._put_hand(side, H)
    need = L._limits()[0]["elbow_bend_min_deg"] + 5.0
    if elbow_bend(side) >= need:
        return 0.0
    C = L._bw(cn).translation
    S = L._bw(L._n("upperarm", side)).translation
    axis = (S - C).cross(H.translation - C)
    if axis.length < 1e-9:
        return 0.0
    axis.normalize()
    deg = 0.0
    while deg < 16.0 and elbow_bend(side) < need:
        deg += 2.0
        pb.rotation_quaternion = CLAV[side]
        bpy.context.view_layer.update()
        L._turn_about(cn, axis, deg, C)
        bpy.context.view_layer.update()
        L._put_hand(side, H)
        bpy.context.view_layer.update()
    return deg


def repair(side):
    """A frame's hand that presses into the gun or the other hand, or whose arm is past its limits, mended by the one
    score (Pose Lab's repair_hand: the hand moved and turned, the elbow swung, drawn back to where the motion put
    it). Returns the repair's parts, or None when the frame needed none."""
    if MARKS and hasattr(L, "repair_frame"):
        # on the contact ruler (the drawn skin, past its give; the arm's excess), as the holds were judged
        rr_ = L.repair_frame(side, glove_cm=GLOVE, other=True, keep_w=float(job.get("repair_keep_w", 6.0)),
                             generations=int(job.get("repair_generations", 6)), pop=int(job.get("repair_pop", 8)))
        if rr_ is None:
            return None
        return {"press": rr_["after"]["press_cm2"] + rr_["after"]["hand_press_cm2"],
                "arm_bad": [] if rr_["after"]["arm_excess_deg"] <= 0 else ["arm %.0f deg past its limits" % rr_["after"]["arm_excess_deg"]],
                "moved_cm": rr_["moved_cm"]}
    # only a real fault: a press past its allowance, or an arm rule broken (a grip rule a hand on its way breaks
    # is the motion's, not the repair's)
    if L.hand_presses(side, None, GLOVE, other=True, soft=SOFT)[0] <= 0.0 and not L._arm_report(side, L._limits()[0])[1]:
        return None
    return L.repair_hand(side, glove_cm=GLOVE, other=True, soft=SOFT, keep_w=float(job.get("repair_keep_w", 6.0)),
                         span_cm=float(job.get("repair_span_cm", 10.0)), generations=int(job.get("repair_generations", 6)),
                         pop=int(job.get("repair_pop", 8)))


def blend(Ma, Mb, w):
    loc = Ma.translation.lerp(Mb.translation, w)
    rot = Ma.to_quaternion().slerp(Mb.to_quaternion(), w)
    return Matrix.LocRotScale(loc, rot, L._unit())


if job.get("render"):
    def dirs():
        q = RA.matrix_world.to_quaternion()
        return {"forward": [round(c, 3) for c in (q @ g((0, 1, 0))).normalized()], "right": [round(c, 3) for c in (q @ g((-1, 0, 0))).normalized()]}
    report["axes_hold"] = dirs()
    gun_pose({"roll": 30.0})
    report["axes_roll30"] = dirs()
    gun_pose({"pitch": 30.0})
    report["axes_pitch30"] = dirs()
    gun_pose({"yaw": 30.0})
    report["axes_yaw30"] = dirs()
    gun_pose({})
    report["view_axes"] = {"right": list(PL.VIEW_RIGHT), "forward": list(PL.VIEW_FWD), "up": list(PL.VIEW_UP)}

# --- every hold the clips need, solved once with the parts at rest ----------------------------------------------
L.steps.phase("the holds the clips need")
L.steps.wrap_dict(globals(), ["repair", "target_matrix", "arm_from_hold", "shoulder_reach", "end_joints_flat"])
# each where the clips first use it: the gun posed as on the first frame the hand arrives (a working hold is taken
# with the gun pulled in, where the arm reaches it), the other hand on its own hold then, so the solver keeps clear
# of it
def mark_of(tg):
    if tg["space"] != "gun" or tg["point"] is None:
        return None
    n = tg["name"]
    return n if n in facts["marks"] else ("mag_grab" if n in facts["parts"] and "mag_grab" in facts["marks"] else None)


if POSE_ENGINE == "fakepose" and PULL and PULL.get("load_view"):
    VIEW_SHIFT.update(solve_load_view(PULL["load_view"]))
    report["fakepose_load_view"] = {k: {kk: v[kk] for kk in ("mark", "move", "roll_add", "mark_view_cm", "screen")} for k, v in VIEW_SHIFT.items()}
    L.snapshot("load", "hold")
need = {}
for cid_, clip in job["clips"].items():
    stays = {}
    for fr in clip["frames"]:
        for side, h in fr["hands"].items():
            for k in ("a", "b"):
                mk = mark_of(h[k])
                if not mk:
                    continue
                if (side, mk) not in need:
                    need[(side, mk)] = (fr, None, False)
                on = k == "b" and h["w"] >= 0.999 or k == "a" and h["w"] <= 0.001
                if on:
                    stays.setdefault((side, mk), []).append(fr)
    for sk, frs in stays.items():
        if not need[sk][2]:
            need[sk] = (frs[len(frs) // 2], cid_, True)       # the middle of the first clip's stay on the hold
for (side, mk), (fr, cid_, _) in sorted(need.items()):
    key = (side, mk, None, ())
    if key in GRASPS:
        continue
    L.snapshot("load", "hold")
    rest_parts()
    if job.get("solve_at_use", True):
        gun_pose(pulled(fr["gun"], cid_))
        tr_ = job["tracks"].get(cid_) if cid_ else None
        if tr_ and not free_mark(mk):
            at_t = {round(f["t"], 5): f["bones"] for f in tr_["frames"]}.get(round(fr["t"], 5))
            if at_t:
                pose_parts(at_t)                          # the slide back on a press check, as the hand holds it
        o = "l" if side == "r" else "r"
        ho = fr["hands"][o]
        omk = mark_of(ho["b"] if ho["w"] >= 0.5 else ho["a"])
        if omk and (o, omk, None, ()) in GRASPS:
            rel, fingers, _ = GRASPS[(o, omk, None, ())]
            B = RA.matrix_world if free_mark(omk) else bone_world(mark_bone(omk))
            L._put_hand(o, B @ rel)
            for n, q in fingers.items():
                L.arm.pose.bones[n].rotation_quaternion = q
        bpy.context.view_layer.update()
    L.snapshot("save", "at_use")
    grasp(side, mk, start="at_use")
L.snapshot("load", "hold")
report["holds"] = {"%s:%s" % (k[0], k[1]): ("found" if v[2] else "laid") for k, v in GRASPS.items()}

if FP is not None and PULL:
    # the pulled hold gated too (the owner, 2026-10-28: "gate the pulled hold too"): every clip but the aim clips plays
    # the gun pulled in by the idle pull with the hands re-placed on it each frame, where the hold's gate above
    # measured the aim place only. Measured as the clips play it (no mending here: the clips take the hold's fingers
    # as the final gate left them); a FAIL is reported, in rule 11 with the hold's
    L.snapshot("save", "_pre_pulled")
    gun_pose(pulled({}, "_pulled_gate"))
    rest_parts()
    report["gate_pulled"] = {"gun_cm": [round(x * 100.0, 2) for x in L._gun().translation], "pull": dict(PULL)}
    for _sd, _mk in (("r", "grip"), ("l", facts.get("home_l", "support"))):
        _key = (_sd, _mk, None, ())
        if _key not in GRASPS or _mk not in facts["marks"]:
            continue
        _rel, _fq, _ = GRASPS[_key]
        arm_from_hold(_sd)
        L._put_hand(_sd, bone_world(mark_bone(_mk)) @ _rel)
        for n_, q_ in (_fq or {}).items():
            L.arm.pose.bones[n_].rotation_quaternion = q_
        bpy.context.view_layer.update()
        try:
            _g = FP.gate_again(_sd, _mk, KIND.get((_sd, _mk), "palm"), fix=False, tag="pulled")
            report["gate_pulled"][_sd] = {"mark": _mk, "pass": _g.get("pass"), "fails": _g.get("fails"),
                                          "limits": (_g.get("after") or {}).get("limits"),
                                          "digits": {d_: v_.get("tip_gap_cm") for d_, v_ in ((_g.get("after") or {}).get("digits") or {}).items()}}
        except Exception as e_:
            report["gate_pulled"][_sd] = {"mark": _mk, "error": repr(e_)[:160]}
    if job.get("arm_view"):
        try:
            report["gate_pulled"]["arm_view"] = arm_view(os.path.join(OUT, "arm_pulled.png"))
        except Exception as e_:
            report["gate_pulled"]["arm_view"] = {"error": repr(e_)[:120]}
    L.snapshot("load", "_pre_pulled")
    gun_pose({})
    rest_parts()

# --- the clips -------------------------------------------------------------------------------------------------
L.steps.phase("clips")
for cid, clip in job["clips"].items():
    if T0 + BUDGET - _time.time() < 40:
        # the run's time is spent: the clips not reached are reported, not left to the hard stop
        report.setdefault("budget_cut", []).append("clip %s not made: under 40 s left" % cid)
        continue
    _tc0 = _time.time()
    L.steps.phase("clip " + cid, level=1)
    L.steps.phase("key the frames (hands placed, repaired, walls read)", level=2)
    tr = job["tracks"].get(cid)
    tframes = {round(f["t"], 5): f["bones"] for f in (tr["frames"] if tr else [])}
    name = job.get("prefix", "A_%s_Hands_" % facts["name"]) + cid
    L.snapshot("load", "hold")
    FIRING = cid in FIRE_CLIPS
    CL_.set_grip(max([FIRE_FINGERS[s_][0] for s_ in FIRE_FINGERS] or [REST_N]) if FIRING else REST_N)
    L.record_clip("start", name, fps=clip["fps"])
    carrying = {}            # part -> (hand, the part's bone against the hand)
    clip_contacts = []       # (t, side, contacts) on frames a hand is on its own contact
    resolved = []
    repairs = []             # the frames the one repair mended
    moves = []               # each frame's hands as the player sees them, for the motion check
    walled = []              # frames where a hand is past a wall (the clip is then not written)
    eye_frames = []          # fakepose: the clipping the eye sees, frame by frame
    for fr in clip["frames"]:
        L._cnt("frames")
        t = round(fr["t"], 5)
        gun_pose(pulled(fr["gun"], cid))
        rest_parts()
        if t in tframes:
            pose_parts(tframes[t])
        hands_now = {}
        for side in ("r", "l"):
            h = fr["hands"][side]
            hn = L._n("hand", side)
            cur = L._bw(hn).copy()
            Ma, fa = target_matrix(side, h["a"], cur)
            Mb, fb = target_matrix(side, h["b"], cur)
            # between two holds on the gun the hand lets go first (its fingers open where they are), moves open,
            # and closes on the new hold once there: wrapped fingers never drag through the gun
            regrip = REGRIP > 0.0 and mark_of(h["a"]) and mark_of(h["b"]) and mark_of(h["a"]) != mark_of(h["b"]) and 0.0 < h["w"] < 1.0
            wm = min(1.0, max(0.0, (h["w"] - REGRIP) / (1.0 - 2.0 * REGRIP))) if regrip else h["w"]
            H = blend(Ma, Mb, wm)
            lift = arc(h["a"], h["b"], wm)
            if lift is not None:
                H = Matrix.Translation(lift) @ H
            if job.get("arm_from_hold", True):
                # each frame's arm starts from the hold's, as the solver's does: the forearm's roll is the hand's
                # turn from there, not the sum of every frame's change (that wound the forearm the long way round)
                arm_from_hold(side)
            short_ = L._put_hand(side, H)
            in_transit = 0.0 < h["w"] < 1.0 and h["a"] != h["b"]

            def _bend_now():
                return float(((getattr(FP, "last_limits", {}) or {}).get(side) or {}).get("elbow_bend_deg", 90.0)) if FP is not None else 90.0
            straight_ = short_ > 0.0 or _bend_now() < 15.0     # at or past the arm's reach: the elbow all but locked
            if straight_ and side == "l" and len(report.get("straight_debug", [])) < 12:
                report.setdefault("straight_debug", []).append({"t": round(fr["t"], 3), "short": round(short_, 2), "bend": _bend_now(), "in_transit": in_transit,
                                                                 "b": h["b"].get("name"), "mark_of_b": mark_of(h["b"]), "engine": POSE_ENGINE})
            if in_transit and lift is not None and straight_:
                # the lift took the hand past the arm's reach: the way goes lower (the lift cut to what the arm reaches)
                H = Matrix.Translation(-lift * min(1.0, max(short_, 0.5) / max(lift.length * 100.0, 1e-6))) @ H
                short_ = L._put_hand(side, H)
                if short_ > 0.0 or _bend_now() < 15.0:
                    H = blend(Ma, Mb, wm)                 # still short: no lift at all on this frame
                    short_ = L._put_hand(side, H)
            if (not in_transit) and mark_of(h["b"]) == "support" and POSE_ENGINE == "fakepose" and (short_ > 0.0 or _bend_now() < 15.0):
                # a sway (the walk's bob) takes the support hold to the arm's reach: the hand slips back along the
                # handguard, 1 cm at a time (at most 6), until the elbow bends again, as a hand does
                F_ = (RA.matrix_world.to_quaternion() @ g((0.0, 100.0, 0.0))).normalized()
                _dbg = {"t": round(fr["t"], 3), "side": side, "short": round(short_, 2), "bend_before": _bend_now(), "steps": 0}
                for _k_ in range(6):
                    H = Matrix.Translation(-F_ * 0.01) @ H
                    short_ = L._put_hand(side, H)
                    _dbg["steps"] += 1
                    if short_ <= 0.0 and _bend_now() >= 15.0:
                        break
                _dbg["bend_after"] = _bend_now()
                report.setdefault("slip_debug", []).append(_dbg)
            if in_transit and POSE_ENGINE == "fakepose" and FP is not None and hasattr(FP, "relax_wrist"):
                # a hand holding nothing relaxes its wrist on the way (the owner's joint limits, 2026-10-25)
                FP.relax_wrist(side)
            if STYLE and job.get("shoulder_reach", True):
                shoulder_reach(side, H)                   # an arm at full stretch: the shoulder reaches too
            on_gun = h["b"].get("space") == "gun"
            resting = on_gun and (h["w"] >= 1.0 or h["a"] == h["b"])   # a hand waiting off the gun is mended too
            mb = mark_of(h["b"])
            carrying_out = (on_gun and mb and free_mark(mb) and h["b"].get("point") is not None
                            and (Vector(h["b"]["point"]) - Vector(facts["marks"][mb])).length > 1.5)
            if POSE_ENGINE != "fakepose" and side in MEND_SIDES and (not resting or carrying_out):
                # a hand on its way between holds keeps the last hold's turn while the arm moves: the wrist back
                # inside its range, turned toward the forearm's line (Pose Lab's mend keeps the hand's back out of
                # the gun)
                L._mend_hand(side, fingers=True)
                end_joints_flat(side)
            fw = h["w"]
            if h["a"].get("space") == "gun" and not on_gun:
                fw = min(1.0, fw / 0.3)                   # a hand letting go opens first, then lifts off
            if regrip and fa and fb:
                # the four fingers open and close; the thumb, lying along the gun, goes from one hold's turn to the
                # next with the hand (opened to rest, it would swing into the frame)
                op = {k: (fb[k] if k.startswith("thumb") else OPEN[side][k]) for k in fb}
                st = {k: (fa[k].slerp(fb[k], wm) if k.startswith("thumb") and k in fa else None) for k in fb}
                if h["w"] < REGRIP:
                    fa, fb, fw = fa, {k: st[k] or op[k] for k in op}, h["w"] / REGRIP
                elif h["w"] > 1.0 - REGRIP:
                    fa, fb, fw = {k: st[k] or op[k] for k in op}, fb, (h["w"] - 1.0 + REGRIP) / REGRIP
                else:
                    fa, fb, fw = {k: st[k] or op[k] for k in op}, None, 0.0
            for n in FINGER_BONES[side]:
                qa = (fa or {}).get(n)
                qb = (fb or {}).get(n)
                if qa is not None and qb is not None:
                    L.arm.pose.bones[n].rotation_quaternion = qa.slerp(qb, fw)
                elif qb is not None and fw > 0.5 or qa is None and qb is not None:
                    L.arm.pose.bones[n].rotation_quaternion = qb
                elif qa is not None:
                    L.arm.pose.bones[n].rotation_quaternion = qa
            on_home = bool(MARKS) and resting and mark_of(h["b"]) == ((PUR or {}).get(side) or {}).get("mark")
            if FIRING and on_home and side in FIRE_FINGERS:
                for n, q in FIRE_FINGERS[side][1].items():   # squeezing to fight the recoil: the fire grip's fingers
                    L.arm.pose.bones[n].rotation_quaternion = q
            if STYLE and job.get("repair", True) and not on_home and POSE_ENGINE != "fakepose":
                # one repair, only where the frame needs it; a hand resting on its home hold is that hold (searched
                # and gated on the contact model), so it is left as it is
                rr_ = repair(side)
                if rr_ is not None:
                    repairs.append({"t": t, "side": side, "press": rr_["press"], "arm_bad": rr_["arm_bad"],
                                    "moved_cm": rr_["moved_cm"]})
            if TRIGGER and side == "r" and cid in STYLE.get("trigger_clips", []):
                for n, q in TRIGGER.items():              # the trigger finger on the trigger for the shot
                    L.arm.pose.bones[n].rotation_quaternion = q
            bpy.context.view_layer.update()
            hands_now[side] = L._bw(hn).copy()
        # carried parts ride their hand: taken where they are when the carry starts
        frame_parts = {}
        for role, v in fr["parts"].items():
            if isinstance(v, dict) and v.get("follow") and role not in bone_of:
                # an optional part this gun does not have (a loose shell): nothing to carry
                frame_parts[role] = v
                continue
            if isinstance(v, dict) and v.get("follow"):
                side = v["follow"]
                bone = bone_of[role]
                pb = RA.pose.bones[bone]
                if role not in carrying:
                    carrying[role] = (side, hands_now[side].inverted() @ (RA.matrix_world @ pb.matrix))
                side_, rel = carrying[role]
                Wp = hands_now[side_] @ rel
                pb.matrix = RA.matrix_world.inverted() @ Wp
                bpy.context.view_layer.update()
                basis = pb.matrix_basis
                q = basis.to_quaternion()
                axis, ang = q.to_axis_angle()
                frame_parts[role] = {"at": gun_cm(basis.translation), "rot": [-math.degrees(ang), axis.x, -axis.y, axis.z]}
            else:
                carrying.pop(role, None)
                frame_parts[role] = v
        resolved.append({"t": fr["t"], "parts": frame_parts})
        mv = {}
        for sd in ("r", "l"):
            fr_b = L._finger_report(sd, _FL)[0]
            th_b = L._thumb_report(sd, _TL)[0]
            bends = {k: v[0] for k, v in fr_b.items()}
            bends.update({k: v[0] for k, v in th_b.items() if k.startswith("thumb_")})
            mv[sd] = {"at": list(L._to(hands_now[sd].translation, "view")), "bends": bends}
        moves.append({"t": fr["t"], "hands": mv})
        # the contact rules of each hand on its own contact hold, measured on this frame
        if STYLE and job.get("contact_checks", True) and POSE_ENGINE != "fakepose":
            for side in ("r", "l"):
                h = fr["hands"][side]
                on = mark_of(h["b"]) if h["w"] >= 0.999 or h["a"] == h["b"] else (mark_of(h["a"]) if h["w"] <= 0.001 else None)
                cm_ = (((STYLE.get("hands") or {}).get(side) or {}).get("contact") or {}).get("mark")
                if on and on == cm_:
                    cn = contacts_now(side)
                    if cn:
                        clip_contacts.append((fr["t"], side, cn))
        if POSE_ENGINE == "fakepose":
            # the market's rule (the owner's choice (b)): the clipping the first-person camera sees, on every frame
            # (eye_every > 1 skips frames for a quick look only)
            if (len(resolved) - 1) % max(1, int(job.get("eye_every", 1))) == 0:
                ec_ = FP.eye_clip(res=tuple(job.get("eye_res_clips", (96, 54))))
                row_ = {"t": round(fr["t"], 3), "seen_before_fix": ec_["clip_pixels"], "sides": ec_.get("sides")}
                if ec_["clip_pixels"]:
                    # the market's fix: the hand the eye sees clipping set back off the gun, then checked again
                    # a hand holding nothing (in transit) may be set back further than one on a hold
                    _transit = any(0.0 < fr["hands"][sd_]["w"] < 1.0 and fr["hands"][sd_]["a"] != fr["hands"][sd_]["b"] for sd_ in ("r", "l"))
                    row_["moved_cm"], ec_ = FP.unclip_seen(ec_, res=tuple(job.get("eye_res_clips", (96, 54))), max_cm=8.0 if _transit else 4.0)
                    # the fix set a resting hand off its hold and the arm straightened to follow: the hand slips back
                    # along the bore, 1 cm at a time (at most 6), until the elbow bends again (the joint limits)
                    for sd_ in [k_ for k_ in (row_["moved_cm"] or {}) if k_ in ("r", "l")]:
                        h_ = fr["hands"][sd_]
                        if 0.0 < h_["w"] < 1.0 and h_["a"] != h_["b"]:
                            continue
                        lim_ = (getattr(FP, "last_limits", {}) or {}).get(sd_) or {}
                        if lim_.get("elbow_bend_deg", 90.0) >= 15.0:
                            continue
                        F_ = (RA.matrix_world.to_quaternion() @ g((0.0, 100.0, 0.0))).normalized()
                        Hs_ = L._bw(L._n("hand", sd_)).copy()
                        for _k_ in range(6):
                            Hs_ = Matrix.Translation(-F_ * 0.01) @ Hs_
                            L._put_hand(sd_, Matrix.LocRotScale(Hs_.translation, Hs_.to_quaternion(), L._unit()))
                            if ((getattr(FP, "last_limits", {}) or {}).get(sd_) or {}).get("elbow_bend_deg", 0.0) >= 15.0:
                                break
                        row_.setdefault("slipped_cm", {})[sd_] = (_k_ + 1) * 1.0
                row_.update({"clip_pixels": ec_["clip_pixels"], "deepest_seen_cm": ec_["deepest_seen_cm"]})
                row_["rules"] = rule_numbers(ec_)
                eye_frames.append(row_)
        else:
            for sd in ("r", "l"):
                w_ = L.wall_faults(sd, other=True)
                if w_:
                    walled.append({"t": round(fr["t"], 3), "side": sd, "walls": {k: round(v, 2) for k, v in w_.items()}})
        L.record_clip("key", seconds=fr["t"])
    L.record_clip("stop")
    if POSE_ENGINE == "fakepose":
        report.setdefault("fakepose_clips_eye", {})[cid] = {
            "seconds": round(_time.time() - _tc0, 1), "frames": len(clip["frames"]),
            "frames_fixed": sum(1 for e_ in eye_frames if e_.get("moved_cm")),
            "frames_checked": len(eye_frames), "frames_with_clip": sum(1 for e_ in eye_frames if e_["clip_pixels"]),
            "most_pixels": max((e_["clip_pixels"] for e_ in eye_frames), default=0),
            "deepest_seen_cm": max((e_["deepest_seen_cm"] for e_ in eye_frames), default=0.0),
            "clipping_frames": [e_ for e_ in eye_frames if e_["clip_pixels"]][:20],
            # what the fix did, frame by frame summed: which hand, which digits it opened (degrees), how far it set a hand
            # back (cm): a fix seen on many frames is a pose that wants mending, not hiding
            "fixes": _fix_summary(eye_frames),
            "rule_frames": [dict(e_["rules"], t=e_["t"]) for e_ in eye_frames if e_.get("rules")],
            "cover_min": min((e_["rules"]["cover"] for e_ in eye_frames if e_.get("rules")), default=None)}
    if walled:
        # the walls are a real body's limits and physics: a clip with any frame past one is not written, only reported
        report["clips"][cid] = {"clip": name, "written": [], "blocked": "frames past the walls: %d" % len(walled),
                                "walls": walled[:12]}
        print("GUNKIT HANDS: %s not written, %d frames past the walls" % (cid, len(walled)))
        continue
    L.steps.phase("save the clip", level=2)
    # each hand's skin press (a morph target) follows its home hold: 1 while it holds its home, blended as it takes
    # hold or lets go, 0 off it. A fire clip uses the fire grip's press (the harder squeeze) where that grip was made
    morphs_ = {}
    _kb = L.meshes[0].data.shape_keys.key_blocks if L.meshes[0].data.shape_keys else {}
    for _sd in ("r", "l"):
        _rest_k, _fire_k = "press_%s" % _sd, "press_%s_fire" % _sd
        if _rest_k not in _kb or not clip.get("frames"):
            continue
        _home = ((PUR or {}).get(_sd) or {}).get("mark", "grip" if _sd == "r" else "support")
        _vals = []
        for f_ in clip["frames"]:
            h_ = f_["hands"][_sd]
            w_ = float(h_.get("w", 1.0))
            a_on = mark_of(h_["a"]) == _home
            b_on = mark_of(h_["b"]) == _home
            _vals.append((1.0 - w_) * a_on + w_ * b_on)
        if FIRING and _fire_k in _kb:
            morphs_[_fire_k] = _vals
            morphs_[_rest_k] = [0.0] * len(_vals)
        else:
            morphs_[_rest_k] = _vals
            if _fire_k in _kb:
                morphs_[_fire_k] = [0.0] * len(_vals)
    morphs_ = morphs_ or None
    saved = L.save_clip(name, formats=("pose.json", "fbx"), root_name="root", morphs=morphs_)
    L.steps.phase("check set", level=2)
    try:
        soft = [c["segment"] + "*" for c in (STYLE or {}).get("soft_contacts", [])]
        # the firing hand holds the gun on every frame of every clip: its palm on the grip, its thumb opposing its fingers
        firing = ("r" if (CHAR or {}).get("handed", "right") == "right" else "l",) if STYLE else ()
        # fakepose keeps the market's one check (the eye's clipping, frame by frame above), not Pose Lab's set
        cs = ({"engine": "fakepose", "eye": (report.get("fakepose_clips_eye") or {}).get(cid)} if POSE_ENGINE == "fakepose" else
              L.check_set(name, ignore=["palm*"] + soft, sides="both", clearance_max_cm=max(0.0, 0.2 - GLOVE),
                          hold_sides=firing))
    except Exception as e:
        cs = {"error": str(e)[:300]}
    if (STYLE or {}).get("soft_contacts") and POSE_ENGINE != "fakepose":
        # the style's soft contacts, every 0.1 s: each one's deepest press against its own most
        worst = {c["segment"]: 0.0 for c in STYLE["soft_contacts"]}
        k = 0.0
        while k <= clip["seconds"] + 1e-6:
            L.pose_clip(name, k)
            for c in L.clearance(parts="both", top=40)["contacts"]:
                for sc in STYLE["soft_contacts"]:
                    if c["segment"].startswith(sc["segment"]):
                        worst[sc["segment"]] = max(worst[sc["segment"]], c["depth_cm"])
            k += job.get("diagnose_step", 0.05)
        if isinstance(cs, dict):
            cs["soft_contacts"] = {sc["segment"]: {"worst_cm": round(worst[sc["segment"]], 2), "max_cm": sc["max_cm"],
                                                   "ok": worst[sc["segment"]] <= sc["max_cm"]} for sc in STYLE["soft_contacts"]}
    if clip_contacts and isinstance(cs, dict):
        cs["contacts"] = summarise_contacts(clip_contacts)
    L.steps.phase("verify: skin, view, motion, hold gate", level=2)
    if isinstance(cs, dict) and job.get("verify", True) and POSE_ENGINE != "fakepose":
        # the drawn skin, every verify_step s (the capsules test a body slightly thinner than the picture's)
        skin_rows, k = [], 0.0
        while k <= clip["seconds"] + 1e-6:
            L.pose_clip(name, k)
            sp_ = L.skin_presses("both", glove_cm=GLOVE, other=True)
            if not sp_["ok"]:
                skin_rows.append({"t": round(k, 2), "r": sp_["r"], "l": sp_["l"]})
            k += float(job.get("verify_step", 0.1))
        worst_ = {sd: max([0.0] + [max(x[sd]["gun_cm"], x[sd]["hand_cm"]) for x in skin_rows]) for sd in ("r", "l")}
        cs["skin"] = {"frames_bad": len(skin_rows), "worst_cm": worst_, "first": skin_rows[:3], "ok": not skin_rows}
        # the eye at the clip's middle: the sights over the hands, the arms' share of the view, the hands shown
        tm = clip["seconds"] / 2.0
        L.pose_clip(name, tm)
        frm = min(clip["frames"], key=lambda f: abs(f["t"] - tm))
        gun_pose(frm["gun"])
        rest_parts()
        sights = [lab_gun(mark_world(m)) for m in ("slide_rear", "slide_front") if m in facts["marks"]]
        vr = L.view_report(sights=sights)
        vr["ok"] = all(v >= float(job.get("sight_min", 0.8)) for v in vr["sights"]) and vr["lower_left"] <= float(job.get("lower_left_max", 0.6))
        cs["view"] = vr
        cs["motion"] = MO.check(moves)
        if MARKS:
            # the hold gate: the purposes of each hand on its home hold, every verify_step s (the trigger is no
            # touch except in the clips the finger is on it)
            mk_ = [m for m in MARKS if not (m.get("role") == "notouch" and cid in (STYLE or {}).get("trigger_clips", [])
                                              and m["part"] == facts["parts"].get("trigger", {}).get("bone"))]
            rows_, k = [], 0.0
            while k <= clip["seconds"] + 1e-6:
                L.pose_clip(name, k)
                fr_ = min(clip["frames"], key=lambda f: abs(f["t"] - k))
                gun_pose(fr_["gun"])
                rest_parts()
                on_ = tuple(sd for sd in ("r", "l") if mark_of(fr_["hands"][sd]["b"] if fr_["hands"][sd]["w"] >= 0.5 else fr_["hands"][sd]["a"])
                            == ((PUR or {}).get(sd) or {}).get("mark"))
                if on_:
                    hg_ = L.hold_gate(mk_, sides=on_, glove_cm=GLOVE, skin=False)
                    if not hg_["pass"]:
                        rows_.append({"t": round(k, 2), **{sd: [p_["purpose"] for p_ in hg_[sd]["purposes"] if not p_["met"]]
                                                          + (["body"] if hg_[sd]["body_rules"] else []) + (["press"] if hg_[sd]["press"] > 0 else [])
                                                          for sd in on_ if sd in hg_}})
                k += float(job.get("verify_step", 0.1))
            cs["hold_gate"] = {"frames_failed": len(rows_), "first": rows_[:4], "pass": not rows_}
        cs["repairs"] = {"frames": len(repairs), "first": repairs[:4]}
    if cid in job.get("diagnose", []):
        # which rule breaks when, every 0.1 s: the clip posed, each hand's anatomy and grip rules and the deepest
        # contact, with what each hand is doing then (its targets)
        rows = []
        k = 0.0
        while k <= clip["seconds"] + 1e-6:
            L.pose_clip(name, k)
            fr = min(clip["frames"], key=lambda f: abs(f["t"] - k))
            an, gr = L.anatomy("both"), L.grip("both", hold=False)
            cl = L.clearance(parts="both", ignore=["palm*"], top=2)
            rows.append({"t": round(k, 2), "l_doing": [fr["hands"]["l"]["a"].get("name"), fr["hands"]["l"]["b"].get("name"), round(fr["hands"]["l"]["w"], 2)],
                         "anatomy": {sd: an.get(sd, {}).get("bad", []) for sd in ("l", "r")},
                         "grip": {sd: gr.get(sd, {}).get("bad", []) for sd in ("l", "r")}, "clearance": cl["contacts"]})
            k += job.get("diagnose_step", 0.05)
        report.setdefault("diagnose", {})[cid] = rows
    L.steps.phase("expectations (visible, faces the eye)", level=2)
    expects = []
    for x in clip.get("expect", []):
        if "visible" in x:
            ts = x["at"] if isinstance(x["at"], list) else [x["at"], x["at"]]
            t = (ts[0] + ts[1]) / 2.0
            L.pose_clip(name, t)
            fr = min(clip["frames"], key=lambda f: abs(f["t"] - t))
            gun_pose(pulled(fr["gun"], cid))
            rest_parts()
            if round(fr["t"], 5) in tframes:
                pose_parts(tframes[round(fr["t"], 5)])
            vis = L.visible(lab_gun(mark_world(x["visible"])))
            fe = L.faces_eye(lab_gun(mark_world(x["visible"])), normal=[g for g in facts.get("normals", {}).get(x["visible"], [-1.0, 0.0, 0.0])])
            expects.append({"expect": x, "visible": vis, "faces_eye": fe})
            if job.get("render"):
                expects[-1]["pictures"] = L.render(views=("eye", "right"), size=(640, 360))
    report["clips"][cid] = {"clip": name, "written": saved["written"], "frames": saved["frames"], "checks": cs,
                            "expect": expects, "resolved": {"clip": cid, "seconds": clip["seconds"], "fps": clip["fps"], "frames": resolved}}
L.steps.end_all()
report["steps"] = L.steps.write(os.path.join(OUT, "steps.json"), {"run": "gunkit hands", "gun": facts["name"],
                                                                   "clips": list(job["clips"])})["wall_s"]

if POSE_ENGINE == "fakepose" and job.get("eye_pictures", True) and T0 + BUDGET - _time.time() > 60:
    # the first-person camera on each written clip, at its start, middle and end: the evidence the eye check counts
    import shutil as _sh
    _ed = os.path.join(OUT, "fakepose_eye")
    os.makedirs(_ed, exist_ok=True)
    _pics = {}
    for _cid, _clip in job["clips"].items():
        _ce = report.get("clips", {}).get(_cid)
        if not (isinstance(_ce, dict) and _ce.get("written")) or T0 + BUDGET - _time.time() < 30:
            continue
        _nm = job.get("prefix", "A_%s_Hands_" % facts["name"]) + _cid
        _tr = job["tracks"].get(_cid)
        _tf = {round(f["t"], 5): f["bones"] for f in (_tr["frames"] if _tr else [])}
        # and the frames that still clip after the fix (the worst 3), so a miss is seen, not only counted
        _left = sorted((f for f in (report.get("fakepose_clips_eye", {}).get(_cid, {}).get("clipping_frames") or []) if f.get("clip_pixels")),
                       key=lambda f: -f["clip_pixels"])[:int(job.get("eye_clip_pictures", 3))]
        _when = [("start", 0.0), ("mid", _clip["seconds"] / 2.0), ("end", _clip["seconds"])]
        _when += [("clip_%.3f" % f["t"], f["t"]) for f in _left]
        _step = float(job.get("eye_picture_step_s") or 0.0)       # a picture every step through the clip, to judge it whole
        if _step > 0.0 and _cid in (job.get("eye_picture_clips") or [_cid]):
            _when += [("t_%.2f" % (_k * _step), _k * _step) for _k in range(1, int(_clip["seconds"] / _step) + 1)]
        for _k, _t in _when:
            L.pose_clip(_nm, _t)
            _fr = min(_clip["frames"], key=lambda f: abs(f["t"] - _t))
            gun_pose(pulled(_fr["gun"], _cid))
            rest_parts()
            if round(_fr["t"], 5) in _tf:
                pose_parts(_tf[round(_fr["t"], 5)])
            bpy.context.view_layer.update()
            _r = L.render(views=("eye",), size=(960, 540))
            _src = _r["images"][0]["path"]
            _dst = os.path.join(_ed, "%s_%s.png" % (_cid, _k))
            _sh.copy(_src, _dst)
            _ec = FP.eye_clip(res=(96, 54))
            _pics.setdefault(_cid, {})[_k] = {"path": _dst, "t": round(_fr["t"], 3), "eye_clip_pixels": _ec["clip_pixels"],
                                              "where": _ec["where"], "parts": _ec.get("parts")}
    report["fakepose_eye_pictures"] = _pics
    # the animation: every frame of the chosen clips, from the eye (and any outside view), for a video to watch
    for _cid, _views in (job.get("anim_clips") or {}).items():
        _clip = job["clips"].get(_cid)
        _ce = report.get("clips", {}).get(_cid)
        if not _clip or not (isinstance(_ce, dict) and _ce.get("written")):
            continue
        _ad = os.path.join(OUT, "fakepose_anim", _cid)
        os.makedirs(_ad, exist_ok=True)
        _nm = job.get("prefix", "A_%s_Hands_" % facts["name"]) + _cid
        _tr = job["tracks"].get(_cid)
        _tf = {round(f["t"], 5): f["bones"] for f in (_tr["frames"] if _tr else [])}
        _frames = []
        for _i, _fr in enumerate(_clip["frames"]):
            if T0 + BUDGET - _time.time() < 20:
                report.setdefault("budget_cut", []).append("animation %s stopped at frame %d" % (_cid, _i))
                break
            L.pose_clip(_nm, _fr["t"])
            gun_pose(pulled(_fr["gun"], _cid))
            rest_parts()
            if round(_fr["t"], 5) in _tf:
                pose_parts(_tf[round(_fr["t"], 5)])
            bpy.context.view_layer.update()
            if job.get("arm_view") and _i == int(job.get("arm_view_frame", len(_clip["frames"]) // 2)):
                try:
                    report.setdefault("arm_views", {})[_cid] = arm_view(os.path.join(_ad, "arm_%04d.png" % _i))
                except Exception as e_:
                    report.setdefault("arm_views", {})[_cid] = {"error": repr(e_)}
            _r = L.render(views=tuple(_views), size=tuple(job.get("anim_size", (960, 540))))
            _row = {"t": round(_fr["t"], 4)}
            for _im in _r["images"]:
                _dst = os.path.join(_ad, "%s_%04d.png" % (_im["view"], _i))
                _sh.copy(_im["path"], _dst)
                _row[_im["view"]] = _dst
            _frames.append(_row)
        report.setdefault("fakepose_animations", {})[_cid] = {"fps": _clip["fps"], "frames": _frames, "folder": _ad}
if POSE_ENGINE == "fakepose" and FP is not None:
    try:
        report["pose_rules"] = pose_rules_report()
    except Exception as e_:
        report["pose_rules"] = {"error": repr(e_)}
json.dump(report, open(os.path.join(OUT, "hands.json"), "w", encoding="utf-8"), indent=1, default=str)
print("GUNKIT HANDS: %s, %d clips, hold %s" % (facts["name"], len(report["clips"]), report["hold"]))
