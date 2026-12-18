"""Tests for scripts/painting_fixes.py (no game bundles needed)."""
from pathlib import Path

from PIL import Image

from scripts import painting_fixes as pf
from scripts.sync_images import is_collision_copy, sync_paintings


# Ingraham "Wanderer in a Miniature World" (yinggelahan_3) as read from its prefab:
# root 4524x3832 pivot (0.490676, 0.666504); the face slot measured in the broken
# published painting is at (569, 469).
PIV = (0.49067598581314087, 0.66650390625)
ROOT = (-PIV[0] * 4524, -PIV[1] * 3832, 4524, 3832)
AX, AY = ROOT[0] + 0.5 * 4524, ROOT[1] + 0.5 * 3832
RW = (AX - 56.2 - PIV[0] * 1850, AY + 154.7 - PIV[1] * 2048, 1850, 2048)
FACE = (AX - 240.4 - 155.5, AY + 215.9 - 153, 311, 306)


def test_face_lands_in_the_slot_found_in_the_broken_painting():
    x, y, s = pf.face_position(RW, FACE, (1850, 2048))
    assert s == 1.0
    assert abs(x - 569) <= 1 and abs(y - 469) <= 1


def test_composite_fills_an_empty_slot():
    img = Image.new("RGBA", (1850, 2048), (200, 0, 0, 255))
    x, y, _ = pf.face_position(RW, FACE, img.size)
    img.paste((0, 0, 0, 0), (x, y, x + 311, y + 306))
    face = Image.new("RGBA", (311, 306), (0, 255, 0, 255))
    out = pf.composite_face_into(img, face, RW, FACE)
    assert out is not None
    assert out.getpixel((x + 150, y + 150)) == (0, 255, 0, 255)


def test_composite_leaves_a_baked_face_alone():
    img = Image.new("RGBA", (1850, 2048), (200, 0, 0, 255))
    face = Image.new("RGBA", (311, 306), (0, 255, 0, 255))
    assert pf.composite_face_into(img, face, RW, FACE) is None


def test_prefab_and_face_names():
    assert pf.prefab_and_face_names("yinggelahan_3_rw") == ("yinggelahan_3", ["yinggelahan_3"])
    assert pf.prefab_and_face_names("yinggelahan_3_n_rw") == ("yinggelahan_3_n", ["yinggelahan_3_n", "yinggelahan_3"])
    assert pf.prefab_and_face_names("daiduo_3") == ("daiduo_3", ["daiduo_3"])


def test_mesh_fallback_accepts_bare_name(monkeypatch):
    calls = []

    def fake(path, name=None):
        calls.append(name)
        return ["v 0 0"] if name == "nabulesi_3_rw" else None

    monkeypatch.setattr(pf, "_load_mesh", fake)
    assert pf.load_mesh_lenient("x", "nabulesi_3_rw-mesh") == ["v 0 0"]
    assert calls == ["nabulesi_3_rw-mesh", "nabulesi_3_rw"]


def test_mesh_fallback_keeps_normal_lookup(monkeypatch):
    monkeypatch.setattr(pf, "_load_mesh", lambda p, n=None: ["ok"] if n == "a-mesh" else None)
    assert pf.load_mesh_lenient("x", "a-mesh") == ["ok"]
    assert pf.load_mesh_lenient("x", "b-mesh") is None


def test_collision_copies_are_not_published(tmp_path: Path):
    src = tmp_path / "src"
    src.mkdir()
    Image.new("RGBA", (4, 4)).save(src / "quejie.png")
    Image.new("RGBA", (4, 4)).save(src / "quejie (1).png")
    assert is_collision_copy(src / "quejie (1).png")
    assert not is_collision_copy(src / "quejie.png")
    dest = tmp_path / "out"
    assert sync_paintings(src, dest) == 1
    assert [p.name for p in dest.iterdir()] == ["quejie.webp"]
