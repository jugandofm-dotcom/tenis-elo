"""Nombre completo de cada jugador y sus páginas en Tennis Abstract y TenniStack.

Una vez por semana lee el ranking público de TenniStack (unas 21 páginas, permitido en su robots.txt)
y lo empareja con los nuestros por apellido, iniciales, sexo y país. Si hay duda, no se enlaza:
mejor sin enlace directo que con el de otro jugador.
Guarda datos/nombres.json: {"fecha", "web": {tour: [[id-slug, nombre, país, puesto]]}, "j": {id: [slug TenniStack, nombre Tennis Abstract]}}
"""
import collections
import datetime as dt
import html
import json
import re
import sys
import time
import unicodedata
import urllib.request
from pathlib import Path

RAIZ = Path(__file__).resolve().parent.parent
RUTA = RAIZ / "datos" / "nombres.json"
FILA = re.compile(r'<td class="c rk">(\d+)\.</td>\s*<td>.*?<a href="/player/(w?\d+-[a-z0-9-]+)">([^<]+)</a></td><td class="c">([^<]*)</td>', re.S)


def plano(s):
    s = (s or "").replace("ß", "ss").replace("ø", "o").replace("Ø", "O").replace("ł", "l").replace("Ł", "L").replace("đ", "d").replace("Đ", "D")
    return unicodedata.normalize("NFKD", s).encode("ascii", "ignore").decode()


def trozos(s):
    return [x for x in re.split(r"[^a-z0-9]+", plano(s).lower().replace("'", "")) if x]


def lee_cache():
    try:
        return json.loads(RUTA.read_text(encoding="utf-8"))
    except (OSError, ValueError):
        return {"fecha": "", "web": {}, "j": {}}


def descarga(tour):
    filas, pag = [], 1
    while pag <= 15:
        pet = urllib.request.Request(f"https://tennistack.com/rankings?tour={tour}&page={pag}", headers={"User-Agent": "tenis-elo (uso personal, 1 vez por semana)"})
        t = urllib.request.urlopen(pet, timeout=40).read().decode("utf-8", "replace")
        n = [[s, html.unescape(nom).strip(), html.unescape(p).strip(), int(r)] for r, s, nom, p in FILA.findall(t)]
        filas += n
        if not n or 'rel="next"' not in t:
            break
        pag += 1
        time.sleep(2)
    return filas


def parte(nuestro):
    """'Carballes Baena R.' -> (['carballes','baena'], ['r'], 'Carballes Baena')"""
    pal = (nuestro or "").split()
    ini = [x for x in pal if x.endswith(".")]
    ape = [x for x in pal if not x.endswith(".")]
    return trozos(" ".join(ape)), [x[0] for x in trozos(" ".join(ini)) if x], " ".join(ape)


def encaja(ape, ini, tk):
    """Posición donde empieza el apellido en el nombre completo, o None."""
    if not ape or not ini:
        return None
    for k in range(1, len(tk) - len(ape) + 1):
        if tk[k:k + len(ape)] == ape and tk[0][0] == ini[0]:
            return k
    return None


# Tennis Abstract los llama de otra forma (comprobado a mano, clave: TenniStack)
MANUAL = {"w44040-maria-camila-osorio-serrano": "CamilaOsorio", "71166-chak-lam-coleman-wong": "ColemanWong"}
# aquí el nombre son dos sílabas y va entero aunque nuestra fuente ponga una inicial
ENTERO = {"China", "Taiwan", "South Korea", "Hong Kong", "North Korea", "Vietnam"}


def nombre_ta(completo, k, apellido, solo_primero=False):
    """Tennis Abstract: nombre + apellido, sin espacios ni signos."""
    if solo_primero:
        completo, k = " ".join(completo.split()[:1]), len(trozos(completo.split()[0]))
    pal = [x for x in re.split(r"[^A-Za-z0-9]+", plano(completo).replace("'", "")) if x]
    ape = [x for x in re.split(r"[^A-Za-z0-9]+", plano(apellido).replace("'", "")) if x]
    return "".join(x[:1].upper() + x[1:] for x in pal[:k] + ape)


def empareja(jug, web, slugs):
    """jug: {id: (nombre, país, sexo, ranking)}"""
    ind = {t: collections.defaultdict(list) for t in ("atp", "wta")}
    for t in ind:
        for f in web.get(t, []):
            tk = trozos(f[1])
            for x in set(tk[1:]):
                ind[t][x].append((f, tk))
    cand = {}
    for jid, (nom, pais, sexo, rk) in jug.items():
        ape, ini, _ = parte(nom)
        if ape:
            cand[jid] = [(f, k) for f, tk in ind["wta" if sexo == "mujeres" else "atp"][ape[0]] if (k := encaja(ape, ini, tk))]
    # los países se escriben distinto en cada sitio: la equivalencia sale de los casos sin duda
    votos = collections.defaultdict(collections.Counter)
    for jid, c in cand.items():
        if len(c) == 1:
            votos[jug[jid][1]][c[0][0][2]] += 1
    eq = {p: {q for q, n in v.items() if n >= max(2, .2 * sum(v.values()))} | {p} for p, v in votos.items()}
    sal, usados = {}, collections.defaultdict(list)
    for jid, c in cand.items():
        nom, pais, sexo, rk = jug[jid]
        cerca = lambda f: rk and abs(f[3] - rk) <= max(15, .15 * rk)
        # mismo país; o puesto casi igual si el país no cuadra (cambios de nacionalidad, neutrales)
        b = [(f, k) for f, k in c if not pais or f[2] in eq.get(pais, {pais})] or [(f, k) for f, k in c if cerca(f)]
        ini = parte(nom)[1]
        if len(b) > 1 and len(ini) > 1:
            b = [(f, k) for f, k in b if [x[0] for x in trozos(f[1])[:k]][:len(ini)] == ini] or b
        if len(b) > 1:
            b = [(f, k) for f, k in b if cerca(f)]
        if len(b) == 1 and rk and abs(b[0][0][3] - rk) > .4 * rk + 40:
            b = []   # puesto muy distinto: puede ser otro con el mismo apellido e inicial
        if len(b) == 1:
            f, k = b[0]
            usados[f[0]].append(jid)
            sal[jid] = [f[0], nombre_ta(f[1], k, parte(nom)[2], len(ini) == 1 and pais not in ENTERO)]
    # dos de los nuestros con la misma página: se queda el de puesto más parecido, si está claro
    pos = {f[0]: f[3] for t in web.values() for f in t}
    for s, ids in usados.items():
        if len(ids) > 1:
            cerca = [i for i in ids if jug[i][3] and abs(jug[i][3] - pos[s]) <= max(15, .15 * pos[s])]
            for i in ids:
                if len(cerca) != 1 or i != cerca[0]:
                    sal.pop(i, None)
    # nombres compuestos o escritos en otro orden: mismo país, mismo puesto y apellido en común
    cogidos = {v[0] for v in sal.values()}
    for jid, (nom, pais, sexo, rk) in jug.items():
        if jid in sal or not rk:
            continue
        ape, ini, _ = parte(nom)
        b = [(f, tk) for f in web.get("wta" if sexo == "mujeres" else "atp", []) if f[0] not in cogidos and abs(f[3] - rk) <= max(3, .02 * rk)
             and f[2] in eq.get(pais, {pais}) and (tk := trozos(f[1])) and any(len(x) > 1 and x in tk for x in ape)
             and (not ini or ini[0] in {x[0] for x in tk})]
        if len(b) == 1:
            f, tk = b[0]
            pal = [x for x in re.split(r"[^A-Za-z0-9]+", plano(f[1]).replace("'", "")) if x]
            if not ini and tk[0] == ape[0]:   # "Huang Yujia": en Tennis Abstract va el nombre delante
                pal = pal[1:] + pal[:1]
            elif ini and all(x in tk for x in ape):
                pal = [x for x in pal if x.lower() not in ape] + parte(nom)[2].replace("-", " ").split()
            sal[jid] = [f[0], "".join(x[:1].upper() + x[1:] for x in pal)]
    for v in sal.values():
        v[1] = MANUAL.get(v[0], v[1])
    # sin ranking: el nombre completo sale de la dirección de la fuente de partidos
    for jid, s in slugs.items():
        if jid in jug and jid not in sal:
            ape, ini, apellido = parte(jug[jid][0])
            tk = s.split("-")
            if ape and tk[:len(ape)] == ape and len(tk) > len(ape) and ini and tk[len(ape)][0] == ini[0]:
                sal[jid] = ["", nombre_ta(" ".join(tk[len(ape):]), len(tk) - len(ape), apellido)]
    return sal


def enlaces():
    """{id: [slug TenniStack, nombre Tennis Abstract]}"""
    return lee_cache()["j"]


def urls(jid, sexo, j):
    """[(web, dirección)] de un jugador; vacío si no hay enlace seguro."""
    x = j.get(jid)
    if not x:
        return []
    m = sexo == "mujeres" or x[0].startswith("w")
    return [("Tennis Abstract", f"https://www.tennisabstract.com/cgi-bin/{'w' if m else ''}player.cgi?p={x[1]}")] + ([("TenniStack", f"https://tennistack.com/player/{x[0]}")] if x[0] else [])


def main():
    c, hoy = lee_cache(), dt.date.today()
    if not c["fecha"] or (hoy - dt.date.fromisoformat(c["fecha"])).days >= 7 or "--ya" in sys.argv:
        try:
            web = {t: descarga(t) for t in ("atp", "wta")}
            if min(len(v) for v in web.values()) >= 500:
                c["web"], c["fecha"] = web, hoy.isoformat()
            else:
                print("Ranking incompleto, sigo con el anterior", {t: len(v) for t, v in web.items()})
        except Exception as ex:  # noqa: BLE001 - sin enlaces nuevos se sigue con los de antes
            print("No se pudo leer el ranking, sigo con el anterior:", ex)
    jug = {}
    for f in (RAIZ / "docs" / "jugadores").glob("*.json"):
        d = json.loads(f.read_text(encoding="utf-8"))
        if isinstance(d, dict) and d.get("nombre"):
            r = str(d.get("ranking") or "")
            jug[d["id"]] = (d["nombre"], d.get("pais") or "", d.get("sexo"), int(r) if r.isdigit() else None)
    slugs = c.get("slugs") or {}
    try:
        slugs.update({i: s for s, i in re.findall(r"/player/([a-z0-9-]+)/([A-Za-z0-9]{8})", (RAIZ / "datos" / "vistos.json").read_text(encoding="utf-8"))})
    except OSError:
        pass
    c["slugs"] = slugs
    c["j"] = empareja(jug, c["web"], slugs)
    RUTA.write_text(json.dumps(c, ensure_ascii=False, separators=(",", ":"), sort_keys=True), encoding="utf-8")
    con = [v for v in jug.values() if v[3]]
    print(f"{len(c['j'])} jugadores con enlace de {len(jug)}; del top 500: {sum(1 for i, v in jug.items() if v[3] and v[3] <= 500 and i in c['j'])} de {sum(v[3] <= 500 for v in con)}")


if __name__ == "__main__":
    main()
