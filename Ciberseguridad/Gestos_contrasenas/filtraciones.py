"""Consulta a Have I Been Pwned(Pwned Passwords) con k-anonymity"""
import hashlib
import http.client
import re
import urllib.request

URL_API = "https://api.pwnedpasswords.com/range/"
LINEA_VALIDA = re.compile(r"([0-9A-F]{35}):(\d+)")

class ErrorConsulta(Exception):
    """No se pudo verificar. Nunca equivale a no esta filtrada"""

def dividir_hash(contrasena: str) -> tuple[str,str]:
    """Calcula SHA-1 y lo separa en prefijo(5) y sufijo(35)"""
    digest = hashlib.sha1(contrasena.encode("utf-8"),
                          usedforsecurity=False).hexdigest().upper()
    return digest[:5], digest[5:]

def descargar_rango(prefijo: str, timeout: float = 10) -> str:
    """Unica funcion que usa la red: solo revice el prefijo."""
    peticion = urllib.request.Request(URL_API + prefijo, headers={
        "User-Agent":"gestor-contrasenas-utils", #HIBP lo exige
        "Add-Padding": "true",# relleno para ocultar el tamaño real
    })
    try:
        with urllib.request.urlopen(peticion, timeout=timeout) as respuesta:
            return respuesta.read().decode("utf-8")
    except(OSError, http.client.HTTPException, UnicodeDecodeError)as error:
        #OSError incluye URLerror, HTTPError y los timeouts
        raise ErrorConsulta(f"Fallo al consultar HIBP: {error}")from error

def buscar_sufijo(cuerpo: str, sufijo: str) -> int:
    """Compara localmente. Devuelve cuantas veces aparace(0 = ninguna)"""
    concidencias= [ LINEA_VALIDA.fullmatch(l.strip())for l in cuerpo.splitlines()]
    if not concidencias or not all(concidencias):
        raise ErrorConsulta("La respuesta no tiene el formato esperado.")
    for c in concidencias:
        if c.group(1) == sufijo:
            return int(c.group(2)) #las lineas de relleno traen 0
    return 0

def veces_filtra(contrasena:str) ->int:
    """Orquesta la consulta sin enviar la contraseña ni el hash completo"""
    prefijo, sufijo = dividir_hash(contrasena)
    return buscar_sufijo(descargar_rango(prefijo), sufijo)