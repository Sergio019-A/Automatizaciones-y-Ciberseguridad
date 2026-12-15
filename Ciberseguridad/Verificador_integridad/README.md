# verificador_integridad

Guarda los hashes SHA-256 de una carpeta (línea base) y luego detecta archivos modificados, agregados o eliminados.

## Instalación
```bash
python -m venv .venv
source .venv/bin/activate        # Windows: .venv\Scripts\activate
pip install -r requirements.txt
cp .env.example .env             # opcional pero recomendado: define CLAVE_BASE
```

## Uso
```bash
python verificador.py crear-base ~/mi_web --base base_web.json --excluir "*.log" --excluir "cache/*"
python verificador.py verificar ~/mi_web --base base_web.json
```
`--forzar` reemplaza una base existente (hazlo solo tras revisar los cambios).

Códigos de salida: `0` sin cambios, `1` hay cambios, `2` error o verificación incompleta.

## Para qué sirve
Detección de manipulación: web shells añadidas a un sitio, binarios o configuraciones alteradas, registros borrados.

## Límites
- Detecta cambios, no los impide ni dice quién los hizo.
- Crea la base cuando el sistema esté limpio.
- Guarda la base y la clave fuera del equipo vigilado (USB, otro servidor). Un atacante con control total puede leer `.env` o alterar el script.
- No revisa permisos, fechas ni carpetas vacías.