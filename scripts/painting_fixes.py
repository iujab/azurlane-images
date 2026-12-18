"""Fixes layered on top of azlassets painting extraction.

1. Mesh name fallback. azlassets' restore_painting looks only for a Mesh named
   "<texture>-mesh". Some bundles (e.g. painting/nabulesi_3_rw_tex) name the
   mesh exactly "<texture>". Without it the raw texture atlas is saved, which
   looks like shuffled tiles. ``install()`` patches load_mesh so it also
   accepts the bare name.

2. Face compositing. Some skins ship their default face as a separate
   paintingface/<skin>/0 sprite that the game draws over a transparent slot in
   the painting at runtime. ``face_offset`` reads where the prefab puts the
   "face" object relative to the painting, and ``composite_faces`` pastes face 0
   into every extracted layer of that skin that has the slot.
"""
from __future__ import annotations

from pathlib import Path

import azlassets.imgrecon as imgrecon
from UnityPy import AssetsManager
from UnityPy.enums import ClassIDType

_load_mesh = imgrecon.load_mesh


def load_mesh_lenient(filepath, require_name=None):
    data = _load_mesh(filepath, require_name)
    if data is None and require_name and require_name.endswith("-mesh"):
        data = _load_mesh(filepath, require_name[: -len("-mesh")])
    return data


def install() -> None:
    imgrecon.load_mesh = load_mesh_lenient


def dump_rects(bundle: Path) -> list[dict]:
    """Every RectTransform in a painting prefab bundle, with its GameObject name and parent name."""
    am = AssetsManager(str(bundle))
    rects = {}
    for obj in am.objects:
        if obj.type == ClassIDType.RectTransform:
            rt = obj.read()
            go = rt.m_GameObject.read() if rt.m_GameObject else None
            rects[obj.path_id] = dict(
                name=getattr(go, "m_Name", "?"),
                father=rt.m_Father.path_id if rt.m_Father else 0,
                pos=(rt.m_AnchoredPosition.x, rt.m_AnchoredPosition.y),
                size=(rt.m_SizeDelta.x, rt.m_SizeDelta.y),
                pivot=(rt.m_Pivot.x, rt.m_Pivot.y),
                amin=(rt.m_AnchorMin.x, rt.m_AnchorMin.y),
                amax=(rt.m_AnchorMax.x, rt.m_AnchorMax.y),
                scale=(rt.m_LocalScale.x, rt.m_LocalScale.y),
                lpos=(rt.m_LocalPosition.x, rt.m_LocalPosition.y),
            )
    for r in rects.values():
        r["father_name"] = rects[r["father"]]["name"] if r["father"] in rects else None
    return list(rects.values())
