"""Mensaje de cada mañana en Telegram: qué hay hoy, qué mirar primero, avisos abiertos y cómo acabó lo de ayer.
Lo manda la primera pasada del vigía a partir de las 8:00 (hora de España), una vez al día y solo si hay algo que contar.
Con el secreto SYNC_CODE (el código de «Apuestas > Ajustes > Sincronizar») incluye también tus apuestas. Nunca escribe datos tuyos en el registro.
Cuando buena parte de lo próximo se juega de madrugada (Australia en enero, Asia en otoño), sale además otro la noche anterior,
a partir de las 22:00, desde el cálculo diario de esa hora (--noche); si no pudo, lo manda el vigía a las 23.
--ver enseña el mensaje sin mandarlo (sin tus apuestas); --ver --noche, el de la noche."""
import base64
import csv
import json
import os
import re
import sys
import urllib.request
from collections import Counter
from datetime import datetime, timedelta, timezone
from pathlib import Path
from zoneinfo import ZoneInfo

RAIZ = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(Path(__file__).resolve().parent))
from combinar import PRUEBA, WEB  # noqa: E402
from historial import apostada, prueba  # noqa: E402
from telegram import ENVIADOS, leer_enviados, nocturnos  # noqa: E402

MADRID = ZoneInfo("Europe/Madrid")
MARCA = RAIZ / "datos" / "manana.json"
DIAS = ("lunes", "martes", "miércoles", "jueves", "viernes", "sábado", "domingo")
MESES = ("enero", "febrero", "marzo", "abril", "mayo", "junio", "julio", "agosto", "septiembre", "octubre", "noviembre", "diciembre")
nf = lambda x, d=2: f"{x:.{d}f}".replace(".", ",")
pl = lambda n, s, p=None: f"{n} {s if n == 1 else p or s + 's'}"


def t(s):
    try:
        d = datetime.fromisoformat(str(s).replace("Z", "+00:00"))
        return d if d.tzinfo else d.replace(tzinfo=timezone.utc)
    except ValueError:
        return None


def lee(ruta, vacio):
    try:
        return json.loads((RAIZ / ruta).read_text(encoding="utf-8"))
    except (OSError, ValueError):
        return vacio


def resultados():
    P = {}
    for p in sorted((RAIZ / "datos" / "partidos").glob("*.csv"))[-3:]:
        with open(p, newline="", encoding="utf-8") as fh:
            P.update({r["match_id"]: r for r in csv.DictReader(fh)})
    return P


def mis_apuestas():
    """Tus apuestas, desde la copia que sincroniza la app. None si no está activada o no se puede leer."""
    c = os.environ.get("SYNC_CODE", "").strip()
    if not c:
        return None
    try:
        tok, g = base64.b64decode(c + "=" * (-len(c) % 4)).decode().split("|")
        r = urllib.request.Request(f"https://api.github.com/gists/{g}", headers={"Authorization": f"Bearer {tok}", "Accept": "application/vnd.github+json", "User-Agent": "tenis"})
        with urllib.request.urlopen(r, timeout=30) as x:
            d = json.loads(json.load(x)["files"]["tenis.json"]["content"])
        return d.get("misApuestas") or [], float(d.get("unidadEur") or 2)
    except Exception as ex:
        print("Mañana: no se han podido leer las apuestas:", type(ex).__name__)
        return None


def resuelta(b, P):
    """+1 ganada, -1 perdida, 0 nula, None sin resolver. Solo apuestas simples al ganador."""
    if b.get("manual"):
        return {"W": 1, "L": -1, "P": 0}.get(b["manual"])
    r = P.get(b.get("mid"))
    if not r or b.get("combi") or b.get("k") not in ("g0", "g1"):
        return None
    if r["estado"] != "completo":
        return 0 if r["estado"] == "walkover" else None   # con retirada depende de la casa: que lo mire él
    return 1 if (b["a"] if b["k"] == "g0" else b["b"])[0] == r["ganador_id"] else -1


def motivo(x):
    """Solo la primera razón, sin cortar los nombres que acaban en punto («Smith T. N. está…»)."""
    return re.split(r"\. (?=(?:El favorito|La favorita|Pero|Tienes|Se |Hay|Los|Las|Partido|Ha |Cara)\b)", x["top"].split("|", 1)[1])[0].rstrip(".")


def de_madrugada(ahora, partidos):
    """Los que empiezan antes de las 9 de la mañana siguiente, si son bastantes para avisar la noche anterior."""
    L = ahora.astimezone(MADRID)
    tope = (L + timedelta(days=1)).replace(hour=9, minute=0, second=0, microsecond=0)
    n = [x for x in partidos if t(x["ini"]) < tope]
    return n if len(n) >= 5 and len(n) >= .3 * len(partidos) else []


def mensaje(ahora, apuestas=None, noche=False):
    """El texto, o None si hoy no hay nada que contar."""
    if noche and PRUEBA:
        return None   # sin dinero de por medio no hay nada que decidir antes de dormir
    dia = lee("datos/dia.json", {"hecho": None, "partidos": []})
    fin, h24, P = ahora + timedelta(hours=24), ahora - timedelta(hours=28), resultados()
    hoy = sorted((x for x in dia["partidos"] if t(x["ini"]) and ahora < t(x["ini"]) <= fin), key=lambda x: t(x["ini"]))
    hora = lambda s: (lambda d: f"{d:%H:%M}" + (" de mañana" if not noche and d.date() > ahora.astimezone(MADRID).date() else ""))(t(s).astimezone(MADRID))
    L = ahora.astimezone(MADRID)
    out = []
    hecho = t(dia["hecho"])
    mad = de_madrugada(ahora, hoy)
    if noche and not mad:
        return None
    if hoy:
        c = Counter(x["c"] for x in hoy)
        out.append(f"🎾 {pl(len(hoy), 'partido')} en las próximas 24 horas ({', '.join(f'{k} {n}' for k, n in c.most_common())}). El primero, a las {hora(hoy[0]['ini'])}.")
        if hecho and ahora - hecho > timedelta(hours=26):
            out[-1] += f"\n⚠️ Ojo: la lista es del {hecho.astimezone(MADRID):%d/%m a las %H:%M} y no se ha renovado."
    av = [a for a in lee("docs/alertas.json", {}).get("dinero", []) if (a.get("d") or {}).get("min") and t(a["inicio"]) and ahora < t(a["inicio"]) <= fin and not PRUEBA]
    if not noche and not PRUEBA:   # los que salieron en horas de silencio, con todo lo necesario para decidir; solo si alguna casa sigue pagando la mínima
        noct = nocturnos()
        de_n = [a for a in av if f"{a['d']['mid']}|{a['d']['jug']}" in noct]
        av = [a for a in av if a not in de_n]
        viva = [a for a in de_n if max(a["d"].get("cuota") or 0, a["d"].get("wmx") or 0) >= a["d"]["min"]][:10]
        if viva:
            wx = lambda d: "sin dato, míralo" if not d.get("wmx") else nf(d["wmx"]) + (" ✅" if d["wmx"] >= d["min"] else " ❌ no llega")
            out.append("🌙 Avisos de esta noche\n" + "\n".join(f"• {a['d']['jug']}: solo a {nf(a['d']['min'])} o más. Empieza a las {hora(a['inicio'])}\n   Paga más: {a['d']['casa']} {nf(a['d']['cuota'])}. Winamax: {wx(a['d'])}"
                       + (f"\n   {a['d']['tor']}" if a["d"].get("tor") else "") for a in viva) + "\nMira la cuota antes de entrar: puede haber cambiado.")
        perd = len(noct) - len(viva)
        if perd > 0:
            out.append(f"{pl(perd, 'aviso')} de esta noche ya no {'vale' if perd == 1 else 'valen'}: {'ha' if perd == 1 else 'han'} empezado o bajado de precio.")
    if noche:   # dos bloques: lo que empieza antes de las 9:00 y lo que puede esperar a mañana
        lim = max(t(x["ini"]) for x in mad)
        puntos = lambda x: int(z) if (z := (x.get("top") or "0|").split("|")[0]).isdigit() else 0
        for tit, G, ok in (("⏰ DECIDE AHORA: antes de las 9:00", mad, lambda s: t(s) <= lim), ("☕ PUEDE ESPERAR A MAÑANA", [x for x in hoy if x not in mad], lambda s: t(s) > lim)):
            A = [a for a in av if ok(a["inicio"])]
            m = [f"🔔 {a['d']['jug']}: solo a {nf(a['d']['min'])} o más, {hora(a['inicio'])}" for a in A[:8]]
            vis = {a["d"].get("mid") for a in A}
            m += [f"👀 {hora(x['ini'])}: {x['a']} vs {x['b']}\n   {motivo(x)}" for x in sorted((x for x in G if puntos(x) >= 2 and x["mid"] not in vis), key=lambda x: (-puntos(x), x["ini"]))[:3 if G is mad else 2]]
            if G or A:
                out.append(f"{tit} ({pl(len(G), 'partido')})\n" + ("\n".join(m) or "Nada que destacar por ahora."))
        if av:
            out.append("🔔 es un aviso abierto. Mira la cuota antes de entrar: puede haber cambiado.")
        av = []
    if av:
        out.append("🔔 Avisos abiertos\n" + "\n".join(f"• {a['d']['jug']}: mínimo {nf(a['d']['min'])}, empieza a las {hora(a['inicio'])}" for a in av[:6]) + ("\nMira la cuota antes de entrar: puede haber cambiado." if len(av) else ""))
    top = sorted(((int((x.get("top") or "0|").split("|")[0]), x) for x in hoy if (x.get("top") or "0|").split("|")[0].isdigit()), key=lambda z: (-z[0], z[1]["ini"]))
    top = [x for n, x in top if n >= 2 and not any(x["mid"] == a["d"].get("mid") for a in av)][:3]
    if top and not noche and not PRUEBA:
        out.append("👀 Para mirar primero\n" + "\n".join(f"• {hora(x['ini'])}: {x['a']} vs {x['b']}\n   {motivo(x)}" for x in top))
    try:
        import fun
        x = fun.del_dia((L.date() + timedelta(days=int(noche))).isoformat())
        dicha = not noche and lee("datos/manana.json", {}).get("noche") == (L.date() - timedelta(days=1)).isoformat()
        if x and not dicha and t(x["ini"]) > ahora:
            out.append(f"🎉 Fun del día, a {nf(x['cuota'])} en {x['casa']}\n" + "\n".join(f"• {hora(y['ini'])}: {y['lab']} ({nf(y['cuota'])})" + f"\n   {y['a'][1]} vs {y['b'][1]}" for y in x["legs"]) + f"\nEs por diversión: 1 €. {WEB}fun.html")
    except Exception as ex:
        print("Mensaje: sin fun del día:", type(ex).__name__)
    if apuestas:
        B, u = apuestas
        pend = sorted((b for b in B if t(b.get("ini") or "") and ahora - timedelta(hours=3) < t(b["ini"]) and resuelta(b, P) is None), key=lambda b: b["ini"])
        if pend:
            out.append("🎟️ Tus apuestas pendientes\n" + "\n".join(f"• {b['lab']} a {nf(b['cuota'])} en {b.get('casa', '')}, {hora(b['ini'])}" for b in pend[:6]))
        ay = [] if noche else [(b, resuelta(b, P)) for b in B if t(b.get("ini") or "") and h24 < t(b["ini"]) <= ahora]
        ay = [(b, r) for b, r in ay if r is not None]
        if ay:
            g = lambda b, r: (b["cuota"] - 1 if r > 0 else r) * b["stake"] * u
            s = sum(g(b, r) for b, r in ay)
            out.append("🧾 Tus apuestas de ayer\n" + "\n".join(f"{'✅' if r > 0 else '❌' if r < 0 else '➖'} {b['lab']} a {nf(b['cuota'])}" for b, r in ay[:8]) + f"\nTotal: {'+' if s >= 0 else '−'}{nf(abs(s))} €")
    if PRUEBA:
        z = prueba()["abre"]
        out.append(f"🧪 Avisos 🆕, sin dinero: {z['n']} medidos" + (f", con un valor medio de {'+' if z['v'] >= 0 else '−'}{nf(abs(z['v'] * 100), 1)}%." if z["n"] else ".")
                   + (f" {pl(z['volaron'], 'aviso')} {'voló' if z['volaron'] == 1 else 'volaron'} antes de poder cogerlo{'' if z['volaron'] == 1 else 's'}." if z["volaron"] else "") + "")
    hs = [x for x in lee("docs/datos/historial.json", []) if x.get("res") and x["res"].get("e") == "completo" and t(x["ini"]) and h24 < t(x["ini"]) <= ahora]
    hs = [x for x in hs if not PRUEBA or "🆕" in x["fam"]]
    if hs and not noche:
        s = sum(apostada(x)[0] - 1 if x["res"]["g"] else -1 for x in hs)
        out.append(f"📊 Los avisos de ayer: {sum(x['res']['g'] for x in hs)} de {len(hs)} ganados ({'+' if s >= 0 else '−'}{nf(abs(s), 1)} unidades{' en papel' if PRUEBA else ' si los hubieras jugado todos'})\n"
                   + "\n".join(f"{'✅' if x['res']['g'] else '❌'} {x['jug']} a {nf(apostada(x)[0])}" for x in hs[:8]))
    F = lee("datos/faltan.json", {})
    nuevos = [x for x in F.get("faltan", []) if x not in F.get("avisado", [])]
    if nuevos and not noche:
        out.append("🧩 No tengo partidos de " + ", ".join(f"{x[1]} ({x[2]}, semana del {int(x[0][8:])}/{int(x[0][5:7])})" for x in nuevos[:6]) + ". Si se jugó, dímelo y lo recupero.")
    if not hoy:
        ayer = {(ahora - timedelta(days=i)).astimezone(MADRID).date().isoformat() for i in (1, 2)}
        if out:
            out.insert(0, "Hoy no hay partidos en la lista.")
        elif any(k > L.date().isoformat() for k in lee("datos/calendario.json", {})):
            return None   # parón conocido
        elif any(r["fecha"] in ayer and not r["tour"].startswith("itf") for r in P.values()):
            out.append("Hoy no hay partidos en la lista. Si sabes que se juega, es que algo ha fallado: dímelo.")
        else:
            return None
    if noche:
        return "🌙 Esta noche hay tenis mientras duermes.\n\n" + "\n\n".join(out) + f"\n\n{WEB}index.html"
    return f"☀️ Buenos días. Hoy es {DIAS[L.weekday()]}, {L.day} de {MESES[L.month - 1]}.\n\n" + "\n\n".join(out) + f"\n\n{WEB}index.html"


def main():
    ahora = datetime.now(timezone.utc)
    if "--ver" in sys.argv:
        print(mensaje(ahora, noche="--noche" in sys.argv) or "(hoy no se mandaría nada)")
        return
    L = ahora.astimezone(MADRID)
    noche = L.hour >= 22 if "--noche" in sys.argv else L.hour == 23
    k, m = "noche" if noche else "dia", lee("datos/manana.json", {})
    if not (noche or (8 <= L.hour < 14 and "--noche" not in sys.argv)) or m.get(k) == L.date().isoformat():
        return
    if not (os.environ.get("TELEGRAM_TOKEN") and os.environ.get("TELEGRAM_CHAT")):
        return
    x = mensaje(ahora, mis_apuestas(), noche)
    if not x:
        print("Mensaje: ahora no hay nada que contar")
        return
    from telegram import manda
    if manda(x[:4000]):
        MARCA.write_text(json.dumps({**m, k: L.date().isoformat()}), encoding="utf-8")
        F = lee("datos/faltan.json", {})
        if F.get("faltan") and not noche:   # cada torneo que falta se cuenta una sola vez
            F["avisado"] = F.get("avisado", []) + [x for x in F["faltan"] if x not in F.get("avisado", [])]
            (RAIZ / "datos" / "faltan.json").write_text(json.dumps(F, ensure_ascii=False), encoding="utf-8")
        if not noche and not PRUEBA:   # los de la noche ya van dentro: que no salgan otra vez sueltos
            nn, ya = nocturnos(), leer_enviados()
            ya.update({a["id"]: a["inicio"] for a in lee("docs/alertas.json", {}).get("dinero", []) if a.get("d") and f"{a['d']['mid']}|{a['d']['jug']}" in nn
                       and t(a["inicio"]) <= ahora + timedelta(hours=24)})
            ENVIADOS.write_text(json.dumps(ya, ensure_ascii=False), encoding="utf-8")
        print("Mensaje enviado:", k)


if __name__ == "__main__":
    main()
