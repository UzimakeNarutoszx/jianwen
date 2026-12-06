"""Reproducible Cycles PBR 3D asset pipeline for Jianwen ("青墨刊印" Celadon & Ink Press).

Usage:
  /Applications/Blender.app/Contents/MacOS/Blender -b --factory-startup --python tools/blender/render_all.py
  /Applications/Blender.app/Contents/MacOS/Blender -b --factory-startup --python tools/blender/render_all.py -- --only hero_press,ajin_hero
  /Applications/Blender.app/Contents/MacOS/Blender -b --factory-startup --python tools/blender/render_all.py -- --skip-convert
"""

import math
import shutil
import subprocess
import sys
import time
from pathlib import Path

import bpy
from mathutils import Euler, Vector

TOOLS_DIR = Path(__file__).resolve().parent
ROOT = TOOLS_DIR.parents[1]
sys.path.insert(0, str(TOOLS_DIR))

import materials as M  # noqa: E402

OUT_3D = ROOT / "webpage" / "assets" / "3d"
OUT_AJIN = ROOT / "webpage" / "assets" / "blender" / "ajin"
OUT_FRONTEND = ROOT / "frontend" / "static" / "3d"
TMP_DIR = ROOT / "草稿" / "blender-tmp"

STATIC_SAMPLES = 40
ANIM_SAMPLES = 18
FPS = 24
LOOP_FRAMES = 72


def ensure_dirs():
    for d in (OUT_3D, OUT_AJIN, OUT_FRONTEND, TMP_DIR):
        d.mkdir(parents=True, exist_ok=True)


def create_box(name, size, location=(0, 0, 0), rotation=(0, 0, 0), mat=None, bevel_w=0.02, bevel_seg=3):
    bpy.ops.mesh.primitive_cube_add(size=1.0, location=location, rotation=rotation)
    obj = bpy.context.object
    obj.name = name
    obj.scale = size
    bpy.ops.object.transform_apply(scale=True)
    if bevel_w > 0:
        M.add_bevel(obj, width=bevel_w, segments=bevel_seg)
    M.shade_smooth(obj)
    if mat is not None:
        obj.data.materials.append(mat)
    return obj


def create_cyl(
    name,
    radius,
    depth,
    vertices=48,
    location=(0, 0, 0),
    rotation=(0, 0, 0),
    mat=None,
    bevel_w=0.015,
    bevel_seg=3,
):
    bpy.ops.mesh.primitive_cylinder_add(
        vertices=vertices,
        radius=radius,
        depth=depth,
        location=location,
        rotation=rotation,
    )
    obj = bpy.context.object
    obj.name = name
    if bevel_w > 0:
        M.add_bevel(obj, width=bevel_w, segments=bevel_seg)
    M.shade_smooth(obj)
    if mat is not None:
        obj.data.materials.append(mat)
    return obj


def create_torus(
    name,
    major_r,
    minor_r,
    major_seg=72,
    minor_seg=24,
    location=(0, 0, 0),
    rotation=(0, 0, 0),
    mat=None,
):
    bpy.ops.mesh.primitive_torus_add(
        major_radius=major_r,
        minor_radius=minor_r,
        major_segments=major_seg,
        minor_segments=minor_seg,
        location=location,
        rotation=rotation,
    )
    obj = bpy.context.object
    obj.name = name
    M.shade_smooth(obj)
    if mat is not None:
        obj.data.materials.append(mat)
    return obj


def create_curved_sheet(
    name,
    width=1.4,
    height=1.0,
    thickness=0.02,
    curl_amp=0.08,
    location=(0, 0, 0),
    rotation=(0, 0, 0),
    mat=None,
):
    """Create a smoothly bent rice-paper sheet using a subdivided grid + solidify + bevel."""
    bpy.ops.mesh.primitive_grid_add(x_subdivisions=24, y_subdivisions=16, size=1.0, location=(0, 0, 0))
    obj = bpy.context.object
    obj.name = name
    for v in obj.data.vertices:
        nx = v.co.x * 2.0  # [-1, 1]
        ny = v.co.y * 2.0
        v.co.x *= width
        v.co.y *= height
        v.co.z = curl_amp * (math.sin(nx * 1.6) * 0.65 + 0.35 * (nx * nx) + 0.15 * math.cos(ny * 1.4))
    sol = obj.modifiers.new("Solidify", "SOLIDIFY")
    sol.thickness = thickness
    sol.offset = 0.0
    M.add_bevel(obj, width=thickness * 0.32, segments=2)
    M.shade_smooth(obj)
    obj.location = location
    obj.rotation_euler = rotation
    if mat is not None:
        obj.data.materials.append(mat)
    return obj


def make_gradient_backdrop_mat(name, color_outer, color_inner, roughness=0.78):
    """Create a studio radial/vertical gradient backdrop material."""
    mat = bpy.data.materials.new(name=name)
    mat.use_nodes = True
    nt = mat.node_tree
    bsdf = nt.nodes["Principled BSDF"]
    bsdf.inputs["Roughness"].default_value = roughness
    if "Specular IOR Level" in bsdf.inputs:
        bsdf.inputs["Specular IOR Level"].default_value = 0.15

    tc = nt.nodes.new("ShaderNodeTexCoord")
    grad = nt.nodes.new("ShaderNodeTexGradient")
    grad.gradient_type = "SPHERICAL"

    mapping = nt.nodes.new("ShaderNodeMapping")
    mapping.inputs["Location"].default_value = (0.0, 0.0, 0.0)
    mapping.inputs["Scale"].default_value = (0.35, 0.35, 0.35)

    ramp = nt.nodes.new("ShaderNodeValToRGB")
    ramp.color_ramp.elements[0].position = 0.0
    ramp.color_ramp.elements[0].color = (*color_outer, 1.0)
    ramp.color_ramp.elements[1].position = 0.92
    ramp.color_ramp.elements[1].color = (*color_inner, 1.0)

    nt.links.new(tc.outputs["Object"], mapping.inputs["Vector"])
    nt.links.new(mapping.outputs["Vector"], grad.inputs["Vector"])
    nt.links.new(grad.outputs["Fac"], ramp.inputs["Fac"])
    nt.links.new(ramp.outputs["Color"], bsdf.inputs["Base Color"])
    return mat


def create_cyclorama(name, color_outer, color_inner, radius=9.0, z_floor=-1.2):
    """Create a smooth curved studio backdrop cyclorama."""
    bpy.ops.mesh.primitive_plane_add(size=18.0, location=(0, 3.2, z_floor))
    obj = bpy.context.object
    obj.name = name
    # Subdivide & curve back edge upward cleanly
    bpy.ops.object.mode_set(mode="EDIT")
    bpy.ops.mesh.subdivide(number_cuts=24)
    bpy.ops.object.mode_set(mode="OBJECT")
    for v in obj.data.vertices:
        if v.co.y > 0.5:
            t = (v.co.y - 0.5) / 8.5
            v.co.z += (t ** 2.1) * radius
            v.co.y = 0.5 + (t * 4.8)
    M.shade_smooth(obj)
    obj.data.materials.append(make_gradient_backdrop_mat(f"{name}_Mat", color_outer, color_inner))
    return obj


def set_linear_keyframe(obj, data_path, frame, value):
    setattr(obj, data_path, value)
    obj.keyframe_insert(data_path=data_path, frame=frame)


def make_fcurves_linear(owner):
    if not owner.animation_data or not owner.animation_data.action:
        return
    action = owner.animation_data.action
    curves = (
        action.fcurves
        if hasattr(action, "fcurves")
        else [
            c
            for layer in action.layers
            for strip in layer.strips
            for bag in strip.channelbags
            for c in bag.fcurves
        ]
    )
    for fc in curves:
        for kp in fc.keyframe_points:
            kp.interpolation = "LINEAR"


# ---------------------------------------------------------------------------
# Scene 1: Hero Press Sculpture (Still 1200x900 + Loop 960x720 72f)
# ---------------------------------------------------------------------------
def build_and_render_hero_press(render_anim=True):
    scene = M.reset_scene()
    mats = M.create_material_library()
    dev = M.configure_cycles(scene, samples=STATIC_SAMPLES, width=1200, height=900, transparent=False, fps=FPS)
    print(f"[hero_press] device={dev}")

    M.setup_studio_world(scene, color=M.hex_to_linear("#0C2430"), strength=0.45)
    create_cyclorama(
        "HeroBackdrop",
        color_outer=M.hex_to_linear("#07151D"),
        color_inner=M.hex_to_linear("#16465B"),
        radius=8.5,
        z_floor=-1.25,
    )

    M.setup_three_point_softbox(target=(0.0, 0.0, 0.28), distance_scale=1.2, energy_scale=1.1, rim_boost=1.2)
    M.add_camera(scene, location=(0.25, -5.20, 1.15), target=(0.0, 0.0, 0.22), lens=55.0, fstop=4.0)

    # Three staggered beveled rice-paper briefing sheets
    sheet_specs = [
        ("SheetBack", (-0.30, 0.34, 0.38), (math.radians(74), math.radians(-8), math.radians(-14)), 0.022, 0.0),
        ("SheetMid", (0.14, 0.06, 0.24), (math.radians(79), math.radians(5), math.radians(8)), 0.024, 2.1),
        ("SheetFront", (-0.05, -0.22, 0.14), (math.radians(84), math.radians(-3), math.radians(-5)), 0.020, 4.2),
    ]
    sheet_pivots = []
    for sname, loc, rot, curl, phase in sheet_specs:
        bpy.ops.object.empty_add(location=loc)
        piv = bpy.context.object
        piv.name = f"{sname}_Pivot"
        sheet = create_curved_sheet(
            sname,
            width=1.36,
            height=0.94,
            thickness=0.024,
            curl_amp=curl,
            location=(0, 0, 0),
            rotation=rot,
            mat=mats["WarmRicePaper"],
        )
        sheet.parent = piv

        # Editorial CeladonInk header rule & BrushedBrass folio bar inlaid cleanly on each sheet
        hdr = create_box(
            f"{sname}_Hdr",
            (0.76, 0.045, 0.009),
            location=(-0.08, 0.29, 0.028),
            mat=mats["CeladonInk"],
            bevel_w=0.002,
            bevel_seg=2,
        )
        hdr.parent = sheet

        rule = create_box(
            f"{sname}_Rule",
            (0.48, 0.018, 0.008),
            location=(-0.22, 0.20, 0.027),
            mat=mats["BrushedBrass"],
            bevel_w=0.002,
            bevel_seg=2,
        )
        rule.parent = sheet
        sheet_pivots.append((piv, loc, phase))

    # CeladonInk square chop block anchoring lower-left foreground
    seal_piv = bpy.data.objects.new("SealPivot", None)
    bpy.context.collection.objects.link(seal_piv)
    seal_piv.location = (-0.76, -0.50, -0.22)

    seal_block = create_box(
        "HeroSealBlock",
        (0.48, 0.48, 0.48),
        location=(0, 0, 0),
        rotation=(math.radians(6), math.radians(-10), math.radians(24)),
        mat=mats["CeladonInk"],
        bevel_w=0.032,
        bevel_seg=4,
    )
    seal_block.parent = seal_piv

    seal_inlay = create_box(
        "HeroSealBrassCap",
        (0.26, 0.26, 0.032),
        location=(0, 0, 0.245),
        mat=mats["BrushedBrass"],
        bevel_w=0.008,
        bevel_seg=3,
    )
    seal_inlay.parent = seal_block

    # BrushedBrass orbital ring + orbiting brass node
    bpy.ops.object.empty_add(location=(0.04, 0.02, 0.24))
    ring_tilt = bpy.context.object
    ring_tilt.name = "BrassRingTilt"
    ring_tilt.rotation_euler = (math.radians(64), math.radians(-24), math.radians(14))

    bpy.ops.object.empty_add(location=(0, 0, 0))
    ring_spin = bpy.context.object
    ring_spin.name = "BrassRingSpin"
    ring_spin.parent = ring_tilt

    ring = create_torus(
        "HeroBrassRing",
        major_r=1.18,
        minor_r=0.025,
        major_seg=96,
        minor_seg=24,
        mat=mats["BrushedBrass"],
    )
    ring.parent = ring_spin

    # Accent brass node riding the orbital ring
    bpy.ops.mesh.primitive_uv_sphere_add(segments=32, ring_count=16, radius=0.068, location=(1.18, 0.0, 0.0))
    orb = bpy.context.object
    orb.name = "HeroOrbitNode"
    M.shade_smooth(orb)
    orb.data.materials.append(mats["BrushedBrass"])
    orb.parent = ring_spin

    # Static hero still (frame 15 for balanced showcase pose)
    scene.frame_set(1)
    still_png = TMP_DIR / "hero-press-sculpture.png"
    scene.render.filepath = str(still_png)
    bpy.ops.render.render(write_still=True)

    if render_anim:
        scene.cycles.samples = ANIM_SAMPLES
        scene.render.resolution_x = 960
        scene.render.resolution_y = 720
        scene.frame_start = 1
        scene.frame_end = LOOP_FRAMES

        # Keyframe seamless 72-frame loop (frame 1..72, periodic over 2*pi * (f-1)/72)
        for f in range(1, LOOP_FRAMES + 1):
            t = 2.0 * math.pi * (f - 1) / LOOP_FRAMES
            ring_spin.rotation_euler.z = t
            ring_spin.keyframe_insert("rotation_euler", frame=f)

            ring_tilt.rotation_euler.x = math.radians(62 + 3.0 * math.sin(t))
            ring_tilt.keyframe_insert("rotation_euler", frame=f)

            for piv, base_loc, phase in sheet_pivots:
                piv.location.z = base_loc[2] + 0.045 * math.sin(t + phase)
                piv.rotation_euler.x = math.radians(1.6 * math.cos(t + phase))
                piv.keyframe_insert("location", frame=f)
                piv.keyframe_insert("rotation_euler", frame=f)

            seal_piv.location.z = -0.22 + 0.03 * math.sin(t + 1.1)
            seal_piv.rotation_euler.z = math.radians(4.0 * math.sin(t))
            seal_piv.keyframe_insert("location", frame=f)
            seal_piv.keyframe_insert("rotation_euler", frame=f)

        anim_dir = TMP_DIR / "hero_press_frames"
        anim_dir.mkdir(parents=True, exist_ok=True)
        scene.render.filepath = str(anim_dir / "frame_")
        bpy.ops.render.render(animation=True)


# ---------------------------------------------------------------------------
# Scene 2: Ajin Hardware Hero (1200x900 RGBA + 900x900 RGBA + 1280x720 MP4)
# ---------------------------------------------------------------------------
def build_ajin_model(mats):
    bpy.ops.object.empty_add(location=(0, 0, 0))
    rig = bpy.context.object
    rig.name = "AjinRig"

    # 1. Dark Walnut stepped base plinth
    walnut_base = create_cyl(
        "AjinWalnutBase",
        radius=0.66,
        depth=0.11,
        vertices=16,
        location=(0, 0, 0.055),
        mat=mats["DarkWalnut"],
        bevel_w=0.024,
        bevel_seg=3,
    )
    walnut_base.parent = rig

    # 2. CeladonInk deep-blue machined collar
    collar = create_cyl(
        "AjinBlueCollar",
        radius=0.60,
        depth=0.07,
        vertices=16,
        location=(0, 0, 0.145),
        mat=mats["CeladonInk"],
        bevel_w=0.018,
        bevel_seg=3,
    )
    collar.parent = rig

    # 3. Warm-Amber breathing ring status light
    amber_ring_mat = M.mat_warm_amber_emit("AjinAmberRingMat", strength=1.45)
    ring_light = create_torus(
        "AjinAmberRing",
        major_r=0.555,
        minor_r=0.015,
        major_seg=64,
        minor_seg=16,
        location=(0, 0, 0.184),
        mat=amber_ring_mat,
    )
    ring_light.parent = rig

    # 4. Low-poly industrial chamfered shell (DeepInkShell)
    shell = create_box(
        "AjinShell",
        (0.90, 0.66, 0.84),
        location=(0, 0, 0.61),
        mat=mats["DeepInkShell"],
        bevel_w=0.15,
        bevel_seg=3,
    )
    shell.parent = rig

    # 5. Subtle BrushedBrass chassis waist seam
    brass_trim = create_box(
        "AjinBrassTrim",
        (0.68, 0.56, 0.018),
        location=(0, -0.04, 0.21),
        mat=mats["BrushedBrass"],
        bevel_w=0.004,
        bevel_seg=2,
    )
    brass_trim.parent = rig

    # 6. Front recessed obsidian-teal glass visor + brass bezel
    visor_bezel = create_box(
        "AjinVisorBezel",
        (0.64, 0.032, 0.44),
        location=(0, -0.322, 0.64),
        mat=mats["BrushedBrass"],
        bevel_w=0.012,
        bevel_seg=3,
    )
    visor_bezel.parent = rig

    visor = create_box(
        "AjinVisorGlass",
        (0.59, 0.036, 0.39),
        location=(0, -0.326, 0.64),
        mat=mats["DarkGlassPanel"],
        bevel_w=0.01,
        bevel_seg=3,
    )
    visor.parent = rig

    # 7. Dual breathing warm-amber eyes + subtle status bar on visor
    eye_mat = M.mat_warm_amber_emit("AjinEyeAmberMat", strength=1.55)
    for idx, ex in enumerate((-0.145, 0.145)):
        eye = create_cyl(
            f"AjinEye_{idx}",
            radius=0.048,
            depth=0.018,
            vertices=12,
            location=(ex, -0.343, 0.685),
            rotation=(math.pi / 2, 0, 0),
            mat=eye_mat,
            bevel_w=0.006,
            bevel_seg=2,
        )
        eye.parent = rig

    status_pill = create_box(
        "AjinStatusBar",
        (0.16, 0.014, 0.018),
        location=(0, -0.343, 0.545),
        mat=eye_mat,
        bevel_w=0.005,
        bevel_seg=2,
    )
    status_pill.parent = rig

    # 8. Sloped top acoustic grille assembly
    bpy.ops.object.empty_add(location=(0, 0.01, 1.025))
    grille_root = bpy.context.object
    grille_root.name = "AjinTopGrille"
    grille_root.rotation_euler = (math.radians(-6.5), 0, 0)
    grille_root.parent = rig

    grille_base = create_box(
        "AjinGrilleWell",
        (0.60, 0.38, 0.036),
        location=(0, 0, 0.0),
        mat=mats["CeladonInk"],
        bevel_w=0.012,
        bevel_seg=2,
    )
    grille_base.parent = grille_root

    for i in range(8):
        ly = -0.14 + i * 0.04
        slat = create_box(
            f"AjinGrilleSlat_{i}",
            (0.50, 0.015, 0.022),
            location=(0, ly, 0.022),
            mat=mats["BrushedBrass"] if i in (0, 7) else mats["DeepInkShell"],
            bevel_w=0.004,
            bevel_seg=2,
        )
        slat.parent = grille_root

    return rig, (amber_ring_mat, eye_mat)


def build_and_render_ajin(render_anim=True):
    scene = M.reset_scene()
    mats = M.create_material_library()
    dev = M.configure_cycles(scene, samples=STATIC_SAMPLES, width=1200, height=900, transparent=True, fps=FPS)
    print(f"[ajin_hero] device={dev}")

    M.setup_studio_world(scene, color=M.COLOR_COOL_MIST, strength=0.6)
    M.setup_three_point_softbox(target=(0.0, 0.0, 0.54), distance_scale=1.0, energy_scale=1.0, rim_boost=1.25)

    rig, glow_mats = build_ajin_model(mats)
    # 3/4 front pose
    rig.rotation_euler = (0, 0, math.radians(-26))

    cam, _ = M.add_camera(scene, location=(0.0, -3.50, 1.32), target=(0.0, 0.0, 0.54), lens=55.0)

    # Desktop 1200x900 RGBA (pure transparent background, zero floor edge artifacts)
    scene.render.filepath = str(TMP_DIR / "ajin-hero.png")
    bpy.ops.render.render(write_still=True)

    # Mobile 900x900 RGBA (centered framing with comfortable margin)
    scene.render.resolution_x = 900
    scene.render.resolution_y = 900
    cam.location = (0.0, -3.45, 1.25)
    scene.render.filepath = str(TMP_DIR / "ajin-hero-mobile.png")
    bpy.ops.render.render(write_still=True)

    if render_anim:
        # 1280x720 dark celadon studio loop (MP4)
        scene.render.film_transparent = False
        scene.render.image_settings.color_mode = "RGB"
        scene.cycles.samples = ANIM_SAMPLES
        scene.render.resolution_x = 1280
        scene.render.resolution_y = 720
        scene.frame_start = 1
        scene.frame_end = LOOP_FRAMES

        M.setup_studio_world(scene, color=M.hex_to_linear("#091B24"), strength=0.4)
        create_cyclorama(
            "AjinStage",
            color_outer=M.hex_to_linear("#06131A"),
            color_inner=M.hex_to_linear("#133748"),
            radius=7.0,
            z_floor=0.0,
        )
        # Re-tune lights slightly for dark studio mood
        bpy.data.objects["StudioKey"].data.energy = 210
        bpy.data.objects["StudioFill"].data.energy = 65
        bpy.data.objects["StudioRim"].data.energy = 320
        cam.location = (0.0, -3.35, 1.22)

        for f in range(1, LOOP_FRAMES + 1):
            t = 2.0 * math.pi * (f - 1) / LOOP_FRAMES
            rig.rotation_euler.z = math.radians(-26.0 + 7.0 * math.sin(t))
            rig.keyframe_insert("rotation_euler", frame=f)
            pulse = 0.5 - 0.5 * math.cos(t)
            for idx, gm in enumerate(glow_mats):
                sock = gm.node_tree.nodes["Principled BSDF"].inputs["Emission Strength"]
                base = 0.9 if idx == 0 else 1.0
                amp = 1.1 if idx == 0 else 1.2
                sock.default_value = base + amp * pulse
                sock.keyframe_insert("default_value", frame=f)

        anim_dir = TMP_DIR / "ajin_loop_frames"
        anim_dir.mkdir(parents=True, exist_ok=True)
        scene.render.filepath = str(anim_dir / "frame_")
        bpy.ops.render.render(animation=True)


# ---------------------------------------------------------------------------
# Scene 3: Shelf Stage Backdrop (1400x640 RGB)
# ---------------------------------------------------------------------------
def build_and_render_shelf_backdrop():
    scene = M.reset_scene()
    M.create_material_library()
    dev = M.configure_cycles(scene, samples=36, width=1400, height=640, transparent=False)
    print(f"[shelf_stage_backdrop] device={dev}")

    M.setup_studio_world(scene, color=M.COLOR_WARM_RICE_PAPER, strength=0.85)

    # Smooth curved warm rice-paper studio wall with subtle overhead light falloff
    wall = create_cyclorama(
        "ShelfBackdropWall",
        color_outer=M.hex_to_linear("#DCE6E5"),
        color_inner=M.hex_to_linear("#F7F8F3"),
        radius=9.0,
        z_floor=-1.2,
    )
    wall.location = (0, 2.0, -1.2)

    # Soft overhead key light & cool gentle side fill
    bpy.ops.object.light_add(type="AREA", location=(0.0, -1.8, 4.2))
    top = bpy.context.object
    top.data.energy = 320.0
    top.data.shape = "DISK"
    top.data.size = 5.5
    top.data.color = (1.0, 0.97, 0.92)
    top.rotation_euler = (Vector((0, 2.0, 0.8)) - top.location).to_track_quat("-Z", "Y").to_euler()

    M.add_camera(scene, location=(0.0, -4.8, 0.95), target=(0.0, 2.0, 0.95), lens=50.0)
    scene.render.filepath = str(TMP_DIR / "shelf-stage-backdrop.png")
    bpy.ops.render.render(write_still=True)


# ---------------------------------------------------------------------------
# Scene 4: Shelf Plinth Walnut (1400x240 RGBA)
# ---------------------------------------------------------------------------
def build_and_render_shelf_plinth():
    scene = M.reset_scene()
    mats = M.create_material_library()
    dev = M.configure_cycles(scene, samples=STATIC_SAMPLES, width=1400, height=240, transparent=True)
    print(f"[shelf_plinth_walnut] device={dev}")

    M.setup_studio_world(scene, color=M.COLOR_COOL_MIST, strength=0.58)
    M.setup_three_point_softbox(target=(0.0, 0.0, 0.14), distance_scale=2.4, energy_scale=2.0, rim_boost=1.15)

    # Solid dark walnut shelf plank
    plinth = create_box(
        "WalnutPlinth",
        (8.8, 1.35, 0.28),
        location=(0, 0, 0.18),
        mat=mats["DarkWalnut"],
        bevel_w=0.032,
        bevel_seg=4,
    )
    # Recessed dark ink shadow kick-plate under shelf
    create_box(
        "PlinthKick",
        (8.2, 0.96, 0.055),
        location=(0, 0.06, 0.03),
        mat=mats["CeladonInk"],
        bevel_w=0.01,
        bevel_seg=2,
    )
    # Brushed brass front inlay trim
    create_box(
        "PlinthBrassTrim",
        (8.72, 0.028, 0.034),
        location=(0, -0.668, 0.255),
        mat=mats["BrushedBrass"],
        bevel_w=0.008,
        bevel_seg=3,
    )
    # Subtle brass end-caps / bookend pins
    for sx in (-4.18, 4.18):
        create_box(
            f"PlinthBrassBracket_{sx}",
            (0.08, 1.24, 0.04),
            location=(sx, 0, 0.322),
            mat=mats["BrushedBrass"],
            bevel_w=0.008,
            bevel_seg=2,
        )

    bpy.ops.mesh.primitive_plane_add(size=40.0, location=(0, 0, 0))
    sc = bpy.context.object
    sc.is_shadow_catcher = True

    M.add_camera(scene, location=(0.0, -8.8, 1.45), target=(0.0, 0.0, 0.16), lens=62.0)
    scene.render.filepath = str(TMP_DIR / "shelf-plinth-walnut.png")
    bpy.ops.render.render(write_still=True)


# ---------------------------------------------------------------------------
# Scene 5: Today Audio Disc (512x512 RGBA)
# ---------------------------------------------------------------------------
def build_and_render_audio_disc():
    scene = M.reset_scene()
    mats = M.create_material_library()
    dev = M.configure_cycles(scene, samples=STATIC_SAMPLES, width=512, height=512, transparent=True)
    print(f"[today_audio_disc] device={dev}")

    M.setup_studio_world(scene, color=M.COLOR_COOL_MIST, strength=0.65)
    M.setup_three_point_softbox(target=(0.0, 0.0, 0.08), distance_scale=1.0, energy_scale=1.05, rim_boost=1.3)

    # Vinyl record platter
    create_cyl(
        "VinylDisc",
        radius=1.02,
        depth=0.042,
        vertices=96,
        location=(-0.08, -0.05, 0.021),
        mat=mats["DeepInkVinyl"],
        bevel_w=0.012,
        bevel_seg=3,
    )
    # Center celadon-ink label
    create_cyl(
        "DiscLabel",
        radius=0.34,
        depth=0.046,
        vertices=64,
        location=(-0.08, -0.05, 0.023),
        mat=mats["CeladonInk"],
        bevel_w=0.005,
        bevel_seg=2,
    )
    # Brass label ring + spindle
    create_torus(
        "DiscBrassRing",
        major_r=0.345,
        minor_r=0.01,
        location=(-0.08, -0.05, 0.044),
        mat=mats["BrushedBrass"],
    )
    create_cyl(
        "DiscSpindle",
        radius=0.032,
        depth=0.14,
        vertices=32,
        location=(-0.08, -0.05, 0.07),
        mat=mats["BrushedBrass"],
        bevel_w=0.008,
        bevel_seg=3,
    )

    # Tonearm base turret on top-right
    turret_loc = (0.94, 0.68, 0.10)
    create_cyl(
        "TonearmBase",
        radius=0.18,
        depth=0.14,
        vertices=48,
        location=turret_loc,
        mat=mats["DarkWalnut"],
        bevel_w=0.018,
        bevel_seg=3,
    )
    create_cyl(
        "TonearmGimbal",
        radius=0.11,
        depth=0.12,
        vertices=36,
        location=(0.94, 0.68, 0.19),
        mat=mats["BrushedBrass"],
        bevel_w=0.012,
        bevel_seg=3,
    )
    # Counterweight
    create_cyl(
        "Counterweight",
        radius=0.075,
        depth=0.14,
        vertices=32,
        location=(1.04, 0.88, 0.22),
        rotation=(math.radians(90), 0, math.radians(26)),
        mat=mats["BrushedBrass"],
        bevel_w=0.012,
        bevel_seg=3,
    )

    # Curved brass tonearm tube via Bezier curve
    curve_data = bpy.data.curves.new("TonearmCurve", type="CURVE")
    curve_data.dimensions = "3D"
    curve_data.bevel_depth = 0.022
    curve_data.bevel_resolution = 6
    spline = curve_data.splines.new("BEZIER")
    pts = [
        (1.02, 0.84, 0.22),
        (0.94, 0.68, 0.22),
        (0.76, 0.26, 0.19),
        (0.42, -0.22, 0.11),
    ]
    spline.bezier_points.add(len(pts) - 1)
    for i, pt in enumerate(pts):
        bp = spline.bezier_points[i]
        bp.co = pt
        bp.handle_left_type = "AUTO"
        bp.handle_right_type = "AUTO"
    arm_obj = bpy.data.objects.new("TonearmTube", curve_data)
    bpy.context.collection.objects.link(arm_obj)
    arm_obj.data.materials.append(mats["BrushedBrass"])

    # Headshell poised over vinyl grooves
    create_box(
        "Headshell",
        (0.11, 0.22, 0.048),
        location=(0.36, -0.31, 0.095),
        rotation=(math.radians(8), 0, math.radians(-34)),
        mat=mats["CeladonInk"],
        bevel_w=0.01,
        bevel_seg=3,
    )
    create_box(
        "HeadshellLift",
        (0.14, 0.025, 0.018),
        location=(0.34, -0.28, 0.12),
        rotation=(math.radians(8), 0, math.radians(-34)),
        mat=mats["BrushedBrass"],
        bevel_w=0.004,
        bevel_seg=2,
    )

    M.add_camera(scene, location=(0.85, -2.55, 2.05), target=(0.08, 0.05, 0.06), lens=55.0)
    scene.render.filepath = str(TMP_DIR / "today-audio-disc.png")
    bpy.ops.render.render(write_still=True)


# ---------------------------------------------------------------------------
# Scene 6: Today Quote Seal (512x512 RGBA)
# ---------------------------------------------------------------------------
def build_and_render_quote_seal():
    scene = M.reset_scene()
    mats = M.create_material_library()
    dev = M.configure_cycles(scene, samples=STATIC_SAMPLES, width=512, height=512, transparent=True)
    print(f"[today_quote_seal] device={dev}")

    M.setup_studio_world(scene, color=M.COLOR_COOL_MIST, strength=0.62)
    M.setup_three_point_softbox(target=(0.0, 0.0, 0.56), distance_scale=1.0, energy_scale=1.05, rim_boost=1.25)

    # Warm celadon-stone square chop body
    create_box(
        "SealBody",
        (0.92, 0.92, 1.02),
        location=(0, 0, 0.51),
        mat=mats["CeladonStone"],
        bevel_w=0.042,
        bevel_seg=4,
    )
    # Stepped chamfered crown shoulder
    create_box(
        "SealCrown",
        (0.76, 0.76, 0.12),
        location=(0, 0, 1.05),
        mat=mats["CeladonInk"],
        bevel_w=0.03,
        bevel_seg=3,
    )
    # Subtle brass waist collar near bottom
    create_box(
        "SealBrassCollar",
        (0.945, 0.945, 0.045),
        location=(0, 0, 0.14),
        mat=mats["BrushedBrass"],
        bevel_w=0.008,
        bevel_seg=2,
    )

    # Sculpted brass knob (印钮): arched bridge + ring finial
    knob_arch = create_torus(
        "SealKnobArch",
        major_r=0.22,
        minor_r=0.052,
        location=(0, 0, 1.12),
        rotation=(math.radians(90), 0, math.radians(45)),
        mat=mats["BrushedBrass"],
    )
    knob_arch.scale = (1.0, 0.85, 1.0)
    create_cyl(
        "SealKnobBase",
        radius=0.24,
        depth=0.045,
        vertices=36,
        location=(0, 0, 1.12),
        mat=mats["BrushedBrass"],
        bevel_w=0.012,
        bevel_seg=3,
    )
    bpy.ops.mesh.primitive_uv_sphere_add(segments=32, ring_count=16, radius=0.075, location=(0, 0, 1.35))
    finial = bpy.context.object
    finial.name = "SealKnobFinial"
    M.shade_smooth(finial)
    finial.data.materials.append(mats["BrushedBrass"])

    M.add_camera(scene, location=(2.25, -2.35, 1.95), target=(0.0, 0.0, 0.62), lens=55.0)
    scene.render.filepath = str(TMP_DIR / "today-quote-seal.png")
    bpy.ops.render.render(write_still=True)


# ---------------------------------------------------------------------------
# Scene 7: Ask Prism (640x640 RGBA)
# ---------------------------------------------------------------------------
def build_and_render_ask_prism():
    scene = M.reset_scene()
    mats = M.create_material_library()
    dev = M.configure_cycles(scene, samples=48, width=640, height=640, transparent=True)
    print(f"[ask_prism] device={dev}")

    M.setup_studio_world(scene, color=M.COLOR_COOL_MIST, strength=0.72)
    M.setup_three_point_softbox(target=(0.0, 0.0, 0.0), distance_scale=1.0, energy_scale=1.15, rim_boost=1.4)

    # Frosted TealGlass equilateral triangular prism
    prism = create_cyl(
        "AskTealPrism",
        radius=0.84,
        depth=1.22,
        vertices=3,
        location=(0.0, 0.0, 0.0),
        rotation=(math.radians(74), math.radians(-18), math.radians(26)),
        mat=mats["TealGlass"],
        bevel_w=0.045,
        bevel_seg=4,
    )

    # Inner celadon-ink core crystal so refraction stays rich on both light and dark UI
    create_cyl(
        "PrismInnerCore",
        radius=0.22,
        depth=0.92,
        vertices=3,
        location=(0.0, 0.0, 0.0),
        rotation=prism.rotation_euler,
        mat=mats["CeladonInk"],
        bevel_w=0.015,
        bevel_seg=3,
    )

    # Floating BrushedBrass light-rail ribbon piercing through the prism
    rail_curve = bpy.data.curves.new("AskLightRail", type="CURVE")
    rail_curve.dimensions = "3D"
    rail_curve.bevel_depth = 0.042
    rail_curve.bevel_resolution = 6
    spline = rail_curve.splines.new("BEZIER")
    pts = [
        (-1.25, -0.32, -0.42),
        (-0.35, -0.08, -0.05),
        (0.42, 0.12, 0.16),
        (1.28, 0.36, 0.44),
    ]
    spline.bezier_points.add(len(pts) - 1)
    for i, pt in enumerate(pts):
        bp = spline.bezier_points[i]
        bp.co = pt
        bp.handle_left_type = "AUTO"
        bp.handle_right_type = "AUTO"
    rail = bpy.data.objects.new("AskBrassLightRail", rail_curve)
    bpy.context.collection.objects.link(rail)
    rail.data.materials.append(mats["BrushedBrass"])

    # Companion brass halo ring framing the refraction path
    create_torus(
        "AskBrassHalo",
        major_r=1.02,
        minor_r=0.022,
        major_seg=80,
        minor_seg=20,
        location=(0.0, 0.0, 0.0),
        rotation=(math.radians(58), math.radians(24), math.radians(-15)),
        mat=mats["BrushedBrass"],
    )

    M.add_camera(scene, location=(1.85, -2.95, 1.15), target=(0.0, 0.0, 0.0), lens=55.0)
    scene.render.filepath = str(TMP_DIR / "ask-prism.png")
    bpy.ops.render.render(write_still=True)


# ---------------------------------------------------------------------------
# Scene 8: Weekly Orbit (640x640 RGBA)
# ---------------------------------------------------------------------------
def build_and_render_weekly_orbit():
    scene = M.reset_scene()
    mats = M.create_material_library()
    dev = M.configure_cycles(scene, samples=STATIC_SAMPLES, width=640, height=640, transparent=True)
    print(f"[weekly_orbit] device={dev}")

    M.setup_studio_world(scene, color=M.COLOR_COOL_MIST, strength=0.65)
    M.setup_three_point_softbox(target=(0.0, 0.0, 0.05), distance_scale=1.1, energy_scale=1.05, rim_boost=1.2)

    # 7 tilted WarmRicePaper schedule cards arranged along an arc (center card in CeladonInk)
    arc_radius = 1.05
    for idx in range(7):
        t = (idx - 3) / 3.0  # [-1, 1]
        ang = t * math.radians(66.0)
        x = arc_radius * math.sin(ang)
        y = -arc_radius * (1.0 - math.cos(ang)) * 0.75 + t * 0.06
        z = t * 0.16
        is_focus = idx == 3
        card_mat = mats["CeladonInk"] if is_focus else mats["WarmRicePaper"]
        accent_mat = mats["BrushedBrass"] if is_focus else mats["CeladonInk"]

        card = create_box(
            f"WeekCard_{idx}",
            (0.36, 0.028, 0.54),
            location=(x, y, z),
            rotation=(math.radians(-12), math.radians(t * 14), -ang * 0.65),
            mat=card_mat,
            bevel_w=0.012,
            bevel_seg=3,
        )
        bar = create_box(
            f"WeekCardBar_{idx}",
            (0.24, 0.01, 0.042),
            location=(0.0, -0.018, 0.16),
            mat=accent_mat,
            bevel_w=0.003,
            bevel_seg=2,
        )
        bar.parent = card

    # BrushedBrass orbital ring circling the 7-card arc
    create_torus(
        "WeeklyBrassOrbit",
        major_r=1.18,
        minor_r=0.024,
        major_seg=96,
        minor_seg=24,
        location=(0.0, -0.22, 0.02),
        rotation=(math.radians(74), math.radians(-16), math.radians(10)),
        mat=mats["BrushedBrass"],
    )

    M.add_camera(scene, location=(1.05, -4.45, 1.55), target=(0.0, -0.15, 0.02), lens=55.0)
    scene.render.filepath = str(TMP_DIR / "weekly-orbit.png")
    bpy.ops.render.render(write_still=True)


# ---------------------------------------------------------------------------
# Scene 9: Discover Compass (640x640 RGBA)
# ---------------------------------------------------------------------------
def build_and_render_discover_compass():
    scene = M.reset_scene()
    mats = M.create_material_library()
    dev = M.configure_cycles(scene, samples=STATIC_SAMPLES, width=640, height=640, transparent=True)
    print(f"[discover_compass] device={dev}")

    M.setup_studio_world(scene, color=M.COLOR_COOL_MIST, strength=0.65)
    M.setup_three_point_softbox(target=(0.0, 0.0, 0.08), distance_scale=1.0, energy_scale=1.1, rim_boost=1.3)

    # CeladonInk porcelain base disc
    create_cyl(
        "CompassPorcelainBody",
        radius=1.04,
        depth=0.16,
        vertices=72,
        location=(0, 0, 0.08),
        mat=mats["CeladonInk"],
        bevel_w=0.028,
        bevel_seg=4,
    )
    # Recessed WarmRicePaper compass dial face
    create_cyl(
        "CompassDialFace",
        radius=0.84,
        depth=0.025,
        vertices=72,
        location=(0, 0, 0.155),
        mat=mats["WarmRicePaper"],
        bevel_w=0.004,
        bevel_seg=2,
    )
    # BrushedBrass graduated outer ring
    create_torus(
        "CompassOuterBezel",
        major_r=0.92,
        minor_r=0.042,
        major_seg=80,
        minor_seg=24,
        location=(0, 0, 0.165),
        mat=mats["BrushedBrass"],
    )
    # 12 radial tick marks on dial
    for i in range(12):
        ang = i * (2.0 * math.pi / 12.0)
        is_cardinal = (i % 3) == 0
        tx = 0.72 * math.sin(ang)
        ty = 0.72 * math.cos(ang)
        create_box(
            f"CompassTick_{i}",
            (0.036 if is_cardinal else 0.018, 0.13 if is_cardinal else 0.075, 0.016),
            location=(tx, ty, 0.172),
            rotation=(0, 0, -ang),
            mat=mats["BrushedBrass"] if is_cardinal else mats["CeladonInk"],
            bevel_w=0.003,
            bevel_seg=2,
        )

    # Two-tone diamond needle pointing ~36° NE
    bpy.ops.object.empty_add(location=(0, 0, 0.21))
    needle_piv = bpy.context.object
    needle_piv.name = "CompassNeedlePivot"
    needle_piv.rotation_euler = (0, 0, math.radians(-38))

    for side, nmat in ((1, mats["BrushedBrass"]), (-1, mats["CeladonInk"])):
        bpy.ops.mesh.primitive_cone_add(
            vertices=4,
            radius1=0.11,
            radius2=0.0,
            depth=0.66,
            location=(0, side * 0.33, 0),
            rotation=(side * -math.pi / 2, math.radians(45), 0),
        )
        half = bpy.context.object
        half.name = f"NeedleHalf_{side}"
        half.scale = (1.0, 1.0, 0.36)
        bpy.ops.object.transform_apply(scale=True)
        half.data.materials.append(nmat)
        half.parent = needle_piv

    # Central brass pivot cap
    create_cyl(
        "CompassPivotCap",
        radius=0.085,
        depth=0.075,
        vertices=32,
        location=(0, 0, 0.22),
        mat=mats["BrushedBrass"],
        bevel_w=0.015,
        bevel_seg=3,
    )

    M.add_camera(scene, location=(1.15, -2.85, 2.05), target=(0.0, 0.0, 0.10), lens=55.0)
    scene.render.filepath = str(TMP_DIR / "discover-compass.png")
    bpy.ops.render.render(write_still=True)


# ---------------------------------------------------------------------------
# Scene 10: Profile Bookmark (512x512 RGBA)
# ---------------------------------------------------------------------------
def build_and_render_profile_bookmark():
    scene = M.reset_scene()
    mats = M.create_material_library()
    dev = M.configure_cycles(scene, samples=STATIC_SAMPLES, width=512, height=512, transparent=True)
    print(f"[profile_bookmark] device={dev}")

    M.setup_studio_world(scene, color=M.COLOR_COOL_MIST, strength=0.62)
    M.setup_three_point_softbox(target=(0.0, 0.0, 0.0), distance_scale=1.0, energy_scale=1.05, rim_boost=1.25)

    # Gracefully curled rice-paper page
    bpy.ops.object.empty_add(location=(0.0, 0.0, 0.0))
    bm_rig = bpy.context.object
    bm_rig.name = "BookmarkRig"
    bm_rig.rotation_euler = (math.radians(66), math.radians(-12), math.radians(14))

    page = create_curved_sheet(
        "BookmarkPage",
        width=1.32,
        height=1.68,
        thickness=0.026,
        curl_amp=0.11,
        location=(0.0, 0.0, 0.0),
        rotation=(0, 0, 0),
        mat=mats["WarmRicePaper"],
    )
    page.parent = bm_rig

    # Subtle CeladonInk margin line inlaid on the left side of the page
    margin = create_box(
        "PageMarginLine",
        (0.018, 1.28, 0.008),
        location=(-0.40, 0.0, 0.032),
        mat=mats["CeladonInk"],
        bevel_w=0.002,
        bevel_seg=2,
    )
    margin.parent = page

    # Slender curved BrushedBrass bookmark following the page surface cleanly in front
    clip = create_curved_sheet(
        "BrassBookmark",
        width=0.22,
        height=1.48,
        thickness=0.020,
        curl_amp=0.04,
        location=(0.24, 0.04, 0.075),
        rotation=(0, 0, math.radians(-4)),
        mat=mats["BrushedBrass"],
    )
    clip.parent = bm_rig

    # Top decorative eyelet ring + CeladonInk jewel stud aligned to bookmark strip
    eyelet = create_torus(
        "BookmarkEyelet",
        major_r=0.062,
        minor_r=0.015,
        location=(0.0, 0.78, 0.035),
        mat=mats["BrushedBrass"],
    )
    eyelet.parent = clip

    stud = create_cyl(
        "BookmarkStud",
        radius=0.042,
        depth=0.024,
        vertices=32,
        location=(0.0, 0.56, 0.032),
        mat=mats["CeladonInk"],
        bevel_w=0.006,
        bevel_seg=2,
    )
    stud.parent = clip

    M.add_camera(scene, location=(0.70, -3.75, 1.25), target=(0.0, 0.0, 0.08), lens=55.0)
    scene.render.filepath = str(TMP_DIR / "profile-bookmark.png")
    bpy.ops.render.render(write_still=True)


# ---------------------------------------------------------------------------
# Scene 11: Auth Emblem (512x512 RGBA)
# ---------------------------------------------------------------------------
def build_and_render_auth_emblem():
    scene = M.reset_scene()
    mats = M.create_material_library()
    dev = M.configure_cycles(scene, samples=STATIC_SAMPLES, width=512, height=512, transparent=True)
    print(f"[auth_emblem] device={dev}")

    M.setup_studio_world(scene, color=M.COLOR_COOL_MIST, strength=0.65)
    M.setup_three_point_softbox(target=(0.0, 0.0, 0.0), distance_scale=1.0, energy_scale=1.1, rim_boost=1.3)

    bpy.ops.object.empty_add(location=(0, 0, 0))
    rig = bpy.context.object
    rig.name = "EmblemRig"
    rig.rotation_euler = (math.radians(68), math.radians(-10), math.radians(18))

    # Deep CeladonInk medallion body
    medallion = create_cyl(
        "EmblemDisc",
        radius=1.02,
        depth=0.16,
        vertices=72,
        location=(0, 0, 0),
        mat=mats["CeladonInk"],
        bevel_w=0.032,
        bevel_seg=4,
    )
    medallion.parent = rig

    # BrushedBrass outer & inner relief rings
    outer_ring = create_torus(
        "EmblemOuterBrass",
        major_r=0.92,
        minor_r=0.038,
        major_seg=80,
        minor_seg=24,
        location=(0, 0, 0.078),
        mat=mats["BrushedBrass"],
    )
    outer_ring.parent = rig

    inner_ring = create_torus(
        "EmblemInnerBrass",
        major_r=0.64,
        minor_r=0.018,
        major_seg=72,
        minor_seg=20,
        location=(0, 0, 0.084),
        mat=mats["BrushedBrass"],
    )
    inner_ring.parent = rig

    # Embossed WarmRicePaper inner crest disc
    crest_pad = create_cyl(
        "EmblemCrestPad",
        radius=0.62,
        depth=0.02,
        vertices=64,
        location=(0, 0, 0.075),
        mat=mats["CeladonStone"],
        bevel_w=0.004,
        bevel_seg=2,
    )
    crest_pad.parent = rig

    # Geometric "见闻" open-book chevron + horizon seal dot in BrushedBrass
    for sx, ang in ((-0.18, -28), (0.18, 28)):
        wing = create_box(
            f"EmblemWing_{sx}",
            (0.42, 0.075, 0.048),
            location=(sx, -0.09, 0.102),
            rotation=(0, 0, math.radians(ang)),
            mat=mats["BrushedBrass"],
            bevel_w=0.01,
            bevel_seg=3,
        )
        wing.parent = rig

    seal_dot = create_cyl(
        "EmblemSealDot",
        radius=0.11,
        depth=0.052,
        vertices=36,
        location=(0.0, 0.19, 0.104),
        mat=mats["BrushedBrass"],
        bevel_w=0.014,
        bevel_seg=3,
    )
    seal_dot.parent = rig

    M.add_camera(scene, location=(0.0, -3.75, 0.28), target=(0.0, 0.0, 0.0), lens=55.0)
    scene.render.filepath = str(TMP_DIR / "auth-emblem.png")
    bpy.ops.render.render(write_still=True)


# ---------------------------------------------------------------------------
# Post-processing: PNG -> WebP, PNG Sequence -> MP4, Mobile Sync
# ---------------------------------------------------------------------------
def convert_png_to_webp(src_png: Path, dst_webp: Path, quality: int = 88, resize_wh=None, max_kb=None):
    """Convert PNG to WebP using cwebp (with optional exact resize and size budget)."""
    q = quality
    while True:
        cmd = [
            "cwebp",
            "-quiet",
            "-q",
            str(q),
            "-alpha_q",
            "95" if q >= 75 else "85",
            "-m",
            "6",
        ]
        if resize_wh is not None:
            cmd.extend(["-resize", str(resize_wh[0]), str(resize_wh[1])])
        cmd.extend([str(src_png), "-o", str(dst_webp)])
        subprocess.run(cmd, check=True)
        size_kb = dst_webp.stat().st_size / 1024.0
        if max_kb is None or size_kb <= max_kb or q <= 35:
            break
        q -= 6


def convert_frames_to_mp4(frames_dir: Path, dst_mp4: Path, max_kb: int = 800):
    """Encode PNG frame sequence to H.264 yuv420p muted MP4 within max_kb."""
    pattern = str(frames_dir / "frame_%04d.png")
    for crf in (22, 24, 26, 28, 30):
        cmd = [
            "ffmpeg",
            "-y",
            "-loglevel",
            "error",
            "-framerate",
            str(FPS),
            "-i",
            pattern,
            "-c:v",
            "libx264",
            "-pix_fmt",
            "yuv420p",
            "-crf",
            str(crf),
            "-preset",
            "slow",
            "-movflags",
            "+faststart",
            "-an",
            str(dst_mp4),
        ]
        subprocess.run(cmd, check=True)
        size_kb = dst_mp4.stat().st_size / 1024.0
        if size_kb <= max_kb:
            print(f"[mp4] {dst_mp4.name}: {size_kb:.1f} KB (crf={crf})")
            return
    print(f"[mp4 WARN] {dst_mp4.name}: {dst_mp4.stat().st_size / 1024.0:.1f} KB exceeds {max_kb} KB")


def run_conversions(selected=None):
    static_map = [
        ("hero_press", TMP_DIR / "hero-press-sculpture.png", OUT_3D / "hero-press-sculpture.webp"),
        ("ajin_hero", TMP_DIR / "ajin-hero.png", OUT_AJIN / "ajin-hero.webp"),
        ("ajin_hero", TMP_DIR / "ajin-hero-mobile.png", OUT_AJIN / "ajin-hero-mobile.webp"),
        ("shelf_stage_backdrop", TMP_DIR / "shelf-stage-backdrop.png", OUT_3D / "shelf-stage-backdrop.webp"),
        ("shelf_plinth_walnut", TMP_DIR / "shelf-plinth-walnut.png", OUT_3D / "shelf-plinth-walnut.webp"),
        ("today_audio_disc", TMP_DIR / "today-audio-disc.png", OUT_3D / "today-audio-disc.webp"),
        ("today_quote_seal", TMP_DIR / "today-quote-seal.png", OUT_3D / "today-quote-seal.webp"),
        ("ask_prism", TMP_DIR / "ask-prism.png", OUT_3D / "ask-prism.webp"),
        ("weekly_orbit", TMP_DIR / "weekly-orbit.png", OUT_3D / "weekly-orbit.webp"),
        ("discover_compass", TMP_DIR / "discover-compass.png", OUT_3D / "discover-compass.webp"),
        ("profile_bookmark", TMP_DIR / "profile-bookmark.png", OUT_3D / "profile-bookmark.webp"),
        ("auth_emblem", TMP_DIR / "auth-emblem.png", OUT_3D / "auth-emblem.webp"),
    ]
    for key, src, dst in static_map:
        if selected and key not in selected:
            continue
        if src.exists():
            convert_png_to_webp(src, dst, quality=88)
            print(f"[webp] {dst.relative_to(ROOT)}: {dst.stat().st_size / 1024.0:.1f} KB")

    if (not selected or "hero_press" in selected) and (TMP_DIR / "hero_press_frames").exists():
        convert_frames_to_mp4(TMP_DIR / "hero_press_frames", OUT_3D / "hero-press-loop.mp4", max_kb=800)

    if (not selected or "ajin_hero" in selected) and (TMP_DIR / "ajin_loop_frames").exists():
        convert_frames_to_mp4(TMP_DIR / "ajin_loop_frames", OUT_AJIN / "ajin-hero-loop.mp4", max_kb=800)

    # Mobile frontend/static/3d/ lightweight sync (each <= 45 KB, total < 350 KB)
    mobile_specs = [
        ("today_quote_seal", TMP_DIR / "today-quote-seal.png", OUT_FRONTEND / "today-quote-seal.webp", (320, 320)),
        ("today_audio_disc", TMP_DIR / "today-audio-disc.png", OUT_FRONTEND / "today-audio-disc.webp", (320, 320)),
        ("discover_compass", TMP_DIR / "discover-compass.png", OUT_FRONTEND / "discover-compass.webp", (360, 360)),
        ("ask_prism", TMP_DIR / "ask-prism.png", OUT_FRONTEND / "ask-prism.webp", (360, 360)),
        ("weekly_orbit", TMP_DIR / "weekly-orbit.png", OUT_FRONTEND / "weekly-orbit.webp", (360, 360)),
        ("profile_bookmark", TMP_DIR / "profile-bookmark.png", OUT_FRONTEND / "profile-bookmark.webp", (320, 320)),
        ("auth_emblem", TMP_DIR / "auth-emblem.png", OUT_FRONTEND / "auth-emblem.webp", (320, 320)),
        ("shelf_plinth_walnut", TMP_DIR / "shelf-plinth-walnut.png", OUT_FRONTEND / "shelf-plinth-walnut.webp", (900, 160)),
    ]
    for key, src, dst, wh in mobile_specs:
        if selected and key not in selected:
            continue
        if src.exists():
            convert_png_to_webp(src, dst, quality=80, resize_wh=wh, max_kb=45)
            print(f"[mobile] {dst.relative_to(ROOT)}: {dst.stat().st_size / 1024.0:.1f} KB")


def cleanup_tmp():
    trash_bin = Path.home() / "agent-skills" / "bin" / "trash"
    if TMP_DIR.exists():
        if trash_bin.exists():
            subprocess.run([str(trash_bin), str(TMP_DIR)], check=False)
        else:
            shutil.rmtree(TMP_DIR, ignore_errors=True)
        # Clean empty 草稿 dir if we created it and it's empty now
        draft_dir = TMP_DIR.parent
        if draft_dir.exists() and not any(draft_dir.iterdir()):
            draft_dir.rmdir()


def main():
    argv = sys.argv[sys.argv.index("--") + 1:] if "--" in sys.argv else []
    selected = None
    skip_anim = "--skip-anim" in argv
    skip_convert = "--skip-convert" in argv
    keep_tmp = "--keep-tmp" in argv

    for i, a in enumerate(argv):
        if a == "--only" and i + 1 < len(argv):
            selected = set(argv[i + 1].split(","))

    t0 = time.time()
    ensure_dirs()

    tasks = [
        ("hero_press", lambda: build_and_render_hero_press(render_anim=not skip_anim)),
        ("ajin_hero", lambda: build_and_render_ajin(render_anim=not skip_anim)),
        ("shelf_stage_backdrop", build_and_render_shelf_backdrop),
        ("shelf_plinth_walnut", build_and_render_shelf_plinth),
        ("today_audio_disc", build_and_render_audio_disc),
        ("today_quote_seal", build_and_render_quote_seal),
        ("ask_prism", build_and_render_ask_prism),
        ("weekly_orbit", build_and_render_weekly_orbit),
        ("discover_compass", build_and_render_discover_compass),
        ("profile_bookmark", build_and_render_profile_bookmark),
        ("auth_emblem", build_and_render_auth_emblem),
    ]

    for name, fn in tasks:
        if selected and name not in selected:
            continue
        ts = time.time()
        fn()
        print(f"[done] {name} in {time.time() - ts:.1f}s")

    if not skip_convert:
        run_conversions(selected=selected)

    if not keep_tmp and not skip_convert:
        cleanup_tmp()

    print(f"ALL DONE in {time.time() - t0:.1f}s")


if __name__ == "__main__":
    main()
