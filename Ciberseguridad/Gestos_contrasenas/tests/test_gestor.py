"""Pruebas sin conexión, solo con contraseñas de ejemplo."""
import string
import sys
import unittest
from pathlib import Path
from unittest.mock import patch

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))
import evaluador
import filtraciones
import generador


class Pruebas(unittest.TestCase):
    def test_generador_respeta_tipos(self):
        for _ in range(200):
            clave = generador.generar_contrasena(8, ["minusculas", "digitos"])
            self.assertEqual(len(clave), 8)
            self.assertTrue(set(clave) <= set(string.ascii_lowercase + string.digits))
            self.assertTrue(any(c.isdigit() for c in clave))
            self.assertTrue(any(c.islower() for c in clave))

    def test_diccionario(self):
        self.assertEqual(len(generador.cargar_palabras()), 7776)

    def test_evaluador(self):
        self.assertEqual(evaluador.evaluar("P@ssw0rd123!").puntuacion, 0)
        self.assertLess(evaluador.estimar_bits("abcabcabcabc"), 28)

    def test_solo_sale_el_prefijo(self):
        prefijo, sufijo = filtraciones.dividir_hash("password")
        self.assertEqual(prefijo, "5BAA6")
        with patch.object(filtraciones, "descargar_rango",
                          return_value=f"{sufijo}:42") as red:
            self.assertEqual(filtraciones.veces_filtrada("password"), 42)
        red.assert_called_once_with("5BAA6")

    def test_respuesta_invalida_no_es_segura(self):
        for cuerpo in ("", "<html>portal</html>"):
            with self.assertRaises(filtraciones.ErrorConsulta):
                filtraciones.buscar_sufijo(cuerpo, "A" * 35)


if __name__ == "__main__":
    unittest.main()
