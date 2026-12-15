"""Cifra y desifra archivos con AES-256-GCM por bloques y claves derivadas con Scrypt"""
import argparse
import os
import struct
import sys
import tempfile
from getpass import getpass
from pathlib import Path
from typing import BinaryIO

from cryptography.exceptions import InvalidTag
from cryptography.hazmat.primitives.ciphers.aead import AESGCM
from cryptography.hazmat.primitives.kdf.scrypt import Scrypt
from dotenv import load_dotenv

MAGIA = b"CIFR"
VERSION = 1
# Cabecera: magia ,version, log2(n) de Scrypt, Salt
CABECERA = struct.Struct(">4sBB16s")
LOG_N = 17               # n=2^17, r=8, p=1: unos 128 MiB de RAM por intento
BLOQUE = 1024 * 1024     # 1 MiB en memoria, sin importar el tamaño del archivo
ETIQUETA = 16            # bytes que GCM añade a cada bloque
MIN_CONTRASENA = 12

def derivar_clave(contrasena: str , salt:bytes , log_n:int) -> bytes:
    """Convierte contraseña + salt en una clave de 256 bits"""
    return Scrypt(salt = salt, lenght=32, n = 2**log_n, r=8, p=1).derive(contrasena.encode())

def crear_nonce(contador:int, es_ultimo:bool) -> bytes:
    """Nonce de 12 bytes : numero de bloques + marca de final
    
    Puede ser predecible porque cada archivo una un salt nuevo y por tanto una clave nueva. Asi se detectan bloques 
    reordenados, borrados o un archivo truncado.
    """
    return contador.to_bytes(11,"big") + bytes([es_ultimo])

def leer_bloques(origen:BinaryIO, tamano: int):
    """Genera (numero, bloque, es_el_ultimo) leyendo un bloque por adelantado"""
    while True:
        siguiente = origen.read(tamano)
        yield contador, actual, not siguiente
        if not siguiente:
            return
        actual, contador = siguiente, contador + 1

def cifrar(origen:BinaryIO, destino: BinaryIO, contrasena: str) -> None:
    salt = os.urandom(16)
    cabecera= CABECERA.pack(MAGIA, VERSION, LOG_N, salt)
    aes = AESGCM(derivar_clave(contrasena, salt, LOG_N))
    destino.write(cabecera)
    for contador, bloque, ultimo in leer_bloques(origen, BLOQUE):
        # La cabecera va como dato autenticado: no se cifra, pero no se puede alterar
        destino.write(aes.encrypt(crear_nonce(contador, ultimo), bloque, cabecera))

def descifrar(origen: BinaryIO, destino: BinaryIO, contrasena: str) -> None:
    cabecera = origen.read(CABECERA.size)
    if len(cabecera) != CABECERA.size:
        raise ValueError("Archivo demasiado corto: no es un archivo cifrado válido.")
    magia, version, log_n, salt = CABECERA.unpack(cabecera)
    if magia != MAGIA or version != VERSION:
        raise ValueError("Formato no reconocido.")
    if log_n != LOG_N:  # evita que un archivo malicioso pida gigas de RAM
        raise ValueError("Parámetros de derivación no admitidos.")
    aes = AESGCM(derivar_clave(contrasena, salt, log_n))
    for contador, bloque, ultimo in leer_bloques(origen, BLOQUE + ETIQUETA):
        destino.write(aes.decrypt(crear_nonce(contador, ultimo), bloque, cabecera))

def procesar(funcion, entrada: Path, salida: Path, contrasena: str, forzar: bool) -> None:
    """Escribe en un temporal y lo renombra solo si todo salió bien."""
    if salida.exists():
        if salida.samefile(entrada):
            raise ValueError("La salida no puede ser el mismo archivo de entrada.")
        if not forzar:
            raise ValueError(f"{salida} ya existe. Usa --forzar para reemplazarlo.")
    temporal = None
    try:
        with entrada.open("rb") as origen, tempfile.NamedTemporaryFile(
            dir=salida.parent, delete=False
        ) as destino:
            temporal = Path(destino.name)
            funcion(origen, destino, contrasena)
        os.replace(temporal, salida)
    finally:
        # Si algo falló (o se pulsó Ctrl+C), no queda contenido a medias
        if temporal:
            temporal.unlink(missing_ok=True)

def pedir_contrasena(usar_env: bool, cifrando: bool) -> str:
    """Obtiene la contraseña por teclado (oculta) o, si se pide, desde .env."""
    if usar_env:
        load_dotenv(Path(__file__).with_name(".env"))
        contrasena = os.getenv("CIFRADOR_PASSWORD", "")
        if not contrasena:
            raise ValueError("CIFRADOR_PASSWORD no está definida en .env.")
    else:
        contrasena = getpass("Contraseña: ")
        if cifrando and contrasena != getpass("Repítela: "):
            raise ValueError("Las contraseñas no coinciden.")
    if cifrando and len(contrasena) < MIN_CONTRASENA:
        raise ValueError(f"Usa al menos {MIN_CONTRASENA} caracteres.")
    return contrasena

def nombre_salida(entrada: Path, cifrando: bool) -> Path:
    if cifrando:
        return entrada.with_name(entrada.name + ".enc")
    if entrada.suffix == ".enc":
        return entrada.with_suffix("")
    return entrada.with_name(entrada.name + ".dec")

def crear_parser() -> argparse.ArgumentParser:
    parser = argparse.ArgumentParser(description="Cifrador de archivos (AES-256-GCM).")
    sub = parser.add_subparsers(dest="comando", required=True)
    for nombre in ("cifrar", "descifrar"):
        p = sub.add_parser(nombre, help=f"{nombre} un archivo")
        p.add_argument("entrada", type=Path)
        p.add_argument("-o", "--salida", type=Path)
        p.add_argument("--forzar", action="store_true", help="sobrescribir la salida")
        p.add_argument("--usar-env", action="store_true", help="leer contraseña de .env")
    return parser

def main() -> int:
    parser = crear_parser()
    args = parser.parse_args()
    if not args.entrada.is_file():
        parser.error(f"no es un archivo: {args.entrada}")
    cifrando = args.comando == "cifrar"
    salida = args.salida or nombre_salida(args.entrada, cifrando)
    try:
        contrasena = pedir_contrasena(args.usar_env, cifrando)
        funcion = cifrar if cifrando else descifrar
        procesar(funcion, args.entrada, salida, contrasena, args.forzar)
    except InvalidTag:
        print("Error: contraseña incorrecta, o archivo dañado o manipulado.", file=sys.stderr)
        return 1
    except (OSError, ValueError, MemoryError) as error:
        print(f"Error: {error}", file=sys.stderr)
        return 2
    except (KeyboardInterrupt, EOFError):
        print("\nCancelado.", file=sys.stderr)
        return 130
    print(f"Listo: {salida}")
    return 0


if __name__ == "__main__":
    sys.exit(main())
