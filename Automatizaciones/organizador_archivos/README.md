# organizador_archivos

Clasifica los archivos de una carpeta en `imagenes`, `documentos`, `videos`, `comprimidos` y `otros`.

## Instalación

Solo necesita Python 3.11 o superior. No tiene dependencias externas, así que no hay `requirements.txt` ni `.env`.

## Uso

Desde esta carpeta (en Linux o macOS puede ser `python3`):

```bash
# 1. Ver qué haría, sin mover nada
python Auto.py --carpeta ~/Downloads --simular

# 2. Organizar
python Auto.py --carpeta ~/Downloads

# Organizar por tipo y año-mes (imagenes/2026-12/foto.jpg)
python Auto.py --carpeta ~/Downloads --por-fecha

# Revertir la última ejecución
python Auto.py --carpeta ~/Downloads --deshacer
```

En PowerShell: `python organizador.py --carpeta "$HOME\Downloads" --simular`

## Categorías propias

Crea un JSON y pásalo con `--config mis_categorias.json`. **Reemplaza** las categorías por defecto.

```json
{
  "ejecutables": [".exe", ".msi"],
  "imagenes": [".jpg", ".jpeg", ".png"]
}
```

## Comportamiento

- Nunca sobrescribe: crea `archivo (1).pdf`.
- No toca subcarpetas, archivos ocultos, enlaces simbólicos ni descargas incompletas.
- La fecha usada es la de última modificación.
- El historial se guarda en `.organizador_log.json` dentro de la carpeta organizada. Cada `--deshacer` revierte una ejecución.
- No ejecutes dos instancias a la vez sobre la misma carpeta.