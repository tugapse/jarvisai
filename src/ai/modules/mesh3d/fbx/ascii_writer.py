"""
FBX 7.400 ASCII writer.

Writes human-readable FBX 7.4 ASCII files compatible with engines and tools
that support text FBX (e.g. omega-engine's FbxReader, Unity, Maya, Three.js).
"""

import base64
from typing import List

from ai.modules.mesh3d.fbx.scene_builder import FbxNode, FbxProp


def _escape_ascii_string(value: str) -> str:
    # In FBX ASCII, object names use "::" in place of binary "\x00\x01".
    if "\x00\x01" in value:
        name, kind = value.split("\x00\x01", 1)
        value = f"{kind}::{name}"
    return value.replace('"', "'")


def _format_scalar(prop: FbxProp) -> str:
    code = prop.code
    val = prop.value
    if code == "S":
        return f'"{_escape_ascii_string(str(val))}"'
    if code == "C":
        return "1" if val else "0"
    if code in ("Y", "I", "L"):
        return str(int(val))
    if code in ("F", "D"):
        return f"{float(val):.6g}"
    if code == "R":
        b64 = base64.b64encode(bytes(val)).decode("ascii")
        return f'"{b64}"'
    raise ValueError(f"Unsupported FBX ASCII scalar property type: {code}")


def _write_array_node(lines: List[str], node: FbxNode, indent: str) -> None:
    prop = node.props[0]
    vals = prop.value
    lines.append(f"{indent}{node.name}: *{len(vals)} {{")
    chunk_size = 16
    formatted = [
        f"{float(v):.6g}" if prop.code == "d" else str(int(v))
        for v in vals
    ]
    if not formatted:
        lines.append(f"{indent}\ta: ")
    else:
        for i in range(0, len(formatted), chunk_size):
            prefix = f"{indent}\ta: " if i == 0 else f"{indent}\t   "
            suffix = "," if i + chunk_size < len(formatted) else ""
            lines.append(prefix + ",".join(formatted[i : i + chunk_size]) + suffix)
    lines.append(f"{indent}}}")


def _write_node(lines: List[str], node: FbxNode, depth: int) -> None:
    indent = "\t" * depth
    # Array nodes (Vertices, PolygonVertexIndex, Normals, UV, UVIndex, Materials)
    if len(node.props) == 1 and node.props[0].code in ("d", "i") and not node.children:
        _write_array_node(lines, node, indent)
        return

    # Embedded binary Content in ASCII FBX is written as base64 lines inside Content: *N
    if node.name == "Content" and len(node.props) == 1 and node.props[0].code == "R":
        b64 = base64.b64encode(bytes(node.props[0].value)).decode("ascii")
        lines.append(f'{indent}Content: "{b64}"')
        return

    prop_str = ", ".join(_format_scalar(p) for p in node.props)
    if node.children:
        header = f"{indent}{node.name}: {prop_str} {{" if prop_str else f"{indent}{node.name}: {{"
        lines.append(header)
        for child in node.children:
            _write_node(lines, child, depth + 1)
        lines.append(f"{indent}}}")
    else:
        lines.append(f"{indent}{node.name}: {prop_str}" if prop_str else f"{indent}{node.name}: {{}}")


def write_fbx_ascii(nodes: List[FbxNode]) -> bytes:
    """Serializes top-level ``FbxNode`` entries into an FBX 7.400 ASCII UTF-8 payload."""
    lines: List[str] = [
        "; FBX 7.4.0 project file",
        "; Created by Jarvis Studio FBX Exporter",
        "; ----------------------------------------------------",
        "",
    ]
    for node in nodes:
        _write_node(lines, node, 0)
        lines.append("")
    return ("\n".join(lines) + "\n").encode("utf-8")
