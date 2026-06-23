import sys
from pathlib import Path
import shutil
Carpetas = {
    ".exe" : "Ejecutables",
    ".txt" : "Textos",
    ".pdf" : "PDFS",
    ".jpg" : "Imagenes",
    ".jpeg": "Imagenes",
    ".png" : "Imagenes"
}
#Ruta de la carpeta donde se organizara los arhcivos
nombre = input("Ingrese la ruta de la carpeta a organizar:").strip().strip('"')
descargar= Path(nombre)

#Revisar que existe el directiorio o archivo
if(descargar.exists()):
    print("El directorio existe")
else:
    print("El directorio no existe")
    sys.exit(1)
#Revisar que es un archivo,directorio o ninguna de las dos
if descargar.is_file():
    print("Es un archivo")
elif descargar.is_dir():
    print("Es un directorio")   
else:
    print("No es un archivo ni un directorio")
#Para ver que archivos hay en la carpeta
for file in descargar.iterdir():
    if file.is_file(): 
        ext = file.suffix.lower()
        nombre_carpeta = Carpetas.get(ext," Otros")
        carpeta= descargar / nombre_carpeta
        carpeta.mkdir(parents=True, exist_ok=True)
        shutil.move(str(file), str(carpeta / file.name))
    else:
        print(f"Directorio nombre:{file.name}")
        
print("Proceso terminado")
