#!/usr/bin/env python3
"""Script principal: generar, evaluar y revisar contraseñas."""
import argparse
import getpass
import sys
import warnings
from pathlib import Path

import evaluador
import filtraciones
import generador

OK, FILTRADA, ERROR_USO, ERROR_CONSULTA = 0, 1, 2, 3
NIVELES = ("muy débil", "débil", "aceptable", "fuerte", "muy fuerte")


def rango(minimo: int, maximo: int):
    """Crea un validador de enteros para argparse."""
    def validar(valor: str) -> int:
        try:
            numero = int(valor)
        except ValueError:
            raise argparse.ArgumentTypeError(f"'{valor}' no es un entero")
        if not minimo <= numero <= maximo:
            raise argparse.ArgumentTypeError(f"debe estar entre {minimo} y {maximo}")
        return numero
    return validar


def crear_parser() -> argparse.ArgumentParser:
    """Define los subcomandos. Ninguno recibe contraseñas como argumento."""
    parser = argparse.ArgumentParser(description="Utilidades de contraseñas.")
    sub = parser.add_subparsers(dest="comando", required=True)

    gen = sub.add_parser("generar", help="genera contraseñas")
    gen.add_argument("-l", "--longitud", type=rango(8, 256), default=20)
    gen.add_argument("-t", "--tipos", nargs="+", choices=generador.CONJUNTOS,
                     default=list(generador.CONJUNTOS))
    gen.add_argument("--sin-ambiguos", action="store_true")

    frase = sub.add_parser("frase", help="genera passphrases")
    frase.add_argument("-p", "--palabras", type=rango(4, 20), default=6)
    frase.add_argument("-s", "--separador", default="-")
    frase.add_argument("-d", "--diccionario", type=Path, default=generador.DICCIONARIO)

    for p in (gen, frase):
        p.add_argument("-n", "--cantidad", type=rango(1, 100), default=1)

    sub.add_parser("evaluar", help="evalúa una contraseña (sin conexión)")
    sub.add_parser("filtrada", help="consulta filtraciones en HIBP")
    return parser


def pedir_contrasena() -> str:
    """Pide la contraseña sin eco. Si no puede ocultarla, aborta."""
    with warnings.catch_warnings():
        warnings.simplefilter("error", getpass.GetPassWarning)
        contrasena = getpass.getpass("Contraseña (no se mostrará): ")
    if not contrasena:
        raise ValueError("No escribiste ninguna contraseña.")
    return contrasena


def cmd_generar(args) -> int:
    for _ in range(args.cantidad):
        print(generador.generar_contrasena(args.longitud, args.tipos, args.sin_ambiguos))
    return OK


def cmd_frase(args) -> int:
    palabras = generador.cargar_palabras(args.diccionario)
    for _ in range(args.cantidad):
        print(generador.generar_passphrase(palabras, args.palabras, args.separador))
    bits = generador.entropia_generacion(len(palabras), args.palabras)
    # A stderr para no mezclar información con las passphrases
    print(f"Entropía de generación: {bits:.1f} bits", file=sys.stderr)
    return OK


def cmd_evaluar(args) -> int:
    r = evaluador.evaluar(pedir_contrasena())
    print(f"Puntuación: {r.puntuacion}/4 ({NIVELES[r.puntuacion]})")
    print(f"Entropía estimada: {r.bits:.0f} bits (es una cota optimista)")
    for consejo in r.recomendaciones:
        print(f"- {consejo}")
    return OK


def cmd_filtrada(args) -> int:
    veces = filtraciones.veces_filtrada(pedir_contrasena())
    if veces:
        print(f"FILTRADA: aparece {veces} veces. Cámbiala donde la uses.")
        return FILTRADA
    print("No aparece en HIBP. Eso no garantiza que sea fuerte.")
    return OK


def main(argv: list[str] | None = None) -> int:
    args = crear_parser().parse_args(argv)
    comandos = {"generar": cmd_generar, "frase": cmd_frase,
                "evaluar": cmd_evaluar, "filtrada": cmd_filtrada}
    try:
        return comandos[args.comando](args)
    except filtraciones.ErrorConsulta as error:
        print(f"NO VERIFICADA. {error}", file=sys.stderr)
        return ERROR_CONSULTA
    except getpass.GetPassWarning:
        print("Error: esta terminal no puede ocultar la entrada.", file=sys.stderr)
    except UnicodeError:
        # Sin detalles: el mensaje original podría incluir parte de la contraseña
        print("Error: codificación de texto no válida.", file=sys.stderr)
    except (ValueError, OSError) as error:
        print(f"Error: {error}", file=sys.stderr)
    except (KeyboardInterrupt, EOFError):
        print("\nCancelado.", file=sys.stderr)
    return ERROR_USO


if __name__ == "__main__":
    sys.exit(main())