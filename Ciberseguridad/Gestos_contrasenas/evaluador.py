"""Estimación de la fortaleza de una contraseña (heurística, no exacta)."""
import math
import re
import string
from dataclasses import dataclass

# Muestra pequeña. El chequeo de filtraciones cubre muchísimas más.
COMUNES = {"password", "contraseña", "contrasena", "qwerty", "admin", "welcome",
           "letmein", "iloveyou", "teamo", "hola", "colombia", "bogota",
           "dragon", "monkey", "futbol", "123456", "12345678", "123456789"}
SECUENCIAS = ("abcdefghijklmnopqrstuvwxyz", "0123456789",
              "qwertyuiop", "asdfghjkl", "zxcvbnm")
# Sustituciones típicas que los atacantes ya prueban: p@ssw0rd -> password
LEET = str.maketrans("@4301!$57", "aaeoiisst")


@dataclass
class Resultado:
    bits: float
    puntuacion: int  # de 0 (muy débil) a 4 (muy fuerte)
    recomendaciones: list[str]


def tamano_alfabeto(texto: str) -> int:
    """Calcula el tamaño del alfabeto que parece haberse usado."""
    grupos = (string.ascii_lowercase, string.ascii_uppercase,
              string.digits, string.punctuation + " ")
    total = sum(len(g) for g in grupos if any(c in g for c in texto))
    if any(c not in "".join(grupos) for c in texto):
        total += 32  # Aproximación para ñ, tildes, emojis, etc.
    return total


def palabra_comun(texto: str) -> bool:
    """Detecta una palabra común, aun con sustituciones o sufijos."""
    bajo = texto.lower()
    nucleo = re.sub(r"[\d\W_]+$", "", bajo)  # quita "123!" del final
    variantes = {bajo, nucleo, bajo.translate(LEET), nucleo.translate(LEET)}
    return bool(variantes & COMUNES)


def tiene_secuencia(texto: str, minimo: int = 4) -> bool:
    """Busca trozos como 'abcd', '4321' o 'qwer'."""
    bajo = texto.lower()
    for secuencia in SECUENCIAS:
        for fila in (secuencia, secuencia[::-1]):
            if any(fila[i:i + minimo] in bajo
                   for i in range(len(fila) - minimo + 1)):
                return True
    return False


def tiene_repeticion(texto: str) -> bool:
    """Detecta 'aaa' o bloques seguidos como 'abcabc'."""
    return bool(re.search(r"(.)\1\1|(.{2,})\2", texto))


def estimar_bits(texto: str) -> float:
    """Entropía teórica, penalizada cuando hay patrones previsibles."""
    if not texto:
        return 0.0
    bits_por_caracter = math.log2(tamano_alfabeto(texto))
    bits = len(texto) * bits_por_caracter
    if palabra_comun(texto):
        return min(bits, 15.0)  # Un atacante la prueba entre las primeras
    # Cada bloque repetido aporta solo lo de una copia
    reducido = re.sub(r"(.+?)\1+", r"\1", texto)
    bits = len(reducido) * bits_por_caracter
    if tiene_secuencia(texto):
        bits *= 0.6
    return bits


def recomendar(texto: str) -> list[str]:
    """Genera consejos concretos, sin repetir la contraseña."""
    reglas = [
        (len(texto) < 14, "Usa al menos 14 caracteres, o una passphrase de 5-6 palabras."),
        (palabra_comun(texto), "Se basa en una palabra muy común; cambiarle letras no basta."),
        (tiene_secuencia(texto), "Evita secuencias como 1234, abcd o qwerty."),
        (tiene_repeticion(texto), "Evita caracteres o bloques repetidos."),
        (bool(re.search(r"(19|20)\d\d", texto)), "Evita años y fechas."),
    ]
    return [mensaje for falla, mensaje in reglas if falla]


def evaluar(texto: str) -> Resultado:
    """Devuelve entropía estimada, puntuación y recomendaciones."""
    bits = estimar_bits(texto)
    puntuacion = sum(bits >= umbral for umbral in (28, 40, 60, 80))
    return Resultado(bits, puntuacion, recomendar(texto))