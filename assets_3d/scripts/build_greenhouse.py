"""
BerryTwin (莓智控) — Venlo-style Glass Smart Strawberry Greenhouse Builder
Target: Blender 5.3.0 headless execution
Outputs:
  - assets_3d/scenes/berrytwin_greenhouse.blend
  - frontend/public/models/berrytwin_greenhouse.glb
  - assets_3d/renders/01_exterior_iso.png
  - assets_3d/renders/02_interior_closeup.png
  - assets_3d/renders/03_demo_active_state.png
  - assets_3d/renders/04_top_back_iso.png
"""

import json
import math
import os
import random
import bpy
import bmesh
from mathutils import Matrix, Vector, Euler

random.seed(42)

# ---------------------------------------------------------------------------
# Paths & Contract Loading
# ---------------------------------------------------------------------------
SCRIPT_DIR = os.path.dirname(os.path.abspath(__file__))
ASSETS_3D_DIR = os.path.dirname(SCRIPT_DIR)
ROOT_DIR = os.path.dirname(ASSETS_3D_DIR)

CONTRACT_PATH = os.path.join(ROOT_DIR, "shared", "contract.json")
BLEND_OUT = os.path.join(ASSETS_3D_DIR, "scenes", "berrytwin_greenhouse.blend")
GLB_OUT = os.path.join(ROOT_DIR, "frontend", "public", "models", "berrytwin_greenhouse.glb")
RENDERS_DIR = os.path.join(ASSETS_3D_DIR, "renders")

os.makedirs(os.path.dirname(BLEND_OUT), exist_ok=True)
os.makedirs(os.path.dirname(GLB_OUT), exist_ok=True)
os.makedirs(RENDERS_DIR, exist_ok=True)

with open(CONTRACT_PATH, "r", encoding="utf-8") as f:
    CONTRACT = json.load(f)

# ---------------------------------------------------------------------------
# Greenhouse Architectural Constants (1 Blender unit = 1 meter, Z-Up)
# ---------------------------------------------------------------------------
WIDTH = 8.0          # X in [-4.0, +4.0]
HALF_W = 4.0
LENGTH = 12.0        # Y in [-6.0, +6.0]
HALF_L = 6.0
EAVE_Z = 3.20
RIDGE_Z = 4.20
RIDGE_XS = (-2.0, 2.0)
ROOF_ANGLE = math.atan2(RIDGE_Z - EAVE_Z, 2.0)  # 26.56505 deg
SLOPE_LEN = math.hypot(2.0, RIDGE_Z - EAVE_Z)   # 2.236068 m
BAY_YS = (-6.0, -3.0, 0.0, 3.0, 6.0)
ROW_XS = (-2.95, -1.30, 1.30, 2.95)


# ---------------------------------------------------------------------------
# Scene Reset & Collection Helpers
# ---------------------------------------------------------------------------
def clear_scene():
    bpy.ops.wm.read_factory_settings(use_empty=True)
    for col in list(bpy.data.collections):
        bpy.data.collections.remove(col)


def get_or_create_collection(name, parent=None):
    col = bpy.data.collections.get(name)
    if col is None:
        col = bpy.data.collections.new(name)
        if parent is None:
            bpy.context.scene.collection.children.link(col)
        else:
            parent.children.link(col)
    return col


def link_obj(obj, col):
    for c in list(obj.users_collection):
        c.objects.unlink(obj)
    col.objects.link(obj)


def create_empty(name, col, location=(0.0, 0.0, 0.0), parent=None):
    empty = bpy.data.objects.new(name, None)
    empty.empty_display_type = "PLAIN_AXES"
    empty.empty_display_size = 0.25
    empty.location = location
    link_obj(empty, col)
    if parent is not None:
        empty.parent = parent
    return empty


def make_mesh_object(name, bm, col, mat=None, location=(0.0, 0.0, 0.0),
                     rotation=(0.0, 0.0, 0.0), smooth=False, parent=None):
    mesh = bpy.data.meshes.new(name + "_Mesh")
    bm.normal_update()
    bm.to_mesh(mesh)
    bm.free()
    if smooth:
        for poly in mesh.polygons:
            poly.use_smooth = True
    obj = bpy.data.objects.new(name, mesh)
    obj.location = location
    obj.rotation_euler = rotation
    if mat is not None:
        if isinstance(mat, (list, tuple)):
            for m in mat:
                obj.data.materials.append(m)
        else:
            obj.data.materials.append(mat)
    link_obj(obj, col)
    if parent is not None:
        obj.parent = parent
    return obj


# ---------------------------------------------------------------------------
# Material Factory (Blender 5.3 Principled BSDF + glTF Clean)
# ---------------------------------------------------------------------------
def make_material(name, base_color, metallic=0.0, roughness=0.5, alpha=1.0,
                  emission_color=(0.0, 0.0, 0.0, 1.0), emission_strength=0.0,
                  coat_weight=0.0, transparent=False):
    mat = bpy.data.materials.get(name)
    if mat is None:
        mat = bpy.data.materials.new(name)
    if mat.node_tree is None:
        mat.use_nodes = True
    nt = mat.node_tree
    bsdf = nt.nodes.get("Principled BSDF")
    if bsdf is None:
        bsdf = nt.nodes.new("ShaderNodeBsdfPrincipled")

    bsdf.inputs["Base Color"].default_value = base_color
    bsdf.inputs["Metallic"].default_value = metallic
    bsdf.inputs["Roughness"].default_value = roughness
    bsdf.inputs["Alpha"].default_value = alpha
    bsdf.inputs["Emission Color"].default_value = emission_color
    bsdf.inputs["Emission Strength"].default_value = emission_strength
    if "Coat Weight" in bsdf.inputs:
        bsdf.inputs["Coat Weight"].default_value = coat_weight

    # Also populate viewport Solid-mode display color so opening .blend shows colors immediately
    mat.diffuse_color = (base_color[0], base_color[1], base_color[2], alpha)

    if transparent or alpha < 0.99:
        mat.surface_render_method = "BLENDED"
        mat.blend_method = "BLEND"
    else:
        mat.surface_render_method = "DITHERED"
        mat.blend_method = "OPAQUE"

    return mat


def build_materials():
    mats = {}
    mats["plinth"] = make_material(
        "Mat_Plinth_Slate", (0.075, 0.09, 0.115, 1.0), metallic=0.1, roughness=0.68
    )
    mats["concrete"] = make_material(
        "Mat_Concrete_Apron", (0.58, 0.59, 0.57, 1.0), metallic=0.0, roughness=0.85
    )
    mats["ground_mat"] = make_material(
        "Mat_Ground_AgriMat", (0.85, 0.87, 0.84, 1.0), metallic=0.0, roughness=0.82
    )
    mats["aisle"] = make_material(
        "Mat_Central_Aisle", (0.44, 0.47, 0.50, 1.0), metallic=0.0, roughness=0.72
    )
    mats["aisle_trim"] = make_material(
        "Mat_Aisle_Trim", (0.16, 0.52, 0.42, 1.0), metallic=0.1, roughness=0.55
    )
    mats["steel"] = make_material(
        "Mat_Galvanized_Steel", (0.70, 0.74, 0.78, 1.0), metallic=0.82, roughness=0.32
    )
    mats["aluminum"] = make_material(
        "Mat_Aluminum_Mullion", (0.82, 0.85, 0.88, 1.0), metallic=0.75, roughness=0.28
    )
    mats["glass"] = make_material(
        "Mat_Glass", (0.74, 0.91, 0.98, 1.0), metallic=0.05, roughness=0.05,
        alpha=0.14, coat_weight=0.45, transparent=True
    )
    mats["trough_white"] = make_material(
        "Mat_PVC_Trough", (0.93, 0.94, 0.93, 1.0), metallic=0.0, roughness=0.35, coat_weight=0.2
    )
    mats["coco_coir"] = make_material(
        "Mat_Coco_Coir", (0.17, 0.11, 0.07, 1.0), metallic=0.0, roughness=0.92
    )
    mats["leaf"] = make_material(
        "Mat_Strawberry_Leaf", (0.11, 0.45, 0.14, 1.0), metallic=0.0, roughness=0.52
    )
    mats["leaf_dark"] = make_material(
        "Mat_Strawberry_Leaf_Dark", (0.07, 0.33, 0.10, 1.0), metallic=0.0, roughness=0.58
    )
    mats["petal"] = make_material(
        "Mat_Flower_White", (0.97, 0.97, 0.95, 1.0), metallic=0.0, roughness=0.45
    )
    mats["flower_center"] = make_material(
        "Mat_Flower_Yellow", (0.95, 0.78, 0.12, 1.0), metallic=0.0, roughness=0.5
    )
    mats["berry"] = make_material(
        "Mat_Strawberry_Red", (0.84, 0.04, 0.07, 1.0), metallic=0.0, roughness=0.22, coat_weight=0.55
    )
    mats["berry_pink"] = make_material(
        "Mat_Strawberry_Pink", (0.94, 0.36, 0.32, 1.0), metallic=0.0, roughness=0.28, coat_weight=0.35
    )
    mats["hedge_green"] = make_material(
        "Mat_Hedge_Green", (0.14, 0.36, 0.16, 1.0), metallic=0.0, roughness=0.78
    )
    mats["sign_accent"] = make_material(
        "Mat_Sign_Accent", (0.06, 0.72, 0.50, 1.0), metallic=0.2, roughness=0.3,
        emission_color=(0.06, 0.85, 0.52, 1.0), emission_strength=1.4
    )
    mats["sign_screen"] = make_material(
        "Mat_Sign_Screen", (0.07, 0.14, 0.22, 1.0), metallic=0.05, roughness=0.25,
        emission_color=(0.08, 0.24, 0.32, 1.0), emission_strength=0.35
    )
    mats["cabinet_body"] = make_material(
        "Mat_Cabinet_Body", (0.76, 0.79, 0.82, 1.0), metallic=0.45, roughness=0.38
    )
    mats["cabinet_screen"] = make_material(
        "Mat_Cabinet_Screen", (0.05, 0.12, 0.20, 1.0), metallic=0.05, roughness=0.2,
        emission_color=(0.06, 0.35, 0.55, 1.0), emission_strength=0.6
    )
    mats["led_red"] = make_material(
        "Mat_LED_Red", (0.85, 0.08, 0.08, 1.0), metallic=0.1, roughness=0.25
    )
    mats["led_amber"] = make_material(
        "Mat_LED_Amber", (0.95, 0.62, 0.08, 1.0), metallic=0.1, roughness=0.25,
        emission_color=(0.95, 0.62, 0.08, 1.0), emission_strength=1.5
    )
    mats["terrain_grass"] = make_material(
        "Mat_Terrain_Grass", (0.19, 0.42, 0.18, 1.0), metallic=0.0, roughness=0.88
    )
    mats["terrain_hill"] = make_material(
        "Mat_Terrain_Hill", (0.14, 0.31, 0.15, 1.0), metallic=0.0, roughness=0.86
    )
    mats["terrain_rock"] = make_material(
        "Mat_Terrain_Rock", (0.36, 0.40, 0.45, 1.0), metallic=0.05, roughness=0.82
    )
    mats["river_bed"] = make_material(
        "Mat_River_Bed", (0.46, 0.40, 0.31, 1.0), metallic=0.0, roughness=0.92
    )
    mats["river_water"] = make_material(
        "Mat_River_Water", (0.10, 0.56, 0.72, 1.0), metallic=0.12, roughness=0.08,
        alpha=0.74, coat_weight=0.5, transparent=True
    )
    mats["wood"] = make_material(
        "Mat_Timber_Wood", (0.44, 0.27, 0.14, 1.0), metallic=0.0, roughness=0.75
    )
    mats["village_wall"] = make_material(
        "Mat_Village_Wall", (0.92, 0.90, 0.85, 1.0), metallic=0.0, roughness=0.78
    )
    mats["village_roof"] = make_material(
        "Mat_Village_Roof", (0.20, 0.24, 0.29, 1.0), metallic=0.1, roughness=0.65
    )
    mats["village_window"] = make_material(
        "Mat_Village_Window", (0.25, 0.34, 0.44, 1.0), metallic=0.15, roughness=0.25,
        emission_color=(1.0, 0.72, 0.28, 1.0), emission_strength=0.15
    )
    mats["tree_pine"] = make_material(
        "Mat_Tree_Pine", (0.09, 0.28, 0.13, 1.0), metallic=0.0, roughness=0.80
    )
    mats["tree_broad"] = make_material(
        "Mat_Tree_Broadleaf", (0.16, 0.46, 0.18, 1.0), metallic=0.0, roughness=0.76
    )
    mats["tree_trunk"] = make_material(
        "Mat_Tree_Trunk", (0.31, 0.20, 0.12, 1.0), metallic=0.0, roughness=0.88
    )
    mats["solar_panel"] = make_material(
        "Mat_Solar_Panel", (0.06, 0.14, 0.34, 1.0), metallic=0.72, roughness=0.18, coat_weight=0.4
    )
    mats["lamp_glow"] = make_material(
        "Mat_Lamp_Glow", (0.98, 0.90, 0.70, 1.0), metallic=0.0, roughness=0.2,
        emission_color=(1.0, 0.84, 0.45, 1.0), emission_strength=0.4
    )
    mats["device_dark"] = make_material(
        "Mat_Device_DarkMetal", (0.14, 0.16, 0.19, 1.0), metallic=0.65, roughness=0.38
    )
    mats["grow_light"] = make_material(
        "Mat_GrowLight", (0.94, 0.87, 0.96, 1.0), metallic=0.0, roughness=0.2,
        emission_color=(0.88, 0.16, 0.98, 1.0), emission_strength=0.0
    )
    mats["fan_blade"] = make_material(
        "Mat_Fan_Blade", (0.76, 0.80, 0.85, 1.0), metallic=0.88, roughness=0.24
    )
    mats["tank_blue"] = make_material(
        "Mat_Water_Tank", (0.10, 0.42, 0.78, 1.0), metallic=0.05, roughness=0.30,
        alpha=0.86, transparent=True
    )
    mats["pump_teal"] = make_material(
        "Mat_Pump_Teal", (0.08, 0.36, 0.46, 1.0), metallic=0.55, roughness=0.35
    )
    mats["drip_pipe"] = make_material(
        "Mat_Drip_Pipe", (0.08, 0.09, 0.10, 1.0), metallic=0.0, roughness=0.55
    )
    mats["drip_led"] = make_material(
        "Mat_DripPump_LED", (0.04, 0.20, 0.12, 1.0), metallic=0.1, roughness=0.25,
        emission_color=(0.06, 0.90, 0.48, 1.0), emission_strength=0.0
    )
    mats["heater_orange"] = make_material(
        "Mat_Heater_Casing", (0.78, 0.24, 0.07, 1.0), metallic=0.35, roughness=0.40
    )
    mats["heater_coil"] = make_material(
        "Mat_HeaterGlow", (0.18, 0.14, 0.13, 1.0), metallic=0.6, roughness=0.45,
        emission_color=(1.0, 0.24, 0.02, 1.0), emission_strength=0.0
    )
    mats["brass"] = make_material(
        "Mat_Brass_Valve", (0.82, 0.63, 0.22, 1.0), metallic=0.88, roughness=0.28
    )
    mats["sensor_white"] = make_material(
        "Mat_Sensor_White", (0.94, 0.95, 0.97, 1.0), metallic=0.05, roughness=0.32
    )
    mats["sensor_led"] = make_material(
        "Mat_Sensor_LED", (0.05, 0.65, 0.90, 1.0), metallic=0.0, roughness=0.2,
        emission_color=(0.08, 0.80, 1.0, 1.0), emission_strength=2.2
    )
    return mats


# ---------------------------------------------------------------------------
# BMesh Primitives (Clean & Exact)
# ---------------------------------------------------------------------------
def add_box(bm, center, size, mat_index=0, rot_euler=None):
    sx, sy, sz = size
    mat = Matrix.Translation(Vector(center))
    if rot_euler is not None:
        mat = mat @ Euler(rot_euler, "XYZ").to_matrix().to_4x4()
    mat = mat @ Matrix.Diagonal(Vector((sx, sy, sz, 1.0)))
    res = bmesh.ops.create_cube(bm, size=1.0, matrix=mat)
    verts = res["verts"]
    for f in bm.faces:
        if all(v in verts for v in f.verts):
            f.material_index = mat_index
    return verts


def add_beam(bm, p1, p2, width=0.05, depth=0.05, mat_index=0):
    v1 = Vector(p1)
    v2 = Vector(p2)
    diff = v2 - v1
    length = diff.length
    if length < 1e-5:
        return
    mid = (v1 + v2) * 0.5
    quat = Vector((0.0, 0.0, 1.0)).rotation_difference(diff.normalized())
    mat = Matrix.Translation(mid) @ quat.to_matrix().to_4x4() @ Matrix.Diagonal(Vector((width, depth, length, 1.0)))
    res = bmesh.ops.create_cube(bm, size=1.0, matrix=mat)
    verts = res["verts"]
    for f in bm.faces:
        if all(v in verts for v in f.verts):
            f.material_index = mat_index


def add_cylinder(bm, p1, p2, radius, segments=12, mat_index=0, cap_ends=True):
    v1 = Vector(p1)
    v2 = Vector(p2)
    diff = v2 - v1
    length = diff.length
    if length < 1e-5:
        return
    mid = (v1 + v2) * 0.5
    quat = Vector((0.0, 0.0, 1.0)).rotation_difference(diff.normalized())
    mat = Matrix.Translation(mid) @ quat.to_matrix().to_4x4()
    res = bmesh.ops.create_cone(
        bm,
        cap_ends=cap_ends,
        cap_tris=False,
        segments=segments,
        radius1=radius,
        radius2=radius,
        depth=length,
        matrix=mat,
    )
    verts = res["verts"]
    for f in bm.faces:
        if all(v in verts for v in f.verts):
            f.material_index = mat_index
    return verts


def add_quad(bm, v0, v1, v2, v3, mat_index=0, thickness=0.0):
    pts = [Vector(v0), Vector(v1), Vector(v2), Vector(v3)]
    if thickness <= 0.0:
        bverts = [bm.verts.new(p) for p in pts]
        f = bm.faces.new(bverts)
        f.material_index = mat_index
        return
    # Thin extruded pane for clean double-sided rendering in glTF
    n = (pts[1] - pts[0]).cross(pts[3] - pts[0])
    if n.length < 1e-6:
        return
    n.normalize()
    half_t = thickness * 0.5
    front = [bm.verts.new(p + n * half_t) for p in pts]
    back = [bm.verts.new(p - n * half_t) for p in pts]
    faces = [
        bm.faces.new(front),
        bm.faces.new(list(reversed(back))),
    ]
    for i in range(4):
        ni = (i + 1) % 4
        faces.append(bm.faces.new([front[i], front[ni], back[ni], back[i]]))
    for f in faces:
        f.material_index = mat_index


def add_uv_quad(bm, v0, v1, v2, v3, mat_index=0):
    """Create a single-sided quad with exact (0,0)->(1,1) UVs for CanvasTexture mapping."""
    uv_layer = bm.loops.layers.uv.verify()
    pts = [Vector(v0), Vector(v1), Vector(v2), Vector(v3)]
    bverts = [bm.verts.new(p) for p in pts]
    f = bm.faces.new(bverts)
    f.material_index = mat_index
    uvs = [(0.0, 0.0), (1.0, 0.0), (1.0, 1.0), (0.0, 1.0)]
    for loop, uv in zip(f.loops, uvs):
        loop[uv_layer].uv = uv
    return f


def add_trapezoid_prism(bm, x_center, y0, y1, z0, z1, bot_w, top_w, mat_index=0):
    hw_b = bot_w * 0.5
    hw_t = top_w * 0.5
    v = [
        bm.verts.new((x_center - hw_b, y0, z0)),
        bm.verts.new((x_center + hw_b, y0, z0)),
        bm.verts.new((x_center + hw_t, y0, z1)),
        bm.verts.new((x_center - hw_t, y0, z1)),
        bm.verts.new((x_center - hw_b, y1, z0)),
        bm.verts.new((x_center + hw_b, y1, z0)),
        bm.verts.new((x_center + hw_t, y1, z1)),
        bm.verts.new((x_center - hw_t, y1, z1)),
    ]
    faces = [
        bm.faces.new([v[0], v[3], v[2], v[1]]),  # front
        bm.faces.new([v[4], v[5], v[6], v[7]]),  # back
        bm.faces.new([v[0], v[1], v[5], v[4]]),  # bottom
        bm.faces.new([v[3], v[7], v[6], v[2]]),  # top
        bm.faces.new([v[0], v[4], v[7], v[3]]),  # left
        bm.faces.new([v[1], v[2], v[6], v[5]]),  # right
    ]
    for f in faces:
        f.material_index = mat_index


# ---------------------------------------------------------------------------
# 1. Architecture Collection (ground_base, greenhouse_frame, greenhouse_glass)
# ---------------------------------------------------------------------------
def roof_z(x):
    """Exact height of 2-span Venlo roof at X in [-4, +4]."""
    if x <= 0.0:
        return RIDGE_Z - 0.5 * abs(x - (-2.0))
    return RIDGE_Z - 0.5 * abs(x - 2.0)


def build_architecture(col, mats):
    # --- 1A. ground_base ---
    bm_g = bmesh.new()
    # Exhibition dark slate plinth (mat 0)
    add_box(bm_g, (0.0, 0.0, -0.17), (11.6, 15.6, 0.30), mat_index=0)
    # Concrete apron slab (mat 1)
    add_box(bm_g, (0.0, 0.0, -0.01), (9.4, 13.4, 0.02), mat_index=1)
    # Bright agricultural ground cover inside greenhouse (mat 2)
    add_box(bm_g, (0.0, 0.0, 0.005), (7.86, 11.86, 0.01), mat_index=2)
    # Central concrete walkway aisle (mat 3)
    add_box(bm_g, (0.0, -0.25, 0.015), (1.36, 11.50, 0.016), mat_index=3)
    # Teal safety border stripes on walkway edges (mat 4)
    add_box(bm_g, (-0.70, -0.25, 0.017), (0.04, 11.50, 0.016), mat_index=4)
    add_box(bm_g, (0.70, -0.25, 0.017), (0.04, 11.50, 0.016), mat_index=4)

    # Perimeter concrete foundation curb (H=0.35m, T=0.16m, open at front doorway X in [-0.9, +0.9])
    curb_h = 0.35
    curb_t = 0.16
    add_box(bm_g, (-4.0, 0.0, curb_h * 0.5), (curb_t, 12.16, curb_h), mat_index=1)
    add_box(bm_g, (4.0, 0.0, curb_h * 0.5), (curb_t, 12.16, curb_h), mat_index=1)
    add_box(bm_g, (0.0, 6.0, curb_h * 0.5), (8.16, curb_t, curb_h), mat_index=1)
    # Front curb split left/right of sliding door
    add_box(bm_g, (-2.45, -6.0, curb_h * 0.5), (3.10, curb_t, curb_h), mat_index=1)
    add_box(bm_g, (2.45, -6.0, curb_h * 0.5), (3.10, curb_t, curb_h), mat_index=1)

    # Entrance stepping slabs in front of sliding door (Y in [-7.25, -6.10])
    add_box(bm_g, (0.0, -6.42, 0.012), (1.76, 0.52, 0.024), mat_index=3)
    add_box(bm_g, (0.0, -7.02, 0.010), (1.76, 0.52, 0.020), mat_index=3)

    # Architectural plinth edge trim & outer low green planter borders along X = +-5.15
    add_box(bm_g, (-5.15, 0.0, 0.04), (0.55, 13.4, 0.10), mat_index=5)
    add_box(bm_g, (5.15, 0.0, 0.04), (0.55, 13.4, 0.10), mat_index=5)
    for hy in (-5.0, -2.5, 0.0, 2.5, 5.0):
        add_box(bm_g, (-5.15, hy, 0.14), (0.42, 1.95, 0.14), mat_index=6)
        add_box(bm_g, (5.15, hy, 0.14), (0.42, 1.95, 0.14), mat_index=6)

    make_mesh_object(
        "ground_base", bm_g, col,
        mat=[
            mats["plinth"], mats["concrete"], mats["ground_mat"],
            mats["aisle"], mats["aisle_trim"], mats["device_dark"], mats["hedge_green"],
        ],
    )

    # --- 1B. greenhouse_frame ---
    bm_f = bmesh.new()
    # Perimeter galvanized columns (X = +-4.0 at every bay Y)
    for x in (-4.0, 4.0):
        for y in BAY_YS:
            add_beam(bm_f, (x, y, 0.34), (x, y, EAVE_Z), 0.10, 0.10, mat_index=0)

    # End-gable columns (Y = -6.0 and +6.0)
    # Front gable (Y = -6.0): door frame posts at +-0.90, central gutter post omitted? Wait: at gable ends X=0 can have a column!
    add_beam(bm_f, (0.0, -6.0, 2.38), (0.0, -6.0, EAVE_Z), 0.09, 0.09, mat_index=0)
    add_beam(bm_f, (0.0, 6.0, 0.34), (0.0, 6.0, EAVE_Z), 0.10, 0.10, mat_index=0)
    # Ridge gable columns at X = +-2.0, Y = +-6.0
    for rx in RIDGE_XS:
        add_beam(bm_f, (rx, -6.0, 0.34), (rx, -6.0, RIDGE_Z), 0.08, 0.08, mat_index=0)
        add_beam(bm_f, (rx, 6.0, 0.34), (rx, 6.0, RIDGE_Z), 0.08, 0.08, mat_index=0)

    # Interior open-web Venlo lattice trusses at Y = -3, 0, +3 (span X = -4 to +4, Z in [2.95, 3.20])
    # Supports the central valley gutter (X = 0) with NO center columns blocking the aisle!
    for y in (-3.0, 0.0, 3.0):
        add_beam(bm_f, (-4.0, y, 3.18), (4.0, y, 3.18), 0.07, 0.07, mat_index=0)
        add_beam(bm_f, (-4.0, y, 2.94), (4.0, y, 2.94), 0.06, 0.06, mat_index=0)
        # Truss verticals & diagonals
        n_diag = 16
        dx = 8.0 / n_diag
        for i in range(n_diag + 1):
            xi = -4.0 + i * dx
            add_beam(bm_f, (xi, y, 2.94), (xi, y, 3.18), 0.03, 0.03, mat_index=0)
            if i < n_diag:
                x_next = xi + dx
                if i % 2 == 0:
                    add_beam(bm_f, (xi, y, 2.94), (x_next, y, 3.18), 0.025, 0.025, mat_index=0)
                else:
                    add_beam(bm_f, (xi, y, 3.18), (x_next, y, 2.94), 0.025, 0.025, mat_index=0)

        # Roof gable rafters at truss lines
        for rx in RIDGE_XS:
            add_beam(bm_f, (rx - 2.0, y, EAVE_Z), (rx, y, RIDGE_Z), 0.06, 0.06, mat_index=0)
            add_beam(bm_f, (rx, y, RIDGE_Z), (rx + 2.0, y, EAVE_Z), 0.06, 0.06, mat_index=0)

    # Front & back gable rafters
    for y in (-6.0, 6.0):
        for rx in RIDGE_XS:
            add_beam(bm_f, (rx - 2.0, y, EAVE_Z), (rx, y, RIDGE_Z), 0.07, 0.07, mat_index=0)
            add_beam(bm_f, (rx, y, RIDGE_Z), (rx + 2.0, y, EAVE_Z), 0.07, 0.07, mat_index=0)

    # Longitudinal rain gutters (X = -4.0, 0.0, +4.0 at Z = 3.20) & Ridge beams (X = +-2.0 at Z = 4.20)
    for gx in (-4.0, 0.0, 4.0):
        add_box(bm_f, (gx, 0.0, EAVE_Z), (0.14, 12.16, 0.09), mat_index=1)
    for rx in RIDGE_XS:
        add_box(bm_f, (rx, 0.0, RIDGE_Z), (0.09, 12.14, 0.09), mat_index=1)

    # Side wall horizontal transoms & aluminum glazing mullions (every 1.5m along Y)
    for x in (-4.0, 4.0):
        add_beam(bm_f, (x, -6.0, 1.75), (x, 6.0, 1.75), 0.05, 0.05, mat_index=1)
        for i in range(9):
            yi = -6.0 + i * 1.5
            add_beam(bm_f, (x, yi, 0.35), (x, yi, EAVE_Z), 0.045, 0.045, mat_index=1)

    # Roof aluminum glazing bars every 1.0m along Y
    for i in range(13):
        yi = -6.0 + i * 1.0
        for rx in RIDGE_XS:
            add_beam(bm_f, (rx - 2.0, yi, EAVE_Z), (rx, yi, RIDGE_Z), 0.036, 0.036, mat_index=1)
            add_beam(bm_f, (rx, yi, RIDGE_Z), (rx + 2.0, yi, EAVE_Z), 0.036, 0.036, mat_index=1)

    # Roof mid-slope purlins on vent boundaries (dx_from_ridge = 1.15 * cos(ROOF_ANGLE) = 1.0286)
    dx_vent = 1.15 * math.cos(ROOF_ANGLE)
    dz_vent = 1.15 * math.sin(ROOF_ANGLE)
    # Bay 1 [-3, 0]: left_1 on (-2.0 -> 0.0) slope; right_1 on (0.0 -> +2.0) slope
    add_beam(bm_f, (-2.0 + dx_vent, -3.0, RIDGE_Z - dz_vent), (-2.0 + dx_vent, 0.0, RIDGE_Z - dz_vent), 0.045, 0.045, mat_index=1)
    add_beam(bm_f, (2.0 - dx_vent, -3.0, RIDGE_Z - dz_vent), (2.0 - dx_vent, 0.0, RIDGE_Z - dz_vent), 0.045, 0.045, mat_index=1)
    # Bay 2 [0, +3]: left_2 on (-4.0 -> -2.0) slope; right_2 on (+2.0 -> +4.0) slope
    add_beam(bm_f, (-2.0 - dx_vent, 0.0, RIDGE_Z - dz_vent), (-2.0 - dx_vent, 3.0, RIDGE_Z - dz_vent), 0.045, 0.045, mat_index=1)
    add_beam(bm_f, (2.0 + dx_vent, 0.0, RIDGE_Z - dz_vent), (2.0 + dx_vent, 3.0, RIDGE_Z - dz_vent), 0.045, 0.045, mat_index=1)

    # Front gable (Y = -6.0): horizontal transoms & sliding double door frame
    add_beam(bm_f, (-4.0, -6.0, 2.38), (4.0, -6.0, 2.38), 0.08, 0.08, mat_index=1)
    add_beam(bm_f, (-4.0, -6.0, 1.75), (-0.90, -6.0, 1.75), 0.045, 0.045, mat_index=1)
    add_beam(bm_f, (0.90, -6.0, 1.75), (4.0, -6.0, 1.75), 0.045, 0.045, mat_index=1)
    # Door jambs & sliding leaf frames (open look or sleek closed glass double door)
    add_beam(bm_f, (-0.90, -6.0, 0.02), (-0.90, -6.0, 2.38), 0.07, 0.07, mat_index=1)
    add_beam(bm_f, (0.90, -6.0, 0.02), (0.90, -6.0, 2.38), 0.07, 0.07, mat_index=1)
    # Door top sliding rail
    add_box(bm_f, (0.0, -6.05, 2.42), (3.4, 0.06, 0.07), mat_index=0)
    # Two sliding door leaves slightly parted (-0.75m open gap or neatly closed with central stile)
    # Let's leave door leaves parted slightly (left leaf [-1.45..-0.55], right leaf [0.55..1.45]) for crisp indoor invitation!
    for sign in (-1.0, 1.0):
        x_in = sign * 0.52
        x_out = sign * 1.42
        add_beam(bm_f, (x_in, -6.03, 0.03), (x_in, -6.03, 2.34), 0.045, 0.045, mat_index=1)
        add_beam(bm_f, (x_out, -6.03, 0.03), (x_out, -6.03, 2.34), 0.045, 0.045, mat_index=1)
        add_beam(bm_f, (x_in, -6.03, 0.04), (x_out, -6.03, 0.04), 0.045, 0.045, mat_index=1)
        add_beam(bm_f, (x_in, -6.03, 2.33), (x_out, -6.03, 2.33), 0.045, 0.045, mat_index=1)
        # Door handle
        add_beam(bm_f, (sign * 0.60, -6.08, 0.98), (sign * 0.60, -6.08, 1.32), 0.022, 0.022, mat_index=0)

    # Back gable (Y = +6.0): horizontal framing & cutouts for 2 exhaust fans at (+-2.0, 6.0, 1.80) [1.10x1.10]
    add_beam(bm_f, (-4.0, 6.0, 1.25), (4.0, 6.0, 1.25), 0.055, 0.055, mat_index=1)
    add_beam(bm_f, (-4.0, 6.0, 2.35), (4.0, 6.0, 2.35), 0.055, 0.055, mat_index=1)
    for fx in (-2.0, 2.0):
        add_beam(bm_f, (fx - 0.55, 6.0, 0.35), (fx - 0.55, 6.0, EAVE_Z), 0.055, 0.055, mat_index=1)
        add_beam(bm_f, (fx + 0.55, 6.0, 0.35), (fx + 0.55, 6.0, EAVE_Z), 0.055, 0.055, mat_index=1)

    make_mesh_object("greenhouse_frame", bm_f, col, mat=[mats["steel"], mats["aluminum"]])

    # --- 1C. greenhouse_glass (Dedicated mesh with genuine cutouts for 4 roof vents & 2 back fans!) ---
    bm_gl = bmesh.new()
    gt = 0.012

    # Side walls (X = -4.0 and +4.0, Z in [0.35, 3.20])
    for x in (-4.0, 4.0):
        add_quad(
            bm_gl,
            (x, -6.0, 0.35), (x, 6.0, 0.35), (x, 6.0, EAVE_Z), (x, -6.0, EAVE_Z),
            mat_index=0, thickness=gt,
        )

    # Front gable glass (Y = -6.0): left/right of door, transom above door, and two triangular gable peaks
    add_quad(bm_gl, (-4.0, -6.0, 0.35), (-0.90, -6.0, 0.35), (-0.90, -6.0, 2.38), (-4.0, -6.0, 2.38), 0, gt)
    add_quad(bm_gl, (0.90, -6.0, 0.35), (4.0, -6.0, 0.35), (4.0, -6.0, 2.38), (0.90, -6.0, 2.38), 0, gt)
    add_quad(bm_gl, (-4.0, -6.0, 2.38), (4.0, -6.0, 2.38), (4.0, -6.0, EAVE_Z), (-4.0, -6.0, EAVE_Z), 0, gt)
    # Sliding door panes
    for sign in (-1.0, 1.0):
        x0 = min(sign * 0.52, sign * 1.42)
        x1 = max(sign * 0.52, sign * 1.42)
        add_quad(bm_gl, (x0, -6.03, 0.05), (x1, -6.03, 0.05), (x1, -6.03, 2.32), (x0, -6.03, 2.32), 0, gt)

    # Back gable glass (Y = +6.0) with HOLLOW 1.10x1.10 cutouts around (-2.0, 1.80) and (+2.0, 1.80)
    # Lower strip Z in [0.35, 1.25]
    add_quad(bm_gl, (-4.0, 6.0, 0.35), (4.0, 6.0, 0.35), (4.0, 6.0, 1.25), (-4.0, 6.0, 1.25), 0, gt)
    # Upper strip Z in [2.35, 3.20]
    add_quad(bm_gl, (-4.0, 6.0, 2.35), (4.0, 6.0, 2.35), (4.0, 6.0, EAVE_Z), (-4.0, 6.0, EAVE_Z), 0, gt)
    # Mid band Z in [1.25, 2.35] split around fan openings
    for x0, x1 in ((-4.0, -2.55), (-1.45, 1.45), (2.55, 4.0)):
        add_quad(bm_gl, (x0, 6.0, 1.25), (x1, 6.0, 1.25), (x1, 6.0, 2.35), (x0, 6.0, 2.35), 0, gt)

    # Gable triangles (front & back)
    for y in (-6.0, 6.0):
        for rx in RIDGE_XS:
            v0 = bm_gl.verts.new((rx - 2.0, y, EAVE_Z))
            v1 = bm_gl.verts.new((rx + 2.0, y, EAVE_Z))
            v2 = bm_gl.verts.new((rx, y, RIDGE_Z))
            f = bm_gl.faces.new([v0, v1, v2])
            f.material_index = 0

    # Roof glass bay-by-bay with exact cutouts for the 4 roof vents!
    vent_cutouts = {
        (1, "left_east"): -2.0 + dx_vent,
        (1, "right_west"): 2.0 - dx_vent,
        (2, "left_west"): -2.0 - dx_vent,
        (2, "right_east"): 2.0 + dx_vent,
    }
    slopes = [
        ("left_west", -4.0, -2.0, EAVE_Z, RIDGE_Z),
        ("left_east", -2.0, 0.0, RIDGE_Z, EAVE_Z),
        ("right_west", 0.0, 2.0, EAVE_Z, RIDGE_Z),
        ("right_east", 2.0, 4.0, RIDGE_Z, EAVE_Z),
    ]
    for b_idx in range(4):
        y0, y1 = BAY_YS[b_idx], BAY_YS[b_idx + 1]
        for s_name, x_a, x_b, z_a, z_b in slopes:
            cut_x = vent_cutouts.get((b_idx, s_name))
            if cut_x is None:
                add_quad(bm_gl, (x_a, y0, z_a), (x_b, y0, z_b), (x_b, y1, z_b), (x_a, y1, z_a), 0, gt)
            else:
                # Keep only the LOWER glass portion (away from ridge)
                if s_name in ("left_east", "right_east"):
                    # Ridge is at x_a, eave is at x_b -> keep [cut_x .. x_b]
                    z_cut = roof_z(cut_x)
                    add_quad(bm_gl, (cut_x, y0, z_cut), (x_b, y0, z_b), (x_b, y1, z_b), (cut_x, y1, z_cut), 0, gt)
                else:
                    # Eave is at x_a, ridge is at x_b -> keep [x_a .. cut_x]
                    z_cut = roof_z(cut_x)
                    add_quad(bm_gl, (x_a, y0, z_a), (cut_x, y0, z_cut), (cut_x, y1, z_cut), (x_a, y1, z_a), 0, gt)

    make_mesh_object("greenhouse_glass", bm_gl, col, mat=mats["glass"])


# ---------------------------------------------------------------------------
# 2. Elevated Soilless Strawberry Cultivation (02_Strawberry_Cultivation)
# ---------------------------------------------------------------------------
def add_strawberry_plant_to_bm(bm, px, py, pz, side_bias, plant_idx):
    """
    Build one lush stylized low-poly strawberry plant at (px, py, pz) on the trough.
    Materials on the combined plants mesh:
      0 = leaf, 1 = leaf_dark, 2 = petal, 3 = flower_center, 4 = berry, 5 = berry_pink
    """
    # 7 two-tier leaves (4 outer arching mature leaves + 3 inner upright young leaves)
    base_yaw = plant_idx * 1.17 + random.uniform(-0.2, 0.2)
    for tier, count, r_len, r_pitch in ((0, 4, (0.12, 0.16), (0.32, 0.56)), (1, 3, (0.075, 0.105), (0.68, 0.92))):
        for li in range(count):
            ang = base_yaw + tier * 0.65 + li * (2.0 * math.pi / count) + random.uniform(-0.16, 0.16)
            pitch = random.uniform(*r_pitch)
            leaf_len = random.uniform(*r_len)
            leaf_w = leaf_len * 0.46
            mat_idx = 0 if (li + tier) % 2 == 0 else 1

            dx = math.cos(ang)
            dy = math.sin(ang)
            perp_x = -dy
            perp_y = dx

            p0 = Vector((px + dx * 0.012, py + dy * 0.012, pz + 0.01))
            p_mid = p0 + Vector((dx * leaf_len * 0.55, dy * leaf_len * 0.55, leaf_len * pitch * 0.62))
            p_tip = p0 + Vector((dx * leaf_len, dy * leaf_len, leaf_len * pitch * (0.16 if tier == 0 else 0.45)))

            v_base = bm.verts.new(p0)
            v_l = bm.verts.new(p_mid + Vector((perp_x * leaf_w, perp_y * leaf_w, 0.012)))
            v_r = bm.verts.new(p_mid - Vector((perp_x * leaf_w, perp_y * leaf_w, 0.012)))
            v_tip = bm.verts.new(p_tip)
            f1 = bm.faces.new([v_base, v_r, v_tip, v_l])
            f1.material_index = mat_idx

    # 1-2 white 5-petal flowers with yellow center
    n_flowers = 2 if plant_idx % 3 == 0 else 1
    for fi in range(n_flowers):
        fang = base_yaw + 0.5 + fi * 2.1
        fx = px + math.cos(fang) * 0.075
        fy = py + math.sin(fang) * 0.075
        fz = pz + 0.105 + fi * 0.018
        add_beam(bm, (px, py, pz + 0.01), (fx, fy, fz), 0.007, 0.007, mat_index=1)
        res_c = bmesh.ops.create_icosphere(
            bm, subdivisions=1, radius=0.012, matrix=Matrix.Translation((fx, fy, fz + 0.004))
        )
        for f in bm.faces:
            if all(v in res_c["verts"] for v in f.verts):
                f.material_index = 3
        for pi in range(5):
            pa = pi * (2.0 * math.pi / 5.0)
            px_d = math.cos(pa) * 0.023
            py_d = math.sin(pa) * 0.023
            res_p = bmesh.ops.create_cube(
                bm,
                size=1.0,
                matrix=(
                    Matrix.Translation((fx + px_d, fy + py_d, fz))
                    @ Euler((0.0, 0.0, pa), "XYZ").to_matrix().to_4x4()
                    @ Matrix.Diagonal(Vector((0.022, 0.014, 0.004, 1.0)))
                ),
            )
            for f in bm.faces:
                if all(v in res_p["verts"] for v in f.verts):
                    f.material_index = 2

    # 2-3 hanging fruit stems draping over BOTH sides (+X and -X) of the white elevated trough
    sides = (-1.0, 1.0, -1.0 if plant_idx % 2 == 0 else 1.0)
    for si, side in enumerate(sides):
        if si == 2 and plant_idx % 2 == 1:
            continue  # alternate 2 and 3 hanging clusters per plant
        y_off = random.uniform(-0.075, 0.075)
        stem_top = Vector((px + side * 0.14, py + y_off, pz + 0.055))
        rim_pt = Vector((px + side * 0.215, py + y_off, pz + 0.02))
        hang_pt = Vector((px + side * 0.235, py + y_off, pz - random.uniform(0.08, 0.16)))

        add_beam(bm, (px, py, pz + 0.01), stem_top, 0.007, 0.007, mat_index=1)
        add_beam(bm, stem_top, rim_pt, 0.006, 0.006, mat_index=1)
        add_beam(bm, rim_pt, hang_pt, 0.006, 0.006, mat_index=1)

        # Occasional coral-pink ripening berry alongside ripe crimson strawberries
        is_ripening = (si == 2 and plant_idx % 4 == 0)
        berry_mat_idx = 5 if is_ripening else 4
        berry_r = random.uniform(0.024, 0.031) if is_ripening else random.uniform(0.029, 0.037)
        berry_h = berry_r * 1.9
        res_b1 = bmesh.ops.create_cone(
            bm,
            cap_ends=True,
            cap_tris=True,
            segments=8,
            radius1=berry_r,
            radius2=berry_r * 0.65,
            depth=berry_h * 0.35,
            matrix=Matrix.Translation(hang_pt - Vector((0.0, 0.0, berry_h * 0.18))),
        )
        res_b2 = bmesh.ops.create_cone(
            bm,
            cap_ends=True,
            cap_tris=True,
            segments=8,
            radius1=berry_r * 0.20,
            radius2=berry_r,
            depth=berry_h * 0.68,
            matrix=Matrix.Translation(hang_pt - Vector((0.0, 0.0, berry_h * 0.68))),
        )
        for res_part in (res_b1, res_b2):
            for f in bm.faces:
                if all(v in res_part["verts"] for v in f.verts):
                    f.material_index = berry_mat_idx

        res_cap = bmesh.ops.create_cone(
            bm,
            cap_ends=True,
            cap_tris=True,
            segments=6,
            radius1=berry_r * 0.95,
            radius2=berry_r * 0.25,
            depth=0.012,
            matrix=Matrix.Translation(hang_pt + Vector((0.0, 0.0, 0.004))),
        )
        for f in bm.faces:
            if all(v in res_cap["verts"] for v in f.verts):
                f.material_index = 0


def build_cultivation(col, mats):
    parent = create_empty("strawberry_beds", col)

    bm_troughs = bmesh.new()   # 0: steel, 1: trough_white, 2: coco_coir
    bm_plants = bmesh.new()    # 0: leaf, 1: leaf_dark, 2: petal, 3: center, 4: berry

    y_start = -4.40
    y_end = 4.40
    n_stands = 6
    n_plants_per_row = 18

    for row_idx, rx in enumerate(ROW_XS):
        # 6 galvanized steel H-frame stands
        for si in range(n_stands):
            sy = y_start + 0.15 + si * ((y_end - y_start - 0.30) / (n_stands - 1))
            add_beam(bm_troughs, (rx - 0.16, sy, 0.01), (rx - 0.14, sy, 0.90), 0.032, 0.032, mat_index=0)
            add_beam(bm_troughs, (rx + 0.16, sy, 0.01), (rx + 0.14, sy, 0.90), 0.032, 0.032, mat_index=0)
            add_beam(bm_troughs, (rx - 0.15, sy, 0.38), (rx + 0.15, sy, 0.38), 0.028, 0.028, mat_index=0)
            add_beam(bm_troughs, (rx - 0.16, sy, 0.89), (rx + 0.16, sy, 0.89), 0.032, 0.032, mat_index=0)

        # White trapezoidal PVC elevated trough (Z in [0.90, 1.10])
        add_trapezoid_prism(bm_troughs, rx, y_start, y_end, 0.90, 1.10, 0.24, 0.36, mat_index=1)
        # End-cap rims & drainage gutter below trough
        add_box(bm_troughs, (rx, y_start, 1.00), (0.37, 0.03, 0.21), mat_index=1)
        add_box(bm_troughs, (rx, y_end, 1.00), (0.37, 0.03, 0.21), mat_index=1)
        add_box(bm_troughs, (rx, 0.0, 0.86), (0.08, y_end - y_start, 0.03), mat_index=0)

        # Dark brown coco-coir substrate filling top of trough (Z = 1.07..1.105)
        add_box(bm_troughs, (rx, 0.0, 1.088), (0.32, y_end - y_start - 0.04, 0.035), mat_index=2)

        # 18 strawberry plants evenly staggered along the trough
        for pi in range(n_plants_per_row):
            py = (y_start + 0.24) + pi * ((y_end - y_start - 0.48) / (n_plants_per_row - 1))
            px_jitter = random.uniform(-0.04, 0.04)
            add_strawberry_plant_to_bm(bm_plants, rx + px_jitter, py, 1.105, 1.0, row_idx * 100 + pi)

    make_mesh_object(
        "strawberry_troughs", bm_troughs, col,
        mat=[mats["steel"], mats["trough_white"], mats["coco_coir"]],
        parent=parent,
    )
    make_mesh_object(
        "strawberry_plants", bm_plants, col,
        mat=[
            mats["leaf"], mats["leaf_dark"], mats["petal"],
            mats["flower_center"], mats["berry"], mats["berry_pink"],
        ],
        parent=parent,
    )


# ---------------------------------------------------------------------------
# 3. Controllable Devices (03_Controllable_Devices) — Exact Contract Nodes
# ---------------------------------------------------------------------------
def build_devices(col, mats):
    # === 3A. grow_light (4 suspended LED horticultural bars) ===
    gl_parent = create_empty("grow_light", col)
    for idx, rx in enumerate(ROW_XS, start=1):
        # Housing + suspension wires
        bm_f = bmesh.new()
        add_box(bm_f, (rx, 0.0, 2.27), (0.14, 8.4, 0.045), mat_index=0)
        # End caps & cooling fins
        for yy in (-3.6, -1.2, 1.2, 3.6):
            add_box(bm_f, (rx, yy, 2.295), (0.15, 0.04, 0.02), mat_index=0)
            # Thin suspension wires up to Z=3.20 / roof truss height
            z_top = min(EAVE_Z, roof_z(rx))
            add_cylinder(bm_f, (rx - 0.05, yy, 2.29), (rx - 0.05, yy, z_top), 0.004, segments=6, mat_index=1)
            add_cylinder(bm_f, (rx + 0.05, yy, 2.29), (rx + 0.05, yy, z_top), 0.004, segments=6, mat_index=1)
        make_mesh_object(
            f"grow_light_frame_{idx}", bm_f, col,
            mat=[mats["device_dark"], mats["steel"]],
            parent=gl_parent,
        )

        # Emissive downward LED strip
        bm_b = bmesh.new()
        add_box(bm_b, (rx, 0.0, 2.242), (0.095, 8.28, 0.015), mat_index=0)
        make_mesh_object(
            f"grow_light_bulb_{idx}", bm_b, col,
            mat=mats["grow_light"],
            parent=gl_parent,
        )

    # === 3B. exhaust_fan (2 industrial square fans at back gable (-2.0, 5.95, 1.80) & (+2.0, 5.95, 1.80)) ===
    ef_parent = create_empty("exhaust_fan", col)
    for idx, fx in enumerate((-2.0, 2.0), start=1):
        center = (fx, 5.95, 1.80)
        # Static frame
        bm_ef = bmesh.new()
        # Outer square shroud 1.10 x 1.10 x 0.34
        add_box(bm_ef, (fx, 5.95, 1.80 + 0.51), (1.10, 0.34, 0.08), mat_index=0)
        add_box(bm_ef, (fx, 5.95, 1.80 - 0.51), (1.10, 0.34, 0.08), mat_index=0)
        add_box(bm_ef, (fx - 0.51, 5.95, 1.80), (0.08, 0.34, 0.94), mat_index=0)
        add_box(bm_ef, (fx + 0.51, 5.95, 1.80), (0.08, 0.34, 0.94), mat_index=0)
        # Circular duct ring built from 16 segments
        n_ring = 16
        r_ring = 0.47
        for i in range(n_ring):
            a0 = i * (2.0 * math.pi / n_ring)
            a1 = (i + 1) * (2.0 * math.pi / n_ring)
            p0 = (fx + math.cos(a0) * r_ring, 5.95, 1.80 + math.sin(a0) * r_ring)
            p1 = (fx + math.cos(a1) * r_ring, 5.95, 1.80 + math.sin(a1) * r_ring)
            add_beam(bm_ef, p0, p1, 0.04, 0.16, mat_index=1)
        # 4 motor mounting struts & rear motor pod
        for a_deg in (45, 135, 225, 315):
            ar = math.radians(a_deg)
            add_beam(
                bm_ef,
                (fx, 5.90, 1.80),
                (fx + math.cos(ar) * 0.46, 5.90, 1.80 + math.sin(ar) * 0.46),
                0.02, 0.02, mat_index=1,
            )
        add_cylinder(bm_ef, (fx, 5.83, 1.80), (fx, 6.00, 1.80), 0.10, segments=12, mat_index=1)
        # Protective front grille bars
        for z_off in (-0.32, -0.16, 0.0, 0.16, 0.32):
            add_beam(bm_ef, (fx - 0.47, 5.79, 1.80 + z_off), (fx + 0.47, 5.79, 1.80 + z_off), 0.01, 0.01, mat_index=1)

        make_mesh_object(
            f"exhaust_fan_frame_{idx}", bm_ef, col,
            mat=[mats["steel"], mats["device_dark"]],
            parent=ef_parent,
        )

        # Rotating 6-blade rotor — local coordinates centered at (0,0,0), placed at exact fan center!
        bm_bl = bmesh.new()
        add_cylinder(bm_bl, (0.0, -0.04, 0.0), (0.0, 0.05, 0.0), 0.085, segments=12, mat_index=0)
        for bi in range(6):
            ba = bi * (2.0 * math.pi / 6.0)
            # Blade angled 28 deg around radial axis so airflow pushes along +-Y
            m_blade = (
                Matrix.Rotation(ba, 4, "Y")
                @ Matrix.Translation((0.26, 0.0, 0.0))
                @ Matrix.Rotation(math.radians(28.0), 4, "X")
                @ Matrix.Diagonal(Vector((0.36, 0.012, 0.12, 1.0)))
            )
            res = bmesh.ops.create_cube(bm_bl, size=1.0, matrix=m_blade)
            for f in bm_bl.faces:
                if all(v in res["verts"] for v in f.verts):
                    f.material_index = 0

        make_mesh_object(
            f"exhaust_fan_blades_{idx}", bm_bl, col,
            mat=mats["fan_blade"],
            location=center,
            rotation=(0.0, 0.0, 0.0),
            parent=ef_parent,
        )

    # === 3C. roof_vent (4 ridge-hinged skylight vents; Origin on exact ridge hinge line!) ===
    rv_parent = create_empty("roof_vent", col)
    vent_specs = [
        # (name, ridge_x, bay_center_y, slope_dir_x (+1 east / -1 west), open_blender_y_deg, open_three_z_deg)
        ("roof_vent_left_1", -2.0, -1.5, +1.0, -38.0, 38.0),
        ("roof_vent_left_2", -2.0, +1.5, -1.0, +38.0, -38.0),
        ("roof_vent_right_1", +2.0, -1.5, -1.0, +38.0, -38.0),
        ("roof_vent_right_2", +2.0, +1.5, +1.0, -38.0, 38.0),
    ]
    dx_v = 1.15 * math.cos(ROOF_ANGLE) * 1.0
    dz_v = -1.15 * math.sin(ROOF_ANGLE)
    half_vy = 1.46  # total length 2.92m inside 3.0m bay

    for vname, rx, cy, sdir, b_deg, t_deg in vent_specs:
        bm_v = bmesh.new()
        # Local coordinates relative to hinge origin (rx, cy, RIDGE_Z)
        x_end = sdir * dx_v
        z_end = dz_v
        # Aluminum sash perimeter bars (mat 0)
        add_beam(bm_v, (0.0, -half_vy, 0.015), (0.0, half_vy, 0.015), 0.045, 0.045, mat_index=0)
        add_beam(bm_v, (x_end, -half_vy, z_end + 0.015), (x_end, half_vy, z_end + 0.015), 0.045, 0.045, mat_index=0)
        for y_bar in (-half_vy, -0.48, 0.48, half_vy):
            add_beam(bm_v, (0.0, y_bar, 0.015), (x_end, y_bar, z_end + 0.015), 0.040, 0.040, mat_index=0)
        # Glass pane inside sash (mat 1)
        add_quad(
            bm_v,
            (sdir * 0.03, -half_vy + 0.03, 0.015 - 0.03 * 0.5),
            (x_end - sdir * 0.03, -half_vy + 0.03, z_end + 0.015 + 0.03 * 0.5),
            (x_end - sdir * 0.03, half_vy - 0.03, z_end + 0.015 + 0.03 * 0.5),
            (sdir * 0.03, half_vy - 0.03, 0.015 - 0.03 * 0.5),
            mat_index=1,
            thickness=0.012,
        )
        v_obj = make_mesh_object(
            vname, bm_v, col,
            mat=[mats["aluminum"], mats["glass"]],
            location=(rx, cy, RIDGE_Z),
            rotation=(0.0, 0.0, 0.0),
            parent=rv_parent,
        )
        v_obj["open_angle_deg_blender_y"] = b_deg
        v_obj["open_angle_deg_three_z"] = t_deg

    # === 3D. drip_pump (Water tank + pump body + LED + manifold & row drip tubes) ===
    dp_parent = create_empty("drip_pump", col)

    # Water tank + centrifugal pump body
    bm_dp = bmesh.new()
    # Steel tank stand at (-3.35, 5.20, 0.0)
    add_box(bm_dp, (-3.35, 5.20, 0.06), (0.86, 0.86, 0.10), mat_index=2)
    # Translucent blue cylindrical water tank (mat 0)
    add_cylinder(bm_dp, (-3.35, 5.20, 0.11), (-3.35, 5.20, 1.48), 0.39, segments=16, mat_index=0)
    # Black tank cap & sight band (mat 2)
    add_cylinder(bm_dp, (-3.35, 5.20, 1.48), (-3.35, 5.20, 1.54), 0.14, segments=12, mat_index=2)
    add_cylinder(bm_dp, (-3.35, 5.20, 0.78), (-3.35, 5.20, 0.82), 0.398, segments=16, mat_index=2)

    # Pump skid & horizontal centrifugal motor at (-2.50, 5.20, 0.0)
    add_box(bm_dp, (-2.48, 5.20, 0.06), (0.62, 0.42, 0.10), mat_index=2)
    add_cylinder(bm_dp, (-2.38, 5.20, 0.25), (-2.12, 5.20, 0.25), 0.13, segments=14, mat_index=1)  # motor
    add_cylinder(bm_dp, (-2.58, 5.20, 0.25), (-2.40, 5.20, 0.25), 0.15, segments=14, mat_index=1)  # volute
    # Brass pressure gauge & intake pipe from tank
    add_cylinder(bm_dp, (-2.96, 5.20, 0.25), (-2.58, 5.20, 0.25), 0.032, segments=10, mat_index=3)
    add_cylinder(bm_dp, (-2.50, 5.20, 0.38), (-2.50, 5.20, 0.56), 0.025, segments=10, mat_index=3)
    add_cylinder(bm_dp, (-2.50, 5.18, 0.60), (-2.50, 5.22, 0.60), 0.055, segments=12, mat_index=3)
    # Control box mounted next to pump
    add_box(bm_dp, (-2.12, 5.20, 0.48), (0.14, 0.22, 0.24), mat_index=2)

    make_mesh_object(
        "drip_pump_body", bm_dp, col,
        mat=[mats["tank_blue"], mats["pump_teal"], mats["device_dark"], mats["brass"]],
        smooth=True,
        parent=dp_parent,
    )

    # Pump status LED indicator
    bm_led = bmesh.new()
    add_cylinder(bm_led, (-2.12, 5.20, 0.60), (-2.12, 5.20, 0.68), 0.036, segments=12, mat_index=0)
    make_mesh_object("drip_pump_led", bm_led, col, mat=mats["drip_led"], smooth=True, parent=dp_parent)

    # Drip manifold + 4 black micro-drip lines running along all 4 strawberry troughs
    bm_pipes = bmesh.new()
    # Rise from pump to manifold along Y = 4.65, Z = 0.55
    add_cylinder(bm_pipes, (-2.50, 5.20, 0.45), (-2.50, 4.65, 0.45), 0.025, segments=8, mat_index=0)
    add_cylinder(bm_pipes, (-2.98, 4.65, 0.45), (2.98, 4.65, 0.45), 0.024, segments=8, mat_index=0)
    for rx in ROW_XS:
        # Riser to trough center Z=1.105
        add_cylinder(bm_pipes, (rx, 4.65, 0.45), (rx, 4.40, 1.115), 0.015, segments=8, mat_index=0)
        # Main black drip line down the center of the coco-coir trough
        add_cylinder(bm_pipes, (rx, -4.35, 1.115), (rx, 4.40, 1.115), 0.012, segments=8, mat_index=0)
    make_mesh_object("drip_pipes", bm_pipes, col, mat=mats["drip_pipe"], parent=dp_parent)

    # === 3E. heater (2 industrial hot-air fan heaters with glowing coil bars) ===
    ht_parent = create_empty("heater", col)
    heater_spots = [
        # (idx, location, yaw_deg pointing toward greenhouse center)
        (1, (3.25, 5.05, 0.0), -135.0),
        (2, (-3.25, -5.05, 0.0), 45.0),
    ]
    for idx, loc, yaw_deg in heater_spots:
        yaw_rad = math.radians(yaw_deg)
        # Heater body in local coordinates centered at floor (0,0,0), facing +X
        bm_hb = bmesh.new()
        # Tubular steel stand
        add_box(bm_hb, (0.0, -0.22, 0.03), (0.50, 0.04, 0.04), mat_index=0)
        add_box(bm_hb, (0.0, 0.22, 0.03), (0.50, 0.04, 0.04), mat_index=0)
        add_beam(bm_hb, (-0.18, -0.22, 0.03), (-0.18, -0.22, 0.36), 0.035, 0.035, mat_index=0)
        add_beam(bm_hb, (-0.18, 0.22, 0.03), (-0.18, 0.22, 0.36), 0.035, 0.035, mat_index=0)
        add_beam(bm_hb, (0.18, -0.22, 0.03), (0.18, -0.22, 0.36), 0.035, 0.035, mat_index=0)
        add_beam(bm_hb, (0.18, 0.22, 0.03), (0.18, 0.22, 0.36), 0.035, 0.035, mat_index=0)
        # Cylindrical/box industrial orange-red casing (mat 1)
        add_box(bm_hb, (0.0, 0.0, 0.42), (0.54, 0.44, 0.42), mat_index=1)
        # Top handle & front louver shroud (wider spacing so glowing coil reads cleanly)
        add_box(bm_hb, (0.0, 0.0, 0.67), (0.30, 0.04, 0.05), mat_index=0)
        add_box(bm_hb, (0.275, 0.0, 0.42), (0.03, 0.38, 0.36), mat_index=0)
        for lz in (0.30, 0.42, 0.54):
            add_box(bm_hb, (0.295, 0.0, lz), (0.018, 0.34, 0.014), mat_index=0)

        make_mesh_object(
            f"heater_body_{idx}", bm_hb, col,
            mat=[mats["device_dark"], mats["heater_orange"]],
            location=loc,
            rotation=(0.0, 0.0, yaw_rad),
            parent=ht_parent,
        )

        # Glowing inner heating coil grid visible cleanly through louvers
        bm_hc = bmesh.new()
        for cz in (0.34, 0.39, 0.45, 0.50):
            add_cylinder(bm_hc, (0.278, -0.15, cz), (0.278, 0.15, cz), 0.016, segments=8, mat_index=0)
        make_mesh_object(
            f"heater_coil_{idx}", bm_hc, col,
            mat=mats["heater_coil"],
            location=loc,
            rotation=(0.0, 0.0, yaw_rad),
            parent=ht_parent,
        )


# ---------------------------------------------------------------------------
# 4. IoT Sensors (04_IoT_Sensors)
# ---------------------------------------------------------------------------
def build_sensors(col, mats):
    # Suspended louvered white radiation shield at center (0, 0, 2.05)
    bm_sh = bmesh.new()
    add_cylinder(bm_sh, (0.0, 0.0, 2.18), (0.0, 0.0, 2.94), 0.012, segments=8, mat_index=1)
    for zi in range(5):
        z = 1.96 + zi * 0.05
        add_cylinder(bm_sh, (0.0, 0.0, z), (0.0, 0.0, z + 0.025), 0.105, segments=14, mat_index=0)
    add_cylinder(bm_sh, (0.0, 0.0, 1.94), (0.0, 0.0, 2.18), 0.065, segments=12, mat_index=1)
    # Cyan status indicator ring
    add_cylinder(bm_sh, (0.0, 0.0, 1.92), (0.0, 0.0, 1.94), 0.045, segments=12, mat_index=2)
    make_mesh_object(
        "sensor_hub", bm_sh, col,
        mat=[mats["sensor_white"], mats["device_dark"], mats["sensor_led"]],
        smooth=True,
    )

    # Soil moisture probe in Row 2 at (-1.30, -2.20, 1.08)
    bm_ss = bmesh.new()
    sx, sy, sz = -1.30, -2.20, 1.09
    add_cylinder(bm_ss, (sx - 0.018, sy, sz - 0.09), (sx - 0.018, sy, sz + 0.02), 0.004, segments=6, mat_index=1)
    add_cylinder(bm_ss, (sx + 0.018, sy, sz - 0.09), (sx + 0.018, sy, sz + 0.02), 0.004, segments=6, mat_index=1)
    add_box(bm_ss, (sx, sy, sz + 0.055), (0.075, 0.045, 0.065), mat_index=0)
    add_cylinder(bm_ss, (sx + 0.025, sy, sz + 0.088), (sx + 0.025, sy, sz + 0.17), 0.004, segments=6, mat_index=1)
    add_box(bm_ss, (sx - 0.015, sy - 0.024, sz + 0.06), (0.018, 0.005, 0.018), mat_index=2)
    make_mesh_object(
        "soil_sensor", bm_ss, col,
        mat=[mats["sensor_white"], mats["device_dark"], mats["sensor_led"]],
    )

    # === 4C. Entrance Smart Signboard (greenhouse_sign + sign_screen) at front-right apron ===
    sign_loc = (2.75, -6.55, 0.0)
    sign_rot = (0.0, 0.0, math.radians(-12.0))
    bm_sign = bmesh.new()
    # Dual dark-metal legs + chamfered frame + glowing emerald accent bar
    add_box(bm_sign, (-0.50, 0.0, 0.56), (0.07, 0.08, 1.12), mat_index=0)
    add_box(bm_sign, (0.50, 0.0, 0.56), (0.07, 0.08, 1.12), mat_index=0)
    add_box(bm_sign, (-0.50, 0.0, 0.02), (0.18, 0.22, 0.04), mat_index=0)
    add_box(bm_sign, (0.50, 0.0, 0.02), (0.18, 0.22, 0.04), mat_index=0)
    add_box(bm_sign, (0.0, 0.0, 1.18), (1.34, 0.11, 0.68), mat_index=0)
    add_box(bm_sign, (0.0, -0.056, 1.50), (1.28, 0.02, 0.03), mat_index=1)
    add_box(bm_sign, (0.0, -0.056, 0.86), (1.28, 0.02, 0.025), mat_index=1)
    make_mesh_object(
        "greenhouse_sign", bm_sign, col,
        mat=[mats["device_dark"], mats["sign_accent"]],
        location=sign_loc,
        rotation=sign_rot,
    )

    bm_sscr = bmesh.new()
    add_uv_quad(
        bm_sscr,
        (-0.60, -0.058, 0.90),
        (0.60, -0.058, 0.90),
        (0.60, -0.058, 1.46),
        (-0.60, -0.058, 1.46),
        mat_index=0,
    )
    make_mesh_object(
        "sign_screen", bm_sscr, col,
        mat=mats["sign_screen"],
        location=sign_loc,
        rotation=sign_rot,
    )

    # === 4D. Interior Smart IoT Control Cabinet (control_cabinet + cabinet_screen) ===
    cab_loc = (2.05, -5.42, 0.0)
    bm_cab = bmesh.new()
    # Plinth + cabinet enclosure (0.56 x 0.34 x 1.32) + top conduit to eave
    add_box(bm_cab, (0.0, 0.0, 0.06), (0.58, 0.36, 0.12), mat_index=1)
    add_box(bm_cab, (0.0, 0.0, 0.74), (0.56, 0.34, 1.24), mat_index=0)
    # Recessed screen bezel & side ventilation louvers
    add_box(bm_cab, (0.0, -0.172, 1.00), (0.42, 0.02, 0.30), mat_index=1)
    # 3 colored status pilot lamps + E-stop button
    add_cylinder(bm_cab, (-0.14, -0.172, 0.76), (-0.14, -0.195, 0.76), 0.016, segments=10, mat_index=2)
    add_cylinder(bm_cab, (-0.05, -0.172, 0.76), (-0.05, -0.195, 0.76), 0.016, segments=10, mat_index=3)
    add_cylinder(bm_cab, (0.04, -0.172, 0.76), (0.04, -0.195, 0.76), 0.016, segments=10, mat_index=4)
    add_cylinder(bm_cab, (0.15, -0.172, 0.76), (0.15, -0.205, 0.76), 0.026, segments=12, mat_index=5)
    # Vertical steel conduit rising to roof transom
    add_cylinder(bm_cab, (-0.16, 0.0, 1.36), (-0.16, 0.0, 3.18), 0.018, segments=8, mat_index=1)
    add_cylinder(bm_cab, (0.16, 0.0, 1.36), (0.16, 0.0, 3.18), 0.018, segments=8, mat_index=1)
    make_mesh_object(
        "control_cabinet", bm_cab, col,
        mat=[
            mats["cabinet_body"], mats["device_dark"], mats["drip_led"],
            mats["sensor_led"], mats["led_amber"], mats["led_red"],
        ],
        location=cab_loc,
    )

    bm_cscr = bmesh.new()
    add_uv_quad(
        bm_cscr,
        (-0.185, -0.184, 0.875),
        (0.185, -0.184, 0.875),
        (0.185, -0.184, 1.125),
        (-0.185, -0.184, 1.125),
        mat_index=0,
    )
    make_mesh_object(
        "cabinet_screen", bm_cscr, col,
        mat=mats["cabinet_screen"],
        location=cab_loc,
    )


# ---------------------------------------------------------------------------
# 5. Studio Lighting & Multi-Angle Verification Renders
# ---------------------------------------------------------------------------
def aim_camera(cam_obj, location, target):
    cam_obj.location = Vector(location)
    direction = Vector(target) - Vector(location)
    rot_quat = direction.to_track_quat("-Z", "Y")
    cam_obj.rotation_euler = rot_quat.to_euler()


def setup_render_studio(col):
    scene = bpy.context.scene
    scene.render.resolution_x = 1280
    scene.render.resolution_y = 720
    scene.render.resolution_percentage = 100
    scene.render.image_settings.file_format = "PNG"

    # Prefer BLENDER_EEVEE (fast & crisp), fallback to CYCLES CPU if needed
    scene.render.engine = "BLENDER_EEVEE"
    if hasattr(scene.eevee, "taa_render_samples"):
        scene.eevee.taa_render_samples = 32

    # Clean bright daylight studio sky with crisp contrast
    world = bpy.data.worlds.new("BerryTwin_World")
    scene.world = world
    if world.node_tree is None:
        world.use_nodes = True
    bg = world.node_tree.nodes.get("Background")
    if bg:
        bg.inputs["Color"].default_value = (0.58, 0.74, 0.88, 1.0)
        bg.inputs["Strength"].default_value = 0.78

    # Key Sun light
    sun_data = bpy.data.lights.new("Studio_Sun", type="SUN")
    sun_data.energy = 3.6
    sun_data.angle = math.radians(2.5)
    sun_obj = bpy.data.objects.new("Studio_Sun", sun_data)
    sun_obj.rotation_euler = Euler((math.radians(48), math.radians(15), math.radians(-35)), "XYZ")
    link_obj(sun_obj, col)

    # Soft fill Area light
    fill_data = bpy.data.lights.new("Studio_Fill", type="AREA")
    fill_data.energy = 320.0
    fill_data.size = 12.0
    fill_obj = bpy.data.objects.new("Studio_Fill", fill_data)
    fill_obj.location = (-9.0, -8.0, 7.5)
    aim_camera(fill_obj, (-9.0, -8.0, 7.5), (0.0, 0.0, 1.5))
    link_obj(fill_obj, col)

    # Camera
    cam_data = bpy.data.cameras.new("Preview_Camera")
    cam_data.lens = 34.0
    cam_data.clip_start = 0.05
    cam_data.clip_end = 200.0
    cam_obj = bpy.data.objects.new("Preview_Camera", cam_data)
    link_obj(cam_obj, col)
    scene.camera = cam_obj

    return cam_obj, sun_data, bg


def render_safe(filepath):
    scene = bpy.context.scene
    scene.render.filepath = filepath
    try:
        bpy.ops.render.render(write_still=True)
    except Exception as exc:
        print(f"[WARN] EEVEE render failed ({exc}), switching to CYCLES CPU fallback...")
        scene.render.engine = "CYCLES"
        scene.cycles.device = "CPU"
        scene.cycles.samples = 32
        bpy.ops.render.render(write_still=True)


def apply_demo_active_preview(studio_col, sun_data, bg):
    """Temporarily showcase all 5 devices active for visual verification (NEVER saved to .blend/.glb)."""
    # 1. Open all 4 roof vents UPWARD around local Y
    for obj in bpy.data.objects:
        if obj.name.startswith("roof_vent_") and "open_angle_deg_blender_y" in obj:
            obj.rotation_euler = Euler((0.0, math.radians(obj["open_angle_deg_blender_y"]), 0.0), "XYZ")
        elif obj.name.startswith("exhaust_fan_blades_"):
            obj.rotation_euler = Euler((0.0, math.radians(28.0), 0.0), "XYZ")

    # 2. Switch emissive device materials ON
    bpy.data.materials["Mat_GrowLight"].node_tree.nodes["Principled BSDF"].inputs["Emission Strength"].default_value = 9.0
    bpy.data.materials["Mat_HeaterGlow"].node_tree.nodes["Principled BSDF"].inputs["Emission Strength"].default_value = 12.0
    bpy.data.materials["Mat_DripPump_LED"].node_tree.nodes["Principled BSDF"].inputs["Emission Strength"].default_value = 10.0

    # 3. Slightly dim daytime sky so purple grow lights & orange heaters pop dramatically
    sun_data.energy = 1.4
    if bg:
        bg.inputs["Color"].default_value = (0.16, 0.21, 0.30, 1.0)
        bg.inputs["Strength"].default_value = 0.70

    # Add temporary purple area lights under each grow light bar
    for idx, rx in enumerate(ROW_XS, start=1):
        ldata = bpy.data.lights.new(f"Tmp_Purple_{idx}", type="AREA")
        ldata.shape = "RECTANGLE"
        ldata.size = 0.25
        ldata.size_y = 7.8
        ldata.color = (0.85, 0.20, 1.0)
        ldata.energy = 90.0
        lobj = bpy.data.objects.new(f"Tmp_Purple_{idx}", ldata)
        lobj.location = (rx, 0.0, 2.20)
        link_obj(lobj, studio_col)

    # Add temporary warm orange point lights near heater outlets
    for idx, loc in enumerate(((2.9, 4.7, 0.45), (-2.9, -4.7, 0.45)), start=1):
        hdata = bpy.data.lights.new(f"Tmp_Heat_{idx}", type="POINT")
        hdata.color = (1.0, 0.35, 0.06)
        hdata.energy = 85.0
        hdata.shadow_soft_size = 0.25
        hobj = bpy.data.objects.new(f"Tmp_Heat_{idx}", hdata)
        hobj.location = loc
        link_obj(hobj, studio_col)


# ---------------------------------------------------------------------------
# 6. Rural Environment Diorama (Mountains, River, Bridge, Village, Trees)
# ---------------------------------------------------------------------------
def river_center_x(y):
    return 11.4 + 2.2 * math.sin(y * 0.13)


def terrain_z(x, y):
    """Smooth analytical elevation for the 58x58m rural diorama (flat plateau under greenhouse)."""
    # Distance outside the central greenhouse + apron rectangle [-6.2..6.2, -8.2..8.2]
    dx = max(0.0, abs(x) - 6.2)
    dy = max(0.0, abs(y) - 8.2)
    d_plat = math.hypot(dx, dy)
    blend = min(1.0, d_plat / 3.8)
    blend = blend * blend * (3.0 - 2.0 * blend)

    z = -0.22
    # Gentle rolling meadow undulation
    rolling = 0.28 * math.sin(x * 0.18) * math.cos(y * 0.16) + 0.18 * math.cos((x + y) * 0.22)

    # Village terrace knoll on the West (-X) side around [-24..-10, -12..+10]
    village_knoll = 0.42 * math.exp(-(((x + 16.5) / 7.5) ** 2 + (y / 11.5) ** 2))

    # Multi-layered rolling mountains along back (+Y > 10.5) & far back-left/right
    m_back = max(0.0, (y - 10.5) / 18.0)
    m_ridge = (m_back ** 1.35) * (
        8.8
        + 3.6 * math.sin(x * 0.16 + 0.6)
        + 2.4 * math.cos(x * 0.29 - 0.8)
        + 1.6 * math.sin(y * 0.21)
    )
    # Secondary side hills on far West (x < -19) and far East behind river (x > 18)
    h_west = max(0.0, (-x - 19.5) / 9.5) ** 1.4 * (4.8 + 1.8 * math.sin(y * 0.22))
    h_east = max(0.0, (x - 18.0) / 11.0) ** 1.35 * (4.4 + 2.1 * math.cos(y * 0.18 + 0.5))

    # Carved S-curve river channel on East side
    rx = river_center_x(y)
    dist_r = abs(x - rx)
    river_cut = 0.0
    if dist_r < 3.4:
        t = 1.0 - dist_r / 3.4
        river_cut = 1.15 * (t * t * (3.0 - 2.0 * t))

    z_env = -0.22 + rolling + village_knoll + m_ridge + h_west + h_east - river_cut
    return z * (1.0 - blend) + z_env * blend


def build_rural_environment(col, mats):
    # --- 6A. Sculpted 58x58m Rural Terrain ---
    bm_t = bmesh.new()
    nx, ny = 52, 52
    size_xy = 58.0
    half = size_xy * 0.5
    grid = []
    for iy in range(ny + 1):
        row = []
        y = -half + (iy / ny) * size_xy
        for ix in range(nx + 1):
            x = -half + (ix / nx) * size_xy
            z = terrain_z(x, y)
            row.append(bm_t.verts.new((x, y, z)))
        grid.append(row)

    for iy in range(ny):
        for ix in range(nx):
            v00 = grid[iy][ix]
            v10 = grid[iy][ix + 1]
            v11 = grid[iy + 1][ix + 1]
            v01 = grid[iy + 1][ix]
            avg_z = (v00.co.z + v10.co.z + v11.co.z + v01.co.z) * 0.25
            avg_x = (v00.co.x + v10.co.x + v11.co.x + v01.co.x) * 0.25
            avg_y = (v00.co.y + v10.co.y + v11.co.y + v01.co.y) * 0.25
            if avg_z < -0.52:
                m_idx = 3  # sandy river bed
            elif avg_z > 5.4:
                m_idx = 2  # misty mountain rock
            elif avg_z > 1.85 or (avg_y > 12.0 and avg_z > 0.6) or abs(avg_x) > 19.5:
                m_idx = 1  # deeper hill green
            else:
                m_idx = 0  # lush pasture grass
            f = bm_t.faces.new([v00, v10, v11, v01])
            f.material_index = m_idx

    make_mesh_object(
        "rural_terrain", bm_t, col,
        mat=[mats["terrain_grass"], mats["terrain_hill"], mats["terrain_rock"], mats["river_bed"]],
        smooth=True,
    )

    # --- 6B. S-Curve River Surface + Pebbles + Wooden Footbridge ---
    bm_w = bmesh.new()
    segs = 44
    y_min, y_max = -28.6, 28.6
    water_z = -0.58
    prev_l = prev_r = None
    for si in range(segs + 1):
        yi = y_min + (si / segs) * (y_max - y_min)
        cx = river_center_x(yi)
        vl = bm_w.verts.new((cx - 2.35, yi, water_z))
        vr = bm_w.verts.new((cx + 2.35, yi, water_z))
        if prev_l is not None:
            f = bm_w.faces.new([prev_l, prev_r, vr, vl])
            f.material_index = 0
        prev_l, prev_r = vl, vr
    make_mesh_object("rural_river", bm_w, col, mat=mats["river_water"], smooth=True)

    # Footbridge spanning the river at Y = -5.8 + gravel path from greenhouse apron to bridge
    bm_br = bmesh.new()
    by = -5.8
    bx = river_center_x(by)
    # Gravel approach path from greenhouse East apron (X=4.7) to bridge (bx - 2.5)
    add_box(bm_br, ((4.7 + bx - 2.3) * 0.5, by, -0.17), (max(1.0, bx - 7.0), 1.65, 0.08), mat_index=1)
    # Stone bridge abutments
    add_box(bm_br, (bx - 2.45, by, -0.35), (0.65, 2.0, 0.90), mat_index=1)
    add_box(bm_br, (bx + 2.45, by, -0.35), (0.65, 2.0, 0.90), mat_index=1)
    # Timber arched deck planks & guardrails
    n_planks = 12
    for pi in range(n_planks):
        t = (pi + 0.5) / n_planks
        px = (bx - 2.35) + t * 4.70
        arch = 0.28 * math.sin(t * math.pi)
        pz = -0.05 + arch
        add_box(bm_br, (px, by, pz), (0.34, 1.75, 0.08), mat_index=0)
    # Side railing posts & top rails
    for side_y in (by - 0.80, by + 0.80):
        for t in (0.0, 0.25, 0.5, 0.75, 1.0):
            px = (bx - 2.2) + t * 4.4
            pz = -0.05 + 0.28 * math.sin(t * math.pi)
            add_beam(bm_br, (px, side_y, pz), (px, side_y, pz + 0.68), 0.06, 0.06, mat_index=0)
        add_beam(bm_br, (bx - 2.2, side_y, 0.63), (bx, side_y, 0.91), 0.07, 0.06, mat_index=0)
        add_beam(bm_br, (bx, side_y, 0.91), (bx + 2.2, side_y, 0.63), 0.07, 0.06, mat_index=0)

    # Decorative riverside rocks
    for ry in (-20.0, -14.5, -10.2, -1.8, 3.2, 8.6, 13.8, 19.5):
        for side in (-1.0, 1.0):
            if random.random() < 0.72:
                rx_pos = river_center_x(ry) + side * random.uniform(2.05, 2.75)
                rz_pos = terrain_z(rx_pos, ry) + 0.06
                rad = random.uniform(0.24, 0.52)
                bmesh.ops.create_icosphere(
                    bm_br, subdivisions=1, radius=rad,
                    matrix=Matrix.Translation((rx_pos, ry, rz_pos)) @ Matrix.Diagonal(Vector((1.2, 0.9, 0.65, 1.0))),
                )
    for f in bm_br.faces:
        if f.material_index not in (0, 1):
            f.material_index = 1
    make_mesh_object("rural_bridge", bm_br, col, mat=[mats["wood"], mats["terrain_rock"]])

    # --- 6C. Chinese New-Rural Village + Traditional Small Hoop Tunnels ---
    bm_vil = bmesh.new()
    # 0: wall, 1: roof, 2: window, 3: wood, 4: plastic_white, 5: soil, 6: crop_green
    houses = [
        (-15.5, -3.5, 3.6, 2.8, 2.2, 12.0),
        (-19.8, 1.8, 4.0, 3.0, 2.4, -8.0),
        (-14.8, 6.2, 3.4, 2.7, 2.1, 18.0),
        (-20.5, -8.8, 3.5, 2.6, 2.1, 5.0),
        (-19.5, 8.8, 3.6, 2.8, 2.2, -15.0),
    ]
    for hx, hy, hw, hd, hh, yaw_deg in houses:
        hz = terrain_z(hx, hy) - 0.15
        yaw = math.radians(yaw_deg)
        rot_m = Euler((0.0, 0.0, yaw), "XYZ").to_matrix().to_4x4()

        def place_part(local_pos, size, mat_idx, local_rot=None):
            m = Matrix.Translation(Vector((hx, hy, hz))) @ rot_m @ Matrix.Translation(Vector(local_pos))
            if local_rot is not None:
                m = m @ Euler(local_rot, "XYZ").to_matrix().to_4x4()
            m = m @ Matrix.Diagonal(Vector((size[0], size[1], size[2], 1.0)))
            res = bmesh.ops.create_cube(bm_vil, size=1.0, matrix=m)
            for f in bm_vil.faces:
                if all(v in res["verts"] for v in f.verts):
                    f.material_index = mat_idx

        # White plaster body
        place_part((0.0, 0.0, hh * 0.5), (hw, hd, hh), 0)
        # Pitched dual-slope dark charcoal roof
        roof_slope = math.radians(24.0)
        slope_w = (hd * 0.5 + 0.35) / math.cos(roof_slope)
        place_part((0.0, -hd * 0.25, hh + 0.28), (hw + 0.45, slope_w, 0.14), 1, (roof_slope, 0.0, 0.0))
        place_part((0.0, hd * 0.25, hh + 0.28), (hw + 0.45, slope_w, 0.14), 1, (-roof_slope, 0.0, 0.0))
        # Ridge beam
        place_part((0.0, 0.0, hh + 0.55), (hw + 0.48, 0.16, 0.14), 1)
        # Warm glowing windows & timber door facing +X (toward greenhouse)
        place_part((hw * 0.5 + 0.02, 0.0, 0.92), (0.04, 0.72, 1.55), 3)
        place_part((hw * 0.5 + 0.02, -hd * 0.28, 1.25), (0.04, 0.58, 0.62), 2)
        place_part((hw * 0.5 + 0.02, hd * 0.28, 1.25), (0.04, 0.58, 0.62), 2)
        place_part((0.0, -hd * 0.5 - 0.02, 1.25), (0.72, 0.04, 0.62), 2)

    # 2 small traditional white hoop tunnels + open farmland plots near (-11.8, -11.5)
    for hy_off in (-10.2, -13.4):
        tx, ty = -11.8, hy_off
        tz = terrain_z(tx, ty) - 0.05
        # Half-cylinder style low hoop tunnel (5 facets)
        add_box(bm_vil, (tx, ty, tz + 0.08), (4.6, 1.55, 0.16), mat_index=5)
        add_cylinder(bm_vil, (tx - 2.2, ty, tz + 0.55), (tx + 2.2, ty, tz + 0.55), 0.76, segments=10, mat_index=4)
    # Furrowed green field strips
    for fi in range(4):
        fy = -16.5 - fi * 1.15
        fz = terrain_z(-11.5, fy) + 0.04
        add_box(bm_vil, (-11.5, fy, fz), (5.4, 0.68, 0.14), mat_index=5)
        add_box(bm_vil, (-11.5, fy, fz + 0.12), (5.1, 0.44, 0.16), mat_index=6)

    make_mesh_object(
        "rural_village", bm_vil, col,
        mat=[
            mats["village_wall"], mats["village_roof"], mats["village_window"],
            mats["wood"], mats["trough_white"], mats["coco_coir"], mats["leaf"],
        ],
    )

    # --- 6D. Stylized Low-Poly Trees (Pines on mountains + Broadleaf near village & river) ---
    bm_tr = bmesh.new()
    # 0: trunk, 1: pine, 2: broadleaf
    pine_coords = [
        (-22, 16), (-17, 19), (-12, 17), (-7, 21), (-2, 18), (4, 22), (9, 17), (16, 20), (22, 16),
        (-24, 11), (-14, 23), (-4, 24), (7, 24), (18, 24), (24, 10), (-25, 4), (-25, -4), (23, 2),
        (21, -8), (24, -14), (-9, 14), (2, 14), (14, 14), (-21, 21), (12, 23), (-19, -15),
    ]
    for px, py in pine_coords:
        pz = terrain_z(px, py) - 0.1
        scale = random.uniform(0.85, 1.38)
        add_cylinder(bm_tr, (px, py, pz), (px, py, pz + 0.85 * scale), 0.12 * scale, segments=6, mat_index=0)
        for tier, (z_off, r_b, h_c) in enumerate(((0.7, 0.85, 1.45), (1.55, 0.64, 1.25), (2.25, 0.42, 1.0))):
            res = bmesh.ops.create_cone(
                bm_tr, cap_ends=True, cap_tris=True, segments=6,
                radius1=r_b * scale, radius2=0.04, depth=h_c * scale,
                matrix=Matrix.Translation((px, py, pz + (z_off + h_c * 0.5) * scale)),
            )
            for f in bm_tr.faces:
                if all(v in res["verts"] for v in f.verts):
                    f.material_index = 1

    broad_coords = [
        (-12.5, -1.0), (-13.0, 3.2), (-18.0, -6.2), (-17.5, 4.5), (-22.0, -1.5),
        (7.8, -9.5), (7.6, -2.5), (7.9, 4.8), (15.5, -9.0), (16.0, -1.2), (16.5, 6.8),
        (6.8, -16.0), (-7.5, -15.5), (-15.8, -19.5), (17.5, -18.0), (3.5, -19.5),
    ]
    for bx_t, by_t in broad_coords:
        bz = terrain_z(bx_t, by_t) - 0.1
        sc = random.uniform(0.85, 1.25)
        add_cylinder(bm_tr, (bx_t, by_t, bz), (bx_t, by_t, bz + 0.95 * sc), 0.11 * sc, segments=6, mat_index=0)
        res = bmesh.ops.create_icosphere(
            bm_tr, subdivisions=1, radius=0.72 * sc,
            matrix=Matrix.Translation((bx_t, by_t, bz + 1.45 * sc)) @ Matrix.Diagonal(Vector((1.1, 1.0, 0.92, 1.0))),
        )
        for f in bm_tr.faces:
            if all(v in res["verts"] for v in f.verts):
                f.material_index = 2

    make_mesh_object("rural_trees", bm_tr, col, mat=[mats["tree_trunk"], mats["tree_pine"], mats["tree_broad"]])

    # --- 6E. Farm Accessories: Solar Panel Canopy, Courtyard Lamps & Outdoor Weather Mast ---
    bm_acc = bmesh.new()
    # 0: steel, 1: solar_panel, 2: device_dark, 3: lamp_glow, 4: sensor_white
    # Solar canopy next to West wall (-5.25, +2.2)
    sx, sy, sz = -5.25, 2.2, -0.20
    for py_p in (sy - 1.4, sy + 1.4):
        add_beam(bm_acc, (sx - 0.55, py_p, sz), (sx - 0.55, py_p, sz + 1.55), 0.06, 0.06, mat_index=0)
        add_beam(bm_acc, (sx + 0.55, py_p, sz), (sx + 0.55, py_p, sz + 1.95), 0.06, 0.06, mat_index=0)
    add_box(bm_acc, (sx, sy, sz + 1.78), (1.55, 3.4, 0.06), mat_index=2, rot_euler=(0.0, math.radians(-20.0), 0.0))
    for pi in range(3):
        add_box(bm_acc, (sx - 0.02, sy - 1.05 + pi * 1.05, sz + 1.82), (1.42, 0.94, 0.03), mat_index=1, rot_euler=(0.0, math.radians(-20.0), 0.0))

    # 2 Courtyard solar lamp posts flanking entrance walkway
    for lx in (-1.45, 1.45):
        ly = -7.35
        add_cylinder(bm_acc, (lx, ly, -0.02), (lx, ly, 2.35), 0.045, segments=8, mat_index=2)
        add_box(bm_acc, (lx, ly, 2.40), (0.28, 0.28, 0.08), mat_index=2)
        add_box(bm_acc, (lx, ly, 2.33), (0.22, 0.22, 0.08), mat_index=3)

    # Outdoor meteorological mast at (-4.95, -6.55, -0.02)
    mx, my, mz = -4.95, -6.55, -0.02
    add_cylinder(bm_acc, (mx, my, mz), (mx, my, mz + 3.25), 0.045, segments=8, mat_index=0)
    add_beam(bm_acc, (mx - 0.42, my, mz + 2.85), (mx + 0.42, my, mz + 2.85), 0.03, 0.03, mat_index=0)
    add_cylinder(bm_acc, (mx - 0.36, my, mz + 2.88), (mx - 0.36, my, mz + 3.06), 0.075, segments=10, mat_index=4)
    # 3-cup anemometer at top
    for ci in range(3):
        ca = ci * (2.0 * math.pi / 3.0)
        cx_c = mx + 0.36 + math.cos(ca) * 0.16
        cy_c = my + math.sin(ca) * 0.16
        add_beam(bm_acc, (mx + 0.36, my, mz + 3.02), (cx_c, cy_c, mz + 3.02), 0.014, 0.014, mat_index=2)
        res_cup = bmesh.ops.create_icosphere(bm_acc, subdivisions=1, radius=0.042, matrix=Matrix.Translation((cx_c, cy_c, mz + 3.02)))
        for f in bm_acc.faces:
            if all(v in res_cup["verts"] for v in f.verts):
                f.material_index = 4

    make_mesh_object(
        "farm_accessories", bm_acc, col,
        mat=[mats["steel"], mats["solar_panel"], mats["device_dark"], mats["lamp_glow"], mats["sensor_white"]],
    )


# ---------------------------------------------------------------------------
# Main Execution
# ---------------------------------------------------------------------------
def main():
    clear_scene()
    mats = build_materials()

    col_arch = get_or_create_collection("01_Architecture")
    col_cult = get_or_create_collection("02_Strawberry_Cultivation")
    col_dev = get_or_create_collection("03_Controllable_Devices")
    col_sens = get_or_create_collection("04_IoT_Sensors")
    col_rural = get_or_create_collection("06_Rural_Environment")
    col_studio = get_or_create_collection("05_Render_Studio")

    build_architecture(col_arch, mats)
    build_cultivation(col_cult, mats)
    build_devices(col_dev, mats)
    build_sensors(col_sens, mats)
    build_rural_environment(col_rural, mats)
    cam_obj, sun_data, bg = setup_render_studio(col_studio)

    # Set neutral default camera view
    aim_camera(cam_obj, (11.5, -13.0, 6.8), (0.0, 0.0, 1.65))

    # 1. Save NEUTRAL editable .blend
    bpy.ops.wm.save_as_mainfile(filepath=BLEND_OUT)
    print(f"[OK] Saved .blend -> {BLEND_OUT}")

    # 2. Export NEUTRAL Three.js .glb (exclude studio cameras & lights)
    bpy.ops.export_scene.gltf(
        filepath=GLB_OUT,
        export_format="GLB",
        export_yup=True,
        export_apply=True,
        export_materials="EXPORT",
        export_extras=True,
        export_cameras=False,
        export_lights=False,
    )
    print(f"[OK] Exported .glb -> {GLB_OUT} ({os.path.getsize(GLB_OUT) / (1024 * 1024):.2f} MB)")

    # 3. Render Neutral Views
    aim_camera(cam_obj, (11.2, -12.6, 6.6), (0.0, 0.0, 1.70))
    render_safe(os.path.join(RENDERS_DIR, "01_exterior_iso.png"))

    cam_obj.data.lens = 28.0
    aim_camera(cam_obj, (0.0, -5.1, 1.72), (0.0, 2.5, 1.25))
    render_safe(os.path.join(RENDERS_DIR, "02_interior_closeup.png"))

    # 4. Render Active Demo Views (temporary transforms only, NOT saved)
    cam_obj.data.lens = 34.0
    apply_demo_active_preview(col_studio, sun_data, bg)
    aim_camera(cam_obj, (11.2, -12.6, 6.6), (0.0, 0.0, 1.75))
    render_safe(os.path.join(RENDERS_DIR, "03_demo_active_state.png"))

    aim_camera(cam_obj, (-11.0, 12.2, 7.6), (0.0, 0.2, 1.95))
    render_safe(os.path.join(RENDERS_DIR, "04_top_back_iso.png"))

    # 5. Wide Panorama Diorama Overview (Mountains + River + Village + Greenhouse)
    cam_obj.data.lens = 30.0
    aim_camera(cam_obj, (24.0, -25.0, 15.5), (-1.5, 2.0, 1.5))
    render_safe(os.path.join(RENDERS_DIR, "05_diorama_overview.png"))

    print("[OK] All 5 verification renders complete!")


if __name__ == "__main__":
    main()
