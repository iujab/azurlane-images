"""Diagnose painting reconstruction for specific bundles.

For every downloaded bundle under ClientAssets/EN/AssetBundles/{painting,paintingface}/,
list the Texture2D and Mesh objects it holds, then report whether each texture
found a matching "<name>-mesh" (in the bundle itself or its _tex / non-_tex sibling),
which is what azlassets' restore_painting needs. A texture with no mesh is saved
raw by azlassets -- that is the "scrambled tiles" failure.

Usage: python -m scripts.diagnose_paintings [ClientAssets/EN/AssetBundles]
"""
from __future__ import annotations
import sys
from pathlib import Path
from UnityPy import AssetsManager
from UnityPy.enums import ClassIDType
import azlassets.imgrecon  # noqa: F401  (sets the Unity fallback version)


def objects(path: Path):
    tex, meshes, other = [], [], []
    try:
        am = AssetsManager(str(path))
    except Exception as exc:  # noqa: BLE001
        return None, None, [f"LOAD ERROR {type(exc).__name__}: {exc}"]
    for obj in am.objects:
        try:
            d = obj.read()
        except Exception as exc:  # noqa: BLE001
            other.append(f"{obj.type.name}: read error {exc}")
            continue
        name = getattr(d, "m_Name", "?")
        if obj.type == ClassIDType.Texture2D:
            tex.append((name, d.m_Width, d.m_Height))
        elif obj.type == ClassIDType.Mesh:
            meshes.append(name)
        elif obj.type in (ClassIDType.Sprite, ClassIDType.GameObject, ClassIDType.RectTransform):
            other.append(f"{obj.type.name}:{name}")
    return tex, meshes, other


def main() -> None:
    root = Path(sys.argv[1] if len(sys.argv) > 1 else "ClientAssets/EN/AssetBundles")
    bundles = sorted(p for d in ("painting", "paintingface") for p in (root / d).glob("*") if p.is_file())
    print(f"{len(bundles)} bundles")
    for b in bundles:
        tex, meshes, other = objects(b)
        print(f"\n=== {b.relative_to(root)}  ({b.stat().st_size} bytes)")
        if tex is None:
            print("  ", other[0]); continue
        sib = b.with_name(b.name[:-4]) if b.name.endswith("_tex") else b.with_name(b.name + "_tex")
        sib_meshes = objects(sib)[1] if sib.exists() else None
        print(f"  meshes here: {meshes}")
        print(f"  sibling {sib.name}: {'MISSING' if sib_meshes is None else sib_meshes}")
        for name, w, h in tex:
            want = name + "-mesh"
            where = "here" if want in meshes else ("sibling" if sib_meshes and want in sib_meshes else None)
            print(f"  texture {name} {w}x{h} -> mesh {want}: {where or 'NOT FOUND -> saved RAW (scrambled)'}")
        if other:
            print(f"  other objects ({len(other)}): {other[:40]}")


if __name__ == "__main__":
    main()
