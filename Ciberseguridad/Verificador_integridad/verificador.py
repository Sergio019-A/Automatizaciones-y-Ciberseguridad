"""Verificador de integridad de archivos mediante hashes SHA-256"""
import argparse
import hashlib
import hmac
import json
import os
import sys
from datetime import datetime,timezone
from fnmatch import fnmatch
from pathlib import Path

from colorama import Fore, Style, just_fix_windows_console
from dotenv import load_dotenv

#Codigos de salida, utiles para automatizar(cron, programar tareas)
SIN_CAMBIOS, HAY_CAMBIOS, ERROR = 0 , 1, 2

def pintar(texto:str , color:str) -> str:
    """Aplica color solo si la salida es una terminal"""
    return f"{color}{texto}{Style.RESET_ALL}" if sys.stdout.isatty() else texto

def limpiar(nombre:str) -> str:
    """Escapa caracteres no imprimibles: un nombre malicioso podria alterar la terminal"""
    return "".join(c if c.isprintable() else repr(c)[1:-1] for c in nombre)

def calcular_hash(ruta: Path) -> str:
    """SHA-256 leyendo por bloques, sin cargar el archivo entero en memeoria"""
    with ruta.open("rb") as archivo:
        return hashlib.file_digest(archivo,"sha256").hexdigest()

def escanear(carpeta:Path , excluir: list[str], ignorar:Path) -> tuple[dict,list[str]]:
    """Recorre la carpeta.Devuelve ({ruta_relativa: hash}, ruta_que_no_se_pudieron_leer)."""
    hashes, errores = {} , []
    def relativa(ruta) -> str:
        return Path(ruta).relative_to(carpeta).as_posix()
    def anotar_error(error:OSError) -> None:
        errores.append(relativa(error.filename))
    for raiz,carpetas,archivos in os.walk(carpeta, onerror=anotar_error):
        enlaces = [c for c in carpetas if Path(raiz, c).is_symlink()]
        for nombre in archivos + enlaces:
            ruta = Path(raiz, nombre)
            rel = relativa(ruta)
            if ruta.resolve() == ignorar or any(fnmatch(rel, p) for p in excluir):
                continue
            try:
                if ruta.is_symlink():
                    hashes[rel] = f"enlace:{os.readlink(ruta)}"
                elif ruta.is_file():
                    hashes[rel] = calcular_hash(ruta)
            except OSError:
                errores.append(rel)
    return hashes, errores

def firmar(datos:dict, clave:str)-> str:
    """HMAX-SHA256 del contenido: sin la clave no se puede falsificar"""
    mensaje= json.dumps(datos, sort_keys=True).encode()
    return hmac.new(clave.encode(), mensaje, hashlib.sha256).hexdigest()

def crear_base(args: argparse.Namespace, clave:str) -> int:
    """Genera la linea base en formato JSON."""
    salida= args.base.resolve()
    if salida.exists() and not args.forzar:
        raise ValueError(f"{salida}:ya existe. Usa --forzzar para remplazarla.")
    hashes, errores = escanear(args.carpeta, args.excluir, salida)
    if errores:
        raise ValueError("No se pudo leer"+ ",".join(map(limpiar, errores)))
    datos = {
        "creada" : datetime.now(timezone.utc).isoformat(),
        "excluir" : args.excluir,
        "archivos" : hashes,
    }
    if clave:
        datos["firma"] = firmar(datos, clave)
    salida.write_text(json.dumps(datos, indent=2), encoding="utf-8")
    print(pintar(f"Linea base creada: {len(hashes)} archivos -> {salida}",Fore.GREEN))
    if not clave:
        print(pintar("Aviso: base SIN firma (define CLAVE_BASE en .env)", Fore.YELLOW))
    return SIN_CAMBIOS

def cargar_base(ruta: Path, clave: str) -> dict:
    """Lee la linea base y comprueba su firma"""
    datos= json. loads(ruta.read_text(encoding="utf-8"))
    if not isinstance(datos, dict)or not isinstance(datos.get("archivos"),dict):
        raise ValueError("El JSON  no es una linea base valida.")
    firma = datos.pop("firma", None)
    if clave:
        #Con clave configurada exigimos firma: si no, bastaria con borrarla
        if not firma or not hmac.compare_digest(str(firma), firmar(datos,clave)):
            raise ValueError(" FIRMA INVALIDA O AUSENTE: la linea base no es confiable")
    elif firma:
        raise ValueError("La base esta firmada: define CLAVE_BASE en .env")
    else:
        print(pintar("Aviso: base sin firma, no se comprueba su autenticidad", Fore.YELLOW))
    return datos

def comparar(antes: dict, ahora: dict, errores: list[str]) -> dict[str, list[str]]:
    """Clasifica las diferencias. Lo legible no se da por eliminado"""
    def ilegible(ruta:str) -> bool:
        return any(e == "." or ruta == e or ruta.startswith(e +"/")for e in errores)

    return{
        "MODIFICADO":sorted(r for r in antes.keys() & ahora.keys() if antes[r] != ahora[r]),
        "AGREGADO": sorted(ahora.keys()- antes.keys()),
        "ELIMINADO": sorted(r for r in antes.keys() - ahora.keys() if not ilegible(r)),
        "NO LEIDO": sorted(errores),
    }

def mostrar_reporte(cambios:dict[str, list[str]],creada:str) -> None:
    """Imprime el reporte con un color por tipo de cambio"""
    colores= {"MODIFICADO": Fore.YELLOW, "AGREGADO":Fore.CYAN, "ELIMINADO": Fore.RED, "NO LEIDO": Fore.MAGENTA}
    print(f"Comparando contra la base del {creada}\n")
    for tipo, rutas in cambios.items():
        for ruta in rutas:
            print(pintar(f"[{tipo}] {limpiar(ruta)}", colores[tipo]))
        if not any(cambios.values()):
            print(pintar("Sin cambios:integridad verificada.", Fore.GREEN))
        else:
            print("\nResumen: " + ", ".join(f"{t}: {len(r)}" for t, r in cambios.items()))

def verificar(args: argparse.Namespace, clave:str) -> int:
    """Compara el estado actual de la carpeta con la linea base"""
    base = args.base.resolve()
    datos = cargar_base(base, clave)
    ahora , errores =escanear(args.carpeta, datos.get("excluir",[]), base)
    cambios = comparar(datos["archivos"], ahora, errores)
    mostrar_reporte(cambios, datos.get("creada", "?"))
    if errores:
        return ERROR
    return HAY_CAMBIOS if any(cambios.values()) else SIN_CAMBIOS

def crear_parser() -> argparse.ArgumentParser:
    """Define los comandos y sus argumentos"""
    parser = argparse.ArgumentParser(description="Verificador de integridad)=(SHA-256)")
    sub = parser.add_subparsers(dest="comando", required=True)
    for nombre, funcion in (("crear-base", crear_base),("verificar",verificar)):
        p=sub.add_parser(nombre, help=function.__doc__)
        p.add_argument("carpeta",type=Path, help="carpeta a revisar")
        p.add_argument("--base" , type=Path, default=Path("base.json"),help="Archivo JSON")
        p.set_defaults(funcion=funcion)
        if funcion is crear_base:
            p.add_argument("--excluir", action="append", default=[],metavar="PATRON")
            p.add_argument("--forzar", action="store_true", help="sobreescribir la base")
    return parser

def main() -> int:
    load_dotenv(Path(__file__).with_name(".env"))
    parser = crear_parser()
    args = parser.parse_args()
    if not args.carpeta.is_dir():
        parser.error(f"no es una carpeta:{args.carpeta}")
    args.carpeta = args.carpeta.resolve()
    try:
        return args.funcion(args , os.getenv("CLAVE_BASE", ""))
    except (OSError, ValueError) as error :
         print(pintar(f"Error:{error}",Fore.RED), file=sys.stderr)
         return ERROR

if __name__ == "__main__":
    sys.exit(main())