"""Gate Fase 2b: "lint custom" — semua subprocess RAAM memakai shell=False.

Pindai AST seluruh modul raam/ dan larang:
- subprocess.* / runner dengan keyword shell=True;
- os.system / os.popen;
- subprocess.getoutput / getstatusoutput.

Kontras dengan kontrak RAAM.md §11.2 (pemanggilan subprocess aman).
"""

from __future__ import annotations

import ast
from pathlib import Path

PAKET = Path(__file__).resolve().parent.parent / "raam"
TERLARANG_CALL = {"system", "popen"}
TERLARANG_SUBPROCESS = {"getoutput", "getstatusoutput"}


def _calls(root: Path) -> list[ast.Call]:
    hasil: list[ast.Call] = []
    for file in sorted(root.rglob("*.py")):
        tree = ast.parse(file.read_text(encoding="utf-8"), filename=str(file))
        for node in ast.walk(tree):
            if isinstance(node, ast.Call):
                hasil.append(node)
    return hasil


def _label(call: ast.Call) -> str:
    func = call.func
    if isinstance(func, ast.Attribute):
        return func.attr
    return ""


def test_ada_modul_yang_dipindai() -> None:
    files = list(PAKET.rglob("*.py"))
    assert len(files) >= 10  # sanity: pindai tidak gagal diam-diam


def test_tidak_ada_shell_true() -> None:
    pelanggaran: list[str] = []
    for file in sorted(PAKET.rglob("*.py")):
        tree = ast.parse(file.read_text(encoding="utf-8"), filename=str(file))
        for node in ast.walk(tree):
            if not isinstance(node, ast.Call):
                continue
            for keyword in node.keywords:
                if keyword.arg == "shell" and isinstance(keyword.value, ast.Constant):
                    if keyword.value.value is True:
                        pelanggaran.append(f"{file.name}: shell=True")
                    elif keyword.value.value is not False:
                        pelanggaran.append(
                            f"{file.name}: shell bukan konstanta False "
                            f"(harus eksplisit shell=False)"
                        )
    assert pelanggaran == []


def test_tidak_ada_os_system_dan_popen() -> None:
    pelanggaran: list[str] = []
    for call in _calls(PAKET):
        if _label(call) in TERLARANG_CALL:
            func = call.func
            if isinstance(func, ast.Attribute) and getattr(func.value, "id", "") == "os":
                pelanggaran.append(f"os.{_label(call)}")
    assert pelanggaran == []


def test_tidak_ada_getoutput() -> None:
    pelanggaran: list[str] = []
    for call in _calls(PAKET):
        func = call.func
        if (
            isinstance(func, ast.Attribute)
            and getattr(func.value, "id", "") == "subprocess"
            and func.attr in TERLARANG_SUBPROCESS
        ):
            pelanggaran.append(f"subprocess.{func.attr}")
    assert pelanggaran == []


def test_semua_subprocess_run_menyertakan_shell_false() -> None:
    """Setiap pemanggilan subprocess.run di raam/ eksplisit shell=False."""
    jumlah = 0
    for file in sorted(PAKET.rglob("*.py")):
        tree = ast.parse(file.read_text(encoding="utf-8"), filename=str(file))
        for node in ast.walk(tree):
            if not isinstance(node, ast.Call):
                continue
            func = node.func
            if (
                isinstance(func, ast.Attribute)
                and getattr(func.value, "id", "") == "subprocess"
                and func.attr == "run"
            ):
                jumlah += 1
                keyword = {k.arg for k in node.keywords}
                assert "shell" in keyword, f"{file.name}: subprocess.run tanpa shell=..."
                assert "timeout" in keyword, f"{file.name}: subprocess.run tanpa timeout"
    assert jumlah >= 1  # local.py memakai subprocess.run langsung; runner lain menyuntikkan
