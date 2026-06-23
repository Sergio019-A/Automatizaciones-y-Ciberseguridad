from pathlib import Path
import shutil
#Ruta de la carpeta donde se organizara los arhcivos
descargar= Path("C:/Users/sergi/OneDrive/Desktop/Prueba")
ext=" "#Variable para guardar la extension del archivo

#Revisar que existe el directiorio o archivo
if(descargar.exists()):
    print("El directorio existe")
else:
    print("El directorio no existe")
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
        print(f"Archivo nombre:{file.name}")
        ext=file.suffix
        if ext== ".exe":
            #Se crea la carpeta de ejecutables
            carpeta=descargar / "Ejecutables"
            carpeta.mkdir(parents=True, exist_ok=True)
            shutil.move(str(file), str(carpeta))
        elif ext == ".txt":
            #Para crear la carpeta si es un .txt
            carpeta=descargar/ "Textos"
            carpeta.mkdir(parents=True, exist_ok=True)
            shutil.move(str(file), str(carpeta))
        elif ext == ".pdf":
            #Se crea la carpeta pdf:
            carpeta=descargar/"PDF"
            carpeta.mkdir(parents=True, exist_ok=True)
            shutil.move(str(file), str(carpeta))
        elif ext == ".jpg":
            #Se crea la carpeta imagenes:
            carpeta=descargar/"Imagenes"
            carpeta.mkdir(parents=True, exist_ok=True)
            shutil.move(str(file), str(carpeta))
        else:
            print(f"Archivo con extension desconocida:{file.name}")
    else:
        print(f"Directorio nombre:{file.name}")
        
print("Proceso terminado")
