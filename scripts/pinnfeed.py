"""Cuotas de Pinnacle desde PinnFeed (plan gratis: 1.000 consultas al día, 30 s de retraso). Clave en PINNFEED_KEY.

Se cruza con nuestros partidos por apellido e inicial de los DOS jugadores y por la hora. Empieza a prueba: se compara con
OddsPapi en la misma mirada y solo se usa en los avisos cuando 10 partidos o más coinciden (vale()); el 1-ene-2027, 13 de 13 con 0,01 puntos de diferencia como mucho. Estado en datos/pinnfeed.json.
--prueba enseña el plan y qué tenis hay ahora mismo."""
import json
import os
import statistics
import sys
import urllib.error
import urllib.parse
import urllib.request
from datetime import datetime, timedelta, timezone
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent))
import nombres as NB  # noqa: E402

RUTA = Path(__file__).resolve().parent.parent / "datos" / "pinnfeed.json"
MIN_PARTIDOS, MEDIANA_MAX, P90_MAX = 10, .7, 2.5   # puntos de probabilidad


def _get(ruta, **p):
    pet = urllib.request.Request(f"https://pinnfeed.io/v1/{ruta}" + ("?" + urllib.parse.urlencode(p) if p else ""),
                                 headers={"x-api-key": os.environ["PINNFEED_KEY"].strip(), "User-Agent": "tenis-elo"})
    with urllib.request.urlopen(pet, timeout=40) as r:
        return json.load(r)


def leer():
    try:
        return json.loads(RUTA.read_text(encoding="utf-8"))
    except (OSError, ValueError):
        return {"cmp": {}, "cob": {}}


def vale(c=None):
    d = sorted((c or leer()).get("cmp", {}).values())
    return len(d) >= MIN_PARTIDOS and statistics.median(d) <= MEDIANA_MAX and d[int(.9 * (len(d) - 1))] <= P90_MAX


def eventos():
    out, off = [], 0
    while off < 1000:
        d = _get("odds", sport="tennis", market="moneyline", main="true", live="false", limit=200, offset=off)
        out += d.get("events") or []
        off += 200
        if len(d.get("events") or []) < 200:
            break
    return out


def novedades(mem):
    """Partidos de tenis con su cuota de ahora. Pide todo cada 30 minutos y, entre medias, solo lo que ha cambiado (`since`).
    Devuelve (partidos, consultas gastadas). `mem` guarda el estado entre llamadas."""
    ahora = datetime.now(timezone.utc).timestamp()
    if mem.get("last") is not None and ahora - mem.get("t", 0) < 1800:
        d = _get("odds", sport="tennis", market="moneyline", main="true", live="false", since=mem["last"])
        if d.get("delta"):
            for e in d.get("events") or []:
                if ganador(e):
                    mem["ev"][str(e["id"])] = e
            for x in d.get("removed") or []:
                mem["ev"].pop(str(x.get("id") if isinstance(x, dict) else x), None)
            mem["last"] = d.get("last", mem["last"])
            return list(mem["ev"].values()), 1
        n0 = 1
    else:
        n0 = 0
    ev, off, last = {}, 0, None
    while off < 1000:
        d = _get("odds", sport="tennis", market="moneyline", main="true", live="false", limit=200, offset=off)
        n0 += 1
        last = d.get("last") if last is None else last   # el de la primera página: lo que cambie mientras tanto se vuelve a pedir
        ev.update({str(e["id"]): e for e in d.get("events") or []})
        off += 200
        if len(d.get("events") or []) < 200:
            break
    mem.update(last=last, t=ahora, ev=ev)
    return list(ev.values()), n0


def ganador(ev):
    for m in ev.get("markets") or []:
        if m.get("type") == "moneyline" and m.get("period") == 0:
            o = {x.get("name"): x.get("decimal") for x in m.get("outcomes") or []}
            if (o.get("home") or 0) > 1 and (o.get("away") or 0) > 1:
                return [o["home"], o["away"]]
    return None


def _es(nuestro, suyo):
    """¿«Carballes Baena R.» es «Roberto Carballes Baena»? (si no tenemos inicial, los mismos nombres en cualquier orden)"""
    ape, ini, _ = NB.parte(nuestro)
    tk = NB.trozos(suyo)
    if not ini:
        return bool(ape) and sorted(ape) == sorted(tk)
    return NB.encaja(ape, ini, tk) is not None


def cruza(evs, cerca):
    """{matchId: [cuota1, cuota2]} con el orden de nuestros jugadores. Si hay duda, ese partido no sale."""
    t = lambda s: datetime.fromisoformat(s.replace("Z", "+00:00"))
    out = {}
    for mid, v in cerca.items():
        ini, a, b = v[:3]
        c = []
        for ev in evs:
            h, w, g = ev.get("home"), ev.get("away"), ganador(ev)
            if not h or not w or not g or "/" in h + w or ev.get("special") or ev.get("parentId") or not ev.get("startTime"):
                continue
            if abs(t(ev["startTime"]) - t(ini)) > timedelta(hours=12):
                continue
            if _es(a, h) and _es(b, w):
                c.append(g)
            elif _es(a, w) and _es(b, h):
                c.append([g[1], g[0]])
        if len(c) == 1:
            out[mid] = c[0]
    return out


def mirar(cerca, ahora):
    if not os.environ.get("PINNFEED_KEY"):
        return {}
    try:   # si el rastreo acaba de leerlo, no se gasta otra consulta
        r = json.loads((Path(os.environ.get("RASTREO_TMP", "/tmp")) / "pins.json").read_text(encoding="utf-8"))
        if 0 <= ahora.timestamp() - r["t"] <= 200:
            return {m: g for m, g in r["p"].items() if m in cerca}
    except (OSError, ValueError, KeyError):
        pass
    evs = eventos()
    out = cruza(evs, cerca)
    c = leer()
    c["cob"][ahora.date().isoformat()] = [len(cerca), len(out), len(evs)]
    c["cob"] = dict(sorted(c["cob"].items())[-30:])
    RUTA.write_text(json.dumps(c, separators=(",", ":")), encoding="utf-8")
    print(f"PinnFeed: {len(evs)} partidos de tenis, {len(out)} de los {len(cerca)} nuestros")
    return out


def compara(pf, op):
    """Diferencia en puntos entre las dos fuentes en la misma mirada; se queda la última de cada partido."""
    p = lambda g: (1 / g[0]) / (1 / g[0] + 1 / g[1])
    c = leer()
    antes = vale(c)
    for m in set(pf) & set(op):
        c["cmp"][m] = round(abs(p(pf[m]) - p(op[m])) * 100, 2)
    c["cmp"] = dict(list(c["cmp"].items())[-200:])
    RUTA.write_text(json.dumps(c, separators=(",", ":")), encoding="utf-8")
    if vale(c) != antes:
        print("PinnFeed:", "ya coincide con OddsPapi, se usa en los avisos" if vale(c) else "ha dejado de coincidir, vuelve a prueba")


def pinnacle(cerca, ahora):
    """Lo que usa el vigía: PinnFeed si ya está comprobada; si no, OddsPapi (y se comparan)."""
    import pinnacle as OP
    pf = {}
    try:
        pf = mirar(cerca, ahora)
    except urllib.error.HTTPError as ex:
        print("PinnFeed: error", ex.code)
    except Exception as ex:  # noqa: BLE001 - si falla, sigue OddsPapi
        print("PinnFeed:", type(ex).__name__)
    if pf and vale():
        return pf
    op = OP.mirar(cerca, ahora)
    if pf and op:
        compara(pf, op)
    return op


def enriquecer(lin, nombres, inicios):
    """Pinnacle en las fotos del cálculo diario, sin gastar OddsPapi. Devuelve cuántos partidos, o None si aún está a prueba."""
    if not os.environ.get("PINNFEED_KEY") or not vale():
        return None
    P = cruza(eventos(), {m: (inicios[m], *nombres[m]) for m in lin if m in nombres and inicios.get(m)})
    for m, g in P.items():
        lin[m]["pinnacle"] = g
    print(f"PinnFeed: Pinnacle en {len(P)} de {len(lin)} partidos de la foto")
    return len(P)


def prueba():
    if not os.environ.get("PINNFEED_KEY"):
        print("PinnFeed: falta PINNFEED_KEY")
        return
    try:
        a = _get("account")
        L = a.get("limits") or {}
        print("PinnFeed: clave correcta · plan", a.get("plan"), "· al día", L.get("perDay"), "· deportes", L.get("sports"), "(2 = tenis) · retraso", L.get("delayedSeconds"), "s")
        mem = {}
        evs, n1 = novedades(mem)
        import time
        time.sleep(20)
        ev2, n2 = novedades(mem)
        print(f"PinnFeed: lectura completa {len(evs)} partidos ({n1} consultas); solo cambios: {len(ev2)} partidos ({n2} consultas), last={mem.get('last') is not None}")
        lig = {}
        for e in evs:
            lig.setdefault((e.get("league") or {}).get("name"), []).append(e)
        print(f"PinnFeed: {len(evs)} partidos de tenis ahora")
        for k, v in lig.items():
            print("  ", k, len(v), [(e.get("home"), e.get("away"), e.get("startTime"), e.get("units"), ganador(e)) for e in v[:2]])
    except urllib.error.HTTPError as ex:
        try:
            m = json.loads(ex.read()).get("error", {})
        except ValueError:
            m = {}
        print("PinnFeed: error", ex.code, m.get("code"), m.get("message"))


if __name__ == "__main__":
    prueba()
