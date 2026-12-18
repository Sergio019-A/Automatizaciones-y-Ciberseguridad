#!/usr/bin/env python3
"""
backup_automatico.py

Comprime una o varias carpetas en un archivo .tar.gz o .zip con fecha y hora
en el nombre, verifica que el archivo se pueda leer completo, guarda su hash
SHA-256 y conserva solo los N backups más recientes.

Pensado para usarse únicamente en tus propios sistemas.

Códigos de salida:
    0 = todo correcto
    1 = error controlado (sin espacio, sin permisos, origen inválido...)
    2 = error en los argumentos (lo devuelve argparse)
"""

import argparse
import errno
import fnmatch
import hashlib
import logging
import os
import re
import shutil
import sys
import tarfile
import zipfile
import zlib
from dataclasses import dataclass
from datetime import datetime
from logging.handlers import RotatingFileHandler
from pathlib import Path

from dotenv import load_dotenv

# ---------------------------------------------------------------------------
# Constantes
# ---------------------------------------------------------------------------
FORMATOS = ("tar.gz", "zip")
MANTENER_POR_DEFECTO = 7
PREFIJO_POR_DEFECTO = "backup"
MARGEN_ESPACIO = 1.05         # exigimos un 5 % extra de espacio libre
SUFIJO_PARCIAL = ".parcial"   # los archivos a medio escribir llevan este sufijo
TAM_BLOQUE = 1024 * 1024      # leemos en bloques de 1 MiB (no cargamos todo en RAM)
NOMBRE_LOG = "backup_automatico.log"

log = logging.getLogger("backup_automatico")


class BackupError(Exception):
    """Error 'esperado': tiene un mensaje claro para mostrar al usuario."""


@dataclass(frozen=True)
class Config:
    """Configuración final, ya validada, con las rutas resueltas."""
    origenes: list[Path]
    destino: Path
    mantener: int
    excluir: list[str]
    formato: str
    prefijo: str
    ruta_log: Path


# ---------------------------------------------------------------------------
# Utilidades pequeñas
# ---------------------------------------------------------------------------
def leer_lista_env(nombre: str) -> list[str]:
    """Lee una variable de entorno 'a,b,c' y la devuelve como lista limpia."""
    valor = os.getenv(nombre, "")
    return [parte.strip() for parte in valor.split(",") if parte.strip()]


def formatear_tamano(num_bytes: float) -> str:
    """Convierte bytes a un texto legible (KiB, MiB, GiB...)."""
    for unidad in ("B", "KiB", "MiB", "GiB", "TiB"):
        if num_bytes < 1024 or unidad == "TiB":
            return f"{num_bytes:.1f} {unidad}"
        num_bytes /= 1024
    return f"{num_bytes:.1f} TiB"  # no se alcanza; satisface al analizador


def nombre_backup(prefijo: str, formato: str, momento: datetime) -> str:
    """Ej.: backup_2026-12-18_14-30-05.tar.gz (se ordena bien alfabéticamente)."""
    return f"{prefijo}_{momento:%Y-%m-%d_%H-%M-%S}.{formato}"


# ---------------------------------------------------------------------------
# Argumentos y configuración
# ---------------------------------------------------------------------------
def parsear_argumentos(argv: list[str] | None = None) -> argparse.Namespace:
    """Define las opciones de línea de comandos.

    OJO: los valores por defecto son None a propósito. Con action="extend" y un
    default no vacío, argparse AÑADIRÍA lo del usuario al default en vez de
    reemplazarlo. Resolvemos los valores del .env después, en construir_config.
    """
    parser = argparse.ArgumentParser(
        prog="backup_automatico.py",
        description="Backup comprimido con verificación, hash SHA-256 y rotación.",
        epilog="Lo que no indiques por línea de comandos se lee del archivo .env.",
    )
    parser.add_argument("--origen", nargs="+", action="extend", metavar="CARPETA",
                        help="Una o varias carpetas a respaldar (env: BACKUP_ORIGEN).")
    parser.add_argument("--destino", metavar="CARPETA",
                        help="Carpeta donde se guardan los backups (env: BACKUP_DESTINO).")
    parser.add_argument("--mantener", type=int, metavar="N",
                        help=f"Cuántos backups conservar (env: BACKUP_MANTENER, "
                             f"por defecto {MANTENER_POR_DEFECTO}).")
    parser.add_argument("--excluir", nargs="+", action="extend", metavar="PATRON",
                        help="Patrones a excluir, ej: '*.tmp' node_modules "
                             "(entre comillas para que el shell no los expanda). "
                             "env: BACKUP_EXCLUIR, separados por comas.")
    parser.add_argument("--formato", choices=FORMATOS,
                        help="Formato del archivo (env: BACKUP_FORMATO, por defecto tar.gz).")
    parser.add_argument("--prefijo", metavar="TEXTO",
                        help=f"Prefijo del nombre (env: BACKUP_PREFIJO, por defecto "
                             f"'{PREFIJO_POR_DEFECTO}'). Solo letras, números, - y _.")
    parser.add_argument("--log", metavar="ARCHIVO",
                        help=f"Archivo de log (env: BACKUP_LOG, por defecto <destino>/{NOMBRE_LOG}).")
    return parser.parse_args(argv)


def resolver_mantener(valor_cli: int | None) -> int:
    """Prioridad: línea de comandos > .env > valor por defecto."""
    if valor_cli is not None:
        valor = valor_cli
    else:
        crudo = os.getenv("BACKUP_MANTENER", str(MANTENER_POR_DEFECTO))
        try:
            valor = int(crudo)
        except ValueError:
            raise BackupError(f"BACKUP_MANTENER debe ser un entero, no {crudo!r}.")
    if valor < 1:
        # Con 0 la rotación borraría TODOS los backups, incluido el recién creado.
        raise BackupError("--mantener debe ser 1 o más.")
    return valor


def validar_origen(texto: str) -> Path:
    """Comprueba que el origen exista, sea carpeta y se pueda leer."""
    ruta = Path(texto).expanduser().resolve()
    if not ruta.exists():
        raise BackupError(f"El origen no existe: {ruta}")
    if not ruta.is_dir():
        raise BackupError(f"El origen no es una carpeta: {ruta}")
    if not os.access(ruta, os.R_OK | os.X_OK):
        raise BackupError(f"Sin permiso de lectura en el origen: {ruta}")
    return ruta


def validar_destino(texto: str, origenes: list[Path]) -> Path:
    """Prepara la carpeta de destino y evita que quede dentro de un origen."""
    ruta = Path(texto).expanduser().resolve()
    for origen in origenes:
        # Si el destino estuviera dentro del origen, el backup se incluiría
        # a sí mismo y crecería sin parar.
        if ruta == origen or origen in ruta.parents:
            raise BackupError(f"El destino ({ruta}) no puede estar dentro del origen ({origen}).")
    try:
        ruta.mkdir(parents=True, exist_ok=True)
    except PermissionError:
        raise BackupError(f"Sin permiso para crear la carpeta de destino: {ruta}")
    except OSError as error:
        raise BackupError(f"No se pudo crear el destino {ruta}: {error.strerror}")
    if not os.access(ruta, os.W_OK | os.X_OK):
        raise BackupError(f"Sin permiso de escritura en el destino: {ruta}")
    return ruta


def construir_config(args: argparse.Namespace) -> Config:
    """Combina argumentos + .env + valores por defecto y valida todo."""
    textos_origen = args.origen or leer_lista_env("BACKUP_ORIGEN")
    if not textos_origen:
        raise BackupError("Falta el origen: usa --origen o define BACKUP_ORIGEN en .env.")
    texto_destino = args.destino or os.getenv("BACKUP_DESTINO")
    if not texto_destino:
        raise BackupError("Falta el destino: usa --destino o define BACKUP_DESTINO en .env.")

    formato = args.formato or os.getenv("BACKUP_FORMATO", "tar.gz")
    if formato not in FORMATOS:
        raise BackupError(f"Formato no válido: {formato!r}. Usa uno de {FORMATOS}.")

    prefijo = args.prefijo or os.getenv("BACKUP_PREFIJO", PREFIJO_POR_DEFECTO)
    if not re.fullmatch(r"[A-Za-z0-9_-]+", prefijo):
        raise BackupError("El prefijo solo puede tener letras, números, '-' y '_'.")

    origenes = [validar_origen(texto) for texto in textos_origen]
    nombres = [origen.name or "raiz" for origen in origenes]
    if len(set(nombres)) != len(nombres):
        raise BackupError("Dos orígenes tienen el mismo nombre de carpeta; "
                          "chocarían dentro del archivo.")
    destino = validar_destino(texto_destino, origenes)

    texto_log = args.log or os.getenv("BACKUP_LOG")
    ruta_log = Path(texto_log).expanduser().resolve() if texto_log else destino / NOMBRE_LOG

    excluir = args.excluir if args.excluir is not None else leer_lista_env("BACKUP_EXCLUIR")
    return Config(origenes, destino, resolver_mantener(args.mantener),
                  excluir, formato, prefijo, ruta_log)


# ---------------------------------------------------------------------------
# Recorrido de archivos y exclusiones
# ---------------------------------------------------------------------------
def esta_excluido(ruta_relativa: Path, patrones: list[str]) -> bool:
    """True si la ruta coincide con algún patrón.

    Se prueba contra la ruta completa ('logs/app.tmp') y contra cada parte
    ('node_modules', '*.tmp'), así un patrón sirve tanto para archivos como
    para carpetas en cualquier nivel.
    """
    texto = ruta_relativa.as_posix()
    for patron in patrones:
        if fnmatch.fnmatch(texto, patron):
            return True
        if any(fnmatch.fnmatch(parte, patron) for parte in ruta_relativa.parts):
            return True
    return False


def _error_de_listado(error: OSError) -> None:
    """os.walk ignora en silencio las carpetas ilegibles; aquí lo convertimos en fallo."""
    raise BackupError(f"No se puede leer: {error.filename} ({error.strerror})")


def recopilar_archivos(origen: Path, patrones: list[str]) -> list[tuple[Path, Path]]:
    """Devuelve [(ruta_real, ruta_dentro_del_archivo)] de los archivos a respaldar."""
    resultado = []
    base = origen.name or "raiz"
    for raiz, carpetas, archivos in os.walk(origen, onerror=_error_de_listado):
        raiz_path = Path(raiz)
        # Modificar 'carpetas' en el sitio hace que os.walk NO entre en las excluidas.
        carpetas[:] = sorted(c for c in carpetas
                             if not esta_excluido((raiz_path / c).relative_to(origen), patrones))
        for nombre in sorted(archivos):
            ruta = raiz_path / nombre
            relativa = ruta.relative_to(origen)
            if esta_excluido(relativa, patrones):
                continue
            if ruta.is_symlink():
                log.warning("Se omite el enlace simbólico: %s", ruta)
                continue
            resultado.append((ruta, Path(base) / relativa))
    return resultado


def recopilar_todo(origenes: list[Path], patrones: list[str]) -> list[tuple[Path, Path]]:
    """Junta los archivos de todos los orígenes."""
    todos = []
    for origen in origenes:
        encontrados = recopilar_archivos(origen, patrones)
        log.info("Origen %s: %d archivos", origen, len(encontrados))
        todos.extend(encontrados)
    return todos


# ---------------------------------------------------------------------------
# Espacio y errores de E/S
# ---------------------------------------------------------------------------
def comprobar_espacio(destino: Path, archivos: list[tuple[Path, Path]]) -> None:
    """Falla pronto si el destino no tiene espacio para el peor caso.

    No se puede saber cuánto comprimirá antes de comprimir, así que suponemos
    'sin compresión' (+5 %). Es conservador: puede rechazar un backup que sí
    cabría. La segunda red de seguridad es capturar ENOSPC al escribir.
    """
    try:
        necesario = sum(ruta.stat().st_size for ruta, _ in archivos) * MARGEN_ESPACIO
    except OSError as error:
        raise BackupError(f"No se pudo leer el tamaño de {error.filename}: {error.strerror}")
    libre = shutil.disk_usage(destino).free
    log.info("Espacio: se necesitan hasta %s, hay %s libres.",
             formatear_tamano(necesario), formatear_tamano(libre))
    if libre < necesario:
        raise BackupError(
            f"Espacio insuficiente en {destino}: se necesitan hasta "
            f"{formatear_tamano(necesario)} y hay {formatear_tamano(libre)} libres.")


def traducir_oserror(error: OSError) -> BackupError:
    """Convierte errores técnicos del sistema en mensajes claros."""
    if isinstance(error, PermissionError):
        return BackupError(f"Permiso denegado: {error.filename or error}")
    if error.errno == errno.ENOSPC:
        return BackupError("Se agotó el espacio en disco mientras se escribía el backup.")
    return BackupError(f"Error de entrada/salida: {error}")


# ---------------------------------------------------------------------------
# Creación del archivo
# ---------------------------------------------------------------------------
def abrir_salida_segura(ruta: Path):
    """Crea el archivo con permisos 600 desde el primer byte.

    O_EXCL hace que falle si ya existe (nunca pisamos un backup anterior).
    Un backup suele contener datos sensibles: solo debe leerlo su dueño.
    """
    descriptor = os.open(ruta, os.O_WRONLY | os.O_CREAT | os.O_EXCL, 0o600)
    return os.fdopen(descriptor, "wb")


def escribir_tar(salida, archivos: list[tuple[Path, Path]]) -> None:
    with tarfile.open(fileobj=salida, mode="w:gz") as tar:
        for ruta, nombre_interno in archivos:
            tar.add(ruta, arcname=nombre_interno.as_posix(), recursive=False)


def escribir_zip(salida, archivos: list[tuple[Path, Path]]) -> None:
    # strict_timestamps=False: sin esto, un archivo con fecha anterior a 1980
    # haría fallar todo el zip (limitación del formato).
    with zipfile.ZipFile(salida, "w", compression=zipfile.ZIP_DEFLATED,
                         compresslevel=6, strict_timestamps=False) as zf:
        for ruta, nombre_interno in archivos:
            zf.write(ruta, arcname=nombre_interno.as_posix())


def escribir_archivo(ruta: Path, formato: str, archivos: list[tuple[Path, Path]]) -> None:
    log.info("Creando %s (%d archivos)...", ruta.name, len(archivos))
    with abrir_salida_segura(ruta) as salida:
        if formato == "zip":
            escribir_zip(salida, archivos)
        else:
            escribir_tar(salida, archivos)


# ---------------------------------------------------------------------------
# Verificación de integridad
# ---------------------------------------------------------------------------
def leer_tar_completo(ruta: Path) -> int:
    """Lee cada archivo del tar.gz hasta el final (así se comprueban los CRC)."""
    contados = 0
    with tarfile.open(ruta, "r:gz") as tar:
        for miembro in tar:
            if miembro.isfile():
                contenido = tar.extractfile(miembro)
                while contenido.read(TAM_BLOQUE):
                    pass
                contados += 1
    return contados


def leer_zip_completo(ruta: Path) -> int:
    """testzip() relee todo y comprueba el CRC de cada entrada."""
    with zipfile.ZipFile(ruta) as zf:
        corrupto = zf.testzip()
        if corrupto:
            raise BackupError(f"Entrada corrupta dentro del zip: {corrupto}")
        return sum(1 for info in zf.infolist() if not info.is_dir())


def verificar_archivo(ruta: Path, formato: str, esperados: int) -> None:
    """Comprueba que el archivo se lee completo y tiene todos los archivos."""
    log.info("Verificando integridad de %s...", ruta.name)
    try:
        leidos = leer_zip_completo(ruta) if formato == "zip" else leer_tar_completo(ruta)
    except (tarfile.TarError, zipfile.BadZipFile, EOFError, zlib.error, OSError) as error:
        raise BackupError(f"La verificación falló, el backup está dañado: {error}") from error
    if leidos != esperados:
        raise BackupError(f"La verificación falló: se esperaban {esperados} archivos "
                          f"y el backup contiene {leidos}.")


def calcular_sha256(ruta: Path) -> str:
    """Hash SHA-256 leyendo por bloques (funciona con archivos enormes)."""
    resumen = hashlib.sha256()
    with open(ruta, "rb") as archivo:
        for bloque in iter(lambda: archivo.read(TAM_BLOQUE), b""):
            resumen.update(bloque)
    return resumen.hexdigest()


def ruta_hash(ruta_backup: Path) -> Path:
    return ruta_backup.with_name(ruta_backup.name + ".sha256")


def escribir_hash(ruta_backup: Path, hash_hex: str) -> None:
    # Dos espacios + nombre: formato compatible con `sha256sum -c`.
    ruta_hash(ruta_backup).write_text(f"{hash_hex}  {ruta_backup.name}\n", encoding="utf-8")


# ---------------------------------------------------------------------------
# Flujo principal del backup y rotación
# ---------------------------------------------------------------------------
def crear_backup(config: Config) -> Path:
    """Crea, verifica y publica el backup. Devuelve la ruta final."""
    archivos = recopilar_todo(config.origenes, config.excluir)
    if not archivos:
        raise BackupError("No hay archivos que respaldar (¿los patrones excluyen todo?).")
    comprobar_espacio(config.destino, archivos)

    nombre = nombre_backup(config.prefijo, config.formato, datetime.now())
    final = config.destino / nombre
    parcial = config.destino / (nombre + SUFIJO_PARCIAL)
    if final.exists() or parcial.exists():
        raise BackupError(f"Ya existe {nombre}: espera un segundo y reintenta.")

    try:
        escribir_archivo(parcial, config.formato, archivos)
        verificar_archivo(parcial, config.formato, len(archivos))
        resumen = calcular_sha256(parcial)
        os.replace(parcial, final)  # renombrado atómico: el backup aparece "de golpe"
        escribir_hash(final, resumen)
    except BaseException as error:
        # Pase lo que pase (incluido Ctrl+C) no dejamos un archivo a medias.
        parcial.unlink(missing_ok=True)
        if isinstance(error, OSError):
            raise traducir_oserror(error) from error
        raise

    log.info("Backup correcto: %s (%s) SHA-256=%s",
             final.name, formatear_tamano(final.stat().st_size), resumen)
    return final


def listar_backups(destino: Path, prefijo: str) -> list[Path]:
    """Backups de este prefijo, del más viejo al más nuevo.

    El patrón es estricto a propósito: la rotación NUNCA debe borrar un archivo
    que no haya creado este script (fotos, otros backups, el propio log...).
    """
    patron = re.compile(
        rf"{re.escape(prefijo)}_\d{{4}}-\d{{2}}-\d{{2}}_\d{{2}}-\d{{2}}-\d{{2}}\.(?:tar\.gz|zip)")
    encontrados = [p for p in destino.iterdir() if p.is_file() and patron.fullmatch(p.name)]
    return sorted(encontrados, key=lambda p: p.name)  # la fecha en el nombre ordena sola


def rotar(destino: Path, prefijo: str, mantener: int) -> None:
    """Borra los backups más viejos y deja solo los últimos 'mantener'."""
    backups = listar_backups(destino, prefijo)
    sobrantes = backups[:-mantener] if len(backups) > mantener else []
    log.info("Rotación: hay %d backups, se conservan %d, se borran %d.",
             len(backups), mantener, len(sobrantes))
    for viejo in sobrantes:
        try:
            viejo.unlink()
            ruta_hash(viejo).unlink(missing_ok=True)
            log.info("Borrado: %s", viejo.name)
        except OSError as error:
            raise BackupError(f"El backup se creó bien, pero no se pudo borrar "
                              f"{viejo.name}: {error.strerror}") from error


# ---------------------------------------------------------------------------
# Logging
# ---------------------------------------------------------------------------
FORMATO_LOG = logging.Formatter("%(asctime)s [%(levelname)s] %(message)s")


def configurar_log_consola() -> None:
    """Primero solo consola: así los errores de validación también se ven."""
    log.setLevel(logging.INFO)
    manejador = logging.StreamHandler()
    manejador.setFormatter(FORMATO_LOG)
    log.addHandler(manejador)


def agregar_log_archivo(ruta: Path) -> None:
    """Añade el archivo de log (con rotación propia: 1 MB x 3 copias)."""
    try:
        manejador = RotatingFileHandler(ruta, maxBytes=1_000_000, backupCount=3,
                                        encoding="utf-8")
    except OSError as error:
        raise BackupError(f"No se puede escribir el log en {ruta}: {error.strerror}")
    manejador.setFormatter(FORMATO_LOG)
    log.addHandler(manejador)


# ---------------------------------------------------------------------------
# Punto de entrada
# ---------------------------------------------------------------------------
def main(argv: list[str] | None = None) -> int:
    # Cargamos el .env que está junto al script, sin depender de dónde se ejecute
    # (importante en cron, cuyo directorio de trabajo es otro).
    load_dotenv(Path(__file__).with_name(".env"))
    configurar_log_consola()
    args = parsear_argumentos(argv)
    try:
        config = construir_config(args)
        agregar_log_archivo(config.ruta_log)
        crear_backup(config)
        rotar(config.destino, config.prefijo, config.mantener)
    except BackupError as error:
        log.error("%s", error)
        return 1
    except KeyboardInterrupt:
        log.error("Interrumpido por el usuario; no queda ningún backup a medias.")
        return 130
    except Exception:
        log.exception("Error inesperado")
        return 1
    return 0


if __name__ == "__main__":
    sys.exit(main())