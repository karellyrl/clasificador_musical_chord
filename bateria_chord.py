import argparse
import csv
import hashlib
import json
import random
from pathlib import Path
from tempfile import TemporaryDirectory
from time import perf_counter, time_ns
from statistics import mean
import requests
from main import cargar_modelo, consultar
from cache import Cache
from chord_cliente import recuperar_archivo, subir_archivo


#Calcula el promedio de una metrica, ignorando valores inexistentes
def promedio(filas, campo):
    valores = []

    for f in filas:
        if f.get(campo) is not None:
            valores.append(f[campo])

    if valores:
        return mean(valores)

    return None


def main():

    #Argumentos para configurar la bateria experimental
    p = argparse.ArgumentParser()

    p.add_argument('--entorno', choices=['chord', 'local'], default='chord')
    p.add_argument('--repeticiones', type=int, default=4)
    p.add_argument('--salida', default='resultados_chord/bateria')

    #Permite ejecutar solamente FIFO 10 y LRU 10
    p.add_argument('--solo10', action='store_true')

    args = p.parse_args()

    #Crear carpeta para guardar los resultados
    salida = Path(args.salida)
    salida.mkdir(parents=True, exist_ok=True)

    #Obtener las 100 canciones del catalogo experimental
    canciones = sorted(Path('canciones100').glob('*.mp3'))

    if len(canciones) != 100:
        p.error('Se requieren exactamente 100 MP3 en canciones100')

    nombres = [r.name for r in canciones]

    #Mezclar las canciones con una semilla fija
    #Esto permite reproducir el mismo orden en ambos entornos
    random.Random(42).shuffle(nombres)

    #Distribucion de Zipf con exponente igual a 1
    #Las primeras canciones tienen mayor probabilidad de solicitarse
    pesos = [1/i for i in range(1, 101)]

    #Generar 100 solicitudes por repeticion
    #El muestreo es con reemplazo, una cancion puede repetirse
    trazas = []

    for r in range(args.repeticiones):
        traza = random.Random(43+r).choices(
            nombres,
            weights=pesos,
            k=100
        )

        trazas.append(traza)

    #Guardar las secuencias de solicitudes para verificar reproducibilidad
    manifiesto = salida / 'trazas.json'

    if manifiesto.exists():
        if json.loads(manifiesto.read_text()) != trazas:
            p.error('Las trazas no coinciden; usa otra carpeta de salida')

    manifiesto.write_text(json.dumps(trazas, indent=2))

    #Cargar el modelo KNN, el escalador y los datos de entrenamiento
    modelo, escalador, entrenamiento = cargar_modelo()

    #Realizar un calentamiento fuera de las mediciones
    #Evita incluir parte del costo inicial de las bibliotecas
    print('Calentamiento local fuera de medicion', flush=True)

    consultar(
        str(canciones[0]),
        modelo,
        escalador,
        entrenamiento
    )

    #Verificar la disponibilidad de los archivos en Chord
    #Esta etapa no forma parte de las mediciones
    if args.entorno == 'chord':

        with TemporaryDirectory() as tmp:

            for nombre in sorted(set(sum(trazas, []))):

                ruta = Path(tmp) / nombre

                try:
                    recuperar_archivo(nombre, ruta)

                except ValueError as e:

                    #Si el archivo no existe, se vuelve a subir
                    if str(e) != 'Error GET: HTTP 404':
                        raise

                    subir_archivo(Path('canciones100') / nombre)
                    recuperar_archivo(nombre, ruta)

                #Verificar que el archivo recuperado sea igual al original
                if ruta.read_bytes() != (Path('canciones100') / nombre).read_bytes():
                    raise ValueError('Contenido diferente: ' + nombre)

                print('Verificado:', nombre, flush=True)

    #Configuraciones experimentales
    #Las capacidades corresponden a la cache RAM del clasificador
    if args.solo10:

        #Ejecutar solamente los experimentos faltantes
        configs = [
            ('FIFO', 10),
            ('LRU', 10)
        ]

    else:

        #Ejecutar la bateria completa en cualquiera de los dos entornos
        configs = [
            ('SIN_CACHE', 0),
            ('FIFO', 40),
            ('LRU', 40),
            ('FIFO', 10),
            ('LRU', 10)
        ]

    #Recorrer las repeticiones experimentales
    for rep, traza in enumerate(trazas, 1):

        #Evaluar cada configuracion con la misma secuencia de solicitudes
        for politica, capacidad in configs:

            base = salida / f'{args.entorno}_{rep}_{politica}_{capacidad}'

            resumen = base.with_suffix('.json')

            #Evitar repetir experimentos que ya finalizaron correctamente
            if resumen.exists():
                print('Ya terminado:', base.name, flush=True)
                continue

            #Crear una cache vacia para cada configuracion
            #Si la capacidad es cero, no se utiliza cache
            if capacidad:
                cache = Cache(capacidad, politica)
            else:
                cache = None

            filas = []

            #Iniciar la medicion del tiempo total de la configuracion
            inicio_config = perf_counter()

            #Columnas del archivo CSV de resultados
            columnas = [
                'solicitud',
                'cancion',
                'estado',
                'cache_local',
                'cache_chord',
                'owner',
                'hops',
                'get_ms',
                'clasificacion_ms',
                'post_ms',
                'respuesta_ms',
                'json',
                'error'
            ]

            #Crear un CSV para cada configuracion y repeticion
            with base.with_suffix('.csv').open('w', newline='') as f:

                w = csv.DictWriter(f, fieldnames=columnas)
                w.writeheader()

                #Procesar las 100 solicitudes de manera secuencial
                for i, nombre in enumerate(traza, 1):

                    #Iniciar la medicion del tiempo de respuesta
                    inicio = perf_counter()

                    fila = dict.fromkeys(columnas)

                    fila.update(
                        solicitud=i,
                        cancion=nombre,
                        estado='ERROR'
                    )

                    try:

                        #Crear una carpeta temporal para recuperar el MP3
                        with TemporaryDirectory() as tmp:

                            #En el entorno local se utiliza el archivo original
                            ruta = Path('canciones100') / nombre

                            if args.entorno == 'chord':

                                #Recuperar el archivo mediante HTTP GET
                                ruta = Path(tmp) / nombre
                                info = recuperar_archivo(nombre, ruta)

                                #Registrar el tiempo de GET y los datos de Chord
                                fila.update(
                                    get_ms=info['tiempo_s'] * 1000,
                                    cache_chord=info['cache_hit'],
                                    owner=info['owner'],
                                    hops=info['hops']
                                )

                            #Calcular una huella digital del contenido del MP3
                            #La clave no depende de la ruta temporal del archivo
                            clave = nombre + ':' + hashlib.sha256(
                                ruta.read_bytes()
                            ).hexdigest()

                            #Consultar la cache y ejecutar la clasificacion
                            #HIT: recuperar las caracteristicas desde RAM
                            #MISS: extraer las caracteristicas del audio
                            datos, genero, similares, estado, tiempo = consultar(
                                str(ruta),
                                modelo,
                                escalador,
                                entrenamiento,
                                cache,
                                clave
                            )

                        #Registrar el estado de la cache y tiempo de clasificacion
                        fila.update(
                            cache_local=estado,
                            clasificacion_ms=tiempo * 1000
                        )

                        #Obtener las cinco recomendaciones musicales
                        recomendaciones = []

                        for _, r in similares.iterrows():

                            recomendaciones.append({
                                'cancion': Path(r['ruta']).name,
                                'genero': str(r['genero']),
                                'distancia': float(r['distancia'])
                            })

                        #Generar un nombre unico para el archivo de salida
                        #time_ns evita conflictos entre resultados repetidos
                        reporte = salida / f'musical_clasificacion_{Path(nombre).stem}_{time_ns()}.json'

                        #Guardar el resultado de la clasificacion en JSON
                        reporte.write_text(json.dumps({
                            'cancion': nombre,
                            'genero': str(genero),
                            'caracteristicas': datos,
                            'recomendaciones': recomendaciones,
                            'cache_local': estado
                        }, indent=2))

                        fila['json'] = reporte.name

                        #En Chord se envia el resultado mediante HTTP POST
                        if args.entorno == 'chord':

                            t = perf_counter()

                            subir_archivo(reporte)

                            #Convertir el tiempo de POST a milisegundos
                            fila['post_ms'] = (perf_counter() - t) * 1000

                        #Indicar que la solicitud termino correctamente
                        fila['estado'] = 'OK'

                    except (
                        requests.exceptions.RequestException,
                        ValueError,
                        OSError
                    ) as e:

                        #Registrar errores de comunicacion o procesamiento
                        fila['error'] = str(e)

                    #Tiempo completo de respuesta de la solicitud
                    fila['respuesta_ms'] = (perf_counter() - inicio) * 1000

                    #Guardar inmediatamente el resultado en el CSV
                    w.writerow(fila)
                    f.flush()

                    filas.append(fila)

                    #Mostrar el avance de la bateria en la terminal
                    print(
                        base.name,
                        f'{i}/100',
                        fila['estado'],
                        fila['cache_local'],
                        round(fila['respuesta_ms'], 2),
                        fila['error'] or '',
                        flush=True
                    )

                    #Detener el experimento si una solicitud falla
                    #Se conserva el CSV parcial para identificar el problema
                    if fila['estado'] != 'OK':

                        raise SystemExit(
                            'Solicitud fallida; CSV parcial conservado. '
                            'Corrige y vuelve a ejecutar.'
                        )

            #Obtener las estadisticas de la cache local
            #Incluye aciertos, fallos, reemplazos, lectura y escritura
            if cache:

                stats = cache.estadisticas()

            else:

                stats = dict.fromkeys([
                    'hits',
                    'misses',
                    'reemplazos',
                    'hit_rate',
                    'lectura_ms',
                    'escritura_ms'
                ])

            #Contabilizar los aciertos y fallos reportados por Chord
            #Son independientes de los aciertos de la cache local
            ch = [str(f['cache_chord']).lower() for f in filas]

            h = ch.count('true')
            m = ch.count('false')

            #Construir el resumen de la configuracion experimental
            resultado = dict(
                entorno=args.entorno,
                repeticion=rep,
                semilla=42 + rep,
                politica=politica,
                capacidad=capacidad,
                solicitudes=100,
                distintas=len(set(traza)),
                exitosas=100,
                fallidas=0,
                **stats
            )

            #Agregar las estadisticas de Chord y el tiempo total
            resultado.update(
                chord_hits=h if args.entorno == 'chord' else None,
                chord_misses=m if args.entorno == 'chord' else None,
                chord_hit_rate=100*h/(h+m) if h+m else None,
                total_s=perf_counter() - inicio_config
            )

            #Calcular los tiempos promedio de cada etapa
            for campo in [
                'get_ms',
                'post_ms',
                'clasificacion_ms',
                'respuesta_ms'
            ]:

                resultado[campo] = promedio(filas, campo)

            #Calcular el tiempo promedio de respuesta para solicitudes HIT
            resultado['hit_ms'] = promedio(
                [f for f in filas if f['cache_local'] == 'HIT'],
                'respuesta_ms'
            )

            #Calcular el tiempo promedio de respuesta para solicitudes MISS
            resultado['miss_ms'] = promedio(
                [f for f in filas if f['cache_local'] == 'MISS'],
                'respuesta_ms'
            )

            #Guardar el resumen final de la configuracion
            resumen.write_text(json.dumps(resultado, indent=2))

            print('RESUMEN:', resultado, flush=True)


if __name__ == '__main__':
    main()
