"""
FBX 7.4 scene tree builder from trimesh scenes/meshes.

Produces a format-agnostic node tree (``FbxNode``) consumed by both the
FBX 7.4 binary writer and the FBX 7.4 ASCII writer.
"""

from dataclasses import dataclass, field
import io
from typing import Any, List, Optional, Tuple


@dataclass
class FbxProp:
    """Typed FBX property value.

    Supported type codes:
      - Scalars: 'Y' (int16), 'C' (bool/uint8), 'I' (int32), 'F' (float32),
                 'D' (float64), 'L' (int64), 'S' (str), 'R' (bytes)
      - Arrays:  'd' (float64 list/array), 'i' (int32 list/array)
    """

    code: str
    value: Any


@dataclass
class FbxNode:
    """Single node in an FBX 7.4 document tree."""

    name: str
    props: List[FbxProp] = field(default_factory=list)
    children: List["FbxNode"] = field(default_factory=list)


def _p(code: str, value: Any) -> FbxProp:
    return FbxProp(code, value)


def _n(name: str, props: Optional[List[FbxProp]] = None, children: Optional[List[FbxNode]] = None) -> FbxNode:
    return FbxNode(name, props or [], children or [])


def _prop70(name: str, ptype: str, subtype: str, flags: str, *values: FbxProp) -> FbxNode:
    return _n("P", [_p("S", name), _p("S", ptype), _p("S", subtype), _p("S", flags), *values])


def _extract_mesh_and_texture(scene_or_mesh) -> Tuple[Any, Optional[bytes], Tuple[float, float, float], float]:
    """Merges a trimesh Scene (or single Trimesh) and extracts its primary albedo PNG if present."""
    import trimesh

    if isinstance(scene_or_mesh, trimesh.Scene):
        geoms = list(scene_or_mesh.geometry.values())
        if not geoms:
            raise ValueError("Empty 3D scene: no geometry to export.")
        mesh = geoms[0] if len(geoms) == 1 else scene_or_mesh.dump(concatenate=True)
    else:
        mesh = scene_or_mesh

    png_bytes: Optional[bytes] = None
    diffuse = (0.8, 0.8, 0.8)
    roughness = 0.6

    visual = getattr(mesh, "visual", None)
    mat = getattr(visual, "material", None)
    if mat is not None:
        # PBRMaterial (glTF/GLB) or SimpleMaterial
        base_factor = getattr(mat, "baseColorFactor", None)
        if base_factor is not None and len(base_factor) >= 3:
            c0, c1, c2 = float(base_factor[0]), float(base_factor[1]), float(base_factor[2])
            if max(c0, c1, c2) > 1.0:
                c0, c1, c2 = c0 / 255.0, c1 / 255.0, c2 / 255.0
            diffuse = (c0, c1, c2)
        rf = getattr(mat, "roughnessFactor", None)
        if rf is not None:
            roughness = float(rf)

        img = getattr(mat, "baseColorTexture", None) or getattr(mat, "image", None)
        if img is not None:
            buf = io.BytesIO()
            img.save(buf, format="PNG")
            png_bytes = buf.getvalue()

    return mesh, png_bytes, diffuse, roughness


def build_fbx_nodes(scene_or_mesh, stem: str = "Model") -> List[FbxNode]:
    """Builds the top-level FBX 7.4 node list for a static mesh with optional embedded PNG texture."""
    import numpy as np

    mesh, png_bytes, diffuse, roughness = _extract_mesh_and_texture(scene_or_mesh)
    name = (stem or "Model").strip() or "Model"

    # Scale metres -> centimetres (FBX default UnitScaleFactor = 1.0 means 1 unit = 1 cm).
    verts = np.asarray(mesh.vertices, dtype=np.float64) * 100.0
    faces = np.asarray(mesh.faces, dtype=np.int32)
    normals = np.asarray(mesh.vertex_normals, dtype=np.float64)

    flat_verts = verts.reshape(-1).tolist()
    # FBX PolygonVertexIndex encodes the last vertex of each polygon as bitwise NOT (~idx = -idx - 1).
    poly_idx = faces.copy()
    poly_idx[:, -1] = -(poly_idx[:, -1] + 1)
    flat_poly_idx = poly_idx.reshape(-1).tolist()
    flat_normals = normals.reshape(-1).tolist()

    uv_attr = getattr(getattr(mesh, "visual", None), "uv", None)
    has_uv = uv_attr is not None and len(uv_attr) == len(verts)
    flat_uvs: List[float] = []
    uv_indices: List[int] = []
    if has_uv:
        uv_arr = np.asarray(uv_attr, dtype=np.float64)
        # trimesh stores glTF UVs in bottom-left (V already flipped on load? Check: trimesh keeps [0,1] bottom-left).
        flat_uvs = uv_arr.reshape(-1).tolist()
        uv_indices = faces.reshape(-1).tolist()

    # Deterministic 64-bit object IDs
    GEOM_ID = 100001
    MODEL_ID = 200001
    MAT_ID = 300001
    TEX_ID = 400001
    VID_ID = 500001

    header = _n("FBXHeaderExtension", [], [
        _n("FBXHeaderVersion", [_p("I", 1003)]),
        _n("FBXVersion", [_p("I", 7400)]),
        _n("EncryptionType", [_p("I", 0)]),
        _n("CreationTimeStamp", [], [
            _n("Version", [_p("I", 1000)]),
            _n("Year", [_p("I", 2026)]),
            _n("Month", [_p("I", 1)]),
            _n("Day", [_p("I", 1)]),
            _n("Hour", [_p("I", 0)]),
            _n("Minute", [_p("I", 0)]),
            _n("Second", [_p("I", 0)]),
            _n("Millisecond", [_p("I", 0)]),
        ]),
        _n("Creator", [_p("S", "Jarvis Studio FBX 7.4 Exporter")]),
    ])

    global_settings = _n("GlobalSettings", [], [
        _n("Version", [_p("I", 1000)]),
        _n("Properties70", [], [
            _prop70("UpAxis", "int", "Integer", "", _p("I", 1)),
            _prop70("UpAxisSign", "int", "Integer", "", _p("I", 1)),
            _prop70("FrontAxis", "int", "Integer", "", _p("I", 2)),
            _prop70("FrontAxisSign", "int", "Integer", "", _p("I", 1)),
            _prop70("CoordAxis", "int", "Integer", "", _p("I", 0)),
            _prop70("CoordAxisSign", "int", "Integer", "", _p("I", 1)),
            _prop70("OriginalUpAxis", "int", "Integer", "", _p("I", 1)),
            _prop70("OriginalUpAxisSign", "int", "Integer", "", _p("I", 1)),
            _prop70("UnitScaleFactor", "double", "Number", "", _p("D", 1.0)),
            _prop70("OriginalUnitScaleFactor", "double", "Number", "", _p("D", 1.0)),
        ]),
    ])

    obj_types = [
        _n("ObjectType", [_p("S", "GlobalSettings")], [_n("Count", [_p("I", 1)])]),
        _n("ObjectType", [_p("S", "Geometry")], [_n("Count", [_p("I", 1)])]),
        _n("ObjectType", [_p("S", "Model")], [_n("Count", [_p("I", 1)])]),
        _n("ObjectType", [_p("S", "Material")], [_n("Count", [_p("I", 1)])]),
    ]
    if png_bytes is not None:
        obj_types.append(_n("ObjectType", [_p("S", "Texture")], [_n("Count", [_p("I", 1)])]))
        obj_types.append(_n("ObjectType", [_p("S", "Video")], [_n("Count", [_p("I", 1)])]))

    definitions = _n("Definitions", [], [
        _n("Version", [_p("I", 100)]),
        _n("Count", [_p("I", len(obj_types))]),
        *obj_types,
    ])

    geom_children: List[FbxNode] = [
        _n("Vertices", [_p("d", flat_verts)]),
        _n("PolygonVertexIndex", [_p("i", flat_poly_idx)]),
        _n("GeometryVersion", [_p("I", 124)]),
        _n("LayerElementNormal", [_p("I", 0)], [
            _n("Version", [_p("I", 101)]),
            _n("Name", [_p("S", "")]),
            _n("MappingInformationType", [_p("S", "ByVertice")]),
            _n("ReferenceInformationType", [_p("S", "Direct")]),
            _n("Normals", [_p("d", flat_normals)]),
        ]),
    ]

    layer_elements = [
        _n("LayerElement", [], [
            _n("Type", [_p("S", "LayerElementNormal")]),
            _n("TypedIndex", [_p("I", 0)]),
        ]),
        _n("LayerElement", [], [
            _n("Type", [_p("S", "LayerElementMaterial")]),
            _n("TypedIndex", [_p("I", 0)]),
        ]),
    ]

    if has_uv:
        geom_children.append(
            _n("LayerElementUV", [_p("I", 0)], [
                _n("Version", [_p("I", 101)]),
                _n("Name", [_p("S", "UVMap")]),
                _n("MappingInformationType", [_p("S", "ByPolygonVertex")]),
                _n("ReferenceInformationType", [_p("S", "IndexToDirect")]),
                _n("UV", [_p("d", flat_uvs)]),
                _n("UVIndex", [_p("i", uv_indices)]),
            ])
        )
        layer_elements.append(
            _n("LayerElement", [], [
                _n("Type", [_p("S", "LayerElementUV")]),
                _n("TypedIndex", [_p("I", 0)]),
            ])
        )

    geom_children.append(
        _n("LayerElementMaterial", [_p("I", 0)], [
            _n("Version", [_p("I", 101)]),
            _n("Name", [_p("S", "")]),
            _n("MappingInformationType", [_p("S", "AllSame")]),
            _n("ReferenceInformationType", [_p("S", "IndexToDirect")]),
            _n("Materials", [_p("i", [0])]),
        ])
    )
    geom_children.append(
        _n("Layer", [_p("I", 0)], [
            _n("Version", [_p("I", 100)]),
            *layer_elements,
        ])
    )

    geometry_node = _n(
        "Geometry",
        [_p("L", GEOM_ID), _p("S", f"{name}\x00\x01Geometry"), _p("S", "Mesh")],
        geom_children,
    )

    model_node = _n(
        "Model",
        [_p("L", MODEL_ID), _p("S", f"{name}\x00\x01Model"), _p("S", "Mesh")],
        [
            _n("Version", [_p("I", 232)]),
            _n("Properties70", [], [
                _prop70("Lcl Translation", "Lcl Translation", "", "A", _p("D", 0.0), _p("D", 0.0), _p("D", 0.0)),
                _prop70("Lcl Rotation", "Lcl Rotation", "", "A", _p("D", 0.0), _p("D", 0.0), _p("D", 0.0)),
                _prop70("Lcl Scaling", "Lcl Scaling", "", "A", _p("D", 1.0), _p("D", 1.0), _p("D", 1.0)),
                _prop70("DefaultAttributeIndex", "int", "Integer", "", _p("I", 0)),
            ]),
            _n("Shading", [_p("C", 1)]),
            _n("Culling", [_p("S", "CullingOff")]),
        ],
    )

    shininess = max(1.0, (1.0 - max(0.0, min(1.0, roughness))) * 64.0)
    material_node = _n(
        "Material",
        [_p("L", MAT_ID), _p("S", f"{name}_Mat\x00\x01Material"), _p("S", "")],
        [
            _n("Version", [_p("I", 102)]),
            _n("ShadingModel", [_p("S", "phong")]),
            _n("MultiLayer", [_p("I", 0)]),
            _n("Properties70", [], [
                _prop70("DiffuseColor", "Color", "", "A", _p("D", diffuse[0]), _p("D", diffuse[1]), _p("D", diffuse[2])),
                _prop70("DiffuseFactor", "Number", "", "A", _p("D", 1.0)),
                _prop70("SpecularColor", "Color", "", "A", _p("D", 0.2), _p("D", 0.2), _p("D", 0.2)),
                _prop70("Shininess", "Number", "", "A", _p("D", shininess)),
                _prop70("ShininessExponent", "Number", "", "A", _p("D", shininess)),
            ]),
        ],
    )

    objects_children: List[FbxNode] = [geometry_node, model_node, material_node]
    connections_children: List[FbxNode] = [
        _n("C", [_p("S", "OO"), _p("L", MODEL_ID), _p("L", 0)]),
        _n("C", [_p("S", "OO"), _p("L", GEOM_ID), _p("L", MODEL_ID)]),
        _n("C", [_p("S", "OO"), _p("L", MAT_ID), _p("L", MODEL_ID)]),
    ]

    if png_bytes is not None:
        tex_filename = f"{name}_albedo.png"
        video_node = _n(
            "Video",
            [_p("L", VID_ID), _p("S", f"{name}_Tex\x00\x01Video"), _p("S", "Clip")],
            [
                _n("Type", [_p("S", "Clip")]),
                _n("Properties70", [], [
                    _prop70("Path", "KString", "XRefUrl", "", _p("S", tex_filename)),
                ]),
                _n("UseMipMap", [_p("I", 0)]),
                _n("Filename", [_p("S", tex_filename)]),
                _n("RelativeFilename", [_p("S", tex_filename)]),
                _n("Content", [_p("R", png_bytes)]),
            ],
        )
        texture_node = _n(
            "Texture",
            [_p("L", TEX_ID), _p("S", f"{name}_Tex\x00\x01Texture"), _p("S", "")],
            [
                _n("Type", [_p("S", "TextureVideoClip")]),
                _n("Version", [_p("I", 202)]),
                _n("TextureName", [_p("S", f"{name}_Tex\x00\x01Texture")]),
                _n("Properties70", [], [
                    _prop70("UVSet", "KString", "", "", _p("S", "UVMap")),
                    _prop70("UseMaterial", "bool", "", "", _p("I", 1)),
                ]),
                _n("Media", [_p("S", f"{name}_Tex\x00\x01Video")]),
                _n("FileName", [_p("S", tex_filename)]),
                _n("RelativeFilename", [_p("S", tex_filename)]),
                _n("ModelUVTranslation", [_p("D", 0.0), _p("D", 0.0)]),
                _n("ModelUVScaling", [_p("D", 1.0), _p("D", 1.0)]),
                _n("Texture_Alpha_Source", [_p("S", "None")]),
                _n("Cropping", [_p("I", 0), _p("I", 0), _p("I", 0), _p("I", 0)]),
            ],
        )
        objects_children.extend([video_node, texture_node])
        connections_children.append(_n("C", [_p("S", "OP"), _p("L", TEX_ID), _p("L", MAT_ID), _p("S", "DiffuseColor")]))
        connections_children.append(_n("C", [_p("S", "OO"), _p("L", VID_ID), _p("L", TEX_ID)]))

    objects = _n("Objects", [], objects_children)
    connections = _n("Connections", [], connections_children)

    return [header, global_settings, definitions, objects, connections]
