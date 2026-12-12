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
        win = P["z0"][i - 3:i + 4, j - 3:j + 4]; cand.append((float(win.max()), r[1], x, y))
    cand.sort(reverse=True); sel = []
    for z, nom, x, y in cand:
        if len(sel) >= n: break
        if all(math.hypot(x - s[2], y - s[3]) > sep_m for s in sel) and not any(s[1] == nom for s in sel): sel.append((z, nom, x, y))
    return sel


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


def generar_render_rotulado(provincia, salida=None, trabajo="trabajo_rotulado", dem=None, limites=None, blender="bpy", paleta="limpia", ancho_render=3200, muestras=16,
                            n_pueblos=14, n_cimas=14, titulo=None, kicker="PROVINCIA DE", subtitulo="República Dominicana", fuentes="GeoNames.org, Copernicus GLO-30 DEM, IGN",
                            reutilizar_render=True, mostrar=False, **kw):
    """Render con sombra larga (paleta `paleta`, por defecto «limpia») + rótulos. n_pueblos/n_cimas: cuántos rótulos (0 = ninguno). kw va a generar_render_hipso."""
    P = mh._preparar(provincia, trabajo, dem, limites); slug = P["slug"]
    base = os.path.join(trabajo, f"{slug}_base_{paleta}.jpg")
    mh.generar_render_hipso(provincia, salida=base, trabajo=trabajo, dem=dem, limites=limites, blender=blender, paleta=paleta, ancho_render=ancho_render, muestras=muestras,
                            reutilizar_render=reutilizar_render, mostrar=False, **kw)
    salida = salida or f"rotulado_{slug}.jpg"
    carp = os.path.join(trabajo, f"{slug}_render_b" + ("" if paleta == "hipso" else f"_{paleta}"))
    img = Image.open(base).convert("RGB"); W, H = img.size; u = W / 3200.0
    px, ppm = _mapa_px(P, os.path.join(carp, "alfa.png")); bg = mh.PALETAS_RENDER[paleta]["fondo"]
    gn = rt.geonames(trabajo); dr0 = ImageDraw.Draw(img); ocup = []; choca = rt.choca_fn(ocup)
    capa = Image.new("RGBA", (W, H), (0, 0, 0, 0)); dr = ImageDraw.Draw(capa)
    halo = (250, 248, 240, 200)

    # ---- título (se reserva primero el rincón libre) ----
    tit = (titulo or provincia).upper(); fT = _f("R", 118 * u)
    anchoT = _ancho(dr, tit, fT, 3 * u)
    if anchoT > 0.40 * W: fT = _f("R", 118 * u * 0.40 * W / anchoT); anchoT = _ancho(dr, tit, fT, 3 * u)
    den = (1 / ppm) / (0.0254 / 200.0); den = int(round(den, -3))
    km_t = 0.2 * W / ppm / 1000; km = min([4, 8, 12, 16, 20, 24, 28, 32, 40, 48], key=lambda k: abs(k - km_t)); barra = km * 1000 * ppm        # múltiplos de 4: las marcas de los 4 tramos son enteras
    bw = int(max(anchoT, barra + 120 * u)); bh = int(290 * u)
    pos = _libre(img, bg, bw + int(20 * u), bh, 18 * u)
    if pos:
        _, esq, x0, y0 = pos
        if esq in ("bl", "tl"): pass
        y = y0
        _txt(dr, (x0 + 4 * u, y), kicker, _f("R", 30 * u), TINTA, tr=5 * u); y += 44 * u
        _txt(dr, (x0, y - 8 * u), tit, fT, TINTA, tr=3 * u); y += fT.size * 1.12
        _txt(dr, (x0 + 4 * u, y), subtitulo, _f("SansM", 30 * u), TINTA, tr=1.2 * u); y += 62 * u
        n = 4; seg = barra / n; yb = y + 18 * u; fe = _f("Sans", 17 * u)
        for k in range(n):
            xa = x0 + 4 * u + k * seg
            dr.rectangle([xa, yb, xa + seg, yb + 9 * u], fill=(30, 28, 24) if k % 2 == 0 else (250, 250, 247), outline=(30, 28, 24), width=max(1, int(1.6 * u)))
            t = f"{int(km * k // n)}" if k else "0"; dr.text((xa - dr.textlength(t, font=fe) / 2, yb - 26 * u), t, font=fe, fill=TINTA)
        t = f"{km} km"; dr.text((x0 + 4 * u + barra - dr.textlength(t, font=fe) / 2, yb - 26 * u), t, font=fe, fill=TINTA)
        _txt(dr, (x0 + 4 * u, yb + 26 * u), f"ESCALA 1:{den:,}".replace(",", " "), _f("SansM", 16 * u), TINTA, tr=1.2 * u)
        _txt(dr, (x0 + 4 * u, yb + 62 * u), "FUENTES: ", _f("SansM", 15 * u), TINTA)
        dr.text((x0 + 4 * u + dr.textlength("FUENTES: ", font=_f("SansM", 15 * u)), yb + 62 * u), fuentes, font=_f("Sans", 15 * u), fill=TINTA)
        ocup.append((x0 - 10 * u, y0 - 10 * u, x0 + bw + 10 * u, y0 + bh + 10 * u))

    # ---- pueblos ----
    sel = []
    if n_pueblos:
        sep = 2600 * ppm
        for q in rt._candidatos(gn, P):
            if len(sel) >= n_pueblos: break
            cx, cy = px(q[3], q[4])
            if all(math.hypot(cx - px(s[3], s[4])[0], cy - px(s[3], s[4])[1]) > sep for s in sel): sel.append(q)
        for nom, pop, fc, x, y in sel:
            cx, cy = px(x, y); cap = fc.startswith("PPLA"); fo = _f("B" if cap else "R", (34 if cap else 23) * u); rd = (6.5 if cap else 4.5) * u
            w_ = _ancho(dr, nom, fo)
            for dx, dy, anc in ((rd + 6 * u, -fo.size * 0.62, "r"), (-rd - 6 * u - w_, -fo.size * 0.62, "l"), (-w_ / 2, -rd - 8 * u - fo.size, "t"), (-w_ / 2, rd + 6 * u, "b")):
                rect = (min(cx - rd, cx + dx) , cy + dy - 2 * u, max(cx + rd, cx + dx + w_), cy + dy + fo.size * 1.2)
                if not choca(rect, 3 * u) and 0 < rect[0] and rect[2] < W - 4 * u and 0 < rect[1] and rect[3] < H - 4 * u: break
            else: continue
            ocup.append(rect)
            _txt(dr, (cx + dx, cy + dy), nom, fo, TINTA, halo=halo, hw=max(1, int(2.2 * u)))
            dr.ellipse([cx - rd, cy - rd, cx + rd, cy + rd], fill=(252, 250, 244), outline=TINTA, width=max(1, int(1.6 * u)))
            if cap: dr.ellipse([cx - rd * 0.38, cy - rd * 0.38, cx + rd * 0.38, cy + rd * 0.38], fill=TINTA)

    # ---- cimas (cursiva + altitud debajo) ----
    if n_cimas:
        for z, nom, x, y in _cimas(gn, P, px, n_cimas, 4200, W, H):
            cx, cy = px(x, y); fo = _f("BI", 21 * u); f2 = _f("I", 15 * u); w_ = max(_ancho(dr, nom, fo), _ancho(dr, f"{z:,.0f}".replace(",", " "), f2))
            for dx in (-w_ / 2, -w_ - 4 * u, 8 * u):
                rect = (cx + dx, cy - 44 * u, cx + dx + w_, cy + 18 * u)
                if not choca(rect, 3 * u) and 0 < rect[0] and rect[2] < W - 4 * u and 0 < rect[1] and rect[3] < H - 4 * u: break
            else: continue
            ocup.append(rect)
            _txt(dr, (cx + dx, cy - 46 * u), nom, fo, TINTA, halo=halo, hw=max(1, int(2.2 * u)))
            _txt(dr, (cx + dx + (w_ - _ancho(dr, f"{z:,.0f}".replace(",", " "), f2)) / 2, cy - 21 * u), f"{z:,.0f}".replace(",", " "), f2, TINTA, halo=halo, hw=max(1, int(2 * u)))
            dr.polygon([(cx, cy - 2 * u), (cx - 5.5 * u, cy + 8 * u), (cx + 5.5 * u, cy + 8 * u)], fill=TINTA, outline=(252, 250, 244))

    img = Image.alpha_composite(img.convert("RGBA"), capa).convert("RGB")
    img.save(salida, quality=95, dpi=(200, 200)); print("listo:", salida, img.size)
    return salida
