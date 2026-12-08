"""Mapa 3D de la altura del dosel arbóreo (estilo «Tree canopy height» de Milos Popovic) para una provincia de RD.

    from mapa_dosel import generar_mapa_dosel
    generar_mapa_dosel("Monseñor Nouel", limites=dict(archivo="provincias.gpkg", campo="TOPONIMIA"), blender=ruta)

Datos: ETH Global Canopy Height 10 m 2020 v1 (Lang et al., 2023; Sentinel-2 + GEDI), leído por ventanas desde libdrive.ethz.ch (no se baja el mosaico entero).
Cada celda se levanta según la altura del árbol (exagerada), con una rampa blanco→amarillo→verde oscuro, cámara oblicua y sombra larga sobre fondo crema.
"""
import os, json, math, subprocess, unicodedata
import numpy as np
from PIL import Image, ImageDraw, ImageFilter
from mapa_poster import _fuente

ETH = "/vsicurl/https://libdrive.ethz.ch/public.php/dav/files/cO8or7iOe5dT2Rt/3deg_cogs/ETH_GlobalCanopyHeight_10m_2020_{t}_Map.tif"
CREMA = (253, 250, 241)
VERDE = (28, 92, 62)
RAMPA = [(0, (246, 243, 236)), (2, (238, 224, 200)), (8, (226, 200, 130)), (14, (226, 208, 92)), (23, (128, 176, 62)), (34, (52, 138, 62)), (45, (18, 86, 52))]


def _norm(s):
    return "".join(c for c in unicodedata.normalize("NFD", str(s).upper()) if unicodedata.category(c) != "Mn").replace("  ", " ").strip()


def _color(h):
    xs = [p[0] for p in RAMPA]; out = np.zeros(h.shape + (3,), np.float32)
    for k in range(3): out[..., k] = np.interp(h, xs, [p[1][k] for p in RAMPA])
    return out


def _tiles(lon0, lat0, lon1, lat1):
    for la in range(int(math.floor(lat0 / 3)) * 3, int(math.ceil(lat1 / 3)) * 3, 3):
        for lo in range(int(math.floor(lon0 / 3)) * 3, int(math.ceil(lon1 / 3)) * 3, 3):
            yield f"{'N' if la >= 0 else 'S'}{abs(la):02d}{'E' if lo >= 0 else 'W'}{abs(lo):03d}"


def _dosel(geom, trabajo, slug, cs=10.0):
    """Altura del dosel (m) sobre la rejilla UTM 19N de 10 m que cubre la provincia, y máscara. Se guarda en caché."""
    import rasterio, geopandas as gpd
    from rasterio.transform import from_origin
    from rasterio.warp import reproject, Resampling
    from rasterio.features import rasterize
    os.makedirs(trabajo, exist_ok=True); f = f"{trabajo}/dosel_{slug}.npz"
    minx, miny, maxx, maxy = geom.bounds; X0 = math.floor(minx / cs) * cs - 200; Y1 = math.ceil(maxy / cs) * cs + 200
    w = int(math.ceil((maxx - X0 + 200) / cs)); h = int(math.ceil((Y1 - miny + 200) / cs)); tr = from_origin(X0, Y1, cs, cs)
    mk = rasterize([geom], out_shape=(h, w), transform=tr, fill=0, default_value=1, dtype="uint8").astype(bool)
    if os.path.exists(f):
        a = np.load(f)["a"]
    else:
        b = gpd.GeoSeries([geom], crs=32619).to_crs(4326).total_bounds
        a = np.full((h, w), 255, np.uint8)
        with rasterio.Env(GDAL_HTTP_MAX_RETRY=4, GDAL_HTTP_RETRY_DELAY=2, CPL_VSIL_CURL_ALLOWED_EXTENSIONS=".tif", GDAL_DISABLE_READDIR_ON_OPEN="EMPTY_DIR"):
            for t in _tiles(b[0], b[1], b[2], b[3]):
                try:
                    with rasterio.open(ETH.format(t=t)) as r:
                        reproject(rasterio.band(r, 1), a, dst_transform=tr, dst_crs="EPSG:32619", src_nodata=255, dst_nodata=255, resampling=Resampling.nearest,
                                  init_dest_nodata=False)
                except Exception as ex: print(f"  tile {t}: {ex}")
        np.savez_compressed(f, a=a)
    alt = np.where(a >= 254, 0, a).astype(np.float32)
    return alt, mk, X0, Y1, cs


def generar_mapa_dosel(provincia, salida=None, trabajo="trabajo_dosel", limites=None, titulo=None, linea1="Altura del dosel arbóreo en 2020", elaboracion="Blender+Claude",
                       inspirado="Milos Popovic", fuente_limites="IGN (División Político-Administrativa 2023)", blender=None, celda=20.0, exageracion=None,
                       ancho_render=3600, muestras=32, gpu=False, azimut=315, elevacion=18, inclinacion=42, sol=4.5, ambiente=0.9, lado_largo=6000,
                       fondo=CREMA, reutilizar_render=False, mostrar=True):
    import geopandas as gpd
    lim = limites or {}
    g = gpd.read_file(lim.get("archivo", "provincias.gpkg")).to_crs(32619)
    sel = g[g[lim.get("campo", "TOPONIMIA")].map(_norm) == _norm(provincia)]
    if sel.empty: sel = g[g[lim.get("campo", "TOPONIMIA")].map(_norm).str.contains(_norm(provincia).replace("NOEL", "NOUEL"))]
    if sel.empty: raise SystemExit(f"No encuentro la provincia «{provincia}» en el archivo de límites.")
    nombre = str(sel.iloc[0][lim.get("campo", "TOPONIMIA")]); geom = sel.geometry.union_all() if hasattr(sel.geometry, "union_all") else sel.geometry.unary_union
    slug = _norm(nombre).replace(" ", "_").lower(); salida = salida or f"dosel_{slug}.jpg"
    alt, mk, X0, Y1, cs = _dosel(geom, trabajo, slug)
    b = max(1, int(round(celda / cs))); hh, ww = alt.shape[0] // b * b, alt.shape[1] // b * b
    ap = alt[:hh, :ww].reshape(hh // b, b, ww // b, b).max((1, 3)); mp = mk[:hh, :ww].reshape(hh // b, b, ww // b, b).mean((1, 3)) > 0.5
    ap = np.where(mp, ap, 0); h2, w2 = ap.shape; csx = cs * b
    ins = ap[mp]; print(f"{nombre}: {w2 * csx / 1000:.0f}×{h2 * csx / 1000:.0f} km, celdas {w2}×{h2}; dosel mediano {np.median(ins):.0f} m, p95 {np.percentile(ins, 95):.0f} m, máx {ins.max():.0f} m")
    Wm = (w2 - 1) * csx; ex = exageracion or float(np.clip(0.05 * Wm / max(np.percentile(ins, 97), 10), 12, 80))
    carp = os.path.abspath(f"{trabajo}/{slug}_bl"); os.makedirs(carp, exist_ok=True)
    rgb = _color(ap).astype(np.uint8); Image.fromarray(np.dstack([rgb, (mp * 255).astype(np.uint8)]), "RGBA").save(f"{carp}/color.png")
    np.save(f"{carp}/height.npy", ap.astype(np.float32)); json.dump({"w": w2, "h": h2, "cs": csx}, open(f"{carp}/meta.json", "w"))
    asp = 0.80; out_png = f"{carp}/render.png"
    prm = dict(carpeta=carp, salida=out_png, ancho=ancho_render, muestras=muestras, azimut=azimut, elevacion=elevacion, exageracion=ex, sol=sol, ambiente=ambiente,
               gpu=gpu, inclinacion=inclinacion, marco=1.05, desplaza=0.10, aspecto=asp, sol_ang=3)
    json.dump(prm, open(f"{carp}/params.json", "w"))
    if not (reutilizar_render and os.path.exists(out_png)):
        import mapa_blender as mb
        if os.path.exists(out_png): os.remove(out_png)
        r = subprocess.run(mb._comando_blender(f"{carp}/params.json", blender, "render_dosel.py"), capture_output=True, text=True)
        if r.returncode or not os.path.exists(out_png): print(r.stdout[-1500:], r.stderr[-2500:]); raise SystemExit("falló el render de Blender")
    ren = Image.open(out_png).convert("RGBA"); al = np.asarray(ren.getchannel("A"), np.float32)
    al = np.clip((al - 14) * 255.0 / 241.0, 0, 255).astype(np.uint8)                   # quita el velo tenue del suelo que solo recibe sombra
    ren.putalpha(Image.fromarray(al)); ren = ren.crop(ren.getchannel("A").point(lambda v: 255 if v > 10 else 0).getbbox())

    CW, CH = lado_largo, int(lado_largo * 3 / 4); u = CW / 6000.0
    img = Image.new("RGBA", (CW, CH), fondo + (255,)); dr = ImageDraw.Draw(img)
    tit = (titulo or nombre).upper(); f1 = _fuente("SerifRegular", 190 * u); f2 = _fuente("SerifRegular", 430 * u)
    while dr.textlength(tit, font=f2) > CW * 0.62 and f2.size > 150 * u: f2 = _fuente("SerifRegular", f2.size - 10)
    x0 = 150 * u; y1 = 110 * u; y2 = y1 + 190 * u * 1.1
    dr.text((x0, y1), linea1, font=f1, fill=(20, 20, 20), anchor="la"); dr.text((x0, y2), tit, font=f2, fill=VERDE, anchor="la")
    fc = _fuente("SerifRegular", 58 * u); yc = y2 + f2.size * 1.25
    cred = [f"Elaboración: {elaboracion}" + (f". Diseño inspirado en {inspirado} (milospopovic.net)" if inspirado else ""),
            "Datos: ETH Global Canopy Height 10 m 2020 v1 (Lang et al., 2023),", "derivado de Sentinel-2 y GEDI; límites: " + fuente_limites]
    for i, t in enumerate(cred): dr.text((x0, yc + i * 74 * u), t, font=fc, fill=(20, 20, 20), anchor="la")
    # mapa: caja inferior derecha
    bx0, by0, bx1, by1 = int(0.20 * CW), int(0.255 * CH), int(CW - 60 * u), int(CH - 40 * u)
    s = min((bx1 - bx0) / ren.width, (by1 - by0) / ren.height); rr = ren.resize((int(ren.width * s), int(ren.height * s)), Image.LANCZOS)
    img.alpha_composite(rr, (bx1 - rr.width, by1 - rr.height))
    # barra de color
    ly1 = CH - 160 * u; lh = 900 * u; lw = 120 * u; lx = 150 * u; ly0 = ly1 - lh; ft = _fuente("SerifRegular", 70 * u)
    for yy in range(int(lh)):
        v = 45 * (1 - yy / lh); dr.rectangle([lx, ly0 + yy, lx + lw, ly0 + yy + 1], fill=tuple(int(c) for c in _color(np.array([v]))[0]))
    dr.text((lx, ly0 - 110 * u), "altura (m)", font=ft, fill=(20, 20, 20), anchor="la")
    for v in (0, 11, 23, 34, 45):
        yy = ly1 - lh * v / 45; dr.line([lx + lw, yy, lx + lw + 22 * u, yy], fill=(20, 20, 20), width=max(2, int(4 * u))); dr.text((lx + lw + 40 * u, yy), str(v), font=ft, fill=(20, 20, 20), anchor="lm")
    img = img.convert("RGB"); img.save(salida, quality=94, dpi=(200, 200)); print("listo:", salida, img.size)
    if mostrar:
        try:
            from IPython.display import display; v = img.copy(); v.thumbnail((1100, 1100)); display(v)
        except Exception: pass
    return salida


if __name__ == "__main__":
    import argparse
    ap = argparse.ArgumentParser(); ap.add_argument("provincia"); ap.add_argument("-o", "--salida"); ap.add_argument("--blender"); ap.add_argument("--ancho", type=int, default=3600)
    a = ap.parse_args(); generar_mapa_dosel(a.provincia, a.salida, limites=dict(archivo="provincias.gpkg", campo="TOPONIMIA"), blender=a.blender, ancho_render=a.ancho, mostrar=False)
