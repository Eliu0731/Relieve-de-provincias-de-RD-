# mapa_cobertura (Colab)

[![Abrir alpino/hipsométrico/ríos en Colab](https://colab.research.google.com/assets/colab-badge.svg)](https://colab.research.google.com/github/Eliu0731/Relieve-de-provincias-de-RD-/blob/main/mapas_relieve_rios.ipynb) [![Abrir cobertura del suelo en Colab](https://colab.research.google.com/assets/colab-badge.svg)](https://colab.research.google.com/github/Eliu0731/Relieve-de-provincias-de-RD-/blob/main/mapa_cobertura_colab.ipynb)

Mapa de cobertura del suelo (Esri Land Cover, Sentinel-2 10 m) sobre relieve, fondo blanco, con los límites del IGN.

Colab: abre `mapa_cobertura_colab.ipynb` (botón de arriba), ejecuta las celdas en orden (clona el repositorio solo) y cambia `PROVINCIA` (`PASTEL=True` por defecto).
Terminal: `python mapa_cobertura.py "La Vega" --limites provincias.gpkg --campo-limites TOPONIMIA --quitar 4 9`

Parámetros de `generar(...)`: `anio` (2017–2024), `quitar_clases` (códigos a ocultar: 4 vegetación inundada, 9 nieve/hielo, 8 suelo desnudo, 10 nubes…),
`titulo`/`subtitulo`, `tinte_relieve`, `exageracion`, `dem`, `limites=dict(archivo=..., campo=...)`. Varias unidades: "Santo Domingo + Distrito Nacional".
Clases: 1 agua, 2 árboles (cobertura boscosa), 4 vegetación inundada, 5 cultivos, 7 construido, 8 suelo desnudo, 9 nieve/hielo, 10 nubes, 11 pastizal.
Datos de Esri Land Cover: licencia CC BY 4.0, citar a Esri / Impact Observatory.


## Gráfico de pastel (nuevo)
`generar(...)` ahora añade por defecto el gráfico «% de cobertura», la silueta de la provincia y el mosaico de colores al pie. La leyenda solo lista las clases presentes. Para el diseño anterior usa `pastel=False` (o `--sin-pastel` en terminal).

Los porcentajes del pastel se calculan solo sobre las clases visibles (si usas `quitar_clases`, se renormalizan) y salen de una muestra de la rejilla.


## Cambios (27-nov-2026)
- Se quitó la bandera.
- Subtítulo por defecto bajo el nombre de la provincia: **Uso y Cobertura**.
- Créditos: «Fuente: Esri Land Cover … y Copernicus GLO-30 | Límite: … | Blender+Claude».


## Estilo póster (28-nov-2026)
`mapa_poster.py` → `generar_poster("La Vega", limites=dict(archivo="provincias.gpkg", campo="TOPONIMIA"))`.
Fondo crema, título fino a la izquierda, relieve sombreado con colores apagados, leyenda «porcentaje del territorio», barra de escala y créditos (cobertura, relieve, límites, elaboración). Horizontal o vertical según la forma; el mapa se coloca evitando la leyenda y los créditos. Tipografía: Fira Sans (carpeta `fuentes/`, licencia OFL).

### Póster con Blender
`generar_poster("La Vega", blender=instalar_blender(), gpu=True, muestras=40, ancho_render=3600, limites=...)`. El relieve se renderiza en Blender/Cycles (cámara ortográfica cenital, sol azimut 315°, elevación 26°); el resto del diseño es igual y el crédito pasa a «Blender+Claude». Con CPU en una sesión de ~8 GB, `ancho_render` > 3600 puede quedarse sin memoria en el paso de reducción de ruido. Prueba en CPU (Ocoa, 3000 px, 16 muestras): ≈ 2,5 min.

Luz del render Blender: `sol=4.2` y `ambiente=0.75` (más bajos salía ~30 % más oscuro que los colores de la paleta). Si lo quieres más claro u oscuro, cambia esos dos números en `generar_poster(...)`.

### Póster con forge3d (experimental)
`generar_poster("La Vega", forge3d=True, ancho_render=2400, limites=...)` (requiere `pip install forge3d`). Path tracing por wgpu: usa la GPU si hay Vulkan/DX12/Metal; si no, cae a CPU por software (muy lento: ≈ 4 min para 1000 px en CPU de prueba). Parámetros: `exageracion_f3d=2`, `sol_f3d=8`, `ambiente_f3d=3.5`, `elevacion_f3d=40`, `gamma_f3d=2.2` (forge3d trata el color como lineal; con gamma 1 sale lavado y con luz baja, oscuro). `python probar_forge3d.py` mide el tiempo en tu equipo y dice qué adaptador usa.

Colocación del mapa (30-nov): el mapa usa todo el lienzo y solo evita el título, la leyenda y los créditos (sube hacia la esquina libre). `reutilizar_render=True` reutiliza un render de Blender ya hecho en `trabajo/` y solo recompone el diseño.


## Relieve hipsométrico: póster «Geo Edición» y render con sombra larga (2-dic-2026)
`mapa_hipso.py` (no descarga cobertura Esri; solo límite + DEM):
```python
from mapa_hipso import generar_poster_hipso, generar_render_hipso
lim = dict(archivo="provincias.gpkg", campo="TOPONIMIA")
generar_poster_hipso("Ocoa", limites=lim)                      # A: póster (relieve sombreado en Python, ~10 s)
generar_poster_hipso("Ocoa", limites=lim, blender=ruta)        # A con relieve renderizado en Blender
generar_render_hipso("Ocoa", limites=lim, blender=ruta)        # B: render limpio con sombra larga (necesita Blender)
```
Terminal: `python mapa_hipso.py Ocoa --estilo poster --ign`  |  `python mapa_hipso.py Ocoa --estilo render --ign --blender RUTA`.

**A (póster).** Fondo blanco, marco doble, título arriba a la derecha con filete y rombo, subtítulo en cobre (`subtitulo=`), leyenda de altitud con marcas redondas, brújula, escala con denominador (a 200 dpi), créditos (elevación, límites, elaboración). Las provincias vecinas se rotulan siguiendo la frontera; los tramos libres del límite se rotulan «MAR CARIBE», «OCÉANO ATLÁNTICO» o «HAITÍ» (regla por posición: es una aproximación; si alguna sale mal, `etiquetas=False`). Las etiquetas que no caben sin tapar la provincia se omiten. Otros parámetros: `tinte_relieve`, `gamma_color`, `orientacion`, `lado_largo`.

**B (render).** Blender/Cycles cenital con sol bajo: `elevacion` (28° por defecto; menos = sombra más larga), `sol_ang` (suavidad de la sombra), `separacion` (altura del relieve sobre el suelo, fracción del lado mayor), `sombra` (intensidad), `exageracion` (auto), `azimut`. El encuadre se calcula para que quepan el relieve y su sombra. Hace una segunda pasada rápida solo con el terreno para separar el relieve de su sombra y teñirla de azul. Pruebas en CPU (Ocoa): 1600 px/12 muestras ≈ 1,5 min.


### Estilo «alpino» (2-dic-2026, a partir de un video de relieve sombreado de Utah)
`generar_poster_hipso("Ocoa", limites=lim, estilo_relieve="alpino", perfil=True)`
- Tinte por altura con paleta fría (turquesa → verde → crema → blanco), sombreado multidireccional y **sombras azuladas con luz cálida**.
- **Textura Sentinel-2** (EOX Sentinel-2 cloudless 2016, CC BY 4.0, se descarga sola) mezclada solo en el terreno bajo y plano (`textura=False` la quita). La atribución sale en los créditos.
- **Agua y zonas urbanas** de la cobertura Esri 2024 (`agua=False` las quita; descarga la cobertura la primera vez, como el resto del paquete).
- **Cima(s)** con su altitud (`picos=n`, `nombres_picos=["Pico X"]` para poner nombre; el DEM no trae nombres).
- **Perfil de elevación** oeste→este por la cima más alta, con relleno degradado y exageración vertical indicada (`perfil=True`, `exag_perfil=3`). Ocupa una franja inferior, así que el mapa queda algo más pequeño.
- Sin Blender (relieve en Python). No incluido del video: nombres curvos sobre cordilleras (se hacían a mano en Illustrator) y variantes de paleta.

### Alpino con Blender y notebook de Colab (2-dic-2026)
`generar_poster_hipso("Ocoa", limites=lim, estilo_relieve="alpino", blender=ruta, gpu=True, ancho_render=3600, muestras=64)`: Cycles renderiza la luz y las sombras del relieve (superficie gris) y de ahí se saca el mapa de sombreado, calibrado al contraste del sombreado en Python; el color alpino, la textura Sentinel-2, el agua, lo urbano y las etiquetas se aplican en Python. Por defecto en este modo: `elevacion=48`, `ambiente=0.8`. Prueba en CPU (Ocoa, 2400 px, 12 muestras): ≈ 2,5 min.

**`mapas_relieve_rios.ipynb`** (botón de arriba): cuaderno aparte con selector de provincia (32), estilo (alpino / póster hipsométrico / render con sombra larga), motor (Blender GPU o Python), calidad (borrador / final), perfil, nombre de la cima y celda para varias provincias en un zip. Clona el repositorio solo al ejecutarse.
En lienzos horizontales el perfil sale más bajo (exageración < 3); `perfil=False` da un mapa más grande.

### Estilo «Elevación y ríos» (2-dic-2026, diseño de Milos Popovic para la Península Ibérica)
`from mapa_rios import generar_mapa_rios; generar_mapa_rios("Ocoa", limites=lim)` (o `blender=ruta` para que Cycles dé la luz). Relieve cobrizo con sombreado de textura, ríos en azul con grosor según el caudal, fondo crema con sombra suave, título arriba a la derecha y créditos centrados abajo («Diseño inspirado en Milos Popovic»).
Los ríos se derivan del DEM con acumulación de flujo (`pyflwdir`, a 30 m, salidas en el borde del DEM y en el mar): `umbral_km2` (0.3 por defecto; menor = más ríos), `k_pend`/`s_min` evitan ríos falsos en llanos, `grosor_rios`, `color_rio`, `fondo`. Con `rios="cauces.gpkg"` se usan cauces propios (líneas) en vez de los derivados. Está en el notebook como cuarto estilo. Ojo: con `outlets="min"` pyflwdir rellena las cuencas hasta la divisoria y aparecen rayas diagonales falsas; por eso se usa `"edge"`.

### Segundo diseño de ríos: «Ríos y relieve» (2-dic-2026, a partir de «Rivers and terrain: Iberia» de Milos Popovic)
`generar_mapa_rios("Ocoa", limites=lim, diseno="terreno")`. Fondo blanco, formato cuadrado, relieve verde→crema→ocre→marrón con sombreado marcado, ríos azul marino con borde oscuro (grosor según caudal), sombra larga y suave hacia el noroeste, título en serif abajo a la derecha («Ríos y relieve» + nombre en negrita) y créditos abajo a la izquierda. Mismos parámetros que el diseño `cobre` (`umbral_km2`, `grosor_rios`, `blender=`…). Está en el notebook como quinto estilo. Fuentes Liberation Serif incluidas en `fuentes/`.

### Ajustes de ríos tras probar Pedernales con Blender (3-dic-2026)
`_red_flujo` descarta ahora las cuencas cerradas rellenadas (`max_relleno=4` m; evitaban rayas paralelas falsas junto a depresiones como la hoya de Enriquillo), los tramos sueltos de menos de `min_celdas=10` celdas y usa `s_min=0.022`. `diseno="terreno"` + `blender=ruta` funciona (Pedernales, 2400 px, 16 muestras: ≈3,4 min en CPU). Limitación: en llanuras kársticas (suroeste de Pedernales) quedan algunos trazos cortos paralelos; subir `umbral_km2` o `k_pend` los reduce.

### Red de ríos propia (4-dic-2026)
`generar_mapa_rios("Ocoa", limites=lim, diseno="terreno", rios="Red densa_rios.gpkg")`. Lee solo los tramos de la provincia (filtro espacial; un gpkg nacional de 180 MB no es problema), acepta cualquier CRS, y dibuja el grosor según el orden de Strahler (`campo_orden="strahler"`; `orden_min=2` quita los arroyos de orden 1). `recorte_borde_m` (120 por defecto con ríos propios) quita el falso «río» que las redes extraídas de un DEM recortado dejan pegado al límite provincial.

Leyenda del orden de Strahler (4-dic-2026): con ríos propios que traen orden se dibuja automáticamente una leyenda (líneas con el grosor de cada orden) en una zona libre del lienzo: abajo a la izquierda en «terreno», arriba a la izquierda en «cobre». `leyenda=False` la quita.

### Altura del dosel en 3D (4-dic-2026, a partir de «Tree canopy height» de Milos Popovic)
`from mapa_dosel import generar_mapa_dosel; generar_mapa_dosel("Monseñor Nouel", limites=lim, blender=ruta)`. Usa ETH Global Canopy Height 10 m 2020 v1 (Lang et al., 2023; Sentinel-2 + GEDI), que lee por ventanas desde libdrive.ethz.ch (no baja el mosaico de 3°; la ventana de una provincia son unos segundos) y guarda en `trabajo_dosel/`. Cada celda (`celda=20` m) se levanta según la altura del árbol (exageración automática), con rampa blanco→amarillo→verde oscuro, cámara ortográfica oblicua (`inclinacion=42`), sol bajo (`elevacion=18`) y sombra larga sobre fondo crema; título arriba a la izquierda y barra de altura abajo a la izquierda. Necesita Blender (`render_dosel.py`). Probado: Monseñor Nouel (3600 px, 12 muestras, ≈8 min en CPU; borrador 2400 px/celda 30 m ≈3 min).

## Selector de DEM, pueblos/cimas por GeoNames y niveles de calidad (8-dic-2026)

**Modelos de elevación.** `mapa_cobertura.cargar_datos` (y por tanto todos los generadores que pasan por ahí: `mapa_hipso`, `mapa_rios`, `mapa_poster`, `mapa_cobertura`, `mapa_blender`) acepta ahora `dem=`:
- `None` / `"cop30"` (por defecto): Copernicus GLO-30, 30 m.
- `"gem15"`: GEM-15 de Google (CC BY 4.0), 15 m — lectura remota del COG por ventanas (`gem15.abrir`, sin bajar la celda completa de ~220 MB salvo que la lectura remota falle, p. ej. por un proxy que intercepta TLS).
- `"terrarium"`: AWS Terrain Tiles (SRTM), ~19 m/px a zoom 13, mosaico de teselas.
- Ruta(s) de GeoTIFF propios, separadas por `;` (como antes).

Cada fuente cachea su DEM por separado (`<provincia>_dem.npy`, `_dem_gem15.npy`, `_dem_terrarium.npy`, `_dem_propio_<hash>.npy`), y el crédito del póster muestra el nombre correcto de la fuente (`mc.nombre_dem(dem)`) en vez de decir siempre «Copernicus GLO-30».

**Pueblos, parajes y cimas con nombre (GeoNames).** Nuevo módulo `rotulos.py`, usado por `generar_poster_hipso` y `generar_mapa_rios`:
- `lugares="ninguna"|"pocas"|"normal"|"muchas"|"todas"` fija cuántos pueblos y parajes rotular (GeoNames DO.txt, se descarga una vez); `n_pueblos=`/`n_parajes=` lo afinan uno a uno. Los pueblos llevan punto y nombre en mayúsculas (los que empiezan con «PPLA» —cabecera provincial— en negrita); los parajes, punto chico y nombre en minúsculas. El texto usa un halo claro u oscuro según el color de fondo bajo cada rótulo, así que se lee igual sobre relieve claro o sombreado.
- Las cimas (`picos=n` en `mapa_hipso`, `cimas=n` en `mapa_rios`) ahora se nombran automáticamente con el topónimo de montaña más cercano en GeoNames («Loma», «Pico», «Alto», «Cerro», «Cordillera») cuando no se da `nombres_picos=[...]`; si no hay ninguno cerca, sigue diciendo «Punto más alto»/«Cima» como antes.
- Todos los rótulos (vecinas, mar/Haití, pueblos, parajes, cimas) comparten una sola lista de rectángulos ocupados para no superponerse entre sí ni con el título/leyenda/brújula/escala.

**Provincias vecinas y mar/Haití ahora también en `mapa_rios`.** `generar_mapa_rios(..., vecinas=True, rotulos_mar=True)` rotula igual que en `mapa_hipso` (necesita `limites=dict(archivo="provincias.gpkg", campo="TOPONIMIA")`); antes solo existía en el póster hipsométrico. En `generar_poster_hipso`, `etiquetas=True` sigue controlando ambas cosas a la vez por compatibilidad, pero `vecinas=`/`rotulos_mar=` las afinan por separado si solo quieres una.

**Niveles de calidad/resolución.** `calidad="borrador"|"media"|"alta"|"maxima"` en `generar_poster_hipso`, `generar_render_hipso` y `generar_mapa_rios` fija a la vez el lado del lienzo y, si hay render en Blender, su ancho y sus muestras (solo cambia los parámetros que se dejaron en su valor por defecto, así que `lado_largo=`/`ancho_render=`/`muestras=` puestos a mano siguen mandando). Por defecto sigue siendo "alta" (el tamaño de siempre: 6000 px / render a 3600 px / 24 muestras).

**Corrección:** en `mapa_rios.py`, la variable del umbral de acumulación de flujo se llamaba igual que la bandera de diseño (`T`), así que con ríos derivados del DEM (el caso por defecto, sin `rios=`) el diseño `"cobre"` terminaba usando por accidente la tipografía/disposición del diseño `"terreno"` (lienzo cuadrado, título serif abajo a la derecha) aunque sí mostraba los colores cobrizos correctos. Se separó en dos variables (`T` para el diseño, `umbral_acc` para el umbral); ahora `"cobre"` sale con su propio lienzo 4:5 y título arriba a la derecha.

```python
from mapa_hipso import generar_poster_hipso
lim = dict(archivo="provincias.gpkg", campo="TOPONIMIA")
generar_poster_hipso("Ocoa", limites=lim, dem="gem15", lugares="normal", picos=2, calidad="alta")

from mapa_rios import generar_mapa_rios
generar_mapa_rios("Ocoa", limites=lim, dem="terrarium", vecinas=True, rotulos_mar=True, lugares="pocas", cimas=1, calidad="media")
```


## Paleta «arcilla» para el render con sombra larga (9-dic-2026)
`generar_render_hipso(..., paleta="arcilla")`: un solo color granate mate sobre suelo gris neutro, con sombra gris suave y las laderas más iluminadas aclaradas a rosa pálido (textura de relieve de «arcilla», calibrada con los colores de una imagen de referencia: sombras ≈ (75,28,28), tonos medios ≈ (122,68,68), luces ≈ (209,182,181), suelo (206,206,206)). La paleta por defecto sigue siendo `"hipso"` (oliva→marrón sobre suelo blanco azulado) y no cambia.
```python
generar_render_hipso("Ocoa", limites=lim, blender=ruta, paleta="arcilla")
generar_render_hipso("Ocoa", limites=lim, blender=ruta, paleta="arcilla", color=(96, 60, 40), fondo=(222, 218, 210))   # otro color de arcilla / otro suelo
```
Terminal: `python mapa_hipso.py Ocoa --estilo render --paleta arcilla --blender RUTA`. En el notebook `mapas_relieve_rios.ipynb`: selector **Paleta** (se aplica a «Render con sombra larga»).
Cada paleta vive en `PALETAS_RENDER` (`mapa_hipso.py`): rampa o color único, suelo, luz ambiente, tinte de la sombra, material (rugosidad/especular), curva de tonos, elevación y potencia del sol y exageración vertical propia (`exag_x`). La arcilla usa por defecto sol a 42° (sombra más corta) y ×1,35 de exageración sobre la automática; lo que pases a mano (`elevacion=`, `sol=`, `ambiente=`, `sombra=`, `exageracion=`) manda sobre la paleta.

**Partes altas blancuzcas (arcilla).** Con la paleta `arcilla` el relieve alto tiende a un color blancuzco, como en la referencia: el color base pasa a rosa pálido con la altitud (a partir de ≈30 % del rango de alturas de la provincia) y esas zonas llevan un poco de brillo propio, así que también se aclaran en la sombra. `blanco_cima=` (0-1) regula la intensidad: `blanco_cima=0` lo quita, `blanco_cima=1.5` lo acentúa. Se define en `PALETAS_RENDER["arcilla"]["cima"]` (color, rango de altura `t0`-`t1`, `emision`).
