"""Relieve con sombra larga + rótulos (estética «limpia»): render de Blender sobre suelo gris claro, y encima
cimas (cursiva con su altitud), pueblos (punto + nombre, en negrita los principales), título en serif, barra de escala,
denominador y fuentes. Reusa generar_render_hipso (paleta «limpia») y el GeoNames de rotulos.py.

    import mapa_sombra_rotulos as msr
    msr.generar_render_rotulado("Santiago Rodríguez", limites=dict(archivo="provincias.gpkg", campo="TOPONIMIA"), blender="bpy")
"""
import os, math
import numpy as np
from PIL import Image, ImageDraw, ImageFont, ImageFilter
from scipy import ndimage as ndi
import mapa_hipso as mh
import rotulos as rt

AQUI = os.path.dirname(os.path.abspath(__file__))
TINTA = (28, 26, 22)
ARCH = {"R": "LiberationSerif-Regular.ttf", "B": "LiberationSerif-Bold.ttf", "I": "LiberationSerif-Italic.ttf", "BI": "LiberationSerif-BoldItalic.ttf",
        "Sans": "FiraSans-Regular.ttf", "SansM": "FiraSans-Medium.ttf", "SansL": "FiraSans-Light.ttf"}


def _f(k, tam):
    for c in (os.path.join(AQUI, "fuentes", ARCH[k]), f"/usr/share/fonts/truetype/liberation/{ARCH[k]}", "DejaVuSerif.ttf"):
        try: return ImageFont.truetype(c, max(8, int(tam)))
        except Exception: pass
    return ImageFont.load_default()


def _ancho(dr, t, fo, tr=0.0):
    return sum(dr.textlength(ch, font=fo) + tr for ch in t) - tr if tr else dr.textlength(t, font=fo)


def _txt(dr, xy, t, fo, fill, tr=0.0, halo=None, hw=0):
    x, y = xy
    if not tr:
        dr.text((x, y), t, font=fo, fill=fill, stroke_width=hw, stroke_fill=halo if hw else None); return
    for ch in t:
        dr.text((x, y), ch, font=fo, fill=fill, stroke_width=hw, stroke_fill=halo if hw else None); x += dr.textlength(ch, font=fo) + tr


def _mapa_px(P, alfa_png):
    """UTM -> píxel del render. La cámara es ortográfica cenital: la silueta del relieve (alfa del render) coincide con la máscara de la provincia."""
    A = np.asarray(Image.open(alfa_png).convert("RGBA"))[..., 3] > 127
    ys, xs = np.where(A); bx0, bx1, by0, by1 = xs.min(), xs.max() + 1, ys.min(), ys.max() + 1
    ys2, xs2 = np.where(P["alfa"] > 127); j0, j1, i0, i1 = xs2.min(), xs2.max() + 1, ys2.min(), ys2.max() + 1
    sx, sy = (bx1 - bx0) / (j1 - j0), (by1 - by0) / (i1 - i0)
    px = lambda x, y: (bx0 + ((x - P["X0"]) / P["cs"] - j0) * sx, by0 + ((P["Y1"] - y) / P["cs"] - i0) * sy)
    return px, (sx + sy) / 2 / P["cs"]                         # px por metro


def _cimas(gn, P, px, n, sep_m, ancho_img, alto_img):
    from pyproj import Transformer
    T = Transformer.from_crs(4326, rt.EPSG, always_xy=True); cand = []; h, w = P["z0"].shape
    for r in gn:
        if r[6] != "T" or r[7] not in ("MT", "PK", "HLL") or not r[1].startswith(("Loma", "Pico", "Alto", "Cerro", "Monte", "El Alto", "La Loma", "Mogote")): continue
        x, y = T.transform(float(r[5]), float(r[4])); j, i = int(round((x - P["X0"]) / P["cs"])), int(round((P["Y1"] - y) / P["cs"]))
        if not (4 <= i < h - 4 and 4 <= j < w - 4) or P["alfa"][i, j] < 200: continue
        win = P["z0"][i - 3:i + 4, j - 3:j + 4]; cand.append((float(win.max()), NOMBRES_FIX.get(r[1], r[1]), x, y))
    cand.sort(reverse=True); sel = []
    for z, nom, x, y in cand:
        if len(sel) >= n: break
        if all(math.hypot(x - s[2], y - s[3]) > sep_m for s in sel) and not any(s[1] == nom for s in sel): sel.append((z, nom, x, y))
    return sel


def _url_base():
    import httpx, re
    try:
        r = httpx.get("https://tiles.openfreemap.org/planet", timeout=30, follow_redirects=True).json()
        return re.sub(r"\{z\}.*$", "", r["tiles"][0])
    except Exception as e:
        print("  sin OpenFreeMap (ríos y presas omitidos):", repr(e)[:80]); return None


def _osm_agua(P, px_ll, url_base, z=12):
    """Ríos con nombre (líneas), cuerpos de agua (polígonos) y nombres de agua de OpenFreeMap, en píxeles del render.
    px_ll(lon, lat) -> (x, y) píxeles. Devuelve (rios y arroyos: {nombre: [polilínea,...]}, lagos: [(polígono px, (lon, lat) del centro),...], nombres: [(texto, x, y)])."""
    import httpx, gzip, re, math
    import mapbox_vector_tile as mvt
    from pyproj import Transformer
    T = Transformer.from_crs(rt.EPSG, 4326, always_xy=True)
    xs = [P["X0"], P["X0"] + P["w2"] * P["cs"]]; ys = [P["Y1"] - P["h2"] * P["cs"], P["Y1"]]
    lo0, la0 = T.transform(xs[0], ys[0]); lo1, la1 = T.transform(xs[1], ys[1]); n = 2 ** z
    tx = lambda lon: int((lon + 180) / 360 * n); ty = lambda lat: int((1 - math.asinh(math.tan(math.radians(lat))) / math.pi) / 2 * n)
    def ll(tx_, ty_, q):
        X = tx_ * 512 + q[0] / 4096 * 512; Y = (ty_ + 1) * 512 - q[1] / 4096 * 512; N = 512 * n
        return X / N * 360 - 180, math.degrees(math.atan(math.sinh(math.pi * (1 - 2 * Y / N))))
    rios, arroyos, lagos, nombres = {}, {}, [], []; vistos = set()
    with httpx.Client(timeout=60, follow_redirects=True) as c:
        for a in range(tx(min(lo0, lo1)) - 1, tx(max(lo0, lo1)) + 2):
            for b in range(ty(max(la0, la1)) - 1, ty(min(la0, la1)) + 2):
                try: r = c.get(f"{url_base}{z}/{a}/{b}.pbf")
                except Exception: continue
                if r.status_code != 200: continue
                d = r.content
                try: d = gzip.decompress(d)
                except Exception: pass
                t = mvt.decode(d)
                for f in t.get("waterway", {}).get("features", []):
                    p = f["properties"]; nm = p.get("name:es") or p.get("name")
                    if p.get("class") not in ("river", "stream") or not nm or f["geometry"]["type"] not in ("LineString", "MultiLineString"): continue
                    nm = re.sub(r"\s*\(.*?\)\s*", " ", str(nm)).strip(); g = f["geometry"]; dst = rios if p.get("class") == "river" else arroyos
                    for ln in ([g["coordinates"]] if g["type"] == "LineString" else g["coordinates"]):
                        if len(ln) > 1: dst.setdefault(nm, []).append([px_ll(*ll(a, b, q)) for q in ln])
                for f in t.get("water", {}).get("features", []):
                    p = f["properties"]
                    if p.get("class") not in ("lake", "river") or f["geometry"]["type"] not in ("Polygon", "MultiPolygon"): continue
                    g = f["geometry"]; polis = [g["coordinates"]] if g["type"] == "Polygon" else g["coordinates"]
                    for pl in polis:
                        rll = [ll(a, b, q) for q in pl[0]]; ring = [px_ll(*q) for q in rll]
                        k = (round(sum(q[0] for q in ring) / len(ring)), round(sum(q[1] for q in ring) / len(ring)), len(ring))
                        if k not in vistos: vistos.add(k); lagos.append((ring, (sum(q[0] for q in rll) / len(rll), sum(q[1] for q in rll) / len(rll))))
                for f in t.get("water_name", {}).get("features", []):
                    p = f["properties"]; nm = p.get("name:es") or p.get("name")
                    if nm: nombres.append((str(nm), *px_ll(*ll(a, b, f["geometry"]["coordinates"]))))
    return rios, arroyos, lagos, nombres


def _libre(img, bg, w, h, margen):
    """Rincón con más espacio libre (sin relieve ni sombra) para el bloque de título: devuelve (x0, y0) o None."""
    a = np.asarray(img.convert("RGB"), np.int16); ocup = (np.abs(a - np.array(bg)[None, None, :]).sum(-1) > 14)
    ocup = ndi.binary_dilation(ocup, iterations=max(1, int(margen))); W, H = img.size; m = int(0.03 * W)
    res = []
    for nom, x0, y0 in (("bl", m, H - m - h), ("br", W - m - w, H - m - h), ("tl", m, m), ("tr", W - m - w, m)):
        x0 = int(x0); y0 = int(y0)
        if x0 < 0 or y0 < 0 or x0 + w > W or y0 + h > H: continue
        res.append((ocup[y0:y0 + h, x0:x0 + w].mean(), nom, x0, y0))
    res.sort(key=lambda r: (round(r[0], 3), ["bl", "br", "tl", "tr"].index(r[1])))
    return res[0] if res else None


NOMBRES_FIX = {"Loma Los Palos de Esco bas": "Loma Los Palos de Escobas"}          # erratas de GeoNames
PRESAS_RD = [("Presa de Monción", -71.1191, 19.4055)]          # (nombre, lon, lat): presas conocidas que GeoNames/OSM no nombran; se rotulan si caen en la provincia
AGUA = (150, 178, 210); AGUA_BORDE = (92, 126, 172); AGUA_TXT = (30, 62, 112)


def _norm(t):
    import unicodedata, re
    t = unicodedata.normalize("NFD", str(t)).encode("ascii", "ignore").decode().lower()
    return re.sub(r"[^a-z0-9 ]", "", t).replace("rio ", "").strip()


def _etiqueta_recta(w, seg, mask, ocup, paso=6, tol=0.10, off=0.0):
    """Mejor ventana casi recta de ancho w sobre la polilínea seg (lista de (x, y) densificada cada `paso` px) cuyo rectángulo girado cae dentro de la máscara y sin chocar. Devuelve (cx, cy, ángulo, rect) o None."""
    P = np.array(seg); n = int(w / paso)
    if len(P) < n + 2: return None
    mejor = None; h = 0
    for i in range(0, len(P) - n, 2):
        Q = P[i:i + n + 1]; a, b = Q[0], Q[-1]; ch = b - a; lc = math.hypot(*ch)
        if lc < 0.80 * w: continue
        dev = np.abs(ch[0] * (Q[:, 1] - a[1]) - ch[1] * (Q[:, 0] - a[0])) / lc
        if dev.max() > tol * w + 6: continue
        ang = math.degrees(math.atan2(ch[1], ch[0])); ang = ang - 180 if ang > 90 else ang + 180 if ang < -90 else ang
        c0 = Q[len(Q) // 2]; th = math.radians(ang); co, si = math.cos(th), math.sin(th)
        for lado in ((1, -1) if off else (0,)):                       # el rótulo va a un lado del cauce (no encima de la línea)
            c = (c0[0] - si * off * lado, c0[1] + co * off * lado)
            esq = [(c[0] + u_ * co - v_ * si, c[1] + u_ * si + v_ * co) for u_, v_ in ((-w / 2, -14), (w / 2, -14), (w / 2, 14), (-w / 2, 14))]
            if not all(0 <= int(x) < mask.shape[1] and 0 <= int(y) < mask.shape[0] and mask[int(y), int(x)] for x, y in esq): continue
            bb = (min(q[0] for q in esq), min(q[1] for q in esq), max(q[0] for q in esq), max(q[1] for q in esq))
            if any(bb[0] < o[2] and bb[2] > o[0] and bb[1] < o[3] and bb[3] > o[1] for o in ocup): continue
            sc = dev.max() / w
            if mejor is None or sc < mejor[0]: mejor = (sc, float(c[0]), float(c[1]), ang, bb)
    return mejor[1:] if mejor else None


def generar_render_rotulado(provincia, salida=None, trabajo="trabajo_rotulado", dem=None, limites=None, blender="bpy", paleta="limpia", ancho_render=3200, muestras=16,
                            n_pueblos=30, n_cimas=26, n_rios=10, n_arroyos=6, presas=True, tam=1.0, titulo=None, kicker="PROVINCIA DE", subtitulo="República Dominicana",
                            fuentes="GeoNames.org, OpenStreetMap, Copernicus GLO-30 DEM, IGN", reutilizar_render=True, mostrar=False, **kw):
    """Render con sombra larga (paleta `paleta`, por defecto «limpia») + rótulos jerárquicos. n_pueblos / n_cimas / n_rios: cuántos (0 = ninguno).
    presas: rotula y pinta embalses (OpenStreetMap + presas conocidas + GeoNames DAM). tam: multiplica el tamaño de todos los rótulos. kw va a generar_render_hipso."""
    from pyproj import Transformer
    P = mh._preparar(provincia, trabajo, dem, limites); slug = P["slug"]
    base = os.path.join(trabajo, f"{slug}_base_{paleta}.jpg")
    mh.generar_render_hipso(provincia, salida=base, trabajo=trabajo, dem=dem, limites=limites, blender=blender, paleta=paleta, ancho_render=ancho_render, muestras=muestras,
                            reutilizar_render=reutilizar_render, mostrar=False, **kw)
    salida = salida or f"rotulado_{slug}.jpg"
    carp = os.path.join(trabajo, f"{slug}_render_b" + ("" if paleta == "hipso" else f"_{paleta}"))
    img = Image.open(base).convert("RGB"); W, H = img.size; u = W / 3200.0; k = u * tam
    px, ppm = _mapa_px(P, os.path.join(carp, "alfa.png")); bg = mh.PALETAS_RENDER[paleta]["fondo"]
    mask = np.asarray(Image.open(os.path.join(carp, "alfa.png")).convert("RGBA"))[..., 3] > 127
    mask_in = ndi.binary_erosion(mask, iterations=max(2, int(10 * u)))
    gn = rt.geonames(trabajo); ocup = []; choca = rt.choca_fn(ocup)
    T = Transformer.from_crs(4326, rt.EPSG, always_xy=True); pll = lambda lo, la: px(*T.transform(lo, la))
    capa = Image.new("RGBA", (W, H), (0, 0, 0, 0)); dr = ImageDraw.Draw(capa); halo = (250, 248, 240, 205); hw = max(1, int(2.4 * k))

    # ---- agua: ríos y embalses (en una capa al doble de tamaño, para bordes suaves) ----
    rios, arroyos, lagos = {}, {}, []
    ub = _url_base() if (n_rios or n_arroyos or presas) else None
    if ub:
        try: rios, arroyos, lagos, _ = _osm_agua(P, pll, ub)
        except Exception as e: print("  OSM agua omitido:", repr(e)[:90])
    cuerpos = []
    if presas:
        from shapely.geometry import Polygon, Point
        for ring, (lo, la) in lagos:
            try: pg = Polygon(ring)
            except Exception: continue
            if not pg.is_valid or pg.area <= 0: continue
            cx_, cy_ = pg.centroid.x, pg.centroid.y
            if 0 <= cx_ < W and 0 <= cy_ < H and mask[int(cy_), int(cx_)] and pg.area / ppm ** 2 / 1e6 >= 0.1: cuerpos.append((pg, lo, la))
        cand_p = [(n_, lo, la) for n_, lo, la in PRESAS_RD] + [(r[1], float(r[5]), float(r[4])) for r in gn if r[7] == "DAM" and r[1].startswith(("Presa", "Contraembalse"))]
    A2 = Image.new("RGBA", (W * 2, H * 2), (0, 0, 0, 0)); d2 = ImageDraw.Draw(A2)
    for pg, lo, la in cuerpos:
        d2.polygon([(x * 2, y * 2) for x, y in pg.exterior.coords], fill=AGUA + (235,), outline=AGUA_BORDE + (255,), width=max(1, int(2.4 * u)))
    cruces = {}
    def _tramos(dic, minimo_km, n_max, ancho0, ancho1):
        lim = {}; nomb = {}; lista = []
        for nm, lns in dic.items():
            kk = _norm(nm)
            if kk not in nomb or (nm != nomb[kk] and (nm.startswith(("Río", "Arroyo")))): nomb[kk] = nm
            lim.setdefault(kk, []).extend(lns)
        for kk, lns in lim.items():
            segs = []
            for ln in lns:
                pts = []
                for (x0_, y0_), (x1_, y1_) in zip(ln[:-1], ln[1:]):
                    m = max(1, int(math.hypot(x1_ - x0_, y1_ - y0_) / 5))
                    pts += [(x0_ + (x1_ - x0_) * t / m, y0_ + (y1_ - y0_) * t / m) for t in range(m)]
                pts.append(ln[-1]); run = []
                for x, y in pts:
                    if 0 <= int(x) < W and 0 <= int(y) < H and mask_in[int(y), int(x)]: run.append((x, y))
                    else:
                        if len(run) > 3: segs.append(run)
                        run = []
                if len(run) > 3: segs.append(run)
            L = sum(len(r) * 5 for r in segs) / ppm / 1000
            if L >= minimo_km: lista.append((L, nomb[kk], segs))
        lista.sort(key=lambda t: -t[0]); lista = lista[:n_max]
        for L, nm, segs in lista:
            ancho = (ancho0 + min(L, 40) / 40 * (ancho1 - ancho0)) * u
            for sg in segs:
                d2.line([(x * 2, y * 2) for x, y in sg], fill=(236, 244, 252, 150), width=int((ancho + 3 * u) * 2), joint="curve")
                d2.line([(x * 2, y * 2) for x, y in sg], fill=(64, 112, 182, 235), width=int(ancho * 2), joint="curve")
        return {nm: segs for L, nm, segs in lista}
    if n_rios and rios: cruces.update(_tramos(rios, 4.0, n_rios, 2.4, 4.6))
    if n_arroyos and arroyos:
        for nm, sg in _tramos({k_: v for k_, v in arroyos.items() if _norm(k_) not in {_norm(r) for r in cruces}}, 6.0, n_arroyos, 1.6, 2.4).items(): cruces[nm] = sg
    A1 = A2.resize((W, H), Image.LANCZOS)
    lago_a = np.asarray(A1)[..., 3].copy()
    if cuerpos:                                                           # el agua no sale del límite provincial (las líneas de ríos ya van recortadas)
        dentro = ndi.binary_dilation(mask, iterations=2); a_ = np.asarray(A1).copy(); a_[..., 3] = np.where(dentro, a_[..., 3], 0); A1 = Image.fromarray(a_, "RGBA")
    capa.alpha_composite(A1)
    dr = ImageDraw.Draw(capa)

    # ---- título (se reserva primero el rincón libre) ----
    tit = (titulo or provincia).upper(); fT = _f("R", 118 * u)
    anchoT = _ancho(dr, tit, fT, 3 * u)
    if anchoT > 0.40 * W: fT = _f("R", 118 * u * 0.40 * W / anchoT); anchoT = _ancho(dr, tit, fT, 3 * u)
    den = (1 / ppm) / (0.0254 / 200.0); den = int(round(den, -3))
    km_t = 0.2 * W / ppm / 1000; km = min([4, 8, 12, 16, 20, 24, 28, 32, 40, 48], key=lambda k_: abs(k_ - km_t)); barra = km * 1000 * ppm
    bw = int(max(anchoT, barra + 120 * u)); bh = int(290 * u)
    pos = _libre(img, bg, bw + int(20 * u), bh, 18 * u)
    if pos:
        _, esq, x0, y0 = pos; y = y0
        _txt(dr, (x0 + 4 * u, y), kicker, _f("R", 30 * u), TINTA, tr=5 * u); y += 44 * u
        _txt(dr, (x0, y - 8 * u), tit, fT, TINTA, tr=3 * u); y += fT.size * 1.12
        _txt(dr, (x0 + 4 * u, y), subtitulo, _f("SansM", 30 * u), TINTA, tr=1.2 * u); y += 62 * u
        n = 4; seg = barra / n; yb = y + 18 * u; fe = _f("Sans", 17 * u)
        for kk in range(n):
            xa = x0 + 4 * u + kk * seg
            dr.rectangle([xa, yb, xa + seg, yb + 9 * u], fill=(30, 28, 24) if kk % 2 == 0 else (250, 250, 247), outline=(30, 28, 24), width=max(1, int(1.6 * u)))
            t = f"{int(km * kk // n)}" if kk else "0"; dr.text((xa - dr.textlength(t, font=fe) / 2, yb - 26 * u), t, font=fe, fill=TINTA)
        t = f"{km} km"; dr.text((x0 + 4 * u + barra - dr.textlength(t, font=fe) / 2, yb - 26 * u), t, font=fe, fill=TINTA)
        _txt(dr, (x0 + 4 * u, yb + 26 * u), f"ESCALA 1:{den:,}".replace(",", " "), _f("SansM", 16 * u), TINTA, tr=1.2 * u)
        _txt(dr, (x0 + 4 * u, yb + 62 * u), "FUENTES: ", _f("SansM", 15 * u), TINTA)
        dr.text((x0 + 4 * u + dr.textlength("FUENTES: ", font=_f("SansM", 15 * u)), yb + 62 * u), fuentes, font=_f("Sans", 15 * u), fill=TINTA)
        ocup.append((x0 - 10 * u, y0 - 10 * u, x0 + bw + 10 * u, y0 + bh + 10 * u))

    def poner(cx, cy, w_, h_, anclas, margen=3):
        """Primera posición de la lista (dx, dy) cuyo rectángulo no choca ni sale del lienzo. Devuelve (dx, dy, rect) o None."""
        for dx, dy in anclas:
            rect = (cx + dx - 2 * k, cy + dy - 2 * k, cx + dx + w_ + 2 * k, cy + dy + h_ + 2 * k)
            if not choca(rect, margen * k) and 4 < rect[0] and rect[2] < W - 4 and 4 < rect[1] and rect[3] < H - 4: return dx, dy, rect
        return None

    # ---- presas (marca + nombre) ----
    if presas:
        fo = _f("BI", 31 * k)
        for nm, lo, la in cand_p:
            cx, cy = pll(lo, la)
            if not (0 <= cx < W and 0 <= cy < H and mask[int(cy), int(cx)]): continue
            pt = Point(cx, cy); cerca = min(((pg.exterior.distance(pt), pg) for pg, _, _ in cuerpos), key=lambda t: t[0], default=None)
            if cerca and cerca[0] < 2500 * ppm:                              # la coordenada publicada cae a veces a ~1 km: se pega a la orilla del embalse
                q_ = cerca[1].exterior.interpolate(cerca[1].exterior.project(pt)); cx, cy = q_.x, q_.y
            w_ = _ancho(dr, nm, fo); r_ = poner(cx, cy, w_, fo.size, [(-w_ / 2, -fo.size - 24 * k), (-w_ / 2, 22 * k), (16 * k, -fo.size / 2), (-w_ - 16 * k, -fo.size / 2)])
            if not r_: continue
            dx, dy, rect = r_; ocup.append(rect)
            _txt(dr, (cx + dx, cy + dy), nm, fo, AGUA_TXT, halo=halo, hw=hw)
            dr.rectangle([cx - 11 * k, cy - 4 * k, cx + 11 * k, cy + 4 * k], fill=(36, 44, 70), outline=(252, 250, 244), width=max(1, int(1.6 * k)))

    # ---- pueblos ----
    if n_pueblos:
        sel = []; sep = 1800 * ppm
        for q in rt._candidatos(gn, P):
            if len(sel) >= n_pueblos: break
            cx, cy = px(q[3], q[4])
            if all(math.hypot(cx - px(s[3], s[4])[0], cy - px(s[3], s[4])[1]) > sep for s in sel): sel.append(q)
        for i, (nom, pop, fc, x, y) in enumerate(sel):
            cx, cy = px(x, y)
            cap, tam_, tipo, rd = (True, 48, "B", 7.5) if fc.startswith("PPLA") and i == 0 else (False, 38, "R", 5.5) if i < 6 else (False, 31, "R", 4.6) if i < 16 else (False, 26, "R", 3.8)
            fo = _f(tipo, tam_ * k); rd *= k; w_ = _ancho(dr, nom, fo)
            r_ = poner(cx, cy, w_, fo.size * 1.1, [(rd + 7 * k, -fo.size * 0.62), (-rd - 7 * k - w_, -fo.size * 0.62), (-w_ / 2, -rd - 8 * k - fo.size * 1.05), (-w_ / 2, rd + 6 * k)])
            if not r_: continue
            dx, dy, rect = r_; ocup.append((min(rect[0], cx - rd), rect[1], max(rect[2], cx + rd), rect[3]))
            _txt(dr, (cx + dx, cy + dy), nom, fo, TINTA, halo=halo, hw=hw)
            dr.ellipse([cx - rd, cy - rd, cx + rd, cy + rd], fill=(252, 250, 244), outline=TINTA, width=max(1, int(1.8 * k)))
            if cap: dr.ellipse([cx - rd * 0.38, cy - rd * 0.38, cx + rd * 0.38, cy + rd * 0.38], fill=TINTA)

    # ---- cimas (cursiva + altitud debajo; las tres más altas, más grandes) ----
    if n_cimas:
        for i, (z, nom, x, y) in enumerate(_cimas(gn, P, px, n_cimas, 2700, W, H)):
            cx, cy = px(x, y); fn, fz = (40, 28) if i < 3 else (31, 22); fo = _f("BI", fn * k); f2 = _f("I", fz * k); zt = f"{z:,.0f}".replace(",", " ")
            w_ = max(_ancho(dr, nom, fo), _ancho(dr, zt, f2)); alto = fo.size + f2.size * 1.05 + 16 * k
            r_ = poner(cx, cy, w_, alto, [(-w_ / 2, -alto - 4 * k), (-w_ / 2, 14 * k), (14 * k, -alto / 2), (-w_ - 14 * k, -alto / 2)])           # arriba, abajo, a la derecha, a la izquierda (siempre pegado al triángulo)
            if not r_: continue
            dx, dy, rect = r_; ocup.append(rect)
            _txt(dr, (cx + dx, cy + dy), nom, fo, TINTA, halo=halo, hw=hw)
            _txt(dr, (cx + dx + (w_ - _ancho(dr, zt, f2)) / 2, cy + dy + fo.size * 1.05), zt, f2, TINTA, halo=halo, hw=max(1, int(2.2 * k)))
            ty_ = cy - 1 * k if dy < -alto * 0.9 else cy - 11 * k if dy > 0 else cy - 6 * k
            dr.polygon([(cx, ty_), (cx - 6 * k, ty_ + 11 * k), (cx + 6 * k, ty_ + 11 * k)], fill=TINTA, outline=(252, 250, 244))

    # ---- nombres de ríos a lo largo del cauce ----
    placed = 0
    for nm, segs in cruces.items():
        fo = _f("I", 28 * k); w_ = _ancho(dr, nm, fo) + 10 * k; mejor = None
        for sg in sorted(segs, key=lambda r: -len(r)):
            if len(sg) * 5 < w_: continue
            for tol in (0.10, 0.16, 0.24):
                r_ = _etiqueta_recta(w_, sg, mask_in, ocup, paso=5, tol=tol, off=17 * k)
                if r_: mejor = r_; break
            if mejor: break
        if not mejor: continue
        cx, cy, ang, bb = mejor; ocup.append(bb)
        L = Image.new("RGBA", (int(w_ + 20 * k), int(fo.size * 1.7)), (0, 0, 0, 0)); ld = ImageDraw.Draw(L)
        ld.text((10 * k, fo.size * 0.2), nm, font=fo, fill=AGUA_TXT + (255,), stroke_width=hw, stroke_fill=halo)
        L = L.rotate(-ang, expand=True, resample=Image.BICUBIC); capa.alpha_composite(L, (int(cx - L.width / 2), int(cy - L.height / 2) - int(14 * k * 0)))
        placed += 1

    img = Image.alpha_composite(img.convert("RGBA"), capa).convert("RGB")
    img.save(salida, quality=95, dpi=(200, 200)); print("listo:", salida, img.size, f"| ríos con nombre: {placed}/{len(cruces)}, cuerpos de agua: {len(cuerpos)}")
    return salida
