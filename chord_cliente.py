import os
import requests
from urllib.parse import quote
from pathlib import Path
from time import perf_counter

URL_CHORD = os.getenv('URL_CHORD', 'http://148.247.204.119:8000')

#Recuperar el archivo desde Chord
def recuperar_archivo(nombre, ruta):
    inicio = perf_counter()
    respuesta = requests.get(URL_CHORD + '/upload/' + quote(nombre, safe=''), timeout=60)
    if respuesta.status_code != 200:
        raise ValueError('Error GET: HTTP ' + str(respuesta.status_code))
    Path(ruta).write_bytes(respuesta.content)
    tiempo = perf_counter() - inicio
    return {
        'tiempo_s': tiempo,
        'owner': respuesta.headers.get('X-Chord-Owner'),
        'hops': respuesta.headers.get('X-Chord-Hops'),
        'cache_hit': respuesta.headers.get('X-Chord-Cache-Hit')
    }

#Guardar un archivo en Chord
def subir_archivo(ruta):
    ruta = Path(ruta)
    with ruta.open('rb') as archivo:
        respuesta = requests.post(URL_CHORD + '/upload',
                                  files={'file': (ruta.name, archivo)}, timeout=60)
    if respuesta.status_code != 201:
        raise ValueError('Error POST: HTTP ' + str(respuesta.status_code))
    return respuesta.json()
