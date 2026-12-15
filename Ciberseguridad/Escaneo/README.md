# Escaner_puertos

Escáner de puertos TCP con lectura básica de banners, para revisar qué servicios expone **tu propio equipo o red**.

> Escanea solo sistemas tuyos o con permiso escrito. Hacerlo sin autorización puede ser ilegal.

## Instalación

Python 3.11 o superior, sin dependencias externas.

## Uso

```bash
python Escaneo.py 127.0.0.1                          # puertos 1-1024
python Escaneo.py 127.0.0.1 --puertos 22,80,443
python Escaneo.py 127.0.0.1 --timeout 1 --hilos 50
python Escaneo.py 127.0.0.1 --sin-banners
```

## Ejemplo de salida

`--puertos 2222,8000,9000` contra servicios de prueba locales (2222 y 8000 abiertos, 9000 cerrado):

```text
Objetivo: 127.0.0.1 (127.0.0.1)
Puertos a escanear: 3
Inicio: 2026-12-15 03:48:25
------------------------------------------------------------
PUERTO    SERVICIO
2222      desconocido | banner: SSH-2.0-OpenSSH_9.6
8000      desconocido | banner: HTTP/1.1 200 OK
------------------------------------------------------------
Escaneo completado en 0.01 segundos.
```

Si el host no existe:

```text
[!] No se pudo resolver el host: no-existe.invalid
```

Entradas no válidas (última línea del mensaje):

```text
Escaneo.py: error: argument --puertos: rango fuera de 1-65535 o invertido: '3000-2000'
Escaneo.py: error: argument --hilos: usa entre 1 y 500 hilos
Escaneo.py: error: IP pública: confirma que tienes permiso con --autorizado
```

Para una IP pública sobre la que tengas permiso, agrega `--autorizado`.

Códigos de salida: `0` completado, `1` no se resolvió el host, `2` argumentos no válidos o escaneo incompleto.

## Cómo leer el resultado

- El nombre del servicio sale del número de puerto según tu sistema. No prueba qué programa escucha.
- El banner lo envía el servicio y puede ser falso.
- Un puerto que no aparece puede estar cerrado o filtrado por un firewall.

## Límites

- Solo TCP e IPv4.
- No lee banners en el puerto 443 (requiere TLS).