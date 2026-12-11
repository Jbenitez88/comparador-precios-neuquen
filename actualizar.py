#!/usr/bin/env python3
"""Baja precios de Precios Claros (SEPA) para los súper de Neuquén Capital y escribe data.json."""
import json, urllib.request, urllib.parse, concurrent.futures as cf, datetime, sys, time

B = "https://d3e6htiiul5ek9.cloudfront.net/prod/"
LAT, LNG = -38.9516, -68.0591

def g(p, tries=4):
    for i in range(tries):
        try:
            r = urllib.request.Request(B + p, headers={"User-Agent": "Mozilla/5.0"})
            return json.load(urllib.request.urlopen(r, timeout=40))
        except Exception as e:
            if i == tries - 1:
                print("ERROR", p[:80], e, file=sys.stderr); return None
            time.sleep(2 * (i + 1))

# Rubro -> términos de búsqueda
CANASTA = {
    "Lácteos y huevos": ["leche entera", "leche descremada", "yogur bebible", "yogur firme", "manteca", "queso cremoso", "queso rallado", "queso untable", "dulce de leche", "crema de leche", "huevos"],
    "Almacén": ["yerba", "cafe molido", "cafe instantaneo", "te en saquitos", "mate cocido", "azucar", "edulcorante", "harina 000", "harina leudante", "arroz largo fino", "fideos tirabuzon", "fideos spaghetti", "polenta", "aceite girasol", "aceite oliva", "vinagre", "sal fina", "mayonesa", "ketchup", "mostaza", "pure de tomate", "tomate perita", "atun", "arvejas", "lentejas", "choclo", "mermelada", "cacao", "caldo", "galletitas de agua", "galletitas dulces", "pan lactal", "tostadas", "cereales", "avena", "bizcochuelo", "gelatina", "flan"],
    "Bebidas": ["gaseosa cola", "gaseosa lima limon", "agua mineral", "agua saborizada", "jugo en polvo", "cerveza", "vino tinto", "fernet", "aperitivo", "jugo de naranja", "soda"],
    "Frescos y congelados": ["salchichas", "hamburguesas", "jamon cocido", "salame", "tapas empanadas", "tapas pascualina", "papas congeladas", "medallones pollo", "ravioles"],
    "Limpieza": ["detergente", "lavandina", "jabon en polvo", "jabon liquido ropa", "suavizante", "limpiador piso", "desengrasante", "esponja", "bolsas residuos", "insecticida"],
    "Perfumería": ["papel higienico", "rollo de cocina", "servilletas", "jabon tocador", "shampoo", "acondicionador", "pasta dental", "cepillo dental", "desodorante", "toallitas femeninas", "pañales", "afeitadora", "algodon"],
    "Snacks y golosinas": ["papas fritas", "chizitos", "maní", "alfajor", "chocolate", "caramelos", "turron"],
    "Mascotas": ["alimento perro", "alimento gato", "piedras sanitarias"],
}
POR_TERMINO = 8

def main(out="data.json", prev=None):
    # 1) Sucursales de Neuquén Capital
    first = g(f"sucursales?lat={LAT}&lng={LNG}&limit=50&offset=0")
    tot = first["total"]
    with cf.ThreadPoolExecutor(8) as ex:
        pages = list(ex.map(lambda o: (g(f"sucursales?lat={LAT}&lng={LNG}&limit=50&offset={o}") or {}).get("sucursales", []), range(0, tot, 50)))
    suc = [s for p in pages for s in p if "NEUQ" in s["localidad"].upper() and float(s["distanciaNumero"]) < 15]
    seen = set(); suc = [s for s in suc if not (s["id"] in seen or seen.add(s["id"]))]
    suc.sort(key=lambda s: (s["banderaDescripcion"], s["sucursalNombre"]))
    if not suc:
        sys.exit("No se encontraron sucursales en Neuquén")
    ids = [s["id"] for s in suc]
    ar = ",".join(ids)
    tiendas = [{"id": s["id"], "cadena": s["banderaDescripcion"].replace("COTO CICSA", "Coto").replace("MAYORISTA YAGUAR", "Yaguar").strip(),
                "suc": s["sucursalNombre"].strip(), "dir": s["direccion"].strip().title(), "tipo": s["sucursalTipo"],
                "lat": float(s["lat"]), "lng": float(s["lng"])} for s in suc]

    # 2) Productos por término
    def buscar(t):
        rubro, term = t
        d = g(f"productos?string={urllib.parse.quote(term)}&array_sucursales={ar}&offset=0&limit={POR_TERMINO}&sort=-cant_sucursales_disponible")
        return [(rubro, p) for p in (d or {}).get("productos", []) if p.get("cantSucursalesDisponible", 0) >= 2]
    tareas = [(r, t) for r, ts in CANASTA.items() for t in ts]
    with cf.ThreadPoolExecutor(8) as ex:
        res = list(ex.map(buscar, tareas))
    prods = {}
    for lst in res:
        for rubro, p in lst:
            prods.setdefault(p["id"], (rubro, p))

    # 3) Precio por sucursal
    def precios(pid):
        d = g(f"producto?id_producto={pid}&array_sucursales={ar}")
        out = {}
        for s in (d or {}).get("sucursales", []):
            pp = s.get("preciosProducto")
            if not pp or not pp.get("precioLista"): continue
            key = f'{s["comercioId"]}-{s["banderaId"]}-{s["id"]}'
            promos = []
            for k in ("promo1", "promo2"):
                pr = pp.get(k) or {}
                if pr.get("precio") not in ("", None) or pr.get("descripcion"):
                    promos.append({"p": float(pr["precio"]) if pr.get("precio") not in ("", None) else None, "d": (pr.get("descripcion") or "").strip()})
            out[key] = [float(pp["precioLista"])] + ([promos] if promos else [])
        return pid, out
    with cf.ThreadPoolExecutor(10) as ex:
        precs = dict(ex.map(precios, list(prods)))

    # 3b) Carrefour (tienda online, por código de barras). Si el sitio no responde, se omite.
    CAR_ID = "carrefour-online"
    def carrefour(pid):
        try:
            u = f"https://www.carrefour.com.ar/api/catalog_system/pub/products/search?fq=alternateIds_Ean:{pid}"
            r = urllib.request.Request(u, headers={"User-Agent": "Mozilla/5.0", "Accept": "application/json"})
            d = json.load(urllib.request.urlopen(r, timeout=30))
            for prod in d or []:
                for it in prod.get("items", []):
                    if str(it.get("ean")) != str(pid): continue
                    for sel in it.get("sellers", []):
                        o = sel.get("commertialOffer") or {}
                        if o.get("Price") and o.get("AvailableQuantity", 0) > 0:
                            return pid, float(o["Price"])
        except Exception:
            return pid, "ERR"
        return pid, None
    car_ok = carrefour(next(iter(prods)))[1] != "ERR" if prods else False
    if car_ok:
        with cf.ThreadPoolExecutor(6) as ex:
            for pid, pc in ex.map(carrefour, list(prods)):
                if isinstance(pc, float): precs.setdefault(pid, {})[CAR_ID] = [pc]
        tiendas.append({"id": CAR_ID, "cadena": "Carrefour", "suc": "Tienda online", "dir": "Precio web carrefour.com.ar", "tipo": "Online", "lat": None, "lng": None})
    else:
        print("Carrefour no disponible; se omite", file=sys.stderr)

    items = []
    for pid, (rubro, p) in prods.items():
        pr = precs.get(pid) or {}
        if len(pr) < 2: continue
        items.append({"id": pid, "n": p["nombre"].strip(), "m": (p.get("marca") or "").strip().title(),
                      "pres": p.get("presentacion", ""), "r": rubro, "pr": pr})
    items.sort(key=lambda i: (i["r"], i["n"]))
    # Comparación con la corrida anterior (si se pasa data_anterior.json)
    if prev:
        try:
            old = {p["id"]: p["pr"] for p in json.load(open(prev))["productos"]}
            for it in items:
                o = old.get(it["id"]) or {}
                ay = {k: o[k][0] for k, v in it["pr"].items() if k in o and o[k][0] != v[0]}
                if ay: it["ay"] = ay
        except Exception as e:
            print("Sin comparación con ayer:", e, file=sys.stderr)
    import collections
    cuenta = collections.Counter(k for it in items for k in it["pr"])
    usadas = {k for k, c in cuenta.items() if c >= 10}
    for it in items:
        it["pr"] = {k: v for k, v in it["pr"].items() if k in usadas}
        if "ay" in it:
            it["ay"] = {k: v for k, v in it["ay"].items() if k in usadas}
            if not it["ay"]: del it["ay"]
    items = [it for it in items if len(it["pr"]) >= 2]
    if len(items) < 200:
        sys.exit(f"Muy pocos productos ({len(items)}); no se guarda nada")
    sin_datos = [t for t in tiendas if t["id"] not in usadas]
    tiendas = [t for t in tiendas if t["id"] in usadas]
    now = datetime.datetime.now(datetime.timezone(datetime.timedelta(hours=-3)))
    data = {"actualizado": now.strftime("%Y-%m-%d %H:%M"), "fuente": "Precios Claros (SEPA), Secretaría de Comercio",
            "tiendas": tiendas, "sinDatos": sin_datos, "rubros": list(CANASTA), "productos": items}
    # Cambios contra la versión anterior: precios distintos, productos o sucursales nuevas o que salieron
    cambios, bajas = None, 0
    if prev:
        try:
            ant = json.load(open(prev))
            viejo = {p["id"]: {k: v[0] for k, v in p["pr"].items()} for p in ant["productos"]}
            nuevo = {p["id"]: {k: v[0] for k, v in p["pr"].items()} for p in items}
            cambios = sum(1 for i in set(viejo) | set(nuevo) if viejo.get(i) != nuevo.get(i))
            if [t["id"] for t in ant["tiendas"]] != [t["id"] for t in tiendas]: cambios += 1
            bajas = sum(1 for p in items for k, o in (p.get("ay") or {}).items() if p["pr"][k][0] < o)
        except Exception as e:
            print("No se pudo comparar:", e, file=sys.stderr)
    json.dump(data, open(out, "w"), ensure_ascii=False, separators=(",", ":"))
    print(f"OK {len(tiendas)} sucursales ({', '.join(sorted({t['cadena'] for t in tiendas}))}), {len(items)} productos -> {out}")
    if cambios is not None:
        print(f"CAMBIOS {cambios} productos (bajaron: {bajas})")

if __name__ == "__main__":
    main(*(sys.argv[1:3]))
