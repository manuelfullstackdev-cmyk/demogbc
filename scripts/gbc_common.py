"""
Utilidades compartidas del agente GBC.

Centraliza:
  * localizacion del GBDK y de sus herramientas
  * construccion de lineas de comandos de lcc
  * parseo del header de un ROM de Game Boy / Game Boy Color
  * ejecucion de procesos con salida capturada

Solo libreria estandar. Compatible con Python 3.9+.
"""

from __future__ import annotations

import json
import os
import re
import shutil
import subprocess
import sys
from dataclasses import dataclass, field
from pathlib import Path
from typing import Any, Dict, Iterable, List, Optional, Sequence, Tuple

# ---------------------------------------------------------------------------
# Constantes del formato de cartucho
# ---------------------------------------------------------------------------

#: Nombres legibles de los tipos de cartucho (byte 0x147).
CARTRIDGE_TYPES: Dict[int, str] = {
    0x00: "ROM ONLY",
    0x01: "MBC1",
    0x02: "MBC1+RAM",
    0x03: "MBC1+RAM+BATTERY",
    0x05: "MBC2",
    0x06: "MBC2+BATTERY",
    0x08: "ROM+RAM",
    0x09: "ROM+RAM+BATTERY",
    0x0B: "MMM01",
    0x0C: "MMM01+RAM",
    0x0D: "MMM01+RAM+BATTERY",
    0x0F: "MBC3+TIMER+BATTERY",
    0x10: "MBC3+TIMER+RAM+BATTERY",
    0x11: "MBC3",
    0x12: "MBC3+RAM",
    0x13: "MBC3+RAM+BATTERY",
    0x19: "MBC5",
    0x1A: "MBC5+RAM",
    0x1B: "MBC5+RAM+BATTERY",
    0x1C: "MBC5+RUMBLE",
    0x1D: "MBC5+RUMBLE+RAM",
    0x1E: "MBC5+RUMBLE+RAM+BATTERY",
    0x20: "MBC6",
    0x22: "MBC7+SENSOR+RUMBLE+RAM+BATTERY",
    0xFC: "POCKET CAMERA",
    0xFD: "BANDAI TAMA5",
    0xFE: "HuC3",
    0xFF: "HuC1+RAM+BATTERY",
}

#: Aliases aceptados en project.json -> byte 0x147.
MBC_ALIASES: Dict[str, int] = {
    "none": 0x00,
    "rom": 0x00,
    "rom+ram": 0x08,
    "rom+ram+batt": 0x09,
    "rom+ram+battery": 0x09,
    "mbc1": 0x01,
    "mbc1+ram": 0x02,
    "mbc1+ram+batt": 0x03,
    "mbc1+ram+battery": 0x03,
    "mbc2": 0x05,
    "mbc2+batt": 0x06,
    "mbc3": 0x11,
    "mbc3+ram": 0x12,
    "mbc3+ram+batt": 0x13,
    "mbc3+ram+battery": 0x13,
    "mbc3+timer+batt": 0x0F,
    "mbc3+timer+ram+batt": 0x10,
    "mbc5": 0x19,
    "mbc5+ram": 0x1A,
    "mbc5+ram+batt": 0x1B,
    "mbc5+ram+battery": 0x1B,
    "mbc5+rumble": 0x1C,
    "mbc5+rumble+ram": 0x1D,
    "mbc5+rumble+ram+batt": 0x1E,
}

#: Valor del byte 0x148 -> numero de bancos de 16 KiB (None = no documentado).
ROM_BANKS_BY_CODE: Dict[int, Optional[int]] = {
    0x00: 2, 0x01: 4, 0x02: 8, 0x03: 16, 0x04: 32,
    0x05: 64, 0x06: 128, 0x07: 256, 0x08: 512,
    0x52: 72, 0x53: 80, 0x54: 96,
}

#: Valor del byte 0x149 -> tamano en KiB de la RAM de cartucho.
RAM_KIB_BY_CODE: Dict[int, int] = {
    0x00: 0, 0x01: 2, 0x02: 8, 0x03: 32, 0x04: 128, 0x05: 64,
}

#: Logo de Nintendo exigido en 0x104-0x133.
NINTENDO_LOGO = bytes(
    [
        0xCE, 0xED, 0x66, 0x66, 0xCC, 0x0D, 0x00, 0x0B, 0x03, 0x73, 0x00, 0x83,
        0x00, 0x0C, 0x00, 0x0D, 0x00, 0x08, 0x11, 0x1F, 0x88, 0x89, 0x00, 0x0E,
        0xDC, 0xCC, 0x6E, 0xE6, 0xDD, 0xDD, 0xD9, 0x99, 0xBB, 0xBB, 0x67, 0x63,
        0x6E, 0x0E, 0xEC, 0xCC, 0xDD, 0xDC, 0x99, 0x9F, 0xBB, 0xB9, 0x33, 0x3E,
    ]
)

#: Symboles de ABI entre lcc y el linker, por plataforma (solo GB aqui).
GB_PLATFORM = "gb"


class GBCError(RuntimeError):
    """Error de alto nivel, mostrado al usuario sin traza."""


# ---------------------------------------------------------------------------
# Localizacion del SDK
# ---------------------------------------------------------------------------


def _is_sdk_root(path: Path) -> bool:
    lcc = path / "bin" / ("lcc.exe" if os.name == "nt" else "lcc")
    inc = path / "include" / "gbdk" / "platform.h"
    return lcc.is_file() and inc.is_file()


def find_gbdk(start: Optional[Path] = None) -> Path:
    """Localiza la raiz de GBDK.

    Orden: ``GBDK_HOME`` -> ``project.json`` (lo resuelve el llamador) ->
    ascendentes del directorio actual y del script -> rutas habituales.
    """
    env = os.environ.get("GBDK_HOME") or os.environ.get("GBDK_DIR")
    if env:
        root = Path(env).expanduser()
        if _is_sdk_root(root):
            return root.resolve()
        raise GBCError(f"GBDK_HOME={env!r} no contiene bin/lcc e include/gbdk")

    candidates: List[Path] = []
    here = (start or Path.cwd()).resolve()
    for base in (here, Path(__file__).resolve().parent):
        for parent in (base, *base.parents):
            candidates.append(parent)
            candidates.append(parent / "gbdk")
    for drive in ("C:/", "D:/", "E:/"):
        candidates += [Path(drive) / "gbdk", Path(drive) / "GBDK"]

    seen = set()
    for cand in candidates:
        key = str(cand)
        if key in seen:
            continue
        seen.add(key)
        try:
            if _is_sdk_root(cand):
                return cand.resolve()
        except OSError:
            continue
    raise GBCError(
        "No encuentro GBDK. Define GBDK_HOME (p.ej. C:/gbdk) o pasa --gbdk."
    )


@dataclass
class Sdk:
    """Rutas de las herramientas de GBDK 4.x."""

    root: Path

    @property
    def bin(self) -> Path:
        return self.root / "bin"

    def tool(self, name: str) -> Path:
        suffix = ".exe" if os.name == "nt" else ""
        path = self.bin / (name + suffix)
        if not path.is_file():
            raise GBCError(f"Falta la herramienta {path}")
        return path

    @property
    def version(self) -> str:
        changelog = self.root / "ChangeLog"
        if changelog.is_file():
            with changelog.open("r", encoding="utf-8", errors="replace") as fh:
                first = fh.readline().strip()
            if first:
                return first
        return "desconocida"


# ---------------------------------------------------------------------------
# Ejecucion de procesos
# ---------------------------------------------------------------------------


@dataclass
class RunResult:
    cmd: List[str]
    code: int
    out: str
    err: str

    @property
    def ok(self) -> bool:
        return self.code == 0

    def tail(self, n: int = 40) -> str:
        text = (self.out + ("\n" + self.err if self.err else "")).strip()
        lines = text.splitlines()
        return "\n".join(lines[-n:])


def run(cmd: Sequence[Any], cwd: Optional[Path] = None, timeout: int = 600) -> RunResult:
    """Ejecuta un comando y captura su salida (sin heredar la consola)."""
    argv = [str(c) for c in cmd]
    try:
        proc = subprocess.run(
            argv,
            cwd=str(cwd) if cwd else None,
            capture_output=True,
            text=True,
            errors="replace",
            timeout=timeout,
        )
    except FileNotFoundError as exc:
        raise GBCError(f"No se ejecuto {argv[0]!r}: {exc}") from exc
    except subprocess.TimeoutExpired as exc:
        raise GBCError(f"Timeout de {timeout}s en {argv[0]!r}") from exc
    return RunResult(argv, proc.returncode, proc.stdout or "", proc.stderr or "")


# ---------------------------------------------------------------------------
# Header de ROM
# ---------------------------------------------------------------------------


@dataclass
class RomHeader:
    path: Path
    size: int
    title: str
    cgb_flag: int
    cartridge_type: int
    rom_size_code: int
    ram_size_code: int
    header_checksum: int
    global_checksum: int
    logo_ok: bool
    diagnostics: List[str] = field(default_factory=list)

    # -- derivados ---------------------------------------------------------
    @property
    def cgb_label(self) -> str:
        return {0x80: "CGB enhanced (corre en DMG)", 0xC0: "CGB only"}.get(
            self.cgb_flag, "DMG / sin flag CGB"
        )

    @property
    def cartridge_name(self) -> str:
        return CARTRIDGE_TYPES.get(self.cartridge_type, f"tipo 0x{self.cartridge_type:02X}")

    @property
    def rom_banks(self) -> int:
        banks = ROM_BANKS_BY_CODE.get(self.rom_size_code)
        if banks is None:
            return max(2, self.size // 0x4000)
        return banks

    @property
    def ram_kib(self) -> int:
        return RAM_KIB_BY_CODE.get(self.ram_size_code, 0)

    @property
    def ram_banks(self) -> int:
        kib = self.ram_kib
        return kib // 8 if kib else 0

    @property
    def expected_size(self) -> int:
        return self.rom_banks * 0x4000

    def to_dict(self) -> Dict[str, Any]:
        return {
            "path": str(self.path),
            "size": self.size,
            "size_kib": self.size // 1024,
            "title": self.title,
            "cgb_flag": f"0x{self.cgb_flag:02X}",
            "cgb": self.cgb_label,
            "cartridge_type": f"0x{self.cartridge_type:02X}",
            "cartridge": self.cartridge_name,
            "rom_size_code": f"0x{self.rom_size_code:02X}",
            "rom_banks": self.rom_banks,
            "expected_size": self.expected_size,
            "ram_size_code": f"0x{self.ram_size_code:02X}",
            "ram_kib": self.ram_kib,
            "ram_banks": self.ram_banks,
            "header_checksum": f"0x{self.header_checksum:02X}",
            "global_checksum": f"0x{self.global_checksum:04X}",
            "logo_ok": self.logo_ok,
            "diagnostics": list(self.diagnostics),
        }


def header_checksum(data: bytes) -> int:
    """Checksum 0x14D: resta iterativa de los bytes 0x134..0x14C."""
    x = 0
    for byte in data[0x134:0x14D]:
        x = (x - byte - 1) & 0xFF
    return x


def global_checksum(data: bytes) -> int:
    """Suma de todos los bytes salvo 0x14E/0x14F, modulo 65536."""
    total = sum(data) - data[0x14E] - data[0x14F]
    return total & 0xFFFF


def read_rom(path: Path) -> Tuple[bytes, RomHeader]:
    if not path.is_file():
        raise GBCError(f"No existe el ROM {path}")
    data = path.read_bytes()
    if len(data) < 0x150:
        raise GBCError(f"{path} es demasiado pequeno para ser un ROM de GB ({len(data)} bytes)")

    title_raw = data[0x134:0x144].split(b"\x00", 1)[0]
    try:
        title = title_raw.decode("ascii")
    except UnicodeDecodeError:
        title = title_raw.decode("latin-1", "replace")
    title = "".join(ch if 32 <= ord(ch) < 127 else "?" for ch in title).strip()

    hdr = RomHeader(
        path=path,
        size=len(data),
        title=title,
        cgb_flag=data[0x143],
        cartridge_type=data[0x147],
        rom_size_code=data[0x148],
        ram_size_code=data[0x149],
        header_checksum=data[0x14D],
        global_checksum=int.from_bytes(data[0x14E:0x150], "big"),
        logo_ok=data[0x104:0x134] == NINTENDO_LOGO,
    )

    diag = hdr.diagnostics
    if not hdr.logo_ok:
        diag.append("Logo de Nintendo invalido en 0x104-0x133 (el boot ROM puede rechazar el cartucho).")
    if header_checksum(data) != hdr.header_checksum:
        diag.append(
            f"Header checksum incorrecto: 0x{hdr.header_checksum:02X}, deberia ser 0x{header_checksum(data):02X}."
        )
    if global_checksum(data) != hdr.global_checksum:
        diag.append(
            f"Global checksum incorrecto: 0x{hdr.global_checksum:04X}, deberia ser 0x{global_checksum(data):04X}."
        )
    if hdr.size != hdr.expected_size:
        diag.append(
            f"Tamano {hdr.size} bytes no coincide con el declarado ({hdr.expected_size} bytes / "
            f"{hdr.rom_banks} bancos)."
        )
    if hdr.cgb_flag not in (0x80, 0xC0):
        diag.append("Byte 0x143 sin flag CGB: el juego no podra usar paletas, VRAM bancos ni doble velocidad.")
    if hdr.cartridge_type in (0x00, 0x08, 0x09) and hdr.rom_banks > 2:
        diag.append("ROM > 32 KiB con cartucho sin MBC: el bank switching no funcionara.")
    if hdr.ram_size_code == 0x01:
        diag.append("RAM de 2 KiB (codigo 0x01): GBDK no soporta ese tamano, usa 8 KiB (0x02) o mas.")

    return data, hdr


def bank_usage(data: bytes, bank_size: int = 0x4000) -> List[int]:
    """Bytes no-0xFF por banco (aproximacion de espacio usado).

    El ultimo byte ocupado se calcula escaneando desde el final del banco; es
    una cota superior fiable para ROMs de GBDK, que rellena con 0xFF.
    """
    usage = []
    for start in range(0, len(data), bank_size):
        chunk = data[start : start + bank_size]
        end = len(chunk)
        while end > 0 and chunk[end - 1] == 0xFF:
            end -= 1
        usage.append(end)
    return usage


# ---------------------------------------------------------------------------
# project.json
# ---------------------------------------------------------------------------


DEFAULT_PROJECT: Dict[str, Any] = {
    "name": "Game",
    "rom": "game.gbc",
    "title": "GBC GAME",
    "cgb": "only",
    "mbc": "mbc5+ram+batt",
    "ram_banks": 4,
    "rom_banks": "auto",
    "autobank": True,
    "profile": "speed",
    "sources": ["src", "assets"],
    "includes": ["src", "assets"],
    "defines": {},
    "assets": "assets.json",
}


def load_project(project_dir: Path) -> Dict[str, Any]:
    """Carga project.json con los valores por defecto aplicados."""
    cfg = dict(DEFAULT_PROJECT)
    path = project_dir / "project.json"
    if path.is_file():
        with path.open("r", encoding="utf-8") as fh:
            try:
                user = json.load(fh)
            except json.JSONDecodeError as exc:
                raise GBCError(f"project.json invalido: {exc}") from exc
        if not isinstance(user, dict):
            raise GBCError("project.json debe contener un objeto JSON")
        cfg.update(user)
    return cfg


def project_sources(cfg: Dict[str, Any], project_dir: Path) -> List[Path]:
    files: List[Path] = []
    for entry in cfg.get("sources", ["src"]):
        base = (project_dir / entry).resolve()
        if base.is_file():
            files.append(base)
        elif base.is_dir():
            files.extend(sorted(p for p in base.rglob("*.c") if p.is_file()))
            files.extend(sorted(p for p in base.rglob("*.s") if p.is_file()))
    # Un mismo archivo puede aparecer dos veces si "src" y "assets" se solapan.
    unique: List[Path] = []
    seen = set()
    for f in files:
        if f not in seen:
            seen.add(f)
            unique.append(f)
    return unique


def project_includes(cfg: Dict[str, Any], project_dir: Path) -> List[Path]:
    dirs: List[Path] = []
    for entry in cfg.get("includes", []):
        path = (project_dir / entry).resolve()
        if path.is_dir():
            dirs.append(path)
    return dirs


def mbc_byte(value: Any) -> int:
    if isinstance(value, int):
        return value & 0xFF
    text = str(value).strip().lower()
    if text.startswith("0x"):
        return int(text, 16) & 0xFF
    if text.isdigit():
        return int(text) & 0xFF
    if text in MBC_ALIASES:
        return MBC_ALIASES[text]
    raise GBCError(f"Tipo de MBC desconocido: {value!r}")


def build_lcc_flags(cfg: Dict[str, Any], project_dir: Path) -> Tuple[List[str], Dict[str, Any]]:
    """Traduce project.json a argumentos de lcc y devuelve metadatos."""
    flags: List[str] = []

    cgb = str(cfg.get("cgb", "only")).lower()
    if cgb in ("only", "cgb-only", "exclusive"):
        flags.append("-Wm-yC")
    elif cgb in ("compat", "compatible", "both", "dmg-compat"):
        flags.append("-Wm-yc")
    elif cgb in ("dmg", "none", "off"):
        pass
    else:
        raise GBCError(f"cgb invalido en project.json: {cfg.get('cgb')!r} (only|compat|dmg)")

    mbc = mbc_byte(cfg.get("mbc", "mbc5+ram+batt"))
    flags.append(f"-Wl-yt0x{mbc:02X}")

    ram_banks = int(cfg.get("ram_banks", 4) or 0)
    if ram_banks:
        flags.append(f"-Wm-ya{ram_banks}")

    rom_banks = cfg.get("rom_banks", "auto")
    if str(rom_banks).lower() in ("auto", "0"):
        flags.append("-Wm-yoA")
    else:
        flags.append(f"-Wm-yo{int(rom_banks)}")

    if cfg.get("autobank", True):
        flags += ["-autobank", "-Wb-ext=.rel"]

    # El titulo viaja como un unico argumento de lcc: sin espacios ni simbolos,
    # o lcc lo parte y el enlazador recibe basura.
    title = "".join(ch for ch in str(cfg.get("title", "GBC GAME")).upper() if ch.isalnum())[:11]
    if title:
        flags.append(f"-Wm-yn{title}")

    profile = str(cfg.get("profile", "speed")).lower()
    if profile == "speed":
        flags.append("-Wf--opt-code-speed")
    elif profile == "size":
        flags.append("-Wf--opt-code-size")
    elif profile in ("balanced", "default", "none"):
        pass
    else:
        raise GBCError(f"profile invalido: {profile!r} (speed|size|balanced)")

    for path in project_includes(cfg, project_dir):
        flags.append(f"-I{path}")

    for key, value in (cfg.get("defines") or {}).items():
        flags.append(f"-D{key}={value}" if value is not None and value is not True else f"-D{key}")

    # Informacion de enlace util para romusage/ihxcheck y depuracion.
    flags += ["-Wl-j"]

    meta = {
        "cgb": cgb,
        "mbc": mbc,
        "mbc_name": CARTRIDGE_TYPES.get(mbc, f"0x{mbc:02X}"),
        "ram_banks": ram_banks,
        "ram_kib": ram_banks * 8,
        "rom_banks": rom_banks,
        "profile": profile,
        "autobank": bool(cfg.get("autobank", True)),
    }
    return flags, meta


def rom_extension(cfg: Dict[str, Any]) -> str:
    rom = str(cfg.get("rom", "game.gbc"))
    return Path(rom).suffix.lower() or ".gbc"


def fmt_bytes(n: int) -> str:
    return f"{n:,} B".replace(",", ".")


def warn(msg: str) -> None:
    print(f"[aviso] {msg}")


def info(msg: str) -> None:
    print(f"[gbc] {msg}")


def fail(msg: str, code: int = 1) -> "None":
    print(f"[error] {msg}", file=sys.stderr)
    raise SystemExit(code)
