#!/usr/bin/env python3
"""
Escáner de puertos con detección básica de servicios.
"""

import argparse
import ipaddress
import socket
import sys
import time
from concurrent.futures import ThreadPoolExecutor
from datetime import datetime

# Timeout por defecto para banner grabbing
BANNER_TIMEOUT = 1.5

def parsear_puertos(rango_str):
    """Convierte '1-1024' o '22,80,443' en una lista de puertos válidos."""
    puertos = set()
    for parte in rango_str.split(","):
        inicio, guion, fin = parte.partition("-")
        try:
            primero = int(inicio)
            ultimo = int(fin) if guion else primero
        except ValueError:
            raise argparse.ArgumentTypeError(f"puerto no válido: {parte!r}")
        if not 1 <= primero <= ultimo <= 65535:
            raise argparse.ArgumentTypeError(f"rango fuera de 1-65535 o invertido: {parte!r}")
        puertos.update(range(primero, ultimo + 1))
    return sorted(puertos)

def validar_hilos(texto):
    numero = int(texto)
    if not 1 <= numero <= 500:
        raise argparse.ArgumentTypeError("usa entre 1 y 500 hilos")
    return numero


def validar_timeout(texto):
    segundos = float(texto)
    if not 0 < segundos <= 30:
        raise argparse.ArgumentTypeError("usa un valor mayor que 0 y hasta 30")
    return segundos

def obtener_banner(ip, puerto, timeout=BANNER_TIMEOUT):
    """
    Intenta obtener un banner del servicio para identificarlo mejor.
    Para HTTP envía una petición GET; para otros protocolos intenta
    leer lo que el servicio envía nada más conectar.
    """
    try:
        with socket.socket(socket.AF_INET, socket.SOCK_STREAM) as s:
            s.settimeout(timeout)
            s.connect((ip, puerto))

            # Servicios que suelen requerir enviar algo primero (HTTP)
            if puerto in (80, 8080, 8000, 8888):
                s.sendall(b"HEAD / HTTP/1.1\r\nHost: %b\r\nConnection: close\r\n\r\n" % ip.encode())
            elif puerto == 443:
                # HTTPS requiere TLS, no leemos banner en texto plano
                return ""

            try:
                data = s.recv(1024)
                return data.decode(errors="ignore").strip()
            except socket.timeout:
                return ""
    except Exception:
        return ""


def identificar_servicio(puerto, banner):
    """
    Intenta identificar el servicio combinando el nombre estándar del
    puerto (según /etc/services vía socket.getservbyport) con el banner
    obtenido, si lo hay.
    """
    try:
        nombre_estandar = socket.getservbyport(puerto, "tcp")
    except OSError:
        nombre_estandar = "desconocido"

    if banner:
        primera_linea = "".join(c for c in banner.splitlines()[0][:80] if c.isprintable())
        return f"{nombre_estandar} | banner: {primera_linea}"
    return nombre_estandar


def escanear_puerto(ip, puerto, timeout, con_banner):
    """Devuelve (puerto, servicio, error)."""
    try:
        with socket.create_connection((ip, puerto), timeout=timeout):
            pass
    except (ConnectionRefusedError, TimeoutError):
        return puerto, None, None          # cerrado o filtrado
    except OSError as error:
        return puerto, None, str(error)    # no se pudo comprobar
    banner = obtener_banner(ip, puerto) if con_banner else ""
    return puerto, identificar_servicio(puerto, banner), None


def escanear(ip, puertos, num_hilos=100, timeout=0.5, obtener_banners=True):
    """Escanea en paralelo y separa los puertos abiertos de los errores."""
    with ThreadPoolExecutor(max_workers=num_hilos) as grupo:
        respuestas = list(grupo.map(
            lambda p: escanear_puerto(ip, p, timeout, obtener_banners), puertos))
    abiertos = [(p, s) for p, s, _ in respuestas if s is not None]
    errores = [(p, e) for p, _, e in respuestas if e]
    return abiertos, errores

def main():
    parser = argparse.ArgumentParser(
        description="Escáner de puertos TCP con detección básica de servicios."
    )
    parser.add_argument("ip", help="IP o hostname objetivo")
    parser.add_argument(
        "--puertos", default="1-1024",type=parsear_puertos,
        help="Rango o lista de puertos, ej: '1-1024' o '22,80,443' (default: 1-1024)"
    )
    parser.add_argument(
        "--hilos", type=validar_hilos, default=100,
        help="Número de hilos concurrentes (default: 100)"
    )
    parser.add_argument(
        "--timeout", type=validar_timeout, default=0.5,
        help="Timeout de conexión por puerto en segundos (default: 0.5)"
    )
    parser.add_argument(
        "--sin-banners", action="store_true",
        help="Desactiva la obtención de banners (escaneo más rápido)"
    )
    parser.add_argument(
        "--autorizado", action="store_true",
        help="confirmo que tengo permiso para escanear una IP pública",
    )
    args = parser.parse_args()

    try:
        ip_resuelta = socket.gethostbyname(args.ip)
    except socket.gaierror:
        print(f"[!] No se pudo resolver el host: {args.ip}")
        sys.exit(1)

    if not (ipaddress.ip_address(ip_resuelta).is_private or args.autorizado):
        parser.error("IP pública: confirma que tienes permiso con --autorizado")
    puertos = args.puertos

    print(f"Objetivo: {args.ip} ({ip_resuelta})")
    print(f"Puertos a escanear: {len(puertos)}")
    print(f"Inicio: {datetime.now().strftime('%Y-%m-%d %H:%M:%S')}")
    print("-" * 60)

    inicio = time.time()
    resultados, errores = escanear(
        ip_resuelta, puertos,
        num_hilos=args.hilos,
        timeout=args.timeout,
        obtener_banners=not args.sin_banners,
    )
    duracion = time.time() - inicio

    if resultados:
        print(f"{'PUERTO':<10}{'SERVICIO'}")
        for puerto, servicio in resultados:
            print(f"{puerto:<10}{servicio}")
    else:
        print("No se encontraron puertos abiertos en el rango indicado.")

    print("-" * 60)
    if errores:
        print(f"[!] Escaneo incompleto: {len(errores)} puertos con error. "
              f"Ejemplo: {errores[0]}", file=sys.stderr)
        sys.exit(2)


if __name__ == "__main__":
    main()