"""Pueblos, parajes y cimas (con su altitud) sobre el mapa de una provincia, y niveles de calidad/resolución de salida.
Común a mapa_hipso.py y mapa_rios.py.

lugares: cuántos rótulos de poblado poner: "ninguna" | "pocas" | "normal" | "muchas" | "todas"; n_pueblos y n_parajes lo afinan
         uno a uno. Los pueblos llevan punto y nombre en mayúsculas; los parajes (caseríos, parajes rurales), punto chico y
         nombre en minúsculas. Las cimas (número de picos y su nombre) las pone cada estilo con su propio parámetro (p. ej.
         picos= en mapa_hipso, cimas= en mapa_rios); aquí solo se busca el nombre más cercano en GeoNames si no se da uno.

calidad: nivel de resolución/nitidez de salida: "borrador" (rápido, para previsualizar) | "media" | "alta" (defecto) | "maxima".
         Fija a la vez el lado del lienzo (píxeles) y, si hay render en Blender, su ancho y sus muestras.
"""
import os, io, csv, math, zipfile
import numpy as np

EPSG = 32619                                      # UTM 19N (toda la República Dominicana)
NIVELES = {"ninguna": (0, 0), "pocas": (5, 0), "normal": (9, 4), "muchas": (16, 10), "todas": (28, 24)}       # -> (n_pueblos, n_parajes)
NIVELES_CALIDAD = {"borrador": dict(lado_largo=2600, ancho_render=1800, muestras=10),
                    "media":    dict(lado_largo=4000, ancho_render=2600, muestras=16),
                    "alta":     dict(lado_largo=6000, ancho_render=3600, muestras=24),
                    "maxima":   dict(lado_largo=8200, ancho_render=4800, muestras=40)}


def niveles(lugares, n_pueblos, n_parajes):
    if lugares not in NIVELES: raise SystemExit(f"lugares debe ser una de {list(NIVELES)}")
    np_, npa_ = NIVELES[lugares]
    return (np_ if n_pueblos is None else int(n_pueblos), npa_ if n_parajes is None else int(n_parajes))


def resolver_calidad(calidad, valores_actuales):
    """valores_actuales: dict con los valores (posiblemente ya puestos por el que llama) de lado_largo/ancho_render/muestras.
    Solo cambia los que sigan en su valor por defecto ("alta"), para no pisar algo que el usuario puso a mano."""
    if not calidad: return valores_actuales
    if calidad not in NIVELES_CALIDAD: raise SystemExit(f"calidad debe ser una de {list(NIVELES_CALIDAD)}")
    pr = NIVELES_CALIDAD[calidad]; defecto = NIVELES_CALIDAD["alta"]
    return {k: (pr[k] if valores_actuales.get(k) == defecto.get(k) else valores_actuales[k]) for k in valores_actuales}


def geonames(trabajo):
    """Filas de GeoNames DO.txt (se descarga una vez por carpeta de trabajo)."""
    f = os.path.join(trabajo, "DO.txt")
    if not os.path.exists(f):
        try:
            import httpx
            z = zipfile.ZipFile(io.BytesIO(httpx.get("https://download.geonames.org/export/dump/DO.zip", timeout=120, follow_redirects=True).content))
            os.makedirs(trabajo, exist_ok=True); open(f, "wb").write(z.read("DO.txt"))
        except Exception as e:
            print("  sin GeoNames (pueblos/cimas omitidos):", repr(e)[:90]); return []
    return [r for r in csv.reader(open(f, encoding="utf-8"), delimiter="\t", quoting=csv.QUOTE_NONE) if len(r) > 14]


def _candidatos(gn, P):
    from pyproj import Transformer
    T4 = Transformer.from_crs(4326, EPSG, always_xy=True); X0, Y1, cs, h2, w2, alfa = P["X0"], P["Y1"], P["cs"], P["h2"], P["w2"], P["alfa"]
    cand = []
    for r in gn:
        if r[6] != "P": continue
        x, y = T4.transform(float(r[5]), float(r[4])); j, i = (x - X0) / cs, (Y1 - y) / cs
        if 0 <= i < h2 and 0 <= j < w2 and alfa[int(i), int(j)] > 200: cand.append((r[1], int(r[14] or 0), r[7], x, y))
    cand.sort(key=lambda q: (not q[2].startswith("PPLA"), -q[1]))
    return cand


def nombre_cima(gn, x, y):
    """Topónimo de montaña (GeoNames MT/PK/HLL/MTS) más cercano a (x, y) UTM, o None."""
    from pyproj import Transformer
    T4 = Transformer.from_crs(4326, EPSG, always_xy=True); best, nom = 3000, None
    for r in gn:
        if r[7] in ("MT", "PK", "HLL", "MTS") and r[1].startswith(("Loma", "Pico", "Alto", "Cerro", "Cordillera")):
            xx, yy = T4.transform(float(r[5]), float(r[4])); dd = math.hypot(xx - x, yy - y)
            if dd < best: best, nom = dd, r[1]
    return nom


def choca_fn(ocup):
    """Closure choca(rect, margen=0) -> True si rect (x0,y0,x1,y1) se superpone con algo ya en ocup."""
    def choca(rect, margen=0):
        a, b, c, d = rect; a, b, c, d = a - margen, b - margen, c + margen, d + margen
        return any(a < o[2] and c > o[0] and b < o[3] and d > o[1] for o in ocup)
    return choca


def dibujar_lugares(img, dr, P, px, u, choca, ocup, trabajo, fuente_fn, picos_fn=None,
                     n_pueblos=0, n_cimas=0, n_parajes=0, nombres_picos=None, gn=None):
    """Dibuja pueblos (punto + nombre en mayúsculas), parajes (punto chico + nombre) y cimas (triángulo + nombre + altitud),
    evitando los rótulos y zonas ya ocupados (ocup, que se actualiza en el sitio con cada rótulo puesto).

    img: imagen PIL ya con el relieve pintado (para tomar el color de fondo bajo cada rótulo y elegir texto claro u oscuro).
    px(x, y): de coordenadas UTM a píxeles del lienzo. u: escala del lienzo (tamaños de letra/punto se multiplican por u).
    fuente_fn(peso, tam): el _fuente(...) del propio estilo (Fira Sans / Liberation Serif del proyecto).
    picos_fn(n): devuelve hasta n cimas como (fila, columna en la rejilla de P, altitud); solo hace falta si n_cimas > 0.
    gn: filas de GeoNames ya leídas (geonames(trabajo)); si no se pasan, se leen aquí."""
    if n_pueblos <= 0 and n_cimas <= 0 and n_parajes <= 0: return
    if gn is None: gn = geonames(trabajo) if (n_pueblos or n_parajes) else []

    def lum(x, y, r=None):
        r = r or max(2, int(0.016 * img.width))
        c = img.crop((int(x - r), int(y - r), int(x + r), int(y + r))).convert("L")
        a = np.asarray(c, np.float32)
        return float(a.mean()) if a.size else 160.0

    def tinta(x, y):
        osc = lum(x, y) < 112
        return ((252, 250, 240) if osc else (22, 22, 18)), ((14, 14, 10, 155) if osc else (252, 248, 232, 165))

    sel = []
    if gn and n_pueblos:
        cand = _candidatos(gn, P); sep = (4500 if n_pueblos <= 9 else 3200 if n_pueblos <= 16 else 2400) * u
        for q in cand:
            if len(sel) >= n_pueblos: break
            cx, cy = px(q[3], q[4])
            if all(math.hypot(cx - px(s[3], s[4])[0], cy - px(s[3], s[4])[1]) > sep for s in sel): sel.append(q)
        for nom, pop, fc, x, y in sel:
            cx, cy = px(x, y); cap = fc.startswith("PPLA"); fo = fuente_fn("Medium" if cap else "Regular", (20 if cap else 14.5) * u); rd = (5.0 if cap else 3.4) * u
            wt = sum(dr.textlength(ch, font=fo) for ch in nom.upper()); rect = (cx - rd, cy - fo.size * 0.7, cx + rd + 6 * u + wt, cy + fo.size * 0.7)
            if choca(rect, 4 * u): continue
            ocup.append(rect); tc, halo = tinta(cx, cy)
            dr.ellipse([cx - rd, cy - rd, cx + rd, cy + rd], fill=(250, 248, 238), outline=(40, 40, 30), width=max(1, int(1.3 * u)))
            dr.text((cx + rd + 6 * u, cy - fo.size * 0.62), nom.upper(), font=fo, fill=tc, stroke_width=max(1, int(2 * u)), stroke_fill=halo)
    if gn and n_parajes:
        cand = _candidatos(gn, P); usados = {q[0] for q in sel}; ya = [(s[3], s[4]) for s in sel]; par = []
        for q in cand:
            if q[0] in usados or len(par) >= n_parajes: continue
            if all(math.hypot(q[3] - ox, q[4] - oy) > 1800 for ox, oy in ya + [(p[3], p[4]) for p in par]): par.append(q)
        for nom, pop, fc, x, y in par:
            cx, cy = px(x, y); fo = fuente_fn("Regular", 10.5 * u); rd = 2.2 * u
            wt = sum(dr.textlength(ch, font=fo) for ch in nom); rect = (cx - rd, cy - fo.size * 0.7, cx + rd + 5 * u + wt, cy + fo.size * 0.7)
            if choca(rect, 3 * u): continue
            ocup.append(rect); tc, halo = tinta(cx, cy)
            dr.ellipse([cx - rd, cy - rd, cx + rd, cy + rd], fill=(250, 248, 238), outline=(40, 40, 30), width=max(1, int(1.0 * u)))
            dr.text((cx + rd + 5 * u, cy - fo.size * 0.62), nom, font=fo, fill=tc, stroke_width=max(1, int(1.6 * u)), stroke_fill=halo)
    if n_cimas and picos_fn:
        for i, (r_, c_, zp) in enumerate(picos_fn(n_cimas)):
            x = P["X0"] + (c_ + .5) * P["cs"]; y = P["Y1"] - (r_ + .5) * P["cs"]; cx, cy = px(x, y); tr = 9 * u
            nom = (nombres_picos[i] if nombres_picos and i < len(nombres_picos) else None) or (nombre_cima(gn, x, y) if gn else None) \
                or ("Punto más alto" if i == 0 else "Cima")
            dr.polygon([(cx, cy - tr), (cx + tr * 0.9, cy + tr * 0.72), (cx - tr * 0.9, cy + tr * 0.72)], fill=(250, 248, 238), outline=(28, 28, 22))
            tc, halo = tinta(cx, cy); fo1 = fuente_fn("Medium", 16.5 * u); fo2 = fuente_fn("Regular", 12.5 * u)
            dr.text((cx + tr * 1.5, cy - tr * 1.5), nom, font=fo1, fill=tc, stroke_width=max(1, int(2 * u)), stroke_fill=halo)
            dr.text((cx + tr * 1.5, cy + tr * 0.2), f"{zp:,.0f} m".replace(",", " "), font=fo2, fill=tc, stroke_width=max(1, int(2 * u)), stroke_fill=halo)
            ocup.append((cx - tr, cy - tr * 1.6, cx + tr * 1.5 + max(dr.textlength(nom, font=fo1), 60 * u), cy + tr * 1.0))
