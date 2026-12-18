# Clasificador musical con Chord

Aplicación que clasifica canciones en ocho géneros mediante KNN (k = 21), utilizando 16 características acústicas y ofreciendo cinco recomendaciones. Esta versión recupera los MP3 mediante GET y almacena los resultados JSON mediante POST en Chord. La caché de características permanece en RAM y utiliza FIFO o LRU.

## Instalación

Se utilizó Ubuntu 22.04 y Python 3.10.

```bash
git clone https://github.com/karellyrl/clasificador_musical_chord.git
cd clasificador_musical_chord
python3 -m venv venv
source venv/bin/activate
pip install -r requirements.txt
```

## Datos

Se procesaron 7994 canciones de FMA small (https://github.com/mdeff/fma). Los MP3 no se incluyen. El modelo, escalador y CSV de entrenamiento son necesarios para la ejecución.

## Integración con Chord

Se requiere un servicio Chord disponible. Configurar la dirección HTTP en `chord_cliente.py`. Colocar las 100 canciones seleccionadas en `canciones100/` y ejecutar:

```bash
python3 subir_canciones.py
python3 main.py
```

Seleccionar LRU, capacidad 40 y opción 1. Introducir `001661.mp3`, previamente almacenada en Chord. Repetir la consulta para observar un MISS y un HIT. La opción 2 muestra las estadísticas y la opción 3 termina el programa.

La aplicación recupera el MP3, identifica la canción mediante su nombre y SHA-256, consulta la caché RAM, extrae características si es necesario, clasifica y recomienda canciones. Finalmente genera un JSON y lo almacena mediante POST.

## Experimentos

Se utilizaron 100 canciones y 100 solicitudes por configuración, con distribución Zipf y reemplazo. Se evaluó sin caché, FIFO y LRU con capacidades 10 y 40, utilizando cuatro trazas comunes por entorno.

```bash
python3 bateria_chord.py --entorno local --repeticiones 4 --salida resultados_chord/local_nuevo
python3 bateria_chord.py --entorno chord --repeticiones 4 --salida resultados_chord/chord_nuevo
```

Para reproducir las mediciones se requiere el mismo catálogo y un servicio Chord disponible. Las carpetas nuevas evitan sobrescribir resultados anteriores.

## Resultados

Se analizaron 40 corridas y 4000 solicitudes. Chord incrementó el tiempo de respuesta, pero la caché RAM permitió reducirlo. FIFO con capacidad 40 obtuvo el menor promedio en ambos entornos bajo las condiciones evaluadas.

## Archivos principales

| Archivo | Descripción |
|---|---|
| main.py | Menú y clasificación |
| cache.py | Políticas FIFO y LRU |
| chord_cliente.py | Comunicación HTTP con Chord |
| subir_canciones.py | Subida inicial de MP3 |
| bateria_chord.py | Experimentos definitivos |
| procesamiento_audio.py | Extracción de características |
| clasificador.py | Entrenamiento KNN |
| preparar_datos.py | Preparación de datos |
| modelo_knn.pkl | Modelo entrenado |
| escalador.pkl | Escalador |
| Dockerfile | Configuración del producto anterior |

Los resultados se encuentran en `resultados/` y `resultados_chord/`. Las consultas de IA se documentan en `prompts/`.

## Autora

Karelly Rivera López
