"""Programa el cual encuentra archivos duplicados por contenido (tamaño + SHA-256)"""

import argparse
import hashlib
import json
import os 
import shutil
import sys
from collections import defaultdict
from datetime import datetime
from pathlib import Path

def crear_parser() -> argparse.ArgumentParser:
    """Define la interfaz de linea de comandos"""
    p = argparse.ArgumentParser(description="Busca archivos duplicados")
    p.add_argument("carpeta",type = Path, help = "carpeta a analizar")
    accion = p.add_mutually_exclusive_group()
    accion.add_argument("--eliminar-iteractivo", action="store_true", help= "pregunta cual conservar y borra el resto")
    accion.add_argument("--mover-a-cuarentena",nargs="?", const="", metavar="DESTINO", help="pregunta cual conservar y mueve el resto")
    p.add_argument("--incluir-ocultos", action="store_true")
    return p


#--- Busqueda ----
def recorrer(carpeta: Path, ocultos: bool, excluir: Path | None, errores: list[str]):
    """Genera (ruta, tamaño) de cada archivo normal no vacios."""
    vistos = set()

    def al_fallar(error: OSError) -> None:
        errores.append(str(error))
    for raiz, subcarpetas,nombres in os.walk(carpeta, onerror=al_fallar):
        subcarpetas[:]=[d for d in subcarpetas if(ocultos or not d.startswith("."))and Path(raiz,d) != excluir]
        for nombre in nombres:
            ruta = Path(raiz,nombre)
            if (not ocultos and nombre.startswith("."))or ruta.is_symlink():
                continue
            try:
                info= ruta.stat()
            except OSError as error:
                al_fallar(error)
                continue
            identidad = (info.st_size, info.st_ino)
            if ruta.is_file() and info.st_size > 0 and identidad not in vistos:
                vistos.add(identidad)
                yield ruta , info.st_size

def calcular_hash(ruta:Path) -> str:
    """SHA256 leyendo por bloques (no carga el archivo entero en memoria)"""
    with ruta.open("rb")as f:
        return hashlib.file_digest(f, "sha256").hexdigest() #Python3.11+

def buscar_duplicados(archivos, errores:list[str]) -> list[tuple[int,str,list[Path]]]:
    """Agrupa por tamaño y solo hashea los grupos con 2 o mas archivos"""
    por_tamano = defaultdict(list)
    for ruta , tamano in archivos:
        por_tamano[tamano].append(ruta)
    grupos=[]
    for tamano, rutas in por_tamano.items():
        if len(ruta)<2:
            continue #tamaño único : imposible que tenga duplicado 
        por_hash = defaultdict(list)
        for ruta in rutas:
            try:
                por_hash[calcular_hash(ruta)].append(ruta)
            except OSError as error:
                errores.append(str(error))
    grupos += [(tamano,h, sorted(r)) for h, r in  por_hash.items()if len(r)>1]
    return sorted(grupos, key=lambda g:g[0]*(len(g[2])- 1), reverse=True) 

#---Reporte ------
def legible(cantidad:float) -> str:
    """Convierte bytes a una unidad comoda de leer"""
    for unidad in ["B","KiB","MiB","GiB"]:
        if cantidad < 1024:
            return f"{cantidad:.1f}{unidad}"
        cantidad /=1024
    return f"{cantidad:.1f} TiB"

def mostrar_grupo(numero:int, tamano:int, rutas:list[Path]) -> None:
    """Imprime un grupo con sus archivos numerados""" 
    print(f"\n Grupo {numero}: {len(rutas)} copias de {legible(tamano)}")
    for i, ruta in enumerate(rutas, start=1):
        fecha = datetime.fromtimestamp(ruta.stat().st_mtime).strftime("%Y-%m-%d %H:%M")
        #repr protege la terminal de nombres con caracteres de control
        visible = str (ruta) if str(ruta).isprintable() else repr(str(ruta))
        print(f" [{i}] {visible} ({fecha})")

def mostrar_reporte(grupos:list) -> None:
    """Imprime todos los grupos y el espacio recuperable"""
    for numero, (tamano, _, rutas) in enumerate(grupos, start = 1):
        mostrar_grupo(numero, tamano, rutas)
    total= sum(t *(len(r)-1 )for t,_,r in grupos )
    print(f"\n {len(grupos)} grupo(s). Espacio recuperable: {legible(total)}")

#-------------------- Acciones -------------------------

def elegir_conservado(cantidad:int)-> int | None:
    """Pide que copia conservar. None = saltar; 'q' termina"""
    while True:
        r=input(f"Cual conservar? [1-{cantidad}, Enter = saltar , q = salir]:").strip().lower()
        if r == "":
            return None
        if r == "q":
            raise EOFError
        if r.isdecimal() and 1 <= int(r) <= cantidad:
            return int(r)-1
        print("Opcion no valida")

def sigue_igual(ruta: Path, huella: str) -> bool:
    """Verifica que el archivo no haya cambiado desde el analisis"""
    return ruta.is_file() and not ruta.is_symlink() and calcular_hash(ruta) == huella

def a_cuarentena(ruta : Path, raiz : Path, sesion: Path, conservado : Path)-> None:
    """Mueve el archivo imitando su estructura original y lo anota """
    destino = sesion / "archivos" / ruta.relative_to(raiz)
    destino.parent.mkdir(parents=True, exist_ok=True)
    if destino.exists():
        raise FileExistsError(f"Ya existe en cuarentena: {destino}")
    #el manifiesto se escribe antes de mover , para no perder el rastro
    with( sesion /"manifiesto.json1").open("a", encoding="utf-8") as f:
        dato = {"original" :str(ruta), "cuarentena":str(destino), "conservado":str(conservado)}
        f.write(json.dumps(dato)+"\n")
    shutil.move(ruta, destino)

def procesar_grupo(huella: str , rutas: list[Path], raiz: Path, sesion: Path | None) -> None:
    """Pregunta, confirma y borra(o mueve) las copias sobrantes."""
    indice = elegir_conservado(len(rutas))
    if indice is None:
        return
    conservado = rutas[indice]
    sobrantes = [r for r in rutas if r != conservado]
    verbo = "mover a cuarentena" if sesion else "BORRAR DEFINITIVAMENTE"
    if input(f"Seguro? Se va a {verbo} {len(sobrantes)} archivo(s)[s/N]:").strip().lower() != "s":
        print("Grupo sin cambios")
        return
    if not sigue_igual(conservado, huella):
        print("La copia a conservar cambio: se omite el grupo")
        return
    for ruta in sobrantes:
        try:
            if not sigue_igual(ruta, huella):
                print(f"Cambio desde el analisis, se omite: {ruta}")
            elif sesion:
                a_cuarentena(ruta, raiz, sesion, conservado)
                print(f"Movido : {ruta}")
            else:
                ruta.unlink()
                print(f"Borrado : {ruta}")
        except OSError as error:
            print(f"No se pudo procesar {ruta} : {error}", file=sys.stderr)
#------ Programa Principal -----------------
def carpeta_cuarentena(valor:str | None, raiz: Path) -> Path | None :
    """Resuelve el destino; por defecto, una carpeta hermana de la analizada"""
    if valor is None:
        return None
    if valor:
        return Path(valor).expanduser().resolve()
    return raiz.parent / f"{raiz.name}_cuarentena"

def main() -> int:
    """Punto de entrada con manejo de errores"""
    parser = crear_parser()
    args = parser.parse_args()
    if not args.carpeta.is_dir():
        parser.error(f"No es una carpeta: {args.carpeta}")
    raiz = args.carpeta.resolve()
    cuarentena = carpeta_cuarentena(args.mover_a_cuarentena, raiz)
    if cuarentena and (cuarentena == raiz or cuarentena in  raiz.parents):
        parser.error("La cuarentena no puede ser la carpeta analizada ni contenerla")

    try:
        errores :list[str] = []
        archivos = recorrer(raiz,args.incluir_ocultos, cuarentena, errores)
        grupos = buscar_duplicados(archivos,errores)
        mostrar_reporte(grupos)
        if errores:
            print(f"\n Aviso: {len(errores)} elemento(s) no se pudieron leer:", file=sys.stderr)
            print(*errores[:10], sep="\n",file=sys.stderr)
        if grupos and( args.eliminar_interactivo or cuarentena):
            marca = datetime.now().strftime("%Y%m%d_%H%M%S_%f")
            sesion = cuarentena / marca if cuarentena else None
            for numero,(tamano , huella, rutas)in enumerate(grupos,start=1):
                mostrar_grupo(numero, tamano, rutas)
                procesar_grupo(huella, rutas, sesion)
        return 0 
    except(KeyboardInterrupt, EOFError):
        print("\n Saliendo.")
        return 130
    except OSError as error:
        print(f"Error: {error}", file=sys.stderr)
        return 1

if __name__ == "__main__":
    sys.exit(main())