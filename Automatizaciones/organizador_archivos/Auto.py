#!/usr/bin/env python3
"""Organiza los archivos de una carpeta en subcarpetas por tipo."""

import argparse
import json
import shutil
import sys
from datetime import datetime
from pathlib import Path

# Categoría -> extensiones. Edita aquí o usa --config.
CATEGORIAS = {
    "imagenes": [".jpg", ".jpeg", ".png", ".gif", ".webp", ".bmp", ".svg", ".heic"],
    "documentos": [".pdf", ".doc", ".docx", ".txt", ".md", ".xls", ".xlsx",
                   ".ppt", ".pptx", ".csv", ".odt"],
    "videos": [".mp4", ".mkv", ".avi", ".mov", ".webm", ".wmv"],
    "comprimidos": [".zip", ".rar", ".7z", ".tar", ".gz", ".bz2", ".xz"],
}
NOMBRE_LOG = ".organizador_log.json"
# Descargas incompletas: moverlas podría romperlas
TEMPORALES = {".crdownload", ".part", ".tmp", ".download"}


def crear_parser() -> argparse.ArgumentParser:
    """Define las opciones de la línea de comandos."""
    parser = argparse.ArgumentParser(description="Organiza archivos por tipo.")
    parser.add_argument("--carpeta", required=True, type=Path, help="carpeta a organizar")
    parser.add_argument("--simular", action="store_true", help="muestra sin mover nada")
    parser.add_argument("--config", type=Path, help="JSON con tus propias categorías")
    # No tiene sentido organizar y deshacer a la vez
    modo = parser.add_mutually_exclusive_group()
    modo.add_argument("--por-fecha", action="store_true", help="agrega subcarpeta año-mes")
    modo.add_argument("--deshacer", action="store_true", help="revierte la última ejecución")
    return parser


def cargar_extensiones(config: Path | None) -> dict[str, str]:
    """Devuelve un diccionario extensión -> categoría."""
    categorias = CATEGORIAS
    if config:
        categorias = json.loads(config.read_text(encoding="utf-8"))
    if not isinstance(categorias, dict):
        raise ValueError("la configuración debe ser un objeto JSON")

    extensiones = {}
    for categoria, lista in categorias.items():
        # Evita rutas como "../fuera" en el nombre de la categoría
        if categoria in ("", ".", "..") or Path(categoria).name != categoria:
            raise ValueError(f"nombre de categoría no válido: {categoria!r}")
        if not isinstance(lista, list) or not all(isinstance(e, str) for e in lista):
            raise ValueError(f"'{categoria}' debe tener una lista de extensiones")
        for extension in lista:
            extensiones[extension.lower()] = categoria
    return extensiones


def listar_archivos(carpeta: Path, excluir: set[Path]) -> list[Path]:
    """Archivos normales del primer nivel que es seguro mover."""
    return sorted(
        ruta for ruta in carpeta.iterdir()
        if ruta.is_file()
        and not ruta.is_symlink()
        and not ruta.name.startswith(".")  # ocultos, incluido el log
        and ruta.suffix.lower() not in TEMPORALES
        and ruta.resolve() not in excluir
    )
def nombre_carpeta_libre(carpeta: Path, nombre: str) -> str:
    """Evita usar como categoría un archivo o un enlace que ya existe."""
    candidata, numero = nombre, 1
    while (carpeta / candidata).is_symlink() or (carpeta / candidata).is_file():
        candidata = f"{nombre} ({numero})"
        numero += 1
    return candidata

def carpeta_destino(archivo: Path, extensiones: dict, por_fecha: bool) -> Path:
    """Calcula la subcarpeta (relativa) que le corresponde a un archivo."""
    categoria = extensiones.get(archivo.suffix.lower(), "otros")
    destino = Path(nombre_carpeta_libre(archivo.parent, categoria))
    
    if por_fecha:
        fecha = datetime.fromtimestamp(archivo.stat().st_mtime)
        destino /= fecha.strftime("%Y-%m")
    return destino


def ruta_libre(ruta: Path) -> Path:
    """Si la ruta ya existe, agrega (1), (2)... para no sobrescribir."""
    candidata, numero = ruta, 1
    while candidata.exists() or candidata.is_symlink():
        candidata = ruta.with_name(f"{ruta.stem} ({numero}){ruta.suffix}")
        numero += 1
    return candidata


def leer_log(carpeta: Path) -> list[dict]:
    """Lee el historial de ejecuciones (lista vacía si no existe)."""
    log = carpeta / NOMBRE_LOG
    if not log.exists():
        return []
    return json.loads(log.read_text(encoding="utf-8"))


def ocultar(ruta: Path) -> None:
    """En Windows el punto inicial no oculta: hay que marcar el atributo."""
    if sys.platform == "win32":
        import ctypes  # solo se necesita en Windows
        atributo_oculto = 0x02
        ctypes.windll.kernel32.SetFileAttributesW(str(ruta), atributo_oculto)


def guardar_log(carpeta: Path, historial: list[dict]) -> None:
    """Escribe en un temporal y reemplaza, para no dejar el log a medias."""
    log = carpeta / NOMBRE_LOG
    if not historial:
        log.unlink(missing_ok=True)  # nada que deshacer: no dejar rastro
        return
    temporal = carpeta / ".organizador_log.tmp"
    temporal.write_text(json.dumps(historial, indent=2, ensure_ascii=False), encoding="utf-8")
    temporal.replace(log)
    ocultar(log)  # el reemplazo crea un archivo nuevo: se oculta cada vez


def carpetas_faltantes(carpeta: Path, destino: Path) -> list[str]:
    """Subcarpetas que habrá que crear (para borrarlas al deshacer)."""
    partes = [destino, *destino.parents][:-1]  # se descarta "."
    return [p.as_posix() for p in partes if not (carpeta / p).exists()]


def organizar(carpeta: Path, extensiones: dict, por_fecha: bool,
              simular: bool, excluir: set[Path]) -> int:
    """Mueve los archivos y registra cada movimiento. Devuelve los errores."""
    historial = leer_log(carpeta)  # si está dañado, falla antes de mover
    ejecucion = {"fecha": datetime.now().isoformat(timespec="seconds"),
                 "movimientos": [], "carpetas_creadas": []}
    errores = movidos = 0

    for archivo in listar_archivos(carpeta, excluir):
        try:
            subcarpeta = carpeta_destino(archivo, extensiones, por_fecha)
            destino = ruta_libre(carpeta / subcarpeta / archivo.name)
            relativo = destino.relative_to(carpeta).as_posix()
            if simular:
                print(f"[SIMULACIÓN] {archivo.name} -> {relativo}")
                continue

            nuevas = carpetas_faltantes(carpeta, subcarpeta)
            destino.parent.mkdir(parents=True, exist_ok=True)
            ejecucion["carpetas_creadas"] += nuevas
            # Se anota ANTES de mover: si se corta la luz, queda registrado
            ejecucion["movimientos"].append({"origen": archivo.name, "destino": relativo})
            if ejecucion not in historial:
                historial.append(ejecucion)
            guardar_log(carpeta, historial)
            try:
                archivo.rename(destino)
            except OSError:
                ejecucion["movimientos"].pop()
                guardar_log(carpeta, historial)
                raise
            movidos += 1
            print(f"{archivo.name} -> {relativo}")
        except OSError as error:
            errores += 1
            print(f"Error con {archivo.name}: {error}", file=sys.stderr)

    if not simular:
        print(f"Archivos movidos: {movidos}. Errores: {errores}.")
    return errores


def ruta_segura(carpeta: Path, relativa: str) -> Path:
    """Impide que un log manipulado toque archivos fuera de la carpeta."""
    ruta = carpeta / relativa
    if not ruta.parent.resolve().is_relative_to(carpeta):
        raise ValueError(f"ruta fuera de la carpeta en el log: {relativa}")
    return ruta


def restaurar(carpeta: Path, movimiento: dict, simular: bool) -> None:
    """Devuelve un archivo a su sitio sin sobrescribir."""
    actual = ruta_segura(carpeta, movimiento["destino"])
    original = ruta_segura(carpeta, movimiento["origen"])
    if not actual.exists():
        if original.exists():
            return  # nunca llegó a moverse o ya se restauró
        raise FileNotFoundError(f"no se encontró {movimiento['destino']}")
    original = ruta_libre(original)
    prefijo = "[SIMULACIÓN] " if simular else ""
    print(f"{prefijo}{movimiento['destino']} -> {original.name}")
    if not simular:
        actual.rename(original)


def borrar_vacias(carpeta: Path, creadas: list[str]) -> None:
    """Borra solo las carpetas que creó el script y quedaron vacías."""
    # Primero las más profundas
    for relativa in sorted(creadas, key=len, reverse=True):
        try:
            ruta_segura(carpeta, relativa).rmdir()  # falla si no está vacía
        except OSError:
            pass


def deshacer(carpeta: Path, simular: bool) -> int:
    """Revierte la última ejecución. Devuelve los errores."""
    historial = leer_log(carpeta)
    if not historial:
        print("No hay nada que deshacer.")
        return 0

    ejecucion = historial[-1]
    pendientes = []
    for movimiento in reversed(ejecucion["movimientos"]):
        try:
            restaurar(carpeta, movimiento, simular)
        except (OSError,ValueError) as error:
            pendientes.insert(0, movimiento)
            print(f"Error: {error}", file=sys.stderr)

    if not simular:
        borrar_vacias(carpeta, ejecucion["carpetas_creadas"])
        # Lo que falló se conserva para reintentar
        if pendientes:
            ejecucion["movimientos"] = pendientes
        else:
            historial.pop()
        guardar_log(carpeta, historial)
    return len(pendientes)


def main() -> int:
    """Punto de entrada: valida la entrada y ejecuta el modo pedido."""
    args = crear_parser().parse_args()
    carpeta = args.carpeta.expanduser().resolve()
    if not carpeta.is_dir():
        print(f"Error: '{carpeta}' no existe o no es una carpeta.", file=sys.stderr)
        return 1
    try:
        if args.deshacer:
            errores = deshacer(carpeta, args.simular)
        else:
            extensiones = cargar_extensiones(args.config)
            # No mover el propio script ni el archivo de configuración
            excluir = {Path(__file__).resolve()}
            if args.config:
                excluir.add(args.config.resolve())
            errores = organizar(carpeta, extensiones, args.por_fecha, args.simular, excluir)
    except (OSError, ValueError, KeyError, TypeError) as error:
        print(f"Error: {error}", file=sys.stderr)
        return 1
    except KeyboardInterrupt:
        print("\nInterrumpido. Puedes revertir con --deshacer.", file=sys.stderr)
        return 130
    return 1 if errores else 0


if __name__ == "__main__":
    sys.exit(main())