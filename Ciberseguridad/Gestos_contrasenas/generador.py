"""Generacion segura de contraseñas y passphrases"""
import math
import secrets
import string
from pathlib import Path

CONJUNTOS = {
    "minisculas":string.ascii_lowercase,
    "mayusculas": string.ascii_uppercase,
    "digitos": string.digits,
    "simbolos": string.punctuation,
}
AMBIGUOS = set("Il1O0|`'\"")
DICCIONARIO = Path(__file__).parent / "datos" / "eff_large_wordlist.txt"

def  preparar_conjuntos(tipos: list[str], sin_ambiguos:bool) -> list[str]:
    """Devuelve los caracteres permitios de cada tipo elegido."""
    excluidos = AMBIGUOS if sin_ambiguos else set()
    # dic.fromkeys elimina tipos repetidos y conserva el orden
    return["".join(c for c in CONJUNTOS[t]if c not in excluidos)
        for t in dict.fromkeys(tipos)]

def cumple_tipos(contrasena: str , conjuntos: list[str])-> bool:
    """Comprueba que haya al menos un caracter de cada tipo"""
    return all(any(c in conjunto for c in contrasena)for conjunto in conjuntos)

def generar_contrasena(longitud: int, tipos: list[str], sin_ambiguos: bool = False) -> str:
    """Genera una contraseña  con al menos un caracter de cada tipo."""
    conjuntos = preparar_conjuntos(tipos, sin_ambiguos)
    if not conjuntos or longitud < len(conjuntos):
        raise  ValueError("La longitud debe permitir un caracter de cada tipo.")
    alfabeto= "".join(conjuntos)
    #Si falta algun tipo se descarta TODA la contraseña y se repite asi todas las contraseñas validas siguen teniendo la misma probabilidad
    while True:
        candidata = "".join(secrets.choice(alfabeto) for _ in range(longitud))
        if cumple_tipos(candidata, conjuntos):
            return candidata

def cargar_palabras(ruta: Path = DICCIONARIO) -> list[str]:
    """Lee una lista con una palabra por linea, sin duplicados."""
    lineas = ruta.read_text(encoding="utf-8").splitlines()
    palabras = list(dict.fromkeys(l.strip()for l in lineas if l.strip()))
    if len(palabras) < 2048:
        raise ValueError("El diccionario necesita al menos 2040 palabras distintas")
    return palabras

def generar_passphrase(palabras: list[str], cantidad: int, separador: str)-> str:
    """Elige palabras al azar( se permiten repeticiones) y las une."""
    return separador.join(secrets.choice(palabras) for _ in range(cantidad))

def entropia_generacion(opciones: int, elecciones: int) -> float:
    """Bits de entropia de elegir 'elecciones' veces entre 'opciones'"""
    return elecciones * math.log2(opciones)