"""Consulta a Have I Been Pwned (Pwned Passwords) con k-anonymity."""
import hashlib
import http.client
import re
import urllib.request

URL_API = "https://api.pwnedpasswords.com/range/"
LINEA_VALIDA = re.compile(r"([0-9A-F]{35}):(\d+)")


class ErrorConsulta(Exception):
    """No se pudo verificar. Nunca equivale a 'no está filtrada'."""


def dividir_hash(contrasena: str) -> tuple[str, str]:
    """Calcula SHA-1 y lo separa en prefijo (5) y sufijo (35)."""
    # SHA-1 lo exige la API. NO sirve para almacenar contraseñas.
    digest = hashlib.sha1(contrasena.encode("utf-8"),
                          usedforsecurity=False).hexdigest().upper()
    return digest[:5], digest[5:]


def descargar_rango(prefijo: str, timeout: float = 10) -> str:
    """Única función que usa la red: solo recibe el prefijo."""
    peticion = urllib.request.Request(URL_API + prefijo, headers={
        "User-Agent": "gestor-contrasenas-utils",  # HIBP lo exige
        "Add-Padding": "true",  # Relleno para ocultar el tamaño real
    })
    try:
        with urllib.request.urlopen(peticion, timeout=timeout) as respuesta:
            return respuesta.read().decode("utf-8")
    except (OSError, http.client.HTTPException, UnicodeDecodeError) as error:
        # OSError incluye URLError, HTTPError y los timeouts
        raise ErrorConsulta(f"Fallo al consultar HIBP: {error}") from error


def buscar_sufijo(cuerpo: str, sufijo: str) -> int:
    """Compara localmente. Devuelve cuántas veces aparece (0 = ninguna)."""
    coincidencias = [LINEA_VALIDA.fullmatch(l.strip()) for l in cuerpo.splitlines()]
    # Una página de error o de un wifi público no debe interpretarse como "segura"
    if not coincidencias or not all(coincidencias):
        raise ErrorConsulta("La respuesta no tiene el formato esperado.")
    for c in coincidencias:
        if c.group(1) == sufijo:
            return int(c.group(2))  # Las líneas de relleno traen 0
    return 0


def veces_filtrada(contrasena: str) -> int:
    """Orquesta la consulta sin enviar la contraseña ni el hash completo."""
    prefijo, sufijo = dividir_hash(contrasena)
    return buscar_sufijo(descargar_rango(prefijo), sufijo)