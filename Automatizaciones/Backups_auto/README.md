# backup_automatico

Comprime una o varias carpetas en un `.tar.gz` o `.zip` con fecha y hora en el
nombre, **verifica** que el archivo se puede leer completo, guarda su hash
**SHA-256** y conserva solo los **últimos N** backups.

> Úsalo únicamente en tus propios sistemas y con datos que te pertenezcan.

## Qué hace, paso a paso

1. Valida origen, destino y permisos (falla pronto y con mensaje claro).
2. Lista los archivos aplicando las exclusiones.
3. Comprueba que haya espacio libre suficiente en el destino.
4. Escribe el backup como `nombre.parcial` con permisos `600`.
5. Lo lee entero para verificar integridad y cuenta los archivos.
6. Calcula el SHA-256, renombra a su nombre final y escribe `nombre.sha256`.
7. Rota: borra los más viejos hasta dejar `--mantener` backups.

Resultado en el destino:

```
backup_2026-12-18_14-30-05.tar.gz
backup_2026-12-18_14-30-05.tar.gz.sha256
backup_automatico.log
```

## Requisitos e instalación

- Python 3.11 o superior
- Linux/macOS (en Windows funciona, pero los permisos `600` no aplican igual)

```bash
cd Automatizaciones/backup_automatico
python3 -m venv .venv
source .venv/bin/activate
pip install -r requirements.txt
cp .env.example .env      # y edítalo con tus rutas
```

## Configuración (`.env`)

Todo lo que no pases por línea de comandos se lee de `.env`.
Prioridad: **línea de comandos > .env > valores por defecto**.

| Variable          | Equivale a    | Por defecto             |
|-------------------|---------------|-------------------------|
| `BACKUP_ORIGEN`   | `--origen`    | (obligatorio)           |
| `BACKUP_DESTINO`  | `--destino`   | (obligatorio)           |
| `BACKUP_MANTENER` | `--mantener`  | `7`                     |
| `BACKUP_EXCLUIR`  | `--excluir`   | ninguno                 |
| `BACKUP_FORMATO`  | `--formato`   | `tar.gz`                |
| `BACKUP_PREFIJO`  | `--prefijo`   | `backup`                |
| `BACKUP_LOG`      | `--log`       | `<destino>/backup_automatico.log` |

Las listas van separadas por comas. `.env` está en el `.gitignore`: nunca se sube.

## Uso

```bash
# Una carpeta, tar.gz, conservar 7
python backup_automatico.py --origen ~/documentos --destino /mnt/externo/backups

# Varias carpetas, excluyendo patrones, conservando 14, en zip
python backup_automatico.py \
    --origen ~/documentos ~/proyectos \
    --destino /mnt/externo/backups \
    --excluir '*.tmp' node_modules .git __pycache__ \
    --mantener 14 --formato zip

# Todo desde .env
python backup_automatico.py
```

Pon los patrones **entre comillas** (`'*.tmp'`): si no, el shell los expande
antes de que lleguen al script.

### Automatizarlo con cron (cada noche a las 02:30)

```cron
30 2 * * * /ruta/Automatizaciones/backup_automatico/.venv/bin/python /ruta/Automatizaciones/backup_automatico/backup_automatico.py
```

Usa rutas absolutas: cron no tiene tu entorno ni tu directorio de trabajo.

### Códigos de salida

| Código | Significado                                              |
|--------|----------------------------------------------------------|
| 0      | Backup creado, verificado y rotación hecha               |
| 1      | Error controlado (sin espacio, sin permisos, dañado...)  |
| 2      | Argumentos inválidos (lo emite `argparse`)               |
| 130    | Interrumpido con Ctrl+C                                  |

## Comprobar y restaurar

```bash
# Comprobar el hash (desde la carpeta de destino)
sha256sum -c backup_2026-12-18_14-30-05.tar.gz.sha256

# Ver el contenido sin extraer
tar -tzf backup_2026-12-18_14-30-05.tar.gz | head
unzip -l backup_2026-12-18_14-30-05.zip

# Restaurar en otra carpeta
mkdir restaurado && tar -xzf backup_2026-12-18_14-30-05.tar.gz -C restaurado
```

**Un backup que nunca has restaurado es solo una esperanza.** Haz una
restauración de prueba de vez en cuando.

## Equivalente con rsync (para comparar)

`rsync` y este script resuelven problemas distintos: rsync **sincroniza** (copia
espejo, rápido, solo transfiere lo que cambió); el script **archiva** (un solo
archivo comprimido, con historial de versiones y verificación).

```bash
# 1) Espejo de la carpeta (simulación primero: -n)
rsync -av --delete -n --exclude='*.tmp' --exclude='node_modules' \
      ~/documentos/ /mnt/externo/espejo/documentos/
# Quita -n para ejecutarlo de verdad. --delete borra en destino lo que ya no existe en origen.

# 2) Snapshots con historial (lo más parecido a "rotación"): cada ejecución crea una
#    carpeta con fecha; los archivos sin cambios son enlaces duros y no ocupan espacio.
rsync -av --delete --exclude='*.tmp' --exclude='node_modules' \
      --link-dest=/mnt/externo/snapshots/ultimo \
      ~/documentos/ /mnt/externo/snapshots/$(date +%F_%H-%M-%S)/
# (después actualiza el enlace "ultimo" para que apunte a la carpeta nueva)

# 3) Comprobar que un backup coincide con el origen: extrae y compara por checksum
mkdir /tmp/comparar && tar -xzf backup_2026-12-18_14-30-05.tar.gz -C /tmp/comparar
rsync -rcni --delete --exclude='*.tmp' --exclude='node_modules' \
      ~/documentos/ /tmp/comparar/documentos/
# Sin líneas de salida = idéntico. Cada línea es una diferencia.
```

Notas: la barra final en `origen/` importa (copia el *contenido*, no la carpeta);
`-c` compara por checksum en vez de fecha/tamaño; `-i` muestra qué cambia;
la ruta interna del backup empieza por el nombre de la carpeta de origen.

## Decisiones de diseño

- **Archivo `.parcial` + renombrado atómico.** El backup se escribe con otro
  nombre y solo recibe su nombre final cuando está verificado. Así la rotación
  nunca cuenta (ni conserva) un backup roto, y si el script muere no queda
  basura que parezca válida.
- **Rotación solo después de un backup correcto.** Si el nuevo falla, los
  viejos no se tocan.
- **La rotación solo borra lo que encaja con un patrón estricto**
  (`prefijo_AAAA-MM-DD_HH-MM-SS.tar.gz|zip`). Nunca borra archivos ajenos.
- **El orden lo da el nombre, no la fecha de modificación.** La fecha de un
  archivo cambia al copiarlo; la del nombre no.
- **Verificación = leer todo el archivo**, que comprueba los CRC internos, más
  contar que están todos los archivos. El SHA-256 sirve para detectar daños
  *después* (disco, copia a otro sitio). No protege contra alguien que pueda
  modificar backup y hash a la vez; para eso hay que guardar el hash aparte.
- **Permisos `600` desde el primer byte** (`os.open` con `O_EXCL`): un backup
  concentra datos sensibles y no debe ser legible por otros usuarios.
- **Si no se puede leer un archivo, el backup falla.** Un backup incompleto que
  parece correcto es peor que un error visible.
- **Enlaces simbólicos: se omiten** (con aviso en el log) para no seguir
  enlaces fuera del origen ni crear bucles.
- **Espacio:** se comprueba antes (peor caso, sin compresión, +5 %) y además se
  captura `ENOSPC` durante la escritura por si el disco se llena a mitad.
- **El destino no puede estar dentro del origen** (el backup se incluiría a sí
  mismo).

## Limitaciones conocidas

- Cada ejecución es un backup **completo** (no incremental).
- No hay bloqueo contra dos ejecuciones simultáneas (en cron, programa
  horarios que no se solapen).
- No cifra los backups. Si el destino es un disco externo o la nube, considera
  cifrarlos aparte (por ejemplo con `age` o `gpg`).
- Las carpetas vacías no se guardan, solo archivos.