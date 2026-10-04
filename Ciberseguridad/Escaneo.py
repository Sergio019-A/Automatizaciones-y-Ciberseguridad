#!/usr/bin/env python3
"""
Escáner de puertos con detección básica de servicios.
"""

import socket
import argparse
import sys
import threading
import queue
import time
from datetime import datetime

# Timeout por defecto para banner grabbing
BANNER_TIMEOUT = 1.5


def parsear_puertos(rango_str):
    """
    Convierte un string como '1-1024' o '22,80,443' en una lista de enteros.
    """
    puertos = set()
    partes = rango_str.split(",")
    for parte in partes:
        parte = parte.strip()
        if "-" in parte:
            inicio, fin = parte.split("-")
            inicio, fin = int(inicio), int(fin)
            puertos.update(range(inicio, fin + 1))
        else:
            puertos.add(int(parte))
    return sorted(puertos)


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
        primera_linea = banner.splitlines()[0][:80]
        return f"{nombre_estandar} | banner: {primera_linea}"
    return nombre_estandar


def escanear_puerto(ip, puerto, timeout, resultados, lock, obtener_banners):
    """
    Escanea un único puerto TCP. Si está abierto, intenta identificar
    el servicio y guarda el resultado en la lista compartida.
    """
    try:
        with socket.socket(socket.AF_INET, socket.SOCK_STREAM) as s:
            s.settimeout(timeout)
            resultado = s.connect_ex((ip, puerto))  # 0 si el puerto está abierto
            if resultado == 0:
                banner = obtener_banner(ip, puerto) if obtener_banners else ""
                servicio = identificar_servicio(puerto, banner)
                with lock:
                    resultados.append((puerto, servicio))
    except socket.error:
        pass


def worker(ip, cola, timeout, resultados, lock, obtener_banners):
    while True:
        try:
            puerto = cola.get_nowait()
        except queue.Empty:
            return
        escanear_puerto(ip, puerto, timeout, resultados, lock, obtener_banners)
        cola.task_done()


def escanear(ip, puertos, num_hilos=100, timeout=0.5, obtener_banners=True):
    cola = queue.Queue()
    for p in puertos:
        cola.put(p)

    resultados = []
    lock = threading.Lock()

    hilos = []
    num_hilos = min(num_hilos, len(puertos)) or 1
    for _ in range(num_hilos):
        t = threading.Thread(
            target=worker,
            args=(ip, cola, timeout, resultados, lock, obtener_banners),
            daemon=True,
        )
        t.start()
        hilos.append(t)

    for t in hilos:
        t.join()

    resultados.sort(key=lambda x: x[0])
    return resultados


def main():
    parser = argparse.ArgumentParser(
        description="Escáner de puertos TCP con detección básica de servicios."
    )
    parser.add_argument("ip", help="IP o hostname objetivo")
    parser.add_argument(
        "--puertos", default="1-1024",
        help="Rango o lista de puertos, ej: '1-1024' o '22,80,443' (default: 1-1024)"
    )
    parser.add_argument(
        "--hilos", type=int, default=100,
        help="Número de hilos concurrentes (default: 100)"
    )
    parser.add_argument(
        "--timeout", type=float, default=0.5,
        help="Timeout de conexión por puerto en segundos (default: 0.5)"
    )
    parser.add_argument(
        "--sin-banners", action="store_true",
        help="Desactiva la obtención de banners (escaneo más rápido)"
    )
    args = parser.parse_args()

    try:
        ip_resuelta = socket.gethostbyname(args.ip)
    except socket.gaierror:
        print(f"[!] No se pudo resolver el host: {args.ip}")
        sys.exit(1)

    puertos = parsear_puertos(args.puertos)

    print(f"Objetivo: {args.ip} ({ip_resuelta})")
    print(f"Puertos a escanear: {len(puertos)}")
    print(f"Inicio: {datetime.now().strftime('%Y-%m-%d %H:%M:%S')}")
    print("-" * 60)

    inicio = time.time()
    resultados = escanear(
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
    print(f"Escaneo completado en {duracion:.2f} segundos.")


if __name__ == "__main__":
    main()