#!/usr/bin/env python3
"""Renombrado masivo de archivos con simulación, confirmación y reversión."""

import argparse
import json
import os
import sys
import uuid
from datetime import datetime
from pathlib import Path

PREFIJO_LOG = "log_renombrado_"
CARACTERES_PROHIBIDOS = set('<>:"/\\|?*\0')  # inválidos en Windows y/o Linux


# ---------- Argumentos ----------

def texto_seguro(valor: str) -> str:
    """Rechaza texto que no puede formar parte de un nombre de archivo.

    Sin esto, --prefijo "../" movería archivos fuera de la carpeta.
    """
    if CARACTERES_PROHIBIDOS & set(valor):
        raise argparse.ArgumentTypeError(f"caracteres no permitidos en: {valor!r}")
    return valor


def entero_no_negativo(valor: str) -> int:
    """Convierte a entero y rechaza negativos."""
    try:
        numero = int(valor)
    except ValueError:
        raise argparse.ArgumentTypeError(f"no es un entero: {valor!r}")
    if numero < 0:
        raise argparse.ArgumentTypeError("debe ser 0 o mayor")
    return numero


def crear_parser() -> argparse.ArgumentParser:
    """Define la interfaz de línea de comandos."""
    p = argparse.ArgumentParser(description="Renombra archivos de una carpeta.")
    p.add_argument("carpeta", nargs="?", type=Path, help="carpeta a procesar")
    p.add_argument("--patron", default="*", help='filtro, ej. "*.jpg" (por defecto: todos)')
    p.add_argument("--numerar", metavar="BASE", type=texto_seguro,
                   help="reemplaza el nombre por BASE_001, BASE_002...")
    p.add_argument("--inicio", type=entero_no_negativo, default=1, help="primer número")
    p.add_argument("--digitos", type=entero_no_negativo, default=3, help="ceros de relleno")
    p.add_argument("--ordenar", choices=["nombre", "fecha"], default="nombre",
                   help="orden para numerar")
    p.add_argument("--reemplazar", nargs=2, metavar=("VIEJO", "NUEVO"),
                   action="append", default=[], help="repetible")
    caja = p.add_mutually_exclusive_group()
    caja.add_argument("--minusculas", action="store_true")
    caja.add_argument("--mayusculas", action="store_true")
    p.add_argument("--fecha", action="store_true",
                   help="antepone la fecha de modificación (AAAA-MM-DD)")
    p.add_argument("--prefijo", type=texto_seguro, default="")
    p.add_argument("--sufijo", type=texto_seguro, default="")
    p.add_argument("--incluir-ocultos", action="store_true")
    p.add_argument("--simular", action="store_true", help="solo muestra los cambios")
    p.add_argument("--revertir", metavar="LOG", type=Path, help="deshace usando un log")
    return p


def validar_argumentos(parser: argparse.ArgumentParser, args: argparse.Namespace) -> None:
    """Comprueba las reglas que argparse no puede expresar por sí solo."""
    if args.revertir:
        if not args.revertir.is_file():
            parser.error(f"no existe el log: {args.revertir}")
        return
    if not args.carpeta or not args.carpeta.is_dir():
        parser.error("indica una carpeta existente")
    if not any([args.numerar, args.reemplazar, args.minusculas, args.mayusculas,
                args.fecha, args.prefijo, args.sufijo]):
        parser.error("indica al menos una transformación (ver --help)")
    for viejo, nuevo in args.reemplazar:
        if not viejo:
            parser.error("VIEJO no puede estar vacío en --reemplazar")
        if CARACTERES_PROHIBIDOS & set(nuevo):
            parser.error(f"caracteres no permitidos en: {nuevo!r}")


# ---------- Planificación (no modifica nada) ----------

def listar_archivos(carpeta: Path, patron: str, ocultos: bool, orden: str) -> list[Path]:
    """Devuelve los archivos a procesar (sin subcarpetas, enlaces ni logs)."""
    archivos = [
        r for r in carpeta.glob(patron)
        if r.parent == carpeta and r.is_file() and not r.is_symlink()
        and not r.name.startswith(PREFIJO_LOG)
        and (ocultos or not r.name.startswith("."))
    ]
    if orden == "fecha":
        return sorted(archivos, key=lambda r: (r.stat().st_mtime, r.name))
    return sorted(archivos, key=lambda r: r.name.casefold())


def nuevo_nombre(ruta: Path, numero: int, args: argparse.Namespace) -> str:
    """Calcula el nombre nuevo. La extensión nunca se modifica."""
    base = ruta.stem
    if args.numerar is not None:
        base = f"{args.numerar}_{numero:0{args.digitos}d}"
    for viejo, nuevo in args.reemplazar:
        base = base.replace(viejo, nuevo)
    if args.minusculas:
        base = base.lower()
    elif args.mayusculas:
        base = base.upper()
    if not base:
        raise ValueError(f"'{ruta.name}' se quedaría sin nombre")
    if args.fecha:
        fecha = datetime.fromtimestamp(ruta.stat().st_mtime).strftime("%Y-%m-%d")
        base = f"{fecha}_{base}"
    # Prefijo y sufijo van al final para respetar lo que escribiste
    return f"{args.prefijo}{base}{args.sufijo}{ruta.suffix}"


def crear_plan(archivos: list[Path], args: argparse.Namespace) -> list[tuple[str, str]]:
    """Lista de (nombre_actual, nombre_nuevo), solo para los que cambian."""
    plan = []
    for numero, ruta in enumerate(archivos, start=args.inicio):
        nombre = nuevo_nombre(ruta, numero, args)
        if nombre != ruta.name:
            plan.append((ruta.name, nombre))
    return plan


def buscar_conflictos(carpeta: Path, plan: list[tuple[str, str]]) -> list[str]:
    """Detecta nombres repetidos o que pisarían un archivo existente.

    Se compara con casefold() porque en Windows y macOS 'A.txt' y 'a.txt'
    suelen ser el mismo archivo.
    """
    origenes = {viejo for viejo, _ in plan}
    ocupados = {r.name.casefold() for r in carpeta.iterdir() if r.name not in origenes}
    conflictos, destinos = [], set()
    for viejo, nuevo in plan:
        clave = nuevo.casefold()
        if clave in ocupados:
            conflictos.append(f"{viejo} -> {nuevo}: ya existe un archivo con ese nombre")
        elif clave in destinos:
            conflictos.append(f"{viejo} -> {nuevo}: dos archivos tendrían el mismo nombre")
        destinos.add(clave)
    return conflictos


# ---------- Ejecución y reversión ----------

def anotar(log: Path, dato: dict) -> None:
    """Añade una línea al log y fuerza su escritura en disco."""
    with log.open("a", encoding="utf-8") as f:
        f.write(json.dumps(dato) + "\n")
        f.flush()
        os.fsync(f.fileno())


def mover(origen: Path, destino: Path) -> None:
    """Renombra sin sobrescribir (en Linux, rename pisa sin avisar)."""
    if destino.exists():
        raise FileExistsError(f"ya existe: {destino.name}")
    origen.rename(destino)


def aplicar(carpeta: Path, plan: list[tuple[str, str]]) -> Path:
    """Renombra en dos fases y registra cada paso ANTES de hacerlo.

    Fase 1: original -> temporal. Fase 2: temporal -> final.
    Así funcionan cadenas e intercambios (001 -> 002, 002 -> 001).
    """
    marca = datetime.now().strftime("%Y%m%d_%H%M%S_%f")
    log = carpeta / f"{PREFIJO_LOG}{marca}.jsonl"
    temporales = [f".tmp_{uuid.uuid4().hex}" for _ in plan]
    pasos = [(viejo, tmp) for (viejo, _), tmp in zip(plan, temporales)]
    pasos += [(tmp, nuevo) for (_, nuevo), tmp in zip(plan, temporales)]
    try:
        for indice, (origen, destino) in enumerate(pasos):
            anotar(log, {"id": indice, "origen": origen, "destino": destino})
            mover(carpeta / origen, carpeta / destino)
    except (OSError, KeyboardInterrupt):
        print("\nFalló a mitad de camino; deshaciendo...", file=sys.stderr)
        if log.exists():
            revertir(log)
        raise
    return log


def leer_pendientes(log: Path) -> list[dict]:
    """Lee el log y devuelve los pasos que aún no se han deshecho."""
    pasos, deshechos = [], set()
    for linea in log.read_text(encoding="utf-8").splitlines():
        dato = json.loads(linea)
        if "deshecho" in dato:
            deshechos.add(dato["deshecho"])
            continue
        # Un log manipulado no debe poder mover archivos fuera de la carpeta
        for nombre in (dato["origen"], dato["destino"]):
            if Path(nombre).name != nombre:
                raise ValueError(f"nombre sospechoso en el log: {nombre!r}")
        pasos.append(dato)
    return [p for p in pasos if p["id"] not in deshechos]


def revertir(log: Path) -> None:
    """Deshace los pasos del log en orden inverso."""
    carpeta = log.parent
    for paso in reversed(leer_pendientes(log)):
        origen, destino = carpeta / paso["origen"], carpeta / paso["destino"]
        if destino.exists() and not origen.exists():
            mover(destino, origen)
        elif not (origen.exists() and not destino.exists()):  # no es "nunca ocurrió"
            raise OSError(f"estado inesperado: {origen.name} / {destino.name}")
        anotar(log, {"deshecho": paso["id"]})
    log.rename(log.with_name(log.name + ".revertido"))


# ---------- Programa principal ----------

def confirmar(pregunta: str) -> bool:
    """Solo acepta una respuesta afirmativa explícita."""
    return input(f"{pregunta} [s/N]: ").strip().lower() in {"s", "si", "sí"}


def ejecutar(args: argparse.Namespace) -> int:
    """Coordina el flujo completo y devuelve el código de salida."""
    if args.revertir:
        if confirmar(f"¿Revertir los cambios de {args.revertir.name}?"):
            revertir(args.revertir.resolve())
            print("Cambios revertidos.")
        return 0

    carpeta = args.carpeta.resolve()
    archivos = listar_archivos(carpeta, args.patron, args.incluir_ocultos, args.ordenar)
    plan = crear_plan(archivos, args)
    if not plan:
        print("No hay nada que renombrar.")
        return 0

    for viejo, nuevo in plan:
        print(f"  {viejo}  ->  {nuevo}")

    conflictos = buscar_conflictos(carpeta, plan)
    if conflictos:
        print("\nConflictos (no se ha modificado nada):", *conflictos, sep="\n  ")
        return 1
    if args.simular:
        print(f"\nSimulación: {len(plan)} archivo(s) cambiarían.")
        return 0
    if not confirmar(f"\n¿Renombrar {len(plan)} archivo(s)?"):
        print("Cancelado.")
        return 0

    log = aplicar(carpeta, plan)
    print(f'Listo. Para deshacer: python renombrar.py --revertir "{log}"')
    return 0


def main() -> int:
    """Punto de entrada con manejo de errores."""
    parser = crear_parser()
    args = parser.parse_args()
    validar_argumentos(parser, args)
    try:
        return ejecutar(args)
    except (KeyboardInterrupt, EOFError):
        print("\nInterrumpido.", file=sys.stderr)
        return 130
    except (OSError, ValueError, KeyError) as error:
        print(f"Error: {error}", file=sys.stderr)
        return 1


if __name__ == "__main__":
    sys.exit(main())