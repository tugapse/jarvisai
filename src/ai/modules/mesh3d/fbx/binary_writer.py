"""
FBX 7.400 binary writer.

Writes standard Kaydara FBX Binary 7.4 files readable by Blender, Unity,
Unreal Engine, and omega-engine's FbxReader.
"""

import array
import io
import struct
import zlib
from typing import List

from ai.modules.mesh3d.fbx.scene_builder import FbxNode, FbxProp

_FBX_MAGIC = b"Kaydara FBX Binary  \x00\x1a\x00"
_FBX_VERSION = 7400
_NULL_RECORD = b"\x00" * 13

# Standard FBX 7.4 footer constants (matches Blender's FBX exporter).
_FOOTER_UNKNOWN_1 = bytes([
    0xFA, 0xBC, 0xAB, 0x09, 0xD0, 0xC8, 0xD4, 0x66,
    0xB1, 0x76, 0xFB, 0x83, 0x1C, 0xF7, 0x26, 0x7E,
])
_FOOTER_MAGIC_2 = bytes([
    0xF8, 0x5A, 0x8C, 0x6A, 0xDE, 0xF5, 0xD9, 0x7E,
    0xEC, 0xE9, 0x0C, 0xE3, 0x75, 0x8F, 0x29, 0x0B,
])


def _encode_prop(prop: FbxProp) -> bytes:
    code = prop.code
    val = prop.value
    if code == "Y":
        return b"Y" + struct.pack("<h", int(val))
    if code == "C":
        return b"C" + struct.pack("<B", 1 if val else 0)
    if code == "I":
        return b"I" + struct.pack("<i", int(val))
    if code == "F":
        return b"F" + struct.pack("<f", float(val))
    if code == "D":
        return b"D" + struct.pack("<d", float(val))
    if code == "L":
        return b"L" + struct.pack("<q", int(val))
    if code == "S":
        raw = str(val).encode("utf-8")
        return b"S" + struct.pack("<I", len(raw)) + raw
    if code == "R":
        raw = bytes(val)
        return b"R" + struct.pack("<I", len(raw)) + raw
    if code == "d":
        arr = array.array("d", val)
        raw = arr.tobytes()
        compressed = zlib.compress(raw, level=1)
        return b"d" + struct.pack("<III", len(arr), 1, len(compressed)) + compressed
    if code == "i":
        arr = array.array("i", val)
        raw = arr.tobytes()
        compressed = zlib.compress(raw, level=1)
        return b"i" + struct.pack("<III", len(arr), 1, len(compressed)) + compressed
    raise ValueError(f"Unsupported FBX binary property type: {code}")


def _write_node(buf: io.BytesIO, node: FbxNode) -> None:
    start_pos = buf.tell()
    name_bytes = node.name.encode("utf-8")
    encoded_props = b"".join(_encode_prop(p) for p in node.props)

    # Placeholder header: end_offset (I), num_props (I), prop_list_len (I), name_len (B)
    buf.write(struct.pack("<IIIB", 0, len(node.props), len(encoded_props), len(name_bytes)))
    buf.write(name_bytes)
    buf.write(encoded_props)

    if node.children:
        for child in node.children:
            _write_node(buf, child)
        buf.write(_NULL_RECORD)
    elif not node.props:
        # Empty container nodes still terminate with a null sentinel in FBX 7.4.
        buf.write(_NULL_RECORD)

    end_pos = buf.tell()
    buf.seek(start_pos)
    buf.write(struct.pack("<I", end_pos))
    buf.seek(end_pos)


def write_fbx_binary(nodes: List[FbxNode]) -> bytes:
    """Serializes top-level ``FbxNode`` entries into an FBX 7.400 binary payload."""
    buf = io.BytesIO()
    buf.write(_FBX_MAGIC)
    buf.write(struct.pack("<I", _FBX_VERSION))

    for node in nodes:
        _write_node(buf, node)
    buf.write(_NULL_RECORD)

    # Footer: 16-byte unknown + 16-byte alignment padding + 4-byte zero + version + 120 zeros + magic2
    buf.write(_FOOTER_UNKNOWN_1)
    pad = ((buf.tell() + 15) & ~15) - buf.tell()
    if pad == 0:
        pad = 16
    buf.write(b"\x00" * pad)
    buf.write(struct.pack("<II", 0, _FBX_VERSION))
    buf.write(b"\x00" * 120)
    buf.write(_FOOTER_MAGIC_2)
    return buf.getvalue()
