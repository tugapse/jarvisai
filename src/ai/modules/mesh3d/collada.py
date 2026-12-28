"""
Pure-Python COLLADA 1.4.1 (.dae) exporter for static 3D meshes.

Produces a standards-compliant COLLADA 1.4.1 XML document (Y-up, metres) plus
an optional companion albedo PNG texture, compatible with Blender, omega-engine's
ColladaParser, Godot, and Unity.
"""

from typing import Optional, Tuple
from xml.sax.saxutils import escape

from ai.modules.mesh3d.fbx.scene_builder import _extract_mesh_and_texture


def export_collada(scene_or_mesh, stem: str = "Model") -> Tuple[bytes, Optional[Tuple[str, bytes]]]:
    """
    Exports a trimesh Scene or Trimesh to COLLADA 1.4.1 XML bytes.
    Returns ``(dae_bytes, (tex_filename, png_bytes) | None)``.
    """
    import numpy as np

    mesh, png_bytes, diffuse, roughness = _extract_mesh_and_texture(scene_or_mesh)
    name = (stem or "Model").strip() or "Model"
    safe_id = "".join(ch if (ch.isalnum() or ch in "_-") else "_" for ch in name) or "Model"

    verts = np.asarray(mesh.vertices, dtype=np.float64)
    faces = np.asarray(mesh.faces, dtype=np.int32)
    normals = np.asarray(mesh.vertex_normals, dtype=np.float64)
    uv_attr = getattr(getattr(mesh, "visual", None), "uv", None)
    has_uv = uv_attr is not None and len(uv_attr) == len(verts)

    pos_str = " ".join(f"{v:.6g}" for v in verts.reshape(-1))
    norm_str = " ".join(f"{v:.6g}" for v in normals.reshape(-1))
    uv_str = ""
    if has_uv:
        uv_arr = np.asarray(uv_attr, dtype=np.float64)
        uv_str = " ".join(f"{v:.6g}" for v in uv_arr.reshape(-1))

    # Shared index per vertex across VERTEX / NORMAL / TEXCOORD (all per-vertex arrays have same length).
    flat_faces = faces.reshape(-1)
    if has_uv:
        p_str = " ".join(f"{i} {i} {i}" for i in flat_faces)
    else:
        p_str = " ".join(f"{i} {i}" for i in flat_faces)

    shininess = max(1.0, (1.0 - max(0.0, min(1.0, roughness))) * 64.0)
    tex_filename = f"{safe_id}_albedo.png"
    img_id = f"{safe_id}_img"
    mat_id = f"{safe_id}_mat"
    eff_id = f"{safe_id}_effect"
    geom_id = f"{safe_id}_mesh"

    images_xml = ""
    effect_params_xml = ""
    if png_bytes is not None:
        images_xml = f"""  <library_images>
    <image id="{img_id}" name="{escape(tex_filename)}">
      <init_from>{escape(tex_filename)}</init_from>
    </image>
  </library_images>"""
        effect_params_xml = f"""        <newparam sid="{img_id}_surface">
          <surface type="2D">
            <init_from>{img_id}</init_from>
          </surface>
        </newparam>
        <newparam sid="{img_id}_sampler">
          <sampler2D>
            <source>{img_id}_surface</source>
          </sampler2D>
        </newparam>"""
        diffuse_xml = f'            <texture texture="{img_id}_sampler" texcoord="UVMap"/>'
    else:
        diffuse_xml = f"            <color>{diffuse[0]:.4f} {diffuse[1]:.4f} {diffuse[2]:.4f} 1</color>"

    uv_source_xml = ""
    uv_input_xml = ""
    if has_uv:
        uv_source_xml = f"""        <source id="{geom_id}-uvs">
          <float_array id="{geom_id}-uvs-array" count="{len(verts) * 2}">{uv_str}</float_array>
          <technique_common>
            <accessor source="#{geom_id}-uvs-array" count="{len(verts)}" stride="2">
              <param name="S" type="float"/>
              <param name="T" type="float"/>
            </accessor>
          </technique_common>
        </source>"""
        uv_input_xml = f'\n          <input semantic="TEXCOORD" source="#{geom_id}-uvs" offset="2" set="0"/>'

    dae_xml = f"""<?xml version="1.0" encoding="utf-8"?>
<COLLADA xmlns="http://www.collada.org/2005/11/COLLADASchema" version="1.4.1">
  <asset>
    <contributor>
      <authoring_tool>Jarvis Studio COLLADA Exporter</authoring_tool>
    </contributor>
    <unit name="meter" meter="1"/>
    <up_axis>Y_UP</up_axis>
  </asset>
{images_xml}
  <library_effects>
    <effect id="{eff_id}">
      <profile_COMMON>
{effect_params_xml}
        <technique sid="common">
          <phong>
            <diffuse>
{diffuse_xml}
            </diffuse>
            <specular>
              <color>0.2 0.2 0.2 1</color>
            </specular>
            <shininess>
              <float>{shininess:.2f}</float>
            </shininess>
          </phong>
        </technique>
      </profile_COMMON>
    </effect>
  </library_effects>
  <library_materials>
    <material id="{mat_id}" name="{escape(name)}_Mat">
      <instance_effect url="#{eff_id}"/>
    </material>
  </library_materials>
  <library_geometries>
    <geometry id="{geom_id}" name="{escape(name)}">
      <mesh>
        <source id="{geom_id}-positions">
          <float_array id="{geom_id}-positions-array" count="{len(verts) * 3}">{pos_str}</float_array>
          <technique_common>
            <accessor source="#{geom_id}-positions-array" count="{len(verts)}" stride="3">
              <param name="X" type="float"/>
              <param name="Y" type="float"/>
              <param name="Z" type="float"/>
            </accessor>
          </technique_common>
        </source>
        <source id="{geom_id}-normals">
          <float_array id="{geom_id}-normals-array" count="{len(normals) * 3}">{norm_str}</float_array>
          <technique_common>
            <accessor source="#{geom_id}-normals-array" count="{len(normals)}" stride="3">
              <param name="X" type="float"/>
              <param name="Y" type="float"/>
              <param name="Z" type="float"/>
            </accessor>
          </technique_common>
        </source>
{uv_source_xml}
        <vertices id="{geom_id}-vertices">
          <input semantic="POSITION" source="#{geom_id}-positions"/>
        </vertices>
        <triangles material="{mat_id}" count="{len(faces)}">
          <input semantic="VERTEX" source="#{geom_id}-vertices" offset="0"/>
          <input semantic="NORMAL" source="#{geom_id}-normals" offset="1"/>{uv_input_xml}
          <p>{p_str}</p>
        </triangles>
      </mesh>
    </geometry>
  </library_geometries>
  <library_visual_scenes>
    <visual_scene id="Scene" name="Scene">
      <node id="{safe_id}" name="{escape(name)}" type="NODE">
        <instance_geometry url="#{geom_id}">
          <bind_material>
            <technique_common>
              <instance_material symbol="{mat_id}" target="#{mat_id}">
                <bind_vertex_input semantic="UVMap" input_semantic="TEXCOORD" input_set="0"/>
              </instance_material>
            </technique_common>
          </bind_material>
        </instance_geometry>
      </node>
    </visual_scene>
  </library_visual_scenes>
  <scene>
    <instance_visual_scene url="#Scene"/>
  </scene>
</COLLADA>
"""
    texture = (tex_filename, png_bytes) if png_bytes is not None else None
    return dae_xml.encode("utf-8"), texture
