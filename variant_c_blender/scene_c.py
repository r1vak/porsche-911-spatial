import math
import os
import sys
import time
import bmesh
import bpy
from mathutils import Vector

THIS_DIR = os.path.dirname(os.path.abspath(__file__))
ASSETS_DIR = os.path.abspath(os.path.join(THIS_DIR, "..", "assets"))

TOTAL_FRAMES = 300
FPS = 30
DEFAULT_WIDTH = 1080
DEFAULT_HEIGHT = 1350

SLAB_WIDTH = 2.40
SLAB_HEIGHT = 3.00
SLAB_BOTTOM_Z = 0.28
SLAB_CENTER_Z = SLAB_BOTTOM_Z + SLAB_HEIGHT * 0.5  # 1.78m

_HANDLES = {}


def clamp(v, lo=0.0, hi=1.0):
    return max(lo, min(hi, v))


def phase(t, start, end):
    if end <= start:
        return 1.0 if t >= end else 0.0
    return clamp((t - start) / (end - start), 0.0, 1.0)


def smootherstep(x):
    x = clamp(x)
    return x * x * x * (x * (x * 6.0 - 15.0) + 10.0)


def clear_scene():
    bpy.ops.wm.read_factory_settings(use_empty=True)


def get_or_make_collection(name):
    if name in bpy.data.collections:
        return bpy.data.collections[name]
    col = bpy.data.collections.new(name)
    bpy.context.scene.collection.children.link(col)
    return col


def make_vertical_uv_quad(name, width, height, y_offset=0.0, col=None):
    """Create a planar XZ quad facing +Y (toward camera at +Y) with exact upright non-mirrored UVs."""
    mesh = bpy.data.meshes.new(name + "_mesh")
    bm = bmesh.new()
    uv_layer = bm.loops.layers.uv.new("UVMap")

    hw = width * 0.5
    hh = height * 0.5
    # Camera stands at +Y looking toward -Y -> Camera-Left is +X, Camera-Right is -X.
    # Winding: BL(+hw,-hh) -> BR(-hw,-hh) -> TR(-hw,+hh) -> TL(+hw,+hh) yields exact +Y normal.
    coords = [
        (hw, y_offset, -hh),
        (-hw, y_offset, -hh),
        (-hw, y_offset, hh),
        (hw, y_offset, hh),
    ]
    uvs = [
        (0.0, 0.0),
        (1.0, 0.0),
        (1.0, 1.0),
        (0.0, 1.0),
    ]
    verts = [bm.verts.new(c) for c in coords]
    face = bm.faces.new(verts)
    for loop, uv in zip(face.loops, uvs):
        loop[uv_layer].uv = uv

    bm.normal_update()
    bm.to_mesh(mesh)
    bm.free()

    obj = bpy.data.objects.new(name, mesh)
    (col or bpy.context.collection).objects.link(obj)
    return obj


def make_hollow_beveled_frame(
    name,
    inner_w,
    inner_h,
    border_w,
    depth,
    bevel_w=0.0055,
    bevel_seg=4,
    col=None,
):
    """Build a single watertight mitered hollow rectangular picture-frame mesh with clean CNC bevels."""
    mesh = bpy.data.meshes.new(name + "_mesh")
    bm = bmesh.new()

    iw = inner_w * 0.5
    ih = inner_h * 0.5
    ow = iw + border_w
    oh = ih + border_w
    hd = depth * 0.5

    outer_pts = [(ow, -oh), (-ow, -oh), (-ow, oh), (ow, oh)]
    inner_pts = [(iw, -ih), (-iw, -ih), (-iw, ih), (iw, ih)]

    of = [bm.verts.new((x, hd, z)) for x, z in outer_pts]
    ob = [bm.verts.new((x, -hd, z)) for x, z in outer_pts]
    inf = [bm.verts.new((x, hd, z)) for x, z in inner_pts]
    inb = [bm.verts.new((x, -hd, z)) for x, z in inner_pts]

    for i in range(4):
        j = (i + 1) % 4
        bm.faces.new([of[i], of[j], inf[j], inf[i]])     # Front (+Y)
        bm.faces.new([ob[j], ob[i], inb[i], inb[j]])     # Back (-Y)
        bm.faces.new([ob[i], ob[j], of[j], of[i]])       # Outer rim
        bm.faces.new([inf[i], inf[j], inb[j], inb[i]])   # Inner aperture wall

    bm.normal_update()
    bm.to_mesh(mesh)
    bm.free()

    obj = bpy.data.objects.new(name, mesh)
    (col or bpy.context.collection).objects.link(obj)

    for poly in obj.data.polygons:
        poly.use_smooth = True

    if bevel_w > 0.0:
        bev = obj.modifiers.new(name="Bevel", type="BEVEL")
        bev.width = bevel_w
        bev.segments = bevel_seg
        bev.limit_method = "ANGLE"
        bev.angle_limit = math.radians(30.0)
        bev.harden_normals = False

    wn = obj.modifiers.new(name="WeightedNormal", type="WEIGHTED_NORMAL")
    wn.weight = 50
    wn.keep_sharp = False
    return obj


def make_beveled_box(name, size_x, size_y, size_z, bevel_w=0.008, bevel_seg=3, location=(0, 0, 0), col=None):
    mesh = bpy.data.meshes.new(name + "_mesh")
    bm = bmesh.new()
    bmesh.ops.create_cube(bm, size=1.0)
    for v in bm.verts:
        v.co.x *= size_x
        v.co.y *= size_y
        v.co.z *= size_z
    bm.normal_update()
    bm.to_mesh(mesh)
    bm.free()

    obj = bpy.data.objects.new(name, mesh)
    (col or bpy.context.collection).objects.link(obj)
    obj.location = location

    for poly in obj.data.polygons:
        poly.use_smooth = True

    if bevel_w > 0.0:
        bev = obj.modifiers.new(name="Bevel", type="BEVEL")
        bev.width = bevel_w
        bev.segments = bevel_seg
        bev.limit_method = "ANGLE"
        bev.angle_limit = math.radians(30.0)
        bev.harden_normals = False

    wn = obj.modifiers.new(name="WeightedNormal", type="WEIGHTED_NORMAL")
    wn.weight = 50
    wn.keep_sharp = False
    return obj


def load_image_plate(filename):
    path = os.path.join(ASSETS_DIR, filename)
    if not os.path.exists(path):
        raise FileNotFoundError(f"Missing plate asset: {path}")
    img = bpy.data.images.load(path, check_existing=True)
    img.colorspace_settings.name = "sRGB"
    img.alpha_mode = "STRAIGHT"
    return img


def make_brushed_metal_mat(name, base_color, metallic=0.90, rough_min=0.20, rough_max=0.30, aniso=0.45):
    mat = bpy.data.materials.new(name)
    nodes = mat.node_tree.nodes
    links = mat.node_tree.links
    bsdf = nodes["Principled BSDF"]
    bsdf.inputs["Base Color"].default_value = (*base_color, 1.0)
    bsdf.inputs["Metallic"].default_value = metallic
    bsdf.inputs["Anisotropic"].default_value = aniso
    bsdf.inputs["Coat Weight"].default_value = 0.16
    bsdf.inputs["Coat Roughness"].default_value = 0.12

    coord = nodes.new("ShaderNodeTexCoord")
    mapping = nodes.new("ShaderNodeMapping")
    mapping.inputs["Scale"].default_value = (4.0, 4.0, 90.0)

    noise = nodes.new("ShaderNodeTexNoise")
    noise.inputs["Scale"].default_value = 16.0
    noise.inputs["Detail"].default_value = 7.0
    noise.inputs["Roughness"].default_value = 0.55

    rmap = nodes.new("ShaderNodeMapRange")
    rmap.inputs["From Min"].default_value = 0.25
    rmap.inputs["From Max"].default_value = 0.75
    rmap.inputs["To Min"].default_value = rough_min
    rmap.inputs["To Max"].default_value = rough_max

    bump = nodes.new("ShaderNodeBump")
    bump.inputs["Strength"].default_value = 0.026
    bump.inputs["Distance"].default_value = 0.003

    links.new(coord.outputs["Object"], mapping.inputs["Vector"])
    links.new(mapping.outputs["Vector"], noise.inputs["Vector"])
    links.new(noise.outputs["Fac"], rmap.inputs["Value"])
    links.new(rmap.outputs["Result"], bsdf.inputs["Roughness"])
    links.new(noise.outputs["Fac"], bump.inputs["Height"])
    links.new(bump.outputs["Normal"], bsdf.inputs["Normal"])
    return mat


def make_bg_panel_mat(img):
    """Slab 1 front photographic plate: rich satin gallery print preserving delicate Alpine mist detail."""
    mat = bpy.data.materials.new("Slab01_BG_Overpass_Mat")
    nodes = mat.node_tree.nodes
    links = mat.node_tree.links
    bsdf = nodes["Principled BSDF"]

    tex = nodes.new("ShaderNodeTexImage")
    tex.image = img
    tex.extension = "CLIP"

    # Slight contrast calibration keeps the overcast pine mist nuanced instead of clipping white under AgX.
    gamma = nodes.new("ShaderNodeGamma")
    gamma.inputs["Gamma"].default_value = 1.08

    bsdf.inputs["Metallic"].default_value = 0.0
    bsdf.inputs["Roughness"].default_value = 0.26
    bsdf.inputs["Specular IOR Level"].default_value = 0.42
    bsdf.inputs["Coat Weight"].default_value = 0.25
    bsdf.inputs["Coat Roughness"].default_value = 0.14
    bsdf.inputs["Emission Strength"].default_value = 0.56

    links.new(tex.outputs["Color"], gamma.inputs["Color"])
    links.new(gamma.outputs["Color"], bsdf.inputs["Base Color"])
    links.new(gamma.outputs["Color"], bsdf.inputs["Emission Color"])
    return mat


def make_type_911_ink_mat(img):
    """Slab 2 alpha-cutout '911' graphic with smooth Charcoal (#161719) -> Porsche Signal Red (#C8281E) shift."""
    mat = bpy.data.materials.new("Slab02_Type911_Ink_Mat")
    mat.surface_render_method = "DITHERED"
    mat.use_transparent_shadow = True

    nodes = mat.node_tree.nodes
    links = mat.node_tree.links
    nodes.clear()

    out = nodes.new("ShaderNodeOutputMaterial")
    tex = nodes.new("ShaderNodeTexImage")
    tex.image = img
    tex.extension = "CLIP"

    alpha_clean = nodes.new("ShaderNodeMapRange")
    alpha_clean.clamp = True
    alpha_clean.inputs["From Min"].default_value = 0.04
    alpha_clean.inputs["From Max"].default_value = 0.96
    alpha_clean.inputs["To Min"].default_value = 0.0
    alpha_clean.inputs["To Max"].default_value = 1.0

    # Animated red_mix driver value (0.0 = matte charcoal #161719, 1.0 = Porsche Signal Red #C8281E)
    red_val = nodes.new("ShaderNodeValue")
    red_val.name = "RedMix_Value"
    red_val.outputs[0].default_value = 0.0

    # Deep saturated Porsche Signal Red (#C8281E) tuned for AgX Medium High Contrast (zero orange/salmon drift!)
    col_mix = nodes.new("ShaderNodeMix")
    col_mix.data_type = "RGBA"
    col_mix.inputs[6].default_value = (0.0080, 0.0086, 0.0100, 1.0)  # Matte charcoal #161719
    col_mix.inputs[7].default_value = (0.360, 0.008, 0.005, 1.0)     # Deep lacquered Porsche Signal Red

    # Calibrated emission strength (~0.52) keeps AgX red rich & deep crimson like Porsche museum lacquer,
    # while still casting a genuine raytraced crimson '911' reflection onto the wet slate floor!
    emit_mul = nodes.new("ShaderNodeMath")
    emit_mul.operation = "MULTIPLY"
    emit_mul.inputs[1].default_value = 0.52

    rough_map = nodes.new("ShaderNodeMapRange")
    rough_map.clamp = True
    rough_map.inputs["From Min"].default_value = 0.0
    rough_map.inputs["From Max"].default_value = 1.0
    rough_map.inputs["To Min"].default_value = 0.44
    rough_map.inputs["To Max"].default_value = 0.14

    bsdf = nodes.new("ShaderNodeBsdfPrincipled")
    bsdf.inputs["Metallic"].default_value = 0.0
    bsdf.inputs["Specular IOR Level"].default_value = 0.55
    bsdf.inputs["Coat Weight"].default_value = 0.55
    bsdf.inputs["Coat Roughness"].default_value = 0.08
    bsdf.inputs["Emission Color"].default_value = (0.62, 0.009, 0.005, 1.0)

    transp = nodes.new("ShaderNodeBsdfTransparent")
    mix_sh = nodes.new("ShaderNodeMixShader")

    links.new(tex.outputs["Alpha"], alpha_clean.inputs["Value"])
    links.new(red_val.outputs[0], col_mix.inputs[0])
    links.new(red_val.outputs[0], emit_mul.inputs[0])
    links.new(red_val.outputs[0], rough_map.inputs["Value"])

    links.new(col_mix.outputs[2], bsdf.inputs["Base Color"])
    links.new(emit_mul.outputs[0], bsdf.inputs["Emission Strength"])
    links.new(rough_map.outputs["Result"], bsdf.inputs["Roughness"])

    links.new(alpha_clean.outputs["Result"], mix_sh.inputs["Fac"])
    links.new(transp.outputs["BSDF"], mix_sh.inputs[1])
    links.new(bsdf.outputs["BSDF"], mix_sh.inputs[2])
    links.new(mix_sh.outputs["Shader"], out.inputs["Surface"])

    return mat, red_val


def make_porsche_hero_mat(img):
    """Slab 3 alpha-cutout silver vintage Porsche 911 with crisp metallic presence & clean alpha."""
    mat = bpy.data.materials.new("Slab03_HeroPorsche_Mat")
    mat.surface_render_method = "DITHERED"
    mat.use_transparent_shadow = True

    nodes = mat.node_tree.nodes
    links = mat.node_tree.links
    nodes.clear()

    out = nodes.new("ShaderNodeOutputMaterial")
    tex = nodes.new("ShaderNodeTexImage")
    tex.image = img
    tex.extension = "CLIP"

    alpha_clean = nodes.new("ShaderNodeMapRange")
    alpha_clean.clamp = True
    alpha_clean.inputs["From Min"].default_value = 0.04
    alpha_clean.inputs["From Max"].default_value = 0.96
    alpha_clean.inputs["To Min"].default_value = 0.0
    alpha_clean.inputs["To Max"].default_value = 1.0

    bsdf = nodes.new("ShaderNodeBsdfPrincipled")
    bsdf.inputs["Metallic"].default_value = 0.10
    bsdf.inputs["Roughness"].default_value = 0.20
    bsdf.inputs["Specular IOR Level"].default_value = 0.58
    bsdf.inputs["Coat Weight"].default_value = 0.55
    bsdf.inputs["Coat Roughness"].default_value = 0.07
    bsdf.inputs["Emission Strength"].default_value = 0.68

    transp = nodes.new("ShaderNodeBsdfTransparent")
    mix_sh = nodes.new("ShaderNodeMixShader")

    links.new(tex.outputs["Alpha"], alpha_clean.inputs["Value"])
    links.new(tex.outputs["Color"], bsdf.inputs["Base Color"])
    links.new(tex.outputs["Color"], bsdf.inputs["Emission Color"])

    links.new(alpha_clean.outputs["Result"], mix_sh.inputs["Fac"])
    links.new(transp.outputs["BSDF"], mix_sh.inputs[1])
    links.new(bsdf.outputs["BSDF"], mix_sh.inputs[2])
    links.new(mix_sh.outputs["Shader"], out.inputs["Surface"])
    return mat


def make_exhibition_glass_mat(name, base_alpha=0.010, grazing_alpha=0.105):
    """Crystal-clear museum optical glass pane with subtle realistic Fresnel specular sheen."""
    mat = bpy.data.materials.new(name)
    mat.surface_render_method = "BLENDED"
    mat.use_transparent_shadow = True

    nodes = mat.node_tree.nodes
    links = mat.node_tree.links
    bsdf = nodes["Principled BSDF"]
    bsdf.inputs["Base Color"].default_value = (0.86, 0.93, 1.0, 1.0)
    bsdf.inputs["Metallic"].default_value = 0.0
    bsdf.inputs["Roughness"].default_value = 0.018
    bsdf.inputs["IOR"].default_value = 1.52
    bsdf.inputs["Specular IOR Level"].default_value = 0.90
    bsdf.inputs["Coat Weight"].default_value = 1.0
    bsdf.inputs["Coat Roughness"].default_value = 0.014

    lw = nodes.new("ShaderNodeLayerWeight")
    lw.inputs["Blend"].default_value = 0.18

    amap = nodes.new("ShaderNodeMapRange")
    amap.clamp = True
    amap.inputs["From Min"].default_value = 0.0
    amap.inputs["From Max"].default_value = 1.0
    amap.inputs["To Min"].default_value = base_alpha
    amap.inputs["To Max"].default_value = grazing_alpha

    links.new(lw.outputs["Fresnel"], amap.inputs["Value"])
    links.new(amap.outputs["Result"], bsdf.inputs["Alpha"])
    return mat


def make_wet_slate_floor_mat():
    """Wet-polished dark architectural slate floor for gorgeous, crisp raytraced slab reflections."""
    mat = bpy.data.materials.new("Wet_Architectural_Slate_Floor")
    nodes = mat.node_tree.nodes
    links = mat.node_tree.links
    bsdf = nodes["Principled BSDF"]

    bsdf.inputs["Base Color"].default_value = (0.016, 0.018, 0.024, 1.0)
    bsdf.inputs["Metallic"].default_value = 0.0
    bsdf.inputs["IOR"].default_value = 1.56
    bsdf.inputs["Specular IOR Level"].default_value = 0.82
    bsdf.inputs["Coat Weight"].default_value = 0.85
    bsdf.inputs["Coat Roughness"].default_value = 0.038

    coord = nodes.new("ShaderNodeTexCoord")

    # Macro wet/damp slate roughness variation (0.07 .. 0.20)
    macro_noise = nodes.new("ShaderNodeTexNoise")
    macro_noise.inputs["Scale"].default_value = 1.6
    macro_noise.inputs["Detail"].default_value = 5.0
    macro_noise.inputs["Roughness"].default_value = 0.56

    rmap = nodes.new("ShaderNodeMapRange")
    rmap.clamp = True
    rmap.inputs["From Min"].default_value = 0.28
    rmap.inputs["From Max"].default_value = 0.72
    rmap.inputs["To Min"].default_value = 0.07
    rmap.inputs["To Max"].default_value = 0.20

    # Subtle stone micro-bump so reflections ripple organically while staying razor-legible
    micro_noise = nodes.new("ShaderNodeTexNoise")
    micro_noise.inputs["Scale"].default_value = 12.0
    micro_noise.inputs["Detail"].default_value = 7.0
    micro_noise.inputs["Roughness"].default_value = 0.60

    bump = nodes.new("ShaderNodeBump")
    bump.inputs["Strength"].default_value = 0.009
    bump.inputs["Distance"].default_value = 0.0025

    links.new(coord.outputs["Object"], macro_noise.inputs["Vector"])
    links.new(macro_noise.outputs["Fac"], rmap.inputs["Value"])
    links.new(rmap.outputs["Result"], bsdf.inputs["Roughness"])

    links.new(coord.outputs["Object"], micro_noise.inputs["Vector"])
    links.new(micro_noise.outputs["Fac"], bump.inputs["Height"])
    links.new(bump.outputs["Normal"], bsdf.inputs["Normal"])
    return mat


def make_solid_mat(name, color, metallic=0.0, roughness=0.5, emit_col=None, emit_str=0.0):
    mat = bpy.data.materials.new(name)
    bsdf = mat.node_tree.nodes["Principled BSDF"]
    bsdf.inputs["Base Color"].default_value = (*color, 1.0)
    bsdf.inputs["Metallic"].default_value = metallic
    bsdf.inputs["Roughness"].default_value = roughness
    if emit_col is not None:
        bsdf.inputs["Emission Color"].default_value = (*emit_col, 1.0)
        bsdf.inputs["Emission Strength"].default_value = emit_str
    return mat


def build_curved_cyclorama(col, cyc_mat):
    """Seamless wide dark charcoal studio cyclorama curving smoothly upward behind y = -5.4m."""
    mesh = bpy.data.meshes.new("Studio_Cyclorama_mesh")
    bm = bmesh.new()

    width = 48.0
    segs_v = 28
    segs_x = 18
    rows = []

    for iv in range(segs_v + 1):
        u = iv / segs_v
        if u < 0.40:
            t = u / 0.40
            y_base = -4.6 - t * 1.4
            z = -0.015
        elif u < 0.72:
            arc = ((u - 0.40) / 0.32) * (math.pi * 0.5)
            r = 5.2
            y_base = -6.0 - math.sin(arc) * r
            z = -0.015 + (1.0 - math.cos(arc)) * r
        else:
            t = (u - 0.72) / 0.28
            y_base = -11.2
            z = 5.185 + t * 9.0

        row = []
        for ix in range(segs_x + 1):
            s = (ix / segs_x) * 2.0 - 1.0
            x = s * (width * 0.5)
            y_wrap = (s * s) * 3.8
            row.append(bm.verts.new((x, y_base + y_wrap, z)))
        rows.append(row)

    for iv in range(len(rows) - 1):
        for ix in range(segs_x):
            v0 = rows[iv][ix]
            v1 = rows[iv][ix + 1]
            v2 = rows[iv + 1][ix + 1]
            v3 = rows[iv + 1][ix]
            bm.faces.new([v0, v3, v2, v1])

    bm.normal_update()
    bm.to_mesh(mesh)
    bm.free()

    cyc = bpy.data.objects.new("Studio_Cyclorama", mesh)
    col.objects.link(cyc)
    for p in cyc.data.polygons:
        p.use_smooth = True
    cyc.data.materials.append(cyc_mat)
    return cyc


def build_wet_floor(col, floor_mat):
    mesh = bpy.data.meshes.new("Wet_Slate_Floor_mesh")
    bm = bmesh.new()
    coords = [
        (-24.0, -5.6, 0.0),
        (24.0, -5.6, 0.0),
        (24.0, 24.0, 0.0),
        (-24.0, 24.0, 0.0),
    ]
    verts = [bm.verts.new(c) for c in coords]
    bm.faces.new(verts)
    bm.normal_update()
    bm.to_mesh(mesh)
    bm.free()

    floor = bpy.data.objects.new("Wet_Slate_Floor", mesh)
    col.objects.link(floor)
    floor.data.materials.append(floor_mat)
    return floor


def build_slab_assembly(
    root_name,
    col,
    inner_w,
    inner_h,
    border_w,
    depth,
    frame_mat,
    art_mat,
    glass_mat=None,
    back_mat=None,
    bevel_w=0.005,
):
    root = bpy.data.objects.new(root_name, None)
    root.empty_display_type = "PLAIN_AXES"
    root.empty_display_size = 0.25
    col.objects.link(root)
    root.location = (0.0, 0.0, SLAB_CENTER_Z)

    frame = make_hollow_beveled_frame(
        f"{root_name}_Frame",
        inner_w=inner_w - 0.004,
        inner_h=inner_h - 0.004,
        border_w=border_w,
        depth=depth,
        bevel_w=bevel_w,
        bevel_seg=4,
        col=col,
    )
    frame.data.materials.append(frame_mat)
    frame.parent = root

    if back_mat is not None:
        back_plate = make_beveled_box(
            f"{root_name}_BackPlate",
            size_x=inner_w + 0.006,
            size_y=depth * 0.62,
            size_z=inner_h + 0.006,
            bevel_w=0.002,
            bevel_seg=2,
            location=(0.0, -depth * 0.14, 0.0),
            col=col,
        )
        back_plate.data.materials.append(back_mat)
        back_plate.parent = root

        art_quad = make_vertical_uv_quad(
            f"{root_name}_Plate",
            width=inner_w + 0.002,
            height=inner_h + 0.002,
            y_offset=depth * 0.22,
            col=col,
        )
        art_quad.data.materials.append(art_mat)
        art_quad.parent = root
    else:
        art_quad = make_vertical_uv_quad(
            f"{root_name}_Graphic",
            width=inner_w + 0.002,
            height=inner_h + 0.002,
            y_offset=0.002,
            col=col,
        )
        art_quad.data.materials.append(art_mat)
        art_quad.parent = root

        if glass_mat is not None:
            glass_quad = make_vertical_uv_quad(
                f"{root_name}_GlassSheen",
                width=inner_w - 0.002,
                height=inner_h - 0.002,
                y_offset=-0.003,
                col=col,
            )
            glass_quad.data.materials.append(glass_mat)
            glass_quad.parent = root

    return root


def add_area_light(name, energy, color, size_x, size_y, loc, target_loc, col, spread_deg=None):
    ldata = bpy.data.lights.new(name=name, type="AREA")
    ldata.energy = energy
    ldata.color = color
    ldata.shape = "RECTANGLE"
    ldata.size = size_x
    ldata.size_y = size_y
    if spread_deg is not None:
        ldata.spread = math.radians(spread_deg)

    lobj = bpy.data.objects.new(name, ldata)
    col.objects.link(lobj)
    lobj.location = loc
    direction = Vector(target_loc) - Vector(loc)
    lobj.rotation_euler = direction.to_track_quat("-Z", "Y").to_euler()
    lobj.visible_camera = False
    return lobj


def setup_compositor(scene):
    ng = bpy.data.node_groups.new("CinemaComp", "CompositorNodeTree")
    ng.interface.new_socket(name="Image", in_out="OUTPUT", socket_type="NodeSocketColor")
    scene.compositing_node_group = ng
    scene.render.use_compositing = True

    rl = ng.nodes.new("CompositorNodeRLayers")

    glare = ng.nodes.new("CompositorNodeGlare")
    glare.inputs["Type"].default_value = "Fog Glow"
    glare.inputs["Quality"].default_value = "High"
    glare.inputs["Threshold"].default_value = 1.25
    glare.inputs["Strength"].default_value = 0.24
    glare.inputs["Size"].default_value = 0.50

    mask = ng.nodes.new("CompositorNodeEllipseMask")
    mask.inputs["Size"].default_value = (0.96, 0.96)

    blur = ng.nodes.new("CompositorNodeBlur")
    blur.inputs["Size"].default_value = (320.0, 320.0)

    mix = ng.nodes.new("ShaderNodeMix")
    mix.data_type = "RGBA"
    mix.blend_type = "MULTIPLY"
    mix.inputs[0].default_value = 0.20

    out = ng.nodes.new("NodeGroupOutput")

    ng.links.new(rl.outputs["Image"], glare.inputs["Image"])
    ng.links.new(mask.outputs["Mask"], blur.inputs["Image"])
    ng.links.new(glare.outputs["Image"], mix.inputs[6])
    ng.links.new(blur.outputs["Image"], mix.inputs[7])
    ng.links.new(mix.outputs[2], out.inputs["Image"])


def evaluate_choreography(t):
    """
    Deterministic, 100% seamless loop choreography across t in [0.0, 1.0].
    Exact value & zero-velocity continuity at t = 0.0 and t = 1.0.
    """
    t = t % 1.0 if t > 1.0 else clamp(t, 0.0, 1.0)

    # --- 1. Physical Slab Separation (0.06m stacked -> 0.95m exploded -> 0.06m stacked) ---
    # Lead (Porsche) unfolds slightly ahead of Support (BG Overpass) for organic museum motion.
    open_car = smootherstep(phase(t, 0.11, 0.36))
    close_car = smootherstep(phase(t, 0.77, 0.97))
    sep_car = 0.06 + (0.95 - 0.06) * clamp(open_car - close_car)

    open_bg = smootherstep(phase(t, 0.14, 0.39))
    close_bg = smootherstep(phase(t, 0.75, 0.96))
    sep_bg = 0.06 + (0.95 - 0.06) * clamp(open_bg - close_bg)

    y_bg = -sep_bg
    y_type = 0.0
    y_car = +sep_car

    # --- 2. Continuous Telephoto Cinema Orbit ---
    az_0 = 4.0 * smootherstep(phase(t, 0.02, 0.14))
    az_1 = 36.0 * smootherstep(phase(t, 0.14, 0.42))
    az_2 = -74.0 * smootherstep(phase(t, 0.42, 0.74))
    az_3 = 34.0 * smootherstep(phase(t, 0.74, 0.98))
    azimuth_deg = az_0 + az_1 + az_2 + az_3

    # Low hero elevation showing generous wet-slate reflections beneath floating slabs
    el_1 = 0.9 * smootherstep(phase(t, 0.14, 0.40))
    el_2 = -1.7 * smootherstep(phase(t, 0.42, 0.58))
    el_3 = 0.8 * smootherstep(phase(t, 0.62, 0.96))
    elevation_deg = 3.5 + el_1 + el_2 + el_3

    # Calibrated telephoto distance for 4:5 vertical (1080x1350, 75mm):
    #   9.85m hero front -> 11.45m full +40 deg exploded clearance -> 10.65m intimate -34 deg left 3/4 -> 9.85m
    dist_1 = 1.60 * smootherstep(phase(t, 0.14, 0.40))
    dist_2 = -0.80 * smootherstep(phase(t, 0.44, 0.66))
    dist_3 = -0.80 * smootherstep(phase(t, 0.74, 0.98))
    distance = 9.85 + dist_1 + dist_2 + dist_3

    aim_z = 1.48 - 0.08 * smootherstep(phase(t, 0.16, 0.44)) + 0.08 * smootherstep(phase(t, 0.74, 0.98))
    orbit_center = Vector((0.0, 0.0, aim_z))

    az_rad = math.radians(azimuth_deg)
    el_rad = math.radians(elevation_deg)
    horiz = distance * math.cos(el_rad)

    cam_loc = Vector((
        orbit_center.x - math.sin(az_rad) * horiz,
        orbit_center.y + math.cos(az_rad) * horiz,
        orbit_center.z + math.sin(el_rad) * distance,
    ))

    # --- 3. Physical Rack Focus along Depth Plane (Porsche -> 911 -> Overpass -> Porsche) ---
    r1 = smootherstep(phase(t, 0.40, 0.53))  # Porsche -> 911
    r2 = smootherstep(phase(t, 0.54, 0.66))  # 911 -> Overpass
    r3 = smootherstep(phase(t, 0.68, 0.84))  # Overpass -> Porsche

    focus_plane_y = y_car * (1.0 - r1) + y_bg * (r2 * (1.0 - r3)) + y_car * r3

    view_dir = (orbit_center - cam_loc).normalized()
    if abs(view_dir.y) > 1e-4:
        s = (focus_plane_y - cam_loc.y) / view_dir.y
        focus_loc = cam_loc + view_dir * s
    else:
        focus_loc = orbit_center.copy()

    # --- 4. Porsche Signal Red Ink Shift ('911' Charcoal -> #C8281E -> Charcoal) ---
    red_in = smootherstep(phase(t, 0.42, 0.54))
    red_out = smootherstep(phase(t, 0.68, 0.80))
    red_mix = clamp(red_in - red_out, 0.0, 1.0)

    return {
        "y_bg": y_bg,
        "y_type": y_type,
        "y_car": y_car,
        "cam_loc": cam_loc,
        "focus_loc": focus_loc,
        "red_mix": red_mix,
    }


def apply_state(state):
    h = _HANDLES
    h["slab_bg"].location = (0.0, state["y_bg"], SLAB_CENTER_Z)
    h["slab_type"].location = (0.0, state["y_type"], SLAB_CENTER_Z)
    h["slab_car"].location = (0.0, state["y_car"], SLAB_CENTER_Z)
    h["cam"].location = state["cam_loc"]
    h["focus"].location = state["focus_loc"]
    h["red_val"].outputs[0].default_value = state["red_mix"]
    # Motivated diffuse-only crimson ambient bounce onto wet slate floor (specular_factor=0 avoids fake bar reflection)
    h["red_bounce"].data.energy = 24.0 * state["red_mix"]


def bake_animation():
    h = _HANDLES
    for f in range(1, TOTAL_FRAMES + 2):
        t = (f - 1) / float(TOTAL_FRAMES)
        state = evaluate_choreography(t)
        apply_state(state)

        h["slab_bg"].keyframe_insert("location", frame=f)
        h["slab_type"].keyframe_insert("location", frame=f)
        h["slab_car"].keyframe_insert("location", frame=f)
        h["cam"].keyframe_insert("location", frame=f)
        h["focus"].keyframe_insert("location", frame=f)
        h["red_val"].outputs[0].keyframe_insert("default_value", frame=f)
        h["red_bounce"].data.keyframe_insert("energy", frame=f)


def build_scene():
    clear_scene()
    scene = bpy.context.scene

    # ─── Render Engine & Color Management (Blender 5.2 EEVEE Raytracing + AgX) ───
    scene.render.engine = "BLENDER_EEVEE"
    scene.eevee.use_raytracing = True
    scene.eevee.taa_render_samples = 24
    scene.eevee.use_bokeh_jittered = False
    scene.eevee.shadow_ray_count = 1
    scene.eevee.shadow_step_count = 6
    scene.render.use_motion_blur = False

    scene.render.fps = FPS
    scene.frame_start = 1
    scene.frame_end = TOTAL_FRAMES
    scene.render.resolution_x = DEFAULT_WIDTH
    scene.render.resolution_y = DEFAULT_HEIGHT
    scene.render.resolution_percentage = 100
    scene.render.image_settings.file_format = "PNG"

    scene.view_settings.view_transform = "AgX"
    scene.view_settings.look = "AgX - Medium High Contrast"
    scene.view_settings.exposure = 0.06

    setup_compositor(scene)

    # ─── Studio World ───
    world = bpy.data.worlds.new("PorscheStudioWorld")
    scene.world = world
    bg = world.node_tree.nodes["Background"]
    bg.inputs["Color"].default_value = (0.008, 0.010, 0.014, 1.0)
    bg.inputs["Strength"].default_value = 0.42

    # ─── Named Collections ───
    col_slabs = get_or_make_collection("01_Slabs")
    col_set = get_or_make_collection("02_Studio_Set")
    col_lgt = get_or_make_collection("03_Lights_Gobo")
    col_cam = get_or_make_collection("04_Cameras")

    # ─── Load 4K Plates ───
    img_bg = load_image_plate("01_layer_bg.jpg")
    img_type = load_image_plate("02_layer_911_type.png")
    img_car = load_image_plate("03_layer_porsche.png")

    # ─── Materials ───
    frame_bg_mat = make_brushed_metal_mat(
        "Dark_Anodized_Aluminum",
        base_color=(0.075, 0.082, 0.096),
        metallic=0.88,
        rough_min=0.22,
        rough_max=0.30,
    )
    frame_type_mat = make_brushed_metal_mat(
        "Brushed_Titanium_Frame",
        base_color=(0.34, 0.37, 0.42),
        metallic=0.92,
        rough_min=0.17,
        rough_max=0.25,
    )
    frame_car_mat = make_brushed_metal_mat(
        "Brushed_Silver_GlassFrame",
        base_color=(0.60, 0.64, 0.70),
        metallic=0.94,
        rough_min=0.14,
        rough_max=0.22,
    )
    back_panel_mat = make_solid_mat(
        "Anodized_BackPlate",
        color=(0.025, 0.028, 0.035),
        metallic=0.82,
        roughness=0.38,
    )

    bg_plate_mat = make_bg_panel_mat(img_bg)
    type_ink_mat, red_val = make_type_911_ink_mat(img_type)
    porsche_hero_mat = make_porsche_hero_mat(img_car)

    glass_type_mat = make_exhibition_glass_mat("Exhibition_Glass_Type", base_alpha=0.010, grazing_alpha=0.105)
    glass_car_mat = make_exhibition_glass_mat("Exhibition_Glass_Hero", base_alpha=0.008, grazing_alpha=0.095)

    wet_floor_mat = make_wet_slate_floor_mat()
    cyc_mat = make_solid_mat("Dark_Studio_Cyclorama", color=(0.011, 0.013, 0.018), metallic=0.0, roughness=0.80)
    plinth_rail_mat = make_solid_mat("Architectural_PlinthRail", color=(0.024, 0.028, 0.036), metallic=0.40, roughness=0.32)

    # ─── 01_Slabs: Three Real Physical 4:5 Exhibition Slabs ───
    slab_bg = build_slab_assembly(
        "01_BG_Overpass",
        col=col_slabs,
        inner_w=SLAB_WIDTH,
        inner_h=SLAB_HEIGHT,
        border_w=0.044,
        depth=0.056,
        frame_mat=frame_bg_mat,
        art_mat=bg_plate_mat,
        glass_mat=None,
        back_mat=back_panel_mat,
        bevel_w=0.0065,
    )

    slab_type = build_slab_assembly(
        "02_Type_911",
        col=col_slabs,
        inner_w=SLAB_WIDTH,
        inner_h=SLAB_HEIGHT,
        border_w=0.026,
        depth=0.034,
        frame_mat=frame_type_mat,
        art_mat=type_ink_mat,
        glass_mat=glass_type_mat,
        back_mat=None,
        bevel_w=0.005,
    )

    slab_car = build_slab_assembly(
        "03_Hero_Porsche",
        col=col_slabs,
        inner_w=SLAB_WIDTH,
        inner_h=SLAB_HEIGHT,
        border_w=0.022,
        depth=0.030,
        frame_mat=frame_car_mat,
        art_mat=porsche_hero_mat,
        glass_mat=glass_car_mat,
        back_mat=None,
        bevel_w=0.0045,
    )

    # ─── 02_Studio_Set: Curved Cyclorama, Wet Slate Floor, Recessed Architectural Plinth Rail ───
    build_wet_floor(col_set, wet_floor_mat)
    build_curved_cyclorama(col_set, cyc_mat)

    plinth_rail = make_beveled_box(
        "Studio_PlinthRail",
        size_x=28.0,
        size_y=0.38,
        size_z=0.10,
        bevel_w=0.010,
        bevel_seg=3,
        location=(0.0, -4.85, 0.05),
        col=col_set,
    )
    plinth_rail.data.materials.append(plinth_rail_mat)

    # ─── 03_Lights_Gobo: Sculpted 3-Point Cinema Studio Rig + Indirect Cove Wash (All visible_camera=False) ───
    # 1. Cool overhead gallery softbox key
    add_area_light(
        "Key_Overhead_Softbox",
        energy=290.0,
        color=(0.94, 0.97, 1.0),
        size_x=5.6,
        size_y=2.6,
        loc=(0.3, 3.4, 5.5),
        target_loc=(0.0, 0.0, 1.65),
        col=col_lgt,
        spread_deg=115.0,
    )

    # 2. Crisp warm-white right rim strip catching beveled aluminum slab frames (-X is Camera-Right)
    add_area_light(
        "Rim_Right_WarmStrip",
        energy=420.0,
        color=(1.0, 0.90, 0.78),
        size_x=0.85,
        size_y=4.8,
        loc=(-4.6, 1.1, 2.3),
        target_loc=(0.0, 0.0, 1.8),
        col=col_lgt,
        spread_deg=92.0,
    )

    # 3. Subtle cool left fill & edge wrap (+X is Camera-Left)
    add_area_light(
        "Fill_Left_Cool",
        energy=185.0,
        color=(0.76, 0.87, 1.0),
        size_x=2.2,
        size_y=4.4,
        loc=(5.0, 2.5, 2.2),
        target_loc=(0.0, 0.0, 1.7),
        col=col_lgt,
        spread_deg=110.0,
    )

    # 4. Back rim separating dark slab silhouettes from curved cyclorama
    add_area_light(
        "Rim_Back_Cyclorama",
        energy=260.0,
        color=(0.78, 0.87, 1.0),
        size_x=8.5,
        size_y=1.8,
        loc=(0.0, -4.3, 3.8),
        target_loc=(0.0, -6.5, 2.0),
        col=col_lgt,
        spread_deg=120.0,
    )

    # 5. Recessed architectural floor-cove wall wash behind plinth rail (smooth gradient, zero aliasing!)
    add_area_light(
        "Cove_Horizon_WallWash",
        energy=255.0,
        color=(0.70, 0.82, 1.0),
        size_x=16.0,
        size_y=0.35,
        loc=(0.0, -5.25, 0.16),
        target_loc=(0.0, -7.2, 2.6),
        col=col_lgt,
        spread_deg=125.0,
    )

    # 6. Motivated diffuse-only Porsche Signal Red floor spill synced to red_mix
    # Aimed tightly downward at z=0.45 so crimson ambience pools strictly on the wet slate floor
    # without tinting Slab 1's grey asphalt behind it (specular_factor=0.0 avoids fake bar reflection).
    red_bounce = add_area_light(
        "Bounce_SignalRed_Floor",
        energy=0.0,
        color=(1.0, 0.020, 0.010),
        size_x=2.4,
        size_y=0.9,
        loc=(0.0, 0.05, 0.45),
        target_loc=(0.0, 0.08, 0.0),
        col=col_lgt,
        spread_deg=78.0,
    )
    red_bounce.data.specular_factor = 0.0
    red_bounce.visible_glossy = False

    # ─── 04_Cameras: Single 75mm Telephoto Cinema Camera + Animated Focus_Target ───
    focus = bpy.data.objects.new("Focus_Target", None)
    focus.empty_display_type = "SPHERE"
    focus.empty_display_size = 0.16
    col_cam.objects.link(focus)

    cam_data = bpy.data.cameras.new("Cinema_Camera_75mm")
    cam_data.lens = 75.0
    cam_data.sensor_width = 36.0
    cam_data.clip_start = 0.1
    cam_data.clip_end = 100.0
    cam_data.dof.use_dof = True
    cam_data.dof.focus_object = focus
    cam_data.dof.aperture_fstop = 2.8
    cam_data.dof.aperture_blades = 7

    cam_obj = bpy.data.objects.new("Cinema_Camera_75mm", cam_data)
    col_cam.objects.link(cam_obj)

    track = cam_obj.constraints.new(type="TRACK_TO")
    track.target = focus
    track.track_axis = "TRACK_NEGATIVE_Z"
    track.up_axis = "UP_Y"

    scene.camera = cam_obj

    _HANDLES.clear()
    _HANDLES.update({
        "slab_bg": slab_bg,
        "slab_type": slab_type,
        "slab_car": slab_car,
        "cam": cam_obj,
        "focus": focus,
        "red_val": red_val,
        "red_bounce": red_bounce,
    })

    bake_animation()
    set_state(scene, 0.0)
    return scene


def set_state(scene, t):
    t = clamp(t, 0.0, 1.0)
    frame_f = 1.0 + t * float(TOTAL_FRAMES)
    frame_i = int(math.floor(frame_f))
    sub = frame_f - frame_i
    scene.frame_set(min(frame_i, TOTAL_FRAMES + 1), subframe=sub if frame_i <= TOTAL_FRAMES else 0.0)

    state = evaluate_choreography(t)
    apply_state(state)
    bpy.context.view_layer.update()


def main():
    argv = sys.argv
    if "--" not in argv:
        return
    args = argv[argv.index("--") + 1 :]
    if not args:
        return

    cmd = args[0]
    if cmd == "--save-blend" and len(args) >= 2:
        blend_path = os.path.abspath(args[1])
        os.makedirs(os.path.dirname(blend_path), exist_ok=True)
        scene = build_scene()
        set_state(scene, 0.625)
        bpy.ops.wm.save_as_mainfile(filepath=blend_path)
        bpy.ops.file.make_paths_relative()
        bpy.ops.wm.save_as_mainfile(filepath=blend_path)
        for img in bpy.data.images:
            if img.filepath:
                print(f"  Image path: {img.name} -> {img.filepath}")
        print(f"Saved Porsche Museum 3D Studio .blend -> {blend_path}")
        return

    if cmd == "--render-frames" and len(args) >= 3:
        out_dir = os.path.abspath(args[1])
        num_frames = int(args[2])
        width = int(args[3]) if len(args) >= 4 else DEFAULT_WIDTH
        height = int(args[4]) if len(args) >= 5 else DEFAULT_HEIGHT

        os.makedirs(out_dir, exist_ok=True)
        scene = build_scene()
        scene.render.resolution_x = width
        scene.render.resolution_y = height
        scene.render.resolution_percentage = 100
        scene.render.image_settings.file_format = "PNG"
        scene.render.image_settings.compression = 15

        t0 = time.perf_counter()
        for i in range(num_frames):
            t = i / float(num_frames)
            set_state(scene, t)
            scene.render.filepath = os.path.join(out_dir, f"frame_{i:04d}.png")
            bpy.ops.render.render(write_still=True)
            if (i + 1) % 30 == 0 or (i + 1) == num_frames:
                elapsed = time.perf_counter() - t0
                avg = elapsed / (i + 1)
                print(f"Rendered {i + 1}/{num_frames} ({avg:.2f}s/frame, elapsed {elapsed:.1f}s)")
        return

    raise RuntimeError(
        f"Unknown CLI arguments: {args}. Supported: --save-blend <path> | --render-frames <out_dir> <num_frames> [width] [height]"
    )


if __name__ == "__main__":
    main()
