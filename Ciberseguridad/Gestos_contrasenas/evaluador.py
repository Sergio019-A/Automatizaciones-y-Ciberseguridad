"""Estimacion de la fortaleza de una contraseña(heuristica , no exacta)."""
import math
import re
import string
from dataclasses import dataclass

#Muestra pequeña. El chequeo de filtraciones cubre muchisimas mas.

COMUNES = {"password", "contraseña", "contrasena","qwerty","admin","welcome","letmain",
           "iloveyou","teamo","hola","colombia","bogota","dragon","monkey","futbol","123456","12345678","123456789"}

SECUENCIAS = ("abcdefghijklmnopqrstuvwxyz", "0123456789","qwertyuiop","asdfghjkl", "zxcvbnm")
# Sustituciones tipicas que los atacantes ya prueban: p@ssw0rd -> password
LEET = str.maketrans("@4301!$57", "aaeolisst")

@dataclass
class Resultado:
    bits: float
    puntacion: int # de 0 (my debil) a 4(muy fuerte)
    recomendaciones: list[str]

def tamano_alfabeto(texto : str) -> int:
    """Calcula el tamaño del alfabero que parecer haberse usado"""
    grupos = (string.ascii_lowercase, string.ascii_uppercase,string.digits, string.punctuation + "")
    total = sum(len(g)for g in grupos if any(c  in g for c in texto))
    if any(c  not 
           in "".join(grupos) for c in texto):
        total +=32
    return total

def palabra_comun(texto : str)-> bool:
    """Detecta una palabra comu, aun con sustituciones o sufijos."""
    bajo = texto.lower()
    nucleo = re.sub(r"[\d\W_]+$","", bajo)
    variantes = {bajo, nucleo, bajo.translate(LEET), nucleo.translate(LEET)}
    return bool(variantes & COMUNES)

def tiene_secuencia(texto: str , minimo: int = 4)-> bool:
    """Busca trozos como'abcd','4321' o 'qwer'"""
    bajo = texto.lower()
    for secuencia in SECUENCIAS:
        for fila in (secuencia, secuencia[::-1]):
            if any(fila[i:i + minimo]in bajo
                for i in range(len(fila)-minimo + 1)):
                return True
    return False

def tiene_repeticion(texto: str) -> bool:
    """Detecta 'aaa' o bloques seguidos como 'abcabc'""" 
    