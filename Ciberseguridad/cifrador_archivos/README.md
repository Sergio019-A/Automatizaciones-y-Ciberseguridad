# Cifrador_archivos

Cifra y descifra archivos con AES-256-GCM. La clave se deriva de tu contraseña con Scrypt y un salt aleatorio.

## Instalación
```bash
python -m venv .venv
source .venv/bin/activate        # Windows: .venv\Scripts\activate
pip install -r requirements.txt
```

## Uso
```bash
python cifrador.py cifrar informe.pdf                      # crea informe.pdf.enc
python cifrador.py descifrar informe.pdf.enc -o copia.pdf
python cifrador.py cifrar backup.zip --usar-env            # contraseña desde .env
```
Para `--usar-env`, copia `.env.example` como `.env`.

Códigos de salida: `0` correcto, `1` contraseña incorrecta o archivo alterado, `2` otro error, `130` cancelado.

## Advertencias
- **Si olvidas la contraseña, no hay recuperación.**
- El original no se borra. Comprueba que puedes descifrar antes de eliminarlo (y en SSD el borrado no garantiza que desaparezca).
- El nombre y el tamaño aproximado del archivo no se ocultan.
- Proyecto educativo: el formato no ha sido auditado. Para datos críticos usa herramientas como `age` o VeraCrypt.