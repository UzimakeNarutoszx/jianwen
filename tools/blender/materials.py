"""Unified PBR materials, studio lighting, and Cycles render helpers for Jianwen 3D assets.

Aesthetic: "青墨刊印" (Celadon & Ink Press).
Compatible with Blender 5.2.2 LTS (Cycles + Metal GPU with CPU fallback).
"""

import math
from typing import Iterable, Tuple

import bpy
from mathutils import Vector


def srgb_to_linear(c: float) -> float:
    """Convert a single sRGB channel [0, 1] to linear RGB."""
    if c <= 0.04045:
        return c / 12.92
    return ((c + 0.055) / 1.055) ** 2.4


def hex_to_linear(hex_str: str) -> Tuple[float, float, float]:
    """Convert a #RRGGBB hex string to linear (R, G, B)."""
    s = hex_str.lstrip("#")
    if len(s) != 6:
        raise ValueError(f"Invalid hex color: {hex_str}")
    r = srgb_to_linear(int(s[0:2], 16) / 255.0)
    g = srgb_to_linear(int(s[2:4], 16) / 255.0)
    b = srgb_to_linear(int(s[4:6], 16) / 255.0)
    return (r, g, b)


# Palette constants (linear RGB)
COLOR_WARM_RICE_PAPER = hex_to_linear("#F2F3EE")
COLOR_CELADON_INK = hex_to_linear("#16465B")
COLOR_TEAL_GLASS = hex_to_linear("#1F5F7A")
COLOR_BRUSHED_BRASS = hex_to_linear("#B88A3E")
COLOR_DARK_WALNUT = hex_to_linear("#3A281E")
COLOR_DARK_WALNUT_GRAIN = hex_to_linear("#23160F")
COLOR_WARM_AMBER = hex_to_linear("#FF7E1A")
COLOR_DEEP_INK_SHELL = hex_to_linear("#132F3E")
COLOR_DEEP_INK_VINYL = hex_to_linear("#0D212B")
COLOR_CELADON_STONE = hex_to_linear("#2B5E73")
COLOR_COOL_MIST = hex_to_linear("#D6E8EC")


def _new_material(name: str):
    if name in bpy.data.materials:
        return bpy.data.materials[name]
    mat = bpy.data.materials.new(name=name)
    mat.use_nodes = True
    return mat


def _get_bsdf(mat):
    nt = mat.node_tree
    bsdf = nt.nodes.get("Principled BSDF")
    if bsdf is None:
        nt.nodes.clear()
        bsdf = nt.nodes.new("ShaderNodeBsdfPrincipled")
        out = nt.nodes.new("ShaderNodeOutputMaterial")
        nt.links.new(bsdf.outputs["BSDF"], out.inputs["Surface"])
    return nt, bsdf


def _set_input(node, name: str, value) -> None:
    if name in node.inputs:
        node.inputs[name].default_value = value


def mat_warm_rice_paper(name: str = "WarmRicePaper"):
    """Matte Xuan/rice paper (#F2F3EE, roughness 0.72) with fine fiber texture."""
    mat = _new_material(name)
    nt, bsdf = _get_bsdf(mat)
    _set_input(bsdf, "Base Color", (*COLOR_WARM_RICE_PAPER, 1.0))
    _set_input(bsdf, "Metallic", 0.0)
    _set_input(bsdf, "Roughness", 0.72)
    _set_input(bsdf, "Specular IOR Level", 0.35)

    tex_coord = nt.nodes.new("ShaderNodeTexCoord")
    noise = nt.nodes.new("ShaderNodeTexNoise")
    noise.inputs["Scale"].default_value = 95.0
    noise.inputs["Detail"].default_value = 6.0
    noise.inputs["Roughness"].default_value = 0.65

    ramp = nt.nodes.new("ShaderNodeValToRGB")
    ramp.color_ramp.elements[0].position = 0.25
    ramp.color_ramp.elements[0].color = (0.68, 0.68, 0.68, 1.0)
    ramp.color_ramp.elements[1].position = 0.75
    ramp.color_ramp.elements[1].color = (0.76, 0.76, 0.76, 1.0)

    bump = nt.nodes.new("ShaderNodeBump")
    bump.inputs["Strength"].default_value = 0.04
    bump.inputs["Distance"].default_value = 0.002

    nt.links.new(tex_coord.outputs["Object"], noise.inputs["Vector"])
    nt.links.new(noise.outputs["Fac"], ramp.inputs["Fac"])
    nt.links.new(ramp.outputs["Color"], bsdf.inputs["Roughness"])
    nt.links.new(noise.outputs["Fac"], bump.inputs["Height"])
    nt.links.new(bump.outputs["Normal"], bsdf.inputs["Normal"])
    return mat


def mat_celadon_ink(name: str = "CeladonInk"):
    """Celadon ink glaze (#16465B, roughness 0.22, subtle clearcoat)."""
    mat = _new_material(name)
    _, bsdf = _get_bsdf(mat)
    _set_input(bsdf, "Base Color", (*COLOR_CELADON_INK, 1.0))
    _set_input(bsdf, "Metallic", 0.04)
    _set_input(bsdf, "Roughness", 0.22)
    _set_input(bsdf, "IOR", 1.52)
    _set_input(bsdf, "Coat Weight", 0.38)
    _set_input(bsdf, "Coat Roughness", 0.07)
    return mat


def mat_teal_glass(name: str = "TealGlass"):
    """Frosted celadon glass (#1F5F7A, transmission 0.85, roughness 0.14, IOR 1.48)."""
    mat = _new_material(name)
    _, bsdf = _get_bsdf(mat)
    _set_input(bsdf, "Base Color", (*COLOR_TEAL_GLASS, 1.0))
    _set_input(bsdf, "Metallic", 0.0)
    _set_input(bsdf, "Roughness", 0.14)
    _set_input(bsdf, "IOR", 1.48)
    _set_input(bsdf, "Transmission Weight", 0.85)
    _set_input(bsdf, "Coat Weight", 0.18)
    _set_input(bsdf, "Coat Roughness", 0.04)
    return mat


def mat_brushed_brass(name: str = "BrushedBrass"):
    """Brushed antique brass (#B88A3E, metallic 0.88, roughness 0.28)."""
    mat = _new_material(name)
    nt, bsdf = _get_bsdf(mat)
    _set_input(bsdf, "Base Color", (*COLOR_BRUSHED_BRASS, 1.0))
    _set_input(bsdf, "Metallic", 0.88)
    _set_input(bsdf, "Roughness", 0.28)
    _set_input(bsdf, "Anisotropic", 0.35)

    tex_coord = nt.nodes.new("ShaderNodeTexCoord")
    mapping = nt.nodes.new("ShaderNodeMapping")
    mapping.inputs["Scale"].default_value = (12.0, 120.0, 12.0)

    noise = nt.nodes.new("ShaderNodeTexNoise")
    noise.inputs["Scale"].default_value = 18.0
    noise.inputs["Detail"].default_value = 4.0

    ramp = nt.nodes.new("ShaderNodeValToRGB")
    ramp.color_ramp.elements[0].position = 0.2
    ramp.color_ramp.elements[0].color = (0.24, 0.24, 0.24, 1.0)
    ramp.color_ramp.elements[1].position = 0.8
    ramp.color_ramp.elements[1].color = (0.33, 0.33, 0.33, 1.0)

    nt.links.new(tex_coord.outputs["Object"], mapping.inputs["Vector"])
    nt.links.new(mapping.outputs["Vector"], noise.inputs["Vector"])
    nt.links.new(noise.outputs["Fac"], ramp.inputs["Fac"])
    nt.links.new(ramp.outputs["Color"], bsdf.inputs["Roughness"])
    return mat


def mat_dark_walnut(name: str = "DarkWalnut"):
    """Dark walnut wood (#3A281E, roughness 0.42) with procedural grain noise."""
    mat = _new_material(name)
    nt, bsdf = _get_bsdf(mat)
    _set_input(bsdf, "Metallic", 0.0)
    _set_input(bsdf, "Specular IOR Level", 0.45)

    tex_coord = nt.nodes.new("ShaderNodeTexCoord")
    mapping = nt.nodes.new("ShaderNodeMapping")
    mapping.inputs["Scale"].default_value = (1.6, 14.0, 4.0)

    wave = nt.nodes.new("ShaderNodeTexWave")
    wave.wave_type = "BANDS"
    wave.bands_direction = "Y"
    wave.wave_profile = "SIN"
    wave.inputs["Scale"].default_value = 3.2
    wave.inputs["Distortion"].default_value = 4.8
    wave.inputs["Detail"].default_value = 5.0
    wave.inputs["Detail Scale"].default_value = 1.8

    color_ramp = nt.nodes.new("ShaderNodeValToRGB")
    color_ramp.color_ramp.elements[0].position = 0.18
    color_ramp.color_ramp.elements[0].color = (*COLOR_DARK_WALNUT_GRAIN, 1.0)
    color_ramp.color_ramp.elements[1].position = 0.82
    color_ramp.color_ramp.elements[1].color = (*COLOR_DARK_WALNUT, 1.0)

    rough_ramp = nt.nodes.new("ShaderNodeValToRGB")
    rough_ramp.color_ramp.elements[0].position = 0.2
    rough_ramp.color_ramp.elements[0].color = (0.37, 0.37, 0.37, 1.0)
    rough_ramp.color_ramp.elements[1].position = 0.8
    rough_ramp.color_ramp.elements[1].color = (0.47, 0.47, 0.47, 1.0)

    bump = nt.nodes.new("ShaderNodeBump")
    bump.inputs["Strength"].default_value = 0.08
    bump.inputs["Distance"].default_value = 0.003

    nt.links.new(tex_coord.outputs["Object"], mapping.inputs["Vector"])
    nt.links.new(mapping.outputs["Vector"], wave.inputs["Vector"])
    nt.links.new(wave.outputs["Fac"], color_ramp.inputs["Fac"])
    nt.links.new(wave.outputs["Fac"], rough_ramp.inputs["Fac"])
    nt.links.new(wave.outputs["Fac"], bump.inputs["Height"])
    nt.links.new(color_ramp.outputs["Color"], bsdf.inputs["Base Color"])
    nt.links.new(rough_ramp.outputs["Color"], bsdf.inputs["Roughness"])
    nt.links.new(bump.outputs["Normal"], bsdf.inputs["Normal"])
    return mat


def mat_warm_amber_emit(name: str = "WarmAmberEmit", strength: float = 1.45):
    """Warm amber breathing status light emission material (tuned for AgX color retention)."""
    mat = _new_material(name)
    _, bsdf = _get_bsdf(mat)
    _set_input(bsdf, "Base Color", (*COLOR_WARM_AMBER, 1.0))
    _set_input(bsdf, "Roughness", 0.25)
    _set_input(bsdf, "Emission Color", (*COLOR_WARM_AMBER, 1.0))
    _set_input(bsdf, "Emission Strength", strength)
    return mat


def mat_deep_ink_shell(name: str = "DeepInkShell"):
    """Matte-satin deep celadon-navy hardware chassis for Ajin."""
    mat = _new_material(name)
    _, bsdf = _get_bsdf(mat)
    _set_input(bsdf, "Base Color", (*COLOR_DEEP_INK_SHELL, 1.0))
    _set_input(bsdf, "Metallic", 0.22)
    _set_input(bsdf, "Roughness", 0.34)
    _set_input(bsdf, "Coat Weight", 0.16)
    _set_input(bsdf, "Coat Roughness", 0.18)
    return mat


def mat_dark_glass_panel(name: str = "DarkGlassPanel"):
    """Obsidian-teal front glass visor for Ajin hardware."""
    mat = _new_material(name)
    _, bsdf = _get_bsdf(mat)
    _set_input(bsdf, "Base Color", (*hex_to_linear("#09161E"), 1.0))
    _set_input(bsdf, "Metallic", 0.05)
    _set_input(bsdf, "Roughness", 0.08)
    _set_input(bsdf, "Coat Weight", 0.55)
    _set_input(bsdf, "Coat Roughness", 0.04)
    return mat


def mat_deep_ink_vinyl(name: str = "DeepInkVinyl"):
    """Deep celadon-ink vinyl disc with fine concentric record grooves."""
    mat = _new_material(name)
    nt, bsdf = _get_bsdf(mat)
    _set_input(bsdf, "Base Color", (*COLOR_DEEP_INK_VINYL, 1.0))
    _set_input(bsdf, "Metallic", 0.08)
    _set_input(bsdf, "Roughness", 0.24)
    _set_input(bsdf, "Anisotropic", 0.55)
    _set_input(bsdf, "Coat Weight", 0.3)
    _set_input(bsdf, "Coat Roughness", 0.12)

    tex_coord = nt.nodes.new("ShaderNodeTexCoord")
    wave = nt.nodes.new("ShaderNodeTexWave")
    wave.wave_type = "RINGS"
    wave.rings_direction = "Z"
    wave.inputs["Scale"].default_value = 42.0
    wave.inputs["Distortion"].default_value = 0.0
    wave.inputs["Detail"].default_value = 1.0

    bump = nt.nodes.new("ShaderNodeBump")
    bump.inputs["Strength"].default_value = 0.12
    bump.inputs["Distance"].default_value = 0.002

    nt.links.new(tex_coord.outputs["Object"], wave.inputs["Vector"])
    nt.links.new(wave.outputs["Fac"], bump.inputs["Height"])
    nt.links.new(bump.outputs["Normal"], bsdf.inputs["Normal"])
    return mat


def mat_celadon_stone(name: str = "CeladonStone"):
    """Warm carved celadon stone for chop seals and inlays."""
    mat = _new_material(name)
    nt, bsdf = _get_bsdf(mat)
    _set_input(bsdf, "Metallic", 0.0)
    _set_input(bsdf, "Roughness", 0.30)
    _set_input(bsdf, "Subsurface Weight", 0.12)
    _set_input(bsdf, "Subsurface Scale", 0.03)
    _set_input(bsdf, "Coat Weight", 0.22)
    _set_input(bsdf, "Coat Roughness", 0.12)

    tex_coord = nt.nodes.new("ShaderNodeTexCoord")
    noise = nt.nodes.new("ShaderNodeTexNoise")
    noise.inputs["Scale"].default_value = 7.5
    noise.inputs["Detail"].default_value = 5.0

    ramp = nt.nodes.new("ShaderNodeValToRGB")
    ramp.color_ramp.elements[0].position = 0.25
    ramp.color_ramp.elements[0].color = (*hex_to_linear("#1E4E62"), 1.0)
    ramp.color_ramp.elements[1].position = 0.78
    ramp.color_ramp.elements[1].color = (*hex_to_linear("#356E82"), 1.0)

    nt.links.new(tex_coord.outputs["Object"], noise.inputs["Vector"])
    nt.links.new(noise.outputs["Fac"], ramp.inputs["Fac"])
    nt.links.new(ramp.outputs["Color"], bsdf.inputs["Base Color"])
    return mat


def create_material_library() -> dict:
    """Create and return the full Celadon & Ink Press PBR material library."""
    return {
        "WarmRicePaper": mat_warm_rice_paper(),
        "CeladonInk": mat_celadon_ink(),
        "TealGlass": mat_teal_glass(),
        "BrushedBrass": mat_brushed_brass(),
        "DarkWalnut": mat_dark_walnut(),
        "WarmAmberEmit": mat_warm_amber_emit(),
        "DeepInkShell": mat_deep_ink_shell(),
        "DarkGlassPanel": mat_dark_glass_panel(),
        "DeepInkVinyl": mat_deep_ink_vinyl(),
        "CeladonStone": mat_celadon_stone(),
    }


def reset_scene():
    """Reset Blender to a clean empty scene."""
    bpy.ops.wm.read_factory_settings(use_empty=True)
    return bpy.context.scene


def configure_cycles(
    scene,
    samples: int = 40,
    width: int = 1024,
    height: int = 1024,
    transparent: bool = True,
    fps: int = 24,
) -> str:
    """Configure Cycles with Metal GPU (CPU fallback), denoising, and AgX."""
    scene.render.engine = "CYCLES"

    device_used = "CPU"
    try:
        prefs = bpy.context.preferences.addons["cycles"].preferences
        prefs.compute_device_type = "METAL"
        prefs.get_devices()
        has_metal = False
        for dev in prefs.devices:
            if dev.type == "METAL":
                dev.use = True
                has_metal = True
            else:
                dev.use = False
        if has_metal:
            scene.cycles.device = "GPU"
            device_used = "METAL_GPU"
        else:
            scene.cycles.device = "CPU"
    except Exception:
        scene.cycles.device = "CPU"

    scene.cycles.samples = samples
    scene.cycles.use_adaptive_sampling = True
    scene.cycles.adaptive_threshold = 0.02
    scene.cycles.use_denoising = True
    scene.cycles.max_bounces = 8
    scene.cycles.diffuse_bounces = 3
    scene.cycles.glossy_bounces = 4
    scene.cycles.transmission_bounces = 8
    scene.cycles.transparent_max_bounces = 8

    scene.render.resolution_x = width
    scene.render.resolution_y = height
    scene.render.resolution_percentage = 100
    scene.render.fps = fps
    scene.render.film_transparent = transparent
    scene.render.image_settings.file_format = "PNG"
    scene.render.image_settings.color_mode = "RGBA" if transparent else "RGB"
    scene.render.image_settings.color_depth = "8"

    try:
        scene.view_settings.view_transform = "AgX"
    except Exception:
        pass
    try:
        scene.view_settings.look = "AgX - Medium High Contrast"
    except Exception:
        try:
            scene.view_settings.look = "None"
        except Exception:
            pass
    scene.view_settings.exposure = 0.15

    return device_used


def setup_studio_world(scene, color: Iterable[float] = COLOR_COOL_MIST, strength: float = 0.55):
    """Configure soft studio world environment for clean reflections on glass & brass."""
    world = bpy.data.worlds.new("CeladonStudioWorld")
    scene.world = world
    world.use_nodes = True
    nt = world.node_tree
    bg = nt.nodes.get("Background")
    if bg:
        bg.inputs["Color"].default_value = (*color, 1.0)
        bg.inputs["Strength"].default_value = strength
    return world


def _add_area_light(name: str, loc, target, energy: float, size: float, color, shape: str = "RECTANGLE"):
    bpy.ops.object.light_add(type="AREA", location=loc)
    light = bpy.context.object
    light.name = name
    light.data.energy = energy
    light.data.shape = shape
    light.data.size = size
    light.data.color = color
    direction = Vector(target) - light.location
    light.rotation_euler = direction.to_track_quat("-Z", "Y").to_euler()
    return light


def setup_three_point_softbox(
    target=(0.0, 0.0, 0.0),
    distance_scale: float = 1.0,
    energy_scale: float = 1.0,
    rim_boost: float = 1.0,
):
    """Unified three-point softbox lighting: warm disk key, cool celadon fill, brass rim."""
    s = distance_scale
    e = energy_scale
    t = Vector(target)

    key = _add_area_light(
        "StudioKey",
        t + Vector((-2.4 * s, -2.8 * s, 2.8 * s)),
        t,
        energy=260.0 * e,
        size=2.6 * s,
        color=(1.0, 0.96, 0.91),
        shape="DISK",
    )
    fill = _add_area_light(
        "StudioFill",
        t + Vector((2.9 * s, -2.1 * s, 1.1 * s)),
        t,
        energy=105.0 * e,
        size=3.4 * s,
        color=(0.74, 0.90, 0.95),
        shape="RECTANGLE",
    )
    rim = _add_area_light(
        "StudioRim",
        t + Vector((1.5 * s, 2.7 * s, 2.3 * s)),
        t,
        energy=230.0 * e * rim_boost,
        size=1.8 * s,
        color=(1.0, 0.85, 0.58),
        shape="RECTANGLE",
    )
    return key, fill, rim


def add_camera(
    scene,
    location,
    target,
    lens: float = 55.0,
    ortho_scale: float = None,
    fstop: float = None,
):
    """Create a camera aimed smoothly at target."""
    bpy.ops.object.camera_add(location=location)
    cam = bpy.context.object
    cam.name = "StudioCamera"
    if ortho_scale is not None:
        cam.data.type = "ORTHO"
        cam.data.ortho_scale = ortho_scale
    else:
        cam.data.type = "PERSP"
        cam.data.lens = lens
    cam.data.clip_start = 0.05
    cam.data.clip_end = 100.0

    bpy.ops.object.empty_add(location=target)
    aim = bpy.context.object
    aim.name = "CameraTarget"

    track = cam.constraints.new("TRACK_TO")
    track.target = aim
    track.track_axis = "TRACK_NEGATIVE_Z"
    track.up_axis = "UP_Y"

    if fstop is not None and ortho_scale is None:
        cam.data.dof.use_dof = True
        cam.data.dof.focus_object = aim
        cam.data.dof.aperture_fstop = fstop

    scene.camera = cam
    return cam, aim


def add_bevel(obj, width: float = 0.02, segments: int = 4, angle_limit_deg: float = 30.0):
    """Add crisp chamfered/rounded edges and weighted normals."""
    mod = obj.modifiers.new("Bevel", "BEVEL")
    mod.width = width
    mod.segments = segments
    mod.limit_method = "ANGLE"
    mod.angle_limit = math.radians(angle_limit_deg)
    mod.harden_normals = False
    return mod


def shade_smooth(obj):
    """Apply smooth shading to mesh polygons (Blender 5.2 compatible)."""
    if obj.type != "MESH" or not obj.data:
        return
    for poly in obj.data.polygons:
        poly.use_smooth = True
    if not obj.modifiers.get("WeightedNormal"):
        wn = obj.modifiers.new("WeightedNormal", "WEIGHTED_NORMAL")
        wn.keep_sharp = True
