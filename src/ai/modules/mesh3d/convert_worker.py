"""
Standalone 3D mesh format conversion worker executed in the isolated 3D venv (where trimesh lives).

Usage: convert_worker.py <input.glb> <format> <output_path> <stem>
"""

import os
import sys
import tempfile
import zipfile


def convert_file(input_path: str, fmt: str, output_path: str, stem: str) -> None:
    import trimesh

    scene = trimesh.load(input_path)
    fmt = fmt.lower().strip()

    if fmt in ("fbx", "fbx-ascii"):
        src_root = os.path.abspath(os.path.join(os.path.dirname(__file__), "..", "..", ".."))
        if src_root not in sys.path:
            sys.path.insert(0, src_root)
        from ai.modules.mesh3d.fbx import export_fbx_ascii, export_fbx_binary

        payload = export_fbx_binary(scene, stem=stem) if fmt == "fbx" else export_fbx_ascii(scene, stem=stem)
        with open(output_path, "wb") as f:
            f.write(payload)
        return

    if fmt == "dae":
        src_root = os.path.abspath(os.path.join(os.path.dirname(__file__), "..", "..", ".."))
        if src_root not in sys.path:
            sys.path.insert(0, src_root)
        from ai.modules.mesh3d.collada import export_collada

        dae_bytes, texture = export_collada(scene, stem=stem)
        with zipfile.ZipFile(output_path, "w", compression=zipfile.ZIP_DEFLATED) as zf:
            zf.writestr(f"{stem}.dae", dae_bytes)
            if texture is not None:
                tex_name, png_bytes = texture
                zf.writestr(tex_name, png_bytes)
        return

    if fmt in ("stl", "ply"):
        data = scene.export(file_type=fmt)
        if isinstance(data, str):
            data = data.encode("utf-8")
        with open(output_path, "wb") as f:
            f.write(data)
        return

    if fmt == "obj":
        with tempfile.TemporaryDirectory(prefix="jarvis-obj-") as tmp:
            obj_path = os.path.join(tmp, f"{stem}.obj")
            scene.export(obj_path)
            with zipfile.ZipFile(output_path, "w", compression=zipfile.ZIP_DEFLATED) as zf:
                for name in sorted(os.listdir(tmp)):
                    full = os.path.join(tmp, name)
                    if os.path.isfile(full):
                        zf.write(full, arcname=name)
        return

    if fmt == "gltf":
        exported = scene.export(file_type="gltf")
        if isinstance(exported, dict):
            with zipfile.ZipFile(output_path, "w", compression=zipfile.ZIP_DEFLATED) as zf:
                for name, raw in sorted(exported.items()):
                    payload = raw.encode("utf-8") if isinstance(raw, str) else raw
                    zf.write(output_path, arcname=name) if False else zf.writestr(name, payload)
        else:
            payload = exported.encode("utf-8") if isinstance(exported, str) else exported
            with open(output_path, "wb") as f:
                f.write(payload)
        return

    raise ValueError(f"Unsupported export format: {fmt}")


def main() -> int:
    if len(sys.argv) < 5:
        print("Usage: convert_worker.py <input.glb> <format> <output_path> <stem>", file=sys.stderr)
        return 2
    convert_file(sys.argv[1], sys.argv[2], sys.argv[3], sys.argv[4])
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
