import requests
import csv
import json
import time
import statistics
from pathlib import Path

URL_CHORD = "http://148.247.204.119:8000"

carpeta = Path("canciones100")
salida = Path("resultados_chord")
salida.mkdir(exist_ok=True)

registros = []
tiempos = []

canciones = sorted(carpeta.glob("*.mp3"))

if len(canciones) == 0:
    print("No se encontraron canciones")
    exit()

ruta_csv = salida / "musical_tiempos_subida.csv"
ruta_json = salida / "musical_resumen_subida.json"

#Crear archivo CSV
with open(ruta_csv, "w", newline="") as archivo_csv:

    columnas = [
        "cancion",
        "tamano_bytes",
        "tamano_mb",
        "tiempo_ms",
        "tiempo_s",
        "velocidad_mb_s",
        "owner",
        "hops",
        "estado"
    ]

    escritor = csv.DictWriter(archivo_csv, fieldnames=columnas)
    escritor.writeheader()

    contador = 0

    #Recorrer las canciones
    for ruta in canciones:

        contador += 1
        print("\nCancion", contador, "de", len(canciones))
        print("Subiendo:", ruta.name)

        tamano_bytes = ruta.stat().st_size
        tamano_mb = tamano_bytes / (1024 * 1024)

        owner = ""
        hops = ""
        velocidad = 0

        with open(ruta, "rb") as archivo:

            #Iniciar medicion
            inicio = time.perf_counter()

            try:
                #Subir archivo a Chord
                respuesta = requests.post(
                    URL_CHORD + "/upload",
                    files={"file": (ruta.name, archivo)},
                    timeout=60
                )

                fin = time.perf_counter()
                estado = respuesta.status_code

            except requests.exceptions.RequestException as error:

                fin = time.perf_counter()
                estado = "ERROR"
                print("Error de conexion:", error)

        #Calcular tiempo de subida
        tiempo_s = fin - inicio
        tiempo_ms = tiempo_s * 1000

        #Verificar subida exitosa
        if estado == 201:

            info = respuesta.json()

            owner = info.get("owner", "")
            hops = info.get("hops", "")

            tiempos.append(tiempo_ms)

            if tiempo_s > 0:
                velocidad = tamano_mb / tiempo_s

            print("Subida exitosa")
            print("Tiempo:", round(tiempo_ms, 3), "ms")
            print("Owner:", owner)
            print("Hops:", hops)

        else:
            print("Error de subida:", estado)

        #Crear registro de la cancion
        registro = {
            "cancion": ruta.name,
            "tamano_bytes": tamano_bytes,
            "tamano_mb": round(tamano_mb, 6),
            "tiempo_ms": round(tiempo_ms, 6),
            "tiempo_s": round(tiempo_s, 6),
            "velocidad_mb_s": round(velocidad, 6),
            "owner": owner,
            "hops": hops,
            "estado": estado
        }

        #Guardar resultado
        registros.append(registro)
        escritor.writerow(registro)
        archivo_csv.flush()

#Verificar que existan subidas exitosas
if len(tiempos) == 0:
    print("No se subieron canciones correctamente")
    exit()

#Calcular estadisticas
media = statistics.mean(tiempos)
mediana = statistics.median(tiempos)
desviacion = statistics.pstdev(tiempos)
tiempo_total = sum(tiempos)

#Crear resumen
resumen = {
    "total_canciones": len(canciones),
    "subidas_exitosas": len(tiempos),
    "subidas_fallidas": len(canciones) - len(tiempos),
    "media_ms": round(media, 6),
    "mediana_ms": round(mediana, 6),
    "desviacion_estandar_ms": round(desviacion, 6),
    "tiempo_minimo_ms": round(min(tiempos), 6),
    "tiempo_maximo_ms": round(max(tiempos), 6),
    "tiempo_acumulado_ms": round(tiempo_total, 6),
    "tiempo_acumulado_s": round(tiempo_total / 1000, 6),
    "detalle": registros
}

#Guardar resumen en JSON
with open(ruta_json, "w", encoding="utf-8") as archivo:
    json.dump(resumen, archivo, indent=4, ensure_ascii=False)

#Mostrar resultados
print("\n========== RESULTADOS ==========")
print("Total de canciones:", len(canciones))
print("Subidas exitosas:", len(tiempos))
print("Subidas fallidas:", len(canciones) - len(tiempos))
print("Media:", round(media, 6), "ms")
print("Mediana:", round(mediana, 6), "ms")
print("Desviacion estandar:", round(desviacion, 6), "ms")
print("Tiempo minimo:", round(min(tiempos), 6), "ms")
print("Tiempo maximo:", round(max(tiempos), 6), "ms")
print("Tiempo acumulado:", round(tiempo_total / 1000, 6), "s")

#Subir reportes a Chord
print("\n========== SUBIR REPORTES ==========")

reportes = [ruta_csv, ruta_json]

for ruta in reportes:

    try:
        with open(ruta, "rb") as archivo:

            respuesta = requests.post(
                URL_CHORD + "/upload",
                files={"file": (ruta.name, archivo)},
                timeout=60
            )

        if respuesta.status_code == 201:
            print("Reporte guardado en Chord:", ruta.name)
        else:
            print("Error:", ruta.name, respuesta.status_code)

    except requests.exceptions.RequestException as error:
        print("Error al subir reporte:", error)