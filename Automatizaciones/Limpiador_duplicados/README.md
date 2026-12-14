# Limpiador de duplicados

Busca archivos con contenido idéntico (tamaño y luego SHA-256), aunque tengan
distinto nombre. Sin opciones de acción, solo muestra el reporte.

## Instalación
Requiere Python 3.11+. Solo usa la biblioteca estándar (no hay `requirements.txt`).

## Uso
```bash
# Solo reporte (no modifica nada)
python limpiar.py ~/Descargas

# Recomendado: mover las copias a ~/Descargas_cuarentena
python limpiar.py ~/Descargas --mover-a-cuarentena

# Cuarentena en otra ruta
python limpiar.py ~/Descargas --mover-a-cuarentena ~/revisar

# Borrado definitivo, grupo por grupo
python limpiar.py ~/Descargas --eliminar-interactivo
```
Escribe la carpeta **antes** de `--mover-a-cuarentena`.

## Qué omite
Archivos vacíos, enlaces simbólicos, enlaces duros repetidos y ocultos
(estos últimos se incluyen con `--incluir-ocultos`).

## Restaurar desde cuarentena
Cada sesión crea una subcarpeta con `archivos/` (misma estructura que el origen)
y `manifiesto.jsonl` (ruta original de cada archivo). Para restaurar, mueve el
archivo de vuelta a la ruta `original`.

## Precaución
Úsalo en carpetas de documentos propios, no en carpetas del sistema o de
programas: allí hay archivos idénticos que son necesarios en ambos sitios.
La cuarentena no libera espacio en el mismo disco hasta que la vacíes.
