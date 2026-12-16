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
    puntacion: int