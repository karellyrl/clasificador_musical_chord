#Referencia: https://scikit-learn.org/stable/modules/neighbors.html

import json
import hashlib
import requests
from tempfile import TemporaryDirectory
from chord_cliente import recuperar_archivo, subir_archivo
import joblib
import pandas as pd
from pathlib import Path
from time import perf_counter, time_ns
from procesamiento_audio import analizar_audio
from clasificador import crear_vector
from cache import Cache


#Cargar los archivos del modelo una sola vez
def cargar_modelo():
    return (joblib.load('modelo_knn.pkl'), joblib.load('escalador.pkl'),
            pd.read_csv('dataset/entrenamiento.csv'))


#Consultar una cancion con o sin cache
def consultar(ruta, modelo, escalador, entrenamiento, cache=None, clave=None):
    inicio = perf_counter()
    #Usar la ruta absoluta como clave
    if clave is None:
        clave = str(Path(ruta).resolve())
    caracteristicas = None
    estado = 'SIN_CACHE'
    if cache is not None:
        caracteristicas = cache.buscar(clave)
        if caracteristicas is not None:
            estado = 'HIT'
        else:
            estado = 'MISS'
    #Extraer las caracteristicas si no estan guardadas
    if caracteristicas is None:
        caracteristicas = analizar_audio(ruta)
        if cache is not None:
            cache.guardar(clave, caracteristicas)
    #Clasificar y buscar canciones similares
    vector = pd.DataFrame([crear_vector(caracteristicas)], columns=escalador.feature_names_in_)
    vector = escalador.transform(vector)
    genero = modelo.predict(vector)[0]
    #Buscar cinco canciones similares
    distancias, indices = modelo.kneighbors(vector, n_neighbors=5)
    similares = entrenamiento.iloc[indices[0]][['ruta', 'genero']].copy()
    similares['distancia'] = distancias[0]
    tiempo = perf_counter() - inicio
    return caracteristicas, genero, similares, estado, tiempo


def main():
    modelo, escalador, entrenamiento = cargar_modelo()
    politica = input('Politica (SIN_CACHE, FIFO, LRU): ').strip().upper()
    if politica == 'SIN_CACHE':
        cache = None
    else:
        capacidad = int(input('Capacidad: '))
        cache = Cache(capacidad, politica)
    while True:
        opcion = input('\n1. Consultar cancion\n2. Estadisticas\n3. Salir\nOpcion: ')
        if opcion == '1':
            nombre = input('Nombre de la cancion: ').strip()
            if not nombre or Path(nombre).name != nombre or not nombre.lower().endswith('.mp3'):
                print('Ingresa solo el nombre del MP3')
                continue
            try:
                inicio = perf_counter()
                with TemporaryDirectory() as carpeta:
                    ruta = Path(carpeta) / nombre
                    info = recuperar_archivo(nombre, ruta)
                    #Identificar la cancion por nombre y contenido, no por ruta temporal
                    clave = nombre + ':' + hashlib.sha256(ruta.read_bytes()).hexdigest()
                    datos, genero, similares, estado, tiempo = consultar(str(ruta), modelo, escalador, entrenamiento, cache, clave)
                recomendaciones = []
                for _, fila in similares.iterrows():
                    recomendaciones.append({
                        'cancion': Path(fila['ruta']).name,
                        'genero': str(fila['genero']),
                        'distancia': float(fila['distancia'])
                    })
                resultado = {
                    'cancion': nombre,
                    'genero': str(genero),
                    'caracteristicas': datos,
                    'recomendaciones': recomendaciones,
                    'cache_local': estado,
                    'chord_get': info,
                    'tiempo_clasificacion_s': tiempo,
                    'tiempo_antes_post_s': perf_counter() - inicio
                }
                salida = Path('resultados_chord')
                salida.mkdir(exist_ok=True)
                #Generar un nombre diferente para cada peticion
                reporte = salida / ('musical_clasificacion_' + Path(nombre).stem + '_' + str(time_ns()) + '.json')
                with reporte.open('w', encoding='utf-8') as archivo:
                    json.dump(resultado, archivo, indent=4, ensure_ascii=False)
                print('Cache local:', estado)
                print('Cache Chord:', info['cache_hit'])
                print('Genero:', genero)
                for campo in ['duracion', 'bpm', 'energia', 'centroide']:
                    print(campo, ':', round(datos[campo], 4))
                print(similares.to_string(index=False))
                print('Tiempo GET (s):', info['tiempo_s'])
                print('Tiempo clasificacion (s):', tiempo)
                print('JSON local:', reporte)
                inicio_post = perf_counter()
                subir_archivo(reporte)
                print('Tiempo POST (s):', perf_counter() - inicio_post)
                print('Resultado guardado en Chord:', reporte.name)
                print('Tiempo total (s):', perf_counter() - inicio)
            except (requests.exceptions.RequestException, ValueError, OSError) as error:
                print('Error:', error)
        elif opcion == '2':
            if cache is not None:
                print(cache.estadisticas())
            else:
                print('Sin cache')
        elif opcion == '3':
            break


if __name__ == '__main__':
    main()
