# Gestor de contaseñas 

Genera contraseñas y passphrases, estima su fortaleza y consulta si aparecen en filtraciones. Uso defensivo, sobre sus propias cuentas y sistemas

## Instalacion

Requiere Python 3.11+. Solo usa la biblioteca estandar, asi que no necesita 'requirements.txt' ni 'pip install.'. Tampoco necesita '.env': la API de Pwned Passwords no pide clave.

## Ejemplos de uso

```bash
python gestor.py generar  #20 caracteres, todos los tipos
python gestor.py generar -l 24 -t minusculas digitos --sin-ambiguos -n 3
python gestor.py frase -p 6 -s " "    # passphase
python gestor.py evaluar              # pide la contraseña , sin red
python gestor.py filtrada             # pide la contraseña , usa HIBP
python gestor.py generar --help 
```

Códigos de salida: `0` correcto, `1` contraseña filtrada, `2` error de uso o entrada, `3` no se pudo consultar HIBP.

## Pruebas 
```bash
python -m unittest discover -s tests -v
```
## Privacidad y limites

- A HIBP solo se envían 5 caracteres del hash SHA-1; el resto se compara en tu equipo.
- La contraseña se pide con `getpass` y no se guarda ni se registra.
- `generar` y `frase` sí imprimen el resultado: cuida el historial visible de la terminal.
- Python no permite borrar de forma fiable una cadena de la memoria.
- El evaluador es heurístico y puede sobreestimar (nombres, frases conocidas).

## Créditos
 
`datos/eff_large_wordlist.txt`: lista larga de la Electronic Frontier Foundation(licencia Creative Commons Attribution), obtenida del paquete `xkcdpass`.