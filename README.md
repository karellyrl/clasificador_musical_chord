# Clasificador musical con Chord

**Producto 3 — Introducción a la Ingeniería y Tecnologías Computacionales**

## Descripción

La aplicación clasifica canciones en ocho géneros musicales y recomienda cinco canciones similares a partir de sus características acústicas. En esta versión se incorporó Chord para recuperar los archivos de audio y almacenar los resultados de manera distribuida. Se conservó la caché en memoria RAM para evitar procesar nuevamente las características de una canción que ya se encuentra en memoria.

## Objetivo

Integrar el clasificador musical con Chord y evaluar el efecto de la comunicación y de las políticas FIFO y LRU sobre el tiempo de respuesta de la aplicación.

## Conjunto de datos y modelo

Se utilizó [FMA small](https://github.com/mdeff/fma), que contiene 8000 canciones de ocho géneros: Electronic, Experimental, Folk, Hip-Hop, Instrumental, International, Pop y Rock. Se procesaron correctamente 7994 canciones.

Para representar cada canción se utilizaron 16 características: BPM, energía, centroide espectral y 13 coeficientes MFCC. Se dividieron los datos en entrenamiento (80 %) y prueba (20 %), se estandarizaron las características y se evaluaron distintos valores de k mediante validación cruzada. El modelo KNN seleccionado utiliza k = 21 y obtuvo una exactitud de 42.59 % en el conjunto de prueba.

El modelo entrenado y el escalador permiten ejecutar la aplicación sin repetir el entrenamiento. El CSV de entrenamiento se utiliza para obtener las cinco recomendaciones.

## Arquitectura y funcionamiento

```text
Usuario: nombre de la canción
            |
            v
      GET a Chord
            |
            v
     MP3 temporal
            |
            v
     Caché RAM FIFO/LRU
       /          \
     HIT          MISS
 Reutilizar     Extraer y guardar
 características características
       \          /
            v
    Escalado y KNN
            |
            v
  Género y recomendaciones
            |
            v
       Archivo JSON
            |
            v
      POST a Chord
```

Chord se utiliza para almacenar y recuperar archivos. La extracción de características, la clasificación y la administración de la caché se realizan localmente. Cada consulta recupera el MP3 mediante GET, incluso cuando sus características ya están en RAM. Los resultados se guardan localmente en formato JSON y se envían a Chord mediante POST.

## Caché de características

La caché utiliza OrderedDict de Python. Cada entrada almacena las características acústicas de una canción. La clave se forma con el nombre del archivo y su hash SHA-256, de modo que la identificación no depende de la ruta temporal del MP3.

- FIFO: elimina la entrada que se insertó primero cuando se llena la caché.
- LRU: elimina la entrada que lleva más tiempo sin utilizarse.
- HIT: las características están disponibles y se reutilizan.
- MISS: se extraen las características y se guardan en la caché.

La capacidad se expresa en número de entradas, no en megabytes. La caché de archivos de Chord es independiente de la caché de características de la aplicación.

## Requisitos e instalación

Se utilizó Ubuntu 22.04 y Python 3.10. Para el modo distribuido se necesita un servicio Chord disponible con las operaciones HTTP GET y POST. Las dependencias de Python se encuentran en requirements.txt.

```bash
git clone https://github.com/karellyrl/clasificador_musical_chord.git
cd clasificador_musical_chord
python3 -m venv venv
source venv/bin/activate
pip install -r requirements.txt
```

Verificar que estén disponibles modelo_knn.pkl, escalador.pkl y dataset/entrenamiento.csv. Los archivos MP3 no se incluyen en el repositorio debido a su tamaño.

## Configuración de Chord

La dirección HTTP puede configurarse mediante la variable de entorno URL_CHORD. Por ejemplo, durante las pruebas se utilizó:

```bash
export URL_CHORD=http://148.247.204.119:8000
```

Sustituir la dirección por la del nodo disponible. La aplicación no crea el anillo Chord; requiere que el servicio esté funcionando previamente.

| Método | Ruta | Función |
|---|---|---|
| POST | /upload | Subir un archivo MP3 o JSON |
| GET | /upload/nombre | Recuperar un archivo almacenado |

## Carga inicial de canciones

Crear la carpeta canciones100 y colocar las 100 canciones seleccionadas en ella.

```bash
mkdir -p canciones100
ls canciones100/*.mp3 | wc -l
python3 subir_canciones.py
```

El programa registra los tiempos de subida y genera archivos con los resultados. Para comprobar la recuperación de una canción previamente almacenada se puede ejecutar:

```bash
curl -f -D - "$URL_CHORD/upload/001661.mp3" -o recuperada.mp3
```

El nombre debe corresponder a una canción disponible en Chord. Una recuperación correcta devuelve HTTP 200.

## Ejecución del clasificador

```bash
python3 main.py
```

Seleccionar una política de reemplazo y una capacidad, por ejemplo LRU con 40 entradas. El menú permite clasificar una canción, consultar las estadísticas de la caché y salir.

Para realizar una prueba, seleccionar la opción 1 e introducir 001661.mp3, si se encuentra almacenada en Chord. Repetir la consulta sin cerrar el programa permite observar un MISS inicial y un HIT posterior. La opción 2 muestra las estadísticas de la caché y la opción 3 termina la ejecución.

El resultado incluye el género predicho, las características acústicas, las recomendaciones y datos de la consulta. Los archivos JSON generados se encuentran en resultados_chord/ y se envían a Chord.

## Diseño experimental

Se compararon dos entornos: almacenamiento local y almacenamiento mediante Chord. Se utilizaron 100 canciones y 100 solicitudes por corrida, generadas mediante una distribución de Zipf con reemplazo. Esto permite que algunas canciones se soliciten con mayor frecuencia y que una misma canción aparezca varias veces.

Se evaluaron cinco configuraciones en cada entorno: sin caché, FIFO 10, LRU 10, FIFO 40 y LRU 40. Se analizaron cuatro repeticiones por configuración, con las mismas secuencias de solicitudes en ambos entornos y la caché RAM inicialmente vacía. En total se analizaron 40 corridas y 4000 solicitudes.

### Ejecución de los experimentos

Modo local:

```bash
python3 bateria_chord.py --entorno local --repeticiones 4 --salida resultados_chord/local_nuevo
```

Modo Chord:

```bash
python3 bateria_chord.py --entorno chord --repeticiones 4 --salida resultados_chord/chord_nuevo
```

Para reproducir las mediciones se requiere el mismo catálogo de canciones y, en el modo distribuido, un servicio Chord disponible. Se utilizan carpetas nuevas para conservar los resultados anteriores.

### Métricas

- Tiempo promedio de respuesta y tiempo total de cada corrida.
- Aciertos, fallos, porcentaje de aciertos y reemplazos de la caché RAM.
- Tiempo de respuesta cuando ocurre un HIT o un MISS.
- Tiempo de lectura y escritura de la caché.
- Tiempo de recuperación mediante GET, clasificación y almacenamiento mediante POST.

## Resultados principales

| Configuración | Tiempo local (ms) | Tiempo Chord (ms) | Aciertos (%) | Reemplazos promedio |
|---|---:|---:|---:|---:|
| Sin caché | 302.12 | 610.78 | — | — |
| FIFO 10 | 178.32 | 455.82 | 36.00 | 54.00 |
| LRU 10 | 163.81 | 446.74 | 39.50 | 50.50 |
| FIFO 40 | 154.85 | 401.09 | 59.25 | 2.25 |
| LRU 40 | 158.25 | 406.82 | 59.00 | 2.50 |

Chord incrementó el tiempo de respuesta debido al trabajo adicional de comunicación y almacenamiento. Sin embargo, la caché RAM permitió reducir el tiempo de procesamiento en ambos entornos. FIFO con capacidad 40 obtuvo el menor tiempo promedio observado, con una reducción de 34.33 % respecto a Chord sin caché.

Al aumentar la capacidad se obtuvieron más aciertos y menos reemplazos. LRU presentó más aciertos con capacidad 10, mientras que con capacidad 40 ambas políticas tuvieron resultados similares. Estas observaciones corresponden a las condiciones evaluadas y no establecen que una política sea siempre mejor que la otra.

## Archivos principales

| Archivo o carpeta | Descripción |
|---|---|
| main.py | Menú, clasificación y recomendaciones |
| cache.py | Implementación de FIFO y LRU |
| chord_cliente.py | Comunicación HTTP con Chord |
| subir_canciones.py | Carga inicial de canciones |
| bateria_chord.py | Batería experimental |
| procesamiento_audio.py | Extracción de características acústicas |
| clasificador.py | Entrenamiento del modelo KNN |
| preparar_datos.py | Preparación del conjunto de datos |
| modelo_knn.pkl | Modelo entrenado |
| escalador.pkl | Escalador de características |
| dataset/ | Archivos CSV del conjunto de datos |
| resultados/ | Resultados del producto anterior |
| resultados_chord/ | Resultados de la integración y experimentos |
| prompts/ | Documentación del uso de IA |
| requirements.txt | Dependencias de Python |
| Dockerfile | Configuración de Docker del producto anterior |

## Referencias

- [FMA: A Dataset for Music Analysis](https://github.com/mdeff/fma)
- [Documentación de librosa](https://librosa.org/doc/latest/)
- [Scikit-learn: Nearest Neighbors](https://scikit-learn.org/stable/modules/neighbors.html)
- [Python: collections](https://docs.python.org/3/library/collections.html)
- [Python: hashlib](https://docs.python.org/3/library/hashlib.html)
- [Chord: A Scalable Peer-to-peer Lookup Service for Internet Applications](https://www.cs.cornell.edu/courses/cs414/2002sp/papers/chord.pdf)

## Autora

Karelly Rivera López — Cinvestav, Unidad Tamaulipas.
