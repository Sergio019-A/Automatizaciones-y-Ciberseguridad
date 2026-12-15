# Organizador_archivos

Clasifica los archivos de una carpeta en `imagenes`, `documentos`, `videos`, `comprimidos` y `otros`, con simulación y deshacer.

## Instalación

Python 3.11 o superior, sin dependencias externas.

## Uso

Desde esta carpeta (en Linux o macOS puede ser `python3`):

```bash
python Auto.py --carpeta ~/Downloads --simular    # ver sin mover nada
python Auto.py --carpeta ~/Downloads              # organizar
python Auto.py --carpeta ~/Downloads --por-fecha  # tipo y año-mes
python Auto.py --carpeta ~/Downloads --deshacer   # revertir la última ejecución
```

En PowerShell: `python Auto.py --carpeta "$HOME\Downloads" --simular`

## Ejemplos de salida

Carpeta de prueba que ya tenía `documentos/informe.pdf`, además de una descarga incompleta (`video.part`).

Simulación:

```text
[SIMULACIÓN] backup.zip -> comprimidos/backup.zip
[SIMULACIÓN] clip.mp4 -> videos/clip.mp4
[SIMULACIÓN] foto.jpg -> imagenes/foto.jpg
[SIMULACIÓN] informe.pdf -> documentos/informe (1).pdf
[SIMULACIÓN] setup.exe -> otros/setup.exe
```

Organizar:

```text
backup.zip -> comprimidos/backup.zip
clip.mp4 -> videos/clip.mp4
foto.jpg -> imagenes/foto.jpg
informe.pdf -> documentos/informe (1).pdf
setup.exe -> otros/setup.exe
Archivos movidos: 5. Errores: 0.
```

Deshacer:

```text
otros/setup.exe -> setup.exe
documentos/informe (1).pdf -> informe.pdf
imagenes/foto.jpg -> foto.jpg
videos/clip.mp4 -> clip.mp4
comprimidos/backup.zip -> backup.zip
```

Sin historial: `No hay nada que deshacer.`

Por fecha (con `--simular`):

```text
[SIMULACIÓN] foto.jpg -> imagenes/2026-12/foto.jpg
```

## Categorías propias

Crea un JSON y pásalo con `--config mis_categorias.json`. **Reemplaza** las categorías por defecto. Las extensiones llevan punto (`.jpg`).

```json
{
  "ejecutables": [".exe", ".msi"],
  "imagenes": [".jpg", ".jpeg", ".png"]
}
```

## Comportamiento

- Si el nombre ya existe en el destino, agrega `(1)`, `(2)`...
- No mueve subcarpetas, archivos ocultos, enlaces simbólicos ni descargas incompletas.
- La fecha usada es la de última modificación.
- El historial se guarda en `.organizador_log.json` dentro de la carpeta organizada. Cada `--deshacer` revierte una ejecución.
- Úsalo en carpetas como Descargas, no en proyectos de código.
- No ejecutes dos instancias a la vez sobre la misma carpeta.