"""Prueba rápida de forge3d en esta computadora: muestra qué adaptador gráfico usa (GPU o CPU) y cuánto tarda un póster de San José de Ocoa.
Uso:  pip install forge3d        (una vez)
      python probar_forge3d.py            # render pequeño (800 px)
      python probar_forge3d.py 1600       # render más grande
Compara el tiempo con 'render forge3d listo en N s'.  Si dice 'por software', no está usando la GPU."""
import sys, time, os, tempfile
os.environ.setdefault("XDG_RUNTIME_DIR", tempfile.gettempdir())
import forge3d as f3d
print("forge3d", getattr(f3d, "__version__", "?"))
try:
    for a in f3d.enumerate_adapters(): print("adaptador:", a.get("name"), "|", a.get("device_type"), "|", a.get("backend"), "| software" if a.get("software_fallback") else "")
except Exception as e: print("no se pudo listar adaptadores:", e)
ancho = int(sys.argv[1]) if len(sys.argv) > 1 else 800
from mapa_poster import generar_poster
t = time.time()
generar_poster("San José de Ocoa", "poster_ocoa_forge3d.jpg", trabajo="trabajo_prueba", limites=dict(archivo="provincias.gpkg", campo="TOPONIMIA"),
               forge3d=True, ancho_render=ancho, mostrar=False)
print(f"TOTAL {time.time() - t:.0f} s (incluye descarga de datos la primera vez)")
