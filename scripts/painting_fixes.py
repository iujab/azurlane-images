"""Fixes layered on top of azlassets painting extraction.

1. Mesh name fallback (``install``).
   azlassets' ``restore_painting`` only looks for a Mesh named ``<texture>-mesh``.
   Some bundles (e.g. ``painting/nabulesi_3_rw_tex``) name it exactly
   ``<texture>``. azlassets then silently saves the raw texture atlas, which
   looks like shuffled tiles. The patched ``load_mesh`` also accepts the bare
   name.

2. Face compositing (``composite_faces``).
   Some skins do not bake their default face into the painting. The game draws
   ``paintingface/<skin>/0`` over a transparent slot at runtime, using the
   position of the ``face`` object in the painting prefab
   (``painting/<skin>``). Without this step the published art has a see-through
   hole where the face should be (e.g. yinggelahan_3_rw).

Usage after ``azl extract``:
    python -m scripts.painting_fixes composite-faces EN
"""
from __future__ import annotations

import argparse
import sys
from pathlib import Path

import azlassets.imgrecon as imgrecon
from PIL import Image
from UnityPy import AssetsManager
from UnityPy.enums import ClassIDType

_load_mesh = imgrecon.load_mesh


def load_mesh_lenient(filepath, require_name=None):
    """``imgrecon.load_mesh`` that also accepts a mesh named without the ``-mesh`` suffix."""
    data = _load_mesh(filepath, require_name)
    if data is None and require_name and require_name.endswith("-mesh"):
        data = _load_mesh(filepath, require_name[: -len("-mesh")])
    return data


def install() -> None:
    """Patch azlassets so every extraction (including pool workers forked later) uses the fallback."""
    imgrecon.load_mesh = load_mesh_lenient


# --------------------------------------------------------------------------- faces

Rect = tuple[float, float, float, float]  # x0, y0 (bottom-left, y up), width, height


def prefab_rects(bundle: Path) -> dict[str, Rect]:
    """Rect of every named GameObject in a painting prefab, in the root's local units (y up).

    Follows Unity's RectTransform rules: a child's pivot sits at
    lerp(anchorMinPoint, anchorMaxPoint, pivot) + anchoredPosition, and its size is
    (anchorMax - anchorMin) * parentSize + sizeDelta.
    """
    am = AssetsManager(str(bundle))
    nodes: dict[int, tuple[str, object]] = {}
    for obj in am.objects:
        if obj.type == ClassIDType.RectTransform:
            rt = obj.read()
            go = rt.m_GameObject.read() if rt.m_GameObject else None
            nodes[obj.path_id] = (getattr(go, "m_Name", ""), rt)

    cache: dict[int, Rect] = {}

    def rect(pid: int) -> Rect:
        if pid in cache:
            return cache[pid]
        _, rt = nodes[pid]
        father = rt.m_Father.path_id if rt.m_Father else 0
        piv = (rt.m_Pivot.x, rt.m_Pivot.y)
        if father not in nodes:  # root: its own pivot is the origin
            w, h = rt.m_SizeDelta.x, rt.m_SizeDelta.y
            r = (-piv[0] * w, -piv[1] * h, w, h)
        else:
            px, py, pw, ph = rect(father)
            amin = (px + rt.m_AnchorMin.x * pw, py + rt.m_AnchorMin.y * ph)
            amax = (px + rt.m_AnchorMax.x * pw, py + rt.m_AnchorMax.y * ph)
            w = amax[0] - amin[0] + rt.m_SizeDelta.x
            h = amax[1] - amin[1] + rt.m_SizeDelta.y
            cx = amin[0] + (amax[0] - amin[0]) * piv[0] + rt.m_AnchoredPosition.x
            cy = amin[1] + (amax[1] - amin[1]) * piv[1] + rt.m_AnchoredPosition.y
            r = (cx - piv[0] * w, cy - piv[1] * h, w, h)
        cache[pid] = r
        return r

    return {name: rect(pid) for pid, (name, _) in nodes.items() if name}


def load_face0(bundle: Path) -> Image.Image | None:
    """The default face sprite ("0") from a paintingface bundle, if the skin has one."""
    am = AssetsManager(str(bundle))
    for obj in am.objects:
        if obj.type == ClassIDType.Texture2D:
            tex = obj.read()
            if tex.m_Name == "0":
                return tex.image.convert("RGBA")
    return None


def face_position(layer: Rect, face: Rect, img_size: tuple[int, int]) -> tuple[int, int, float]:
    """Top-left pixel of the face inside the layer image, plus the layer's pixels-per-unit scale."""
    lx, ly, lw, lh = layer
    fx, fy, fw, fh = face
    s = img_size[0] / lw if lw else 1.0
    return round((fx - lx) * s), round(((ly + lh) - (fy + fh)) * s), s


def composite_face_into(img: Image.Image, face: Image.Image, layer: Rect, face_rect: Rect) -> Image.Image | None:
    """Paste ``face`` into ``img`` if the layer has an empty slot there; None when it does not."""
    x, y, s = face_position(layer, face_rect, img.size)
    if abs(s - 1.0) > 1e-3:
        face = face.resize((round(face.width * s), round(face.height * s)), Image.LANCZOS)
    box = (x, y, x + face.width, y + face.height)
    if x < 0 or y < 0 or box[2] > img.width or box[3] > img.height:
        return None
    alpha = img.getchannel("A").crop(box)
    hist = alpha.histogram()
    transparent = sum(hist[:9]) / (face.width * face.height)
    if transparent < 0.5:  # face already baked in (or this layer is not the character)
        return None
    out = img.copy()
    out.alpha_composite(face, (x, y))
    return out


def prefab_and_face_names(stem: str) -> tuple[str, list[str]]:
    """Painting-prefab bundle name and candidate face-bundle names for an extracted layer stem."""
    prefab = stem[:-3] if stem.endswith("_rw") else stem
    faces = [prefab]
    if prefab.endswith("_n"):
        faces.append(prefab[:-2])
    return prefab, faces


def composite_faces(extract_root: Path, bundle_root: Path) -> int:
    """Composite default faces into every freshly extracted painting layer that needs one."""
    fixed = 0
    for png in sorted(extract_root.glob("*/painting/*.png")):
        stem = png.stem
        if " (" in stem:
            continue
        prefab, face_names = prefab_and_face_names(stem)
        prefab_bundle = bundle_root / "painting" / prefab
        face_bundle = next((bundle_root / "paintingface" / f for f in face_names
                            if (bundle_root / "paintingface" / f).is_file()), None)
        if face_bundle is None or not prefab_bundle.is_file():
            continue
        try:
            face = load_face0(face_bundle)
            if face is None:
                continue
            rects = prefab_rects(prefab_bundle)
            if stem not in rects or "face" not in rects:
                continue
            with Image.open(png) as im:
                out = composite_face_into(im.convert("RGBA"), face, rects[stem], rects["face"])
        except Exception as exc:  # noqa: BLE001 - one odd prefab must not stop the run
            print(f"FACE-SKIP {stem}: {type(exc).__name__}: {exc}", flush=True)
            continue
        if out is not None:
            out.save(png)
            fixed += 1
            print(f"FACE {stem} <- {face_bundle.name}/0", flush=True)
    return fixed


def main(argv: list[str] | None = None) -> int:
    parser = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    sub = parser.add_subparsers(dest="cmd", required=True)
    c = sub.add_parser("composite-faces")
    c.add_argument("client", nargs="?", default="EN")
    args = parser.parse_args(argv)
    if args.cmd == "composite-faces":
        n = composite_faces(Path("ClientExtract", args.client), Path("ClientAssets", args.client, "AssetBundles"))
        print(f"faces composited: {n}")
    return 0


if __name__ == "__main__":
    sys.exit(main())
