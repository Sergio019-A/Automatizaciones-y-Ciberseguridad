# Renombrado masivo

Renombra los archivos de una carpeta (sin entrar en subcarpetas). Permite simular,
pide confirmación y guarda un log para revertir.

## Instalación
Requiere Python 3.11+. Solo usa la biblioteca estándar (no hay `requirements.txt`).

## Uso
```bash
# Ver qué pasaría, sin tocar nada
python renombrar.py ~/Fotos --patron "*.jpg" --numerar foto --simular
# IMG_8812.jpg -> foto_001.jpg

# Numerar por fecha, con 4 dígitos, empezando en 10
python renombrar.py ~/Fotos --numerar viaje --ordenar fecha --digitos 4 --inicio 10

# Reemplazar texto y pasar a minúsculas
python renombrar.py ~/Docs --reemplazar " " "_" --minusculas

# Fecha de modificación + prefijo y sufijo
python renombrar.py ~/Docs --fecha --prefijo acme_ --sufijo _final

# Deshacer
python renombrar.py --revertir ~/Fotos/log_renombrado_AAAAMMDD_HHMMSS_ffffff.jsonl
```

## Reglas
- Orden de las transformaciones: numerar, reemplazar, mayúsculas/minúsculas, fecha, prefijo/sufijo.
- La extensión no cambia. En `datos.tar.gz` la extensión considerada es `.gz`.
- Los ocultos se omiten salvo con `--incluir-ocultos`.
- Si hay algún conflicto de nombres, no se renombra nada.
- Los patrones van entre comillas para que la terminal no los expanda.
- Para revertir varias operaciones, empieza por el log más reciente.
