#!/usr/bin/env python3
"""
Pipeline por etapas con puerta de aprobacion humana.

La regla es una sola: **ninguna etapa arranca hasta que el usuario acepte lo que
produjo la anterior**. El estado vive en `<proyecto>/.gates.json` (fuera de
`build/`, para que `build.py --clean` no borre las aprobaciones).

Etapas, en orden:

    1 arte     determinista  gen_art -> assets --force -> art_guard -> frame_report
    2 build    determinista  build -> check_gfx
    3 qa       agente        capturas y veredicto en scratch/qa-report.json
    4 docs     agente        NOTES.md de handoff
    5 entrega  determinista  verify --frames 90

Las etapas deterministas las ejecuta este script. Las de agente no: solo dejan
el encargo escrito en `build/gates/<etapa>.prompt.txt` y esperan el artefacto.
Aceptar es cosa del usuario; el agente pide la aceptacion y se detiene.

Uso:
    python scripts/gate.py <proyecto> status
    python scripts/gate.py <proyecto> run <etapa>
    python scripts/gate.py <proyecto> accept <etapa> [--nota "..."]
    python scripts/gate.py <proyecto> reject <etapa> --nota "..."
    python scripts/gate.py <proyecto> reset [<etapa>]

Codigos: 0 bien, 1 fallo de la etapa o del contrato, 2 etapa bloqueada.
"""

from __future__ import annotations

import argparse
import json
import re
import sys
from datetime import datetime
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent))

import gbc_common as gbc  # noqa: E402
import ship  # noqa: E402

ORDEN = ["arte", "build", "qa", "docs", "entrega"]
TIPO = {"arte": "determinista", "build": "determinista", "qa": "agente", "docs": "agente", "entrega": "determinista"}
AGENTE = {"qa": "pixel-qa", "docs": "handoff-docs"}
SALIDA = {
    "arte": "build/gates/arte.log",
    "build": "build/gates/build.log",
    "qa": "scratch/qa-report.json",
    "docs": "NOTES.md",
    "entrega": "build/gates/entrega.log",
}
SIN_HACER = "sin_hacer"
PENDIENTE = "pendiente_aceptacion"
ACEPTADO = "aceptado"
RECHAZADO = "rechazado"


def parse_args(argv=None):
    p = argparse.ArgumentParser(description="Pipeline por etapas con aprobacion humana.")
    p.add_argument("project", nargs="?", default=".")
    p.add_argument("accion", nargs="?", default="status", choices=["status", "run", "accept", "reject", "reset"])
    p.add_argument("etapa", nargs="?")
    p.add_argument("--nota", default="")
    p.add_argument("--json", action="store_true")
    return p.parse_args(argv)


def _now() -> str:
    return datetime.now().isoformat(timespec="seconds")


def _ts(iso: str | None) -> float | None:
    if not iso:
        return None
    try:
        return datetime.fromisoformat(iso).timestamp()
    except ValueError:
        return None


# --- estado ---------------------------------------------------------------


def state_path(project: Path) -> Path:
    return project / ".gates.json"


def load_state(project: Path) -> dict:
    path = state_path(project)
    if path.exists():
        try:
            data = json.loads(path.read_text(encoding="utf-8-sig"))
        except json.JSONDecodeError as exc:
            raise gbc.GBCError(f"{path.name} corrupto: {exc}") from exc
        data.setdefault("stages", {})
        for name in ORDEN:
            data["stages"].setdefault(name, {"estado": SIN_HACER})
        return data
    return {
        "version": 1,
        "proyecto": project.name,
        "orden": ORDEN,
        "stages": {name: {"estado": SIN_HACER} for name in ORDEN},
    }


def save_state(project: Path, state: dict) -> None:
    state_path(project).write_text(json.dumps(state, indent=2, ensure_ascii=False) + "\n", encoding="utf-8")


def _idx(arg: str) -> int:
    if arg in ORDEN:
        return ORDEN.index(arg)
    if arg.isdigit() and 1 <= int(arg) <= len(ORDEN):
        return int(arg) - 1
    raise gbc.GBCError(f"etapa desconocida: {arg!r} (usa {', '.join(ORDEN)} o 1..{len(ORDEN)})")


def _pendientes_previas(state: dict, i: int) -> list[str]:
    return [ORDEN[j] for j in range(i) if state["stages"][ORDEN[j]].get("estado") != ACEPTADO]


# --- contrato de cada etapa -----------------------------------------------


def _log(project: Path, name: str) -> Path:
    return project / "build" / "gates" / f"{name}.log"


def _rom(project: Path) -> Path | None:
    cands = sorted((project / "build").glob("*.gbc"))
    return cands[0] if cands else None


def _faltan(project: Path, name: str, stage: dict) -> list[str]:
    """Que le falta al artefacto para poder aceptarse. Vacio = se puede aceptar."""
    faltan: list[str] = []
    start = _ts(stage.get("iniciado"))

    def rel(p: Path) -> str:
        try:
            return p.relative_to(project).as_posix()
        except ValueError:
            return str(p)

    if name in ("arte", "build", "entrega"):
        log = _log(project, name)
        if not log.exists():
            faltan.append(f"no existe {rel(log)} (nada ejecutado)")
        elif start and log.stat().st_mtime < start:
            faltan.append(f"{rel(log)} es mas viejo que esta ejecucion")
        else:
            txt = log.read_text(encoding="utf-8-sig", errors="replace")
            esperado = {"arte": "ARTE: OK", "build": "[OK]", "entrega": "RESULTADO: OK"}[name]
            if esperado not in txt:
                faltan.append(f"{rel(log)} no contiene '{esperado}'")
        if name == "build":
            rom = _rom(project)
            if rom is None:
                faltan.append("no hay ninguna ROM en build/")
            elif start and rom.stat().st_mtime < start:
                faltan.append(f"{rel(rom)} es mas vieja que esta ejecucion")

    if name == "qa":
        rep = project / "scratch" / "qa-report.json"
        if not rep.exists():
            faltan.append(f"no existe {rel(rep)}")
        else:
            if start and rep.stat().st_mtime < start:
                faltan.append(f"{rel(rep)} es mas viejo que esta ejecucion")
            try:
                data = json.loads(rep.read_text(encoding="utf-8-sig"))
            except json.JSONDecodeError as exc:
                data = None
                faltan.append(f"{rel(rep)} no es JSON valido: {exc}")
            if isinstance(data, dict):
                if data.get("veredicto") not in ("ok", "fallo"):
                    faltan.append("qa-report.json sin 'veredicto' (ok|fallo)")
                if not data.get("capturas"):
                    faltan.append("qa-report.json sin 'capturas' (lista de PNG revisados)")
                if not data.get("resumen"):
                    faltan.append("qa-report.json sin 'resumen'")

    if name == "docs":
        notes = project / "NOTES.md"
        if not notes.exists():
            faltan.append("no existe NOTES.md")
        elif start and notes.stat().st_mtime < start:
            faltan.append("NOTES.md no se ha tocado desde que empezo la etapa")
        else:
            txt = notes.read_text(encoding="utf-8-sig", errors="replace")
            for clave in ("OAM", "tiles"):
                if clave.lower() not in txt.lower():
                    faltan.append(f"NOTES.md no menciona '{clave}'")
    return faltan


# --- ejecucion ------------------------------------------------------------


def _cadena(project: Path, name: str) -> list[tuple[str, object]]:
    if name == "arte":
        return [
            ("gen_art", lambda p, f: ship.step_gen_art(p)),
            ("assets", lambda p, f: ship.step_assets(p)),
            ("art_guard", lambda p, f: ship.step_art_guard(p)),
            ("frame_report", lambda p, f: ship.step_frames(p)),
        ]
    if name == "build":
        return [("build", lambda p, f: ship.step_build(p)), ("check_gfx", lambda p, f: ship.step_gfx(p))]
    return [("verify", lambda p, f: ship.step_verify(p, f))]


def _claves(name: str, texto: str) -> list[str]:
    """Las lineas que el usuario necesita leer para aceptar o rechazar."""
    patrones = {
        "arte": (r"ARTE: ", r"FRAMES: ", r"pies: ", r"\[error\]", r"\[aviso\]"),
        "build": (r"ROM\s", r"bytes \|", r"banco 0", r"\[OK\] .*tiles", r"\[error\]"),
        "entrega": (r"RESULTADO:", r"\[error\]"),
    }[name]
    out = []
    for line in texto.splitlines():
        if any(re.search(p, line) for p in patrones):
            out.append(line.strip())
    return out


def _run(project: Path, state: dict, arg: str) -> int:
    i = _idx(arg)
    name = ORDEN[i]
    bloqueo = _pendientes_previas(state, i)
    if bloqueo:
        print(f"[error] '{name}' esta bloqueada: antes hay que aceptar {', '.join(bloqueo)}")
        print(f"        asi se evita el retrabajo: python scripts/gate.py {project.name} status")
        return 2

    stage = state["stages"][name]
    stage.update({"estado": SIN_HACER, "iniciado": _now(), "terminado": None, "aceptado": None, "nota": ""})

    if TIPO[name] == "agente":
        prompt = _write_prompt(project, name)
        stage["estado"] = PENDIENTE
        print(f"[{name}] etapa de agente: nada se ejecuta solo.")
        print(f"        encargo: {prompt.relative_to(project)}")
        print(f"        agente:  gbc/agents/{AGENTE[name]}.md")
        print(f"        salida:  {SALIDA[name]}")
        print(f"        cuando el agente termine y revises: python scripts/gate.py {project.name} accept {name}")
        save_state(project, state)
        return 0

    log = _log(project, name)
    log.parent.mkdir(parents=True, exist_ok=True)
    trozos = []
    code = 0
    for paso, fn in _cadena(project, name):
        c, out = fn(project, 90)
        trozos.append(f"### {paso} (codigo {c})\n{out}")
        if c != 0:
            code = c
            break
    texto = "\n".join(trozos)
    log.write_text(texto + "\n", encoding="utf-8")

    stage["terminado"] = _now()
    stage["estado"] = PENDIENTE if code == 0 else RECHAZADO
    save_state(project, state)

    for line in _claves(name, texto):
        print(f"  {line}")
    print(f"  log completo: {log.relative_to(project)}")
    if code != 0:
        print(f"[FALLO] la etapa '{name}' no paso; corrige y repite el run")
        return 1
    print(f"[{name}] ejecutada. NO se avanza: falta que el usuario la acepte.")
    print(f"        revisa el log y luego: python scripts/gate.py {project.name} accept {name}")
    return 0


def _write_prompt(project: Path, name: str) -> Path:
    out = _log(project, name).with_suffix(".prompt.txt")
    out.parent.mkdir(parents=True, exist_ok=True)
    agente = AGENTE[name]
    if name == "qa":
        contrato = (
            "Escribe scratch/qa-report.json con este esquema exacto:\n"
            '  {"veredicto": "ok" | "fallo",\n'
            '   "resumen": "<2-4 lineas, en espanol>",\n'
            '   "capturas": ["scratch/qa/01-idle.png", ...],\n'
            '   "problemas": [{"que": "...", "donde": "pose/frame", "arreglo": "..."}]}\n'
            "Cada captura debe existir en disco y estar mirada de verdad."
        )
        alcance = "scratch/qa/** y scratch/qa-report.json; no toques src/, assets.json ni NOTES.md"
    else:
        contrato = (
            "Actualiza NOTES.md (es el handoff, no un diario): tiles por asset, reparto de OAM,\n"
            "constantes de geometria (PLAYER_FEET, HERO_DRAW_DY), pipeline y trampas nuevas\n"
            "con sintoma/causa/arreglo. Nada que no hayas compilado o ejecutado."
        )
        alcance = "NOTES.md; no toques src/, assets.json ni los scripts"
    texto = (
        f"Etapa {ORDEN.index(name) + 1}/{len(ORDEN)} '{name}' del pipeline de {project.name}.\n"
        f"Agente: {agente} (lee gbc/agents/{agente}.md y sigue su contrato).\n\n"
        f"Contexto: las etapas anteriores estan aceptadas. Proyecto: {project.resolve()}\n\n"
        f"Entregable obligatorio:\n{contrato}\n\n"
        f"Alcance: {alcance}\n\n"
        f"Al terminar, pide la aceptacion del usuario y DETENTE:\n"
        f"  python scripts/gate.py {project.name} status\n"
        f"  python scripts/gate.py {project.name} accept {name}\n"
    )
    out.write_text(texto, encoding="utf-8")
    return out


def _accept(project: Path, state: dict, arg: str, nota: str) -> int:
    i = _idx(arg)
    name = ORDEN[i]
    stage = state["stages"][name]
    if stage.get("estado") != PENDIENTE:
        print(f"[error] '{name}' esta en '{stage.get('estado')}'; solo se acepta lo pendiente de aceptacion")
        print(f"        primero: python scripts/gate.py {project.name} run {name}")
        return 2
    faltan = _faltan(project, name, stage)
    if faltan:
        print(f"[error] no se puede aceptar '{name}', al artefacto le falta:")
        for f in faltan:
            print(f"        - {f}")
        return 1

    stage["estado"] = ACEPTADO
    stage["aceptado"] = _now()
    stage["nota"] = nota
    for j in range(i + 1, len(ORDEN)):
        state["stages"][ORDEN[j]] = {"estado": SIN_HACER}
    save_state(project, state)

    print(f"[{name}] ACEPTADA por el usuario.")
    if i + 1 < len(ORDEN):
        print(f"        siguiente: python scripts/gate.py {project.name} run {ORDEN[i + 1]}")
    else:
        print("        pipeline completo.")
    return 0


def _reject(project: Path, state: dict, arg: str, nota: str) -> int:
    i = _idx(arg)
    name = ORDEN[i]
    stage = state["stages"][name]
    if stage.get("estado") not in (PENDIENTE, ACEPTADO):
        print(f"[error] '{name}' esta en '{stage.get('estado')}'; no hay nada que rechazar")
        return 2
    if not nota:
        print("[error] un rechazo sin nota no sirve de nada: --nota \"que falla\"")
        return 1
    stage["estado"] = RECHAZADO
    stage["nota"] = nota
    stage["aceptado"] = None
    for j in range(i + 1, len(ORDEN)):
        state["stages"][ORDEN[j]] = {"estado": SIN_HACER}
    save_state(project, state)
    print(f"[{name}] RECHAZADA: {nota}")
    print(f"        corrige y repite: python scripts/gate.py {project.name} run {name}")
    return 0


def _reset(project: Path, state: dict, arg: str | None) -> int:
    if arg:
        i = _idx(arg)
        for j in range(i, len(ORDEN)):
            state["stages"][ORDEN[j]] = {"estado": SIN_HACER}
        print(f"[reset] desde '{ORDEN[i]}' en adelante")
    else:
        state["stages"] = {name: {"estado": SIN_HACER} for name in ORDEN}
        print("[reset] todas las etapas")
    save_state(project, state)
    return 0


def _status(project: Path, state: dict, as_json: bool) -> int:
    if as_json:
        print(json.dumps(state, indent=2, ensure_ascii=False))
        return 0
    print(f"pipeline de {project.name}: {state_path(project).name}")
    print(f"  {'#':>2} {'etapa':<8} {'tipo':<13} {'estado':<22} artefacto")
    for i, name in enumerate(ORDEN):
        st = state["stages"][name]
        extra = ""
        if st.get("estado") == ACEPTADO and st.get("aceptado"):
            extra = f" {st['aceptado'][11:16]}"
        if st.get("estado") == RECHAZADO and st.get("nota"):
            extra = f" ({st['nota'][:40]})"
        print(f"  {i + 1:>2} {name:<8} {TIPO[name]:<13} {st.get('estado', SIN_HACER) + extra:<22} {SALIDA[name]}")
    bloqueo = next((n for n in ORDEN if state["stages"][n].get("estado") != ACEPTADO), None)
    if bloqueo is None:
        print("SIGUIENTE: nada, pipeline completo")
        return 0
    st = state["stages"][bloqueo]
    if st.get("estado") == PENDIENTE:
        faltan = _faltan(project, bloqueo, st)
        if faltan:
            print(f"SIGUIENTE: '{bloqueo}' pendiente de aceptacion, pero le falta:")
            for f in faltan:
                print(f"           - {f}")
        else:
            print(f"SIGUIENTE: aceptar '{bloqueo}' -> python scripts/gate.py {project.name} accept {bloqueo}")
    elif st.get("estado") == RECHAZADO:
        print(f"SIGUIENTE: corregir y repetir '{bloqueo}' -> python scripts/gate.py {project.name} run {bloqueo}")
    else:
        print(f"SIGUIENTE: ejecutar '{bloqueo}' -> python scripts/gate.py {project.name} run {bloqueo}")
    return 0


def main(argv=None) -> int:
    opt = parse_args(argv)
    project = Path(opt.project).resolve()
    if not project.is_dir():
        raise gbc.GBCError(f"no existe el proyecto {project}")
    state = load_state(project)

    if opt.accion == "status":
        return _status(project, state, opt.json)
    if opt.accion in ("run", "accept", "reject") and not opt.etapa:
        raise gbc.GBCError(f"{opt.accion} necesita la etapa ({', '.join(ORDEN)})")
    if opt.accion == "run":
        return _run(project, state, opt.etapa)
    if opt.accion == "accept":
        return _accept(project, state, opt.etapa, opt.nota)
    if opt.accion == "reject":
        return _reject(project, state, opt.etapa, opt.nota)
    return _reset(project, state, opt.etapa)


if __name__ == "__main__":
    try:
        raise SystemExit(main())
    except gbc.GBCError as exc:
        print(f"[error] {exc}", file=sys.stderr)
        raise SystemExit(1)
