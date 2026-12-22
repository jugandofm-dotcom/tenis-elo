"""Mensaje de cada mañana en Telegram: qué hay hoy, qué mirar primero, avisos abiertos y cómo acabó lo de ayer.
Lo manda la primera pasada del vigía a partir de las 8:00 (hora de España), una vez al día y solo si hay algo que contar.
Con el secreto SYNC_CODE (el código de «Apuestas > Ajustes > Sincronizar») incluye también tus apuestas. Nunca escribe datos tuyos en el registro.
--ver enseña el mensaje sin mandarlo (sin tus apuestas)."""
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
from combinar import WEB  # noqa: E402
from historial import apostada  # noqa: E402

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


def mensaje(ahora, apuestas=None):
    """El texto, o None si hoy no hay nada que contar."""
    dia = lee("datos/dia.json", {"hecho": None, "partidos": []})
    fin, h24, P = ahora + timedelta(hours=24), ahora - timedelta(hours=28), resultados()
    hoy = sorted((x for x in dia["partidos"] if t(x["ini"]) and ahora < t(x["ini"]) <= fin), key=lambda x: t(x["ini"]))
    hora = lambda s: (lambda d: f"{d:%H:%M}" + (" de mañana" if d.date() > ahora.astimezone(MADRID).date() else ""))(t(s).astimezone(MADRID))
    L = ahora.astimezone(MADRID)
    out = []
    hecho = t(dia["hecho"])
    if hoy:
        c = Counter(x["c"] for x in hoy)
        out.append(f"🎾 {pl(len(hoy), 'partido')} en las próximas 24 horas ({', '.join(f'{k} {n}' for k, n in c.most_common())}). El primero, a las {hora(hoy[0]['ini'])}.")
        if hecho and ahora - hecho > timedelta(hours=26):
            out[-1] += f"\n⚠️ Ojo: la lista es del {hecho.astimezone(MADRID):%d/%m a las %H:%M} y no se ha renovado."
    av = [a for a in lee("docs/alertas.json", {}).get("dinero", []) if (a.get("d") or {}).get("min") and t(a["inicio"]) and ahora < t(a["inicio"]) <= fin]
    if av:
        out.append("🔔 Avisos abiertos\n" + "\n".join(f"• {a['d']['jug']}: mínimo {nf(a['d']['min'])}, empieza a las {hora(a['inicio'])}" for a in av[:6]) + ("\nMira la cuota antes de entrar: puede haber cambiado." if len(av) else ""))
    top = sorted(((int((x.get("top") or "0|").split("|")[0]), x) for x in hoy if (x.get("top") or "0|").split("|")[0].isdigit()), key=lambda z: (-z[0], z[1]["ini"]))
    top = [x for n, x in top if n >= 2 and not any(x["mid"] == a["d"].get("mid") for a in av)][:3]
    if top:
        out.append("👀 Para mirar primero\n" + "\n".join(f"• {hora(x['ini'])}: {x['a']} vs {x['b']}\n   {motivo(x)}" for x in top))
    if apuestas:
        B, u = apuestas
        pend = sorted((b for b in B if t(b.get("ini") or "") and ahora - timedelta(hours=3) < t(b["ini"]) and resuelta(b, P) is None), key=lambda b: b["ini"])
        if pend:
            out.append("🎟️ Tus apuestas pendientes\n" + "\n".join(f"• {b['lab']} a {nf(b['cuota'])} en {b.get('casa', '')}, {hora(b['ini'])}" for b in pend[:6]))
        ay = [(b, resuelta(b, P)) for b in B if t(b.get("ini") or "") and h24 < t(b["ini"]) <= ahora]
        ay = [(b, r) for b, r in ay if r is not None]
        if ay:
            g = lambda b, r: (b["cuota"] - 1 if r > 0 else r) * b["stake"] * u
            s = sum(g(b, r) for b, r in ay)
            out.append("🧾 Tus apuestas de ayer\n" + "\n".join(f"{'✅' if r > 0 else '❌' if r < 0 else '➖'} {b['lab']} a {nf(b['cuota'])}" for b, r in ay[:8]) + f"\nTotal: {'+' if s >= 0 else '−'}{nf(abs(s))} €")
    hs = [x for x in lee("docs/datos/historial.json", []) if x.get("res") and x["res"].get("e") == "completo" and t(x["ini"]) and h24 < t(x["ini"]) <= ahora]
    if hs:
        s = sum(apostada(x)[0] - 1 if x["res"]["g"] else -1 for x in hs)
        out.append(f"📊 Los avisos de ayer: {sum(x['res']['g'] for x in hs)} de {len(hs)} ganados ({'+' if s >= 0 else '−'}{nf(abs(s), 1)} unidades si los hubieras jugado todos)\n"
                   + "\n".join(f"{'✅' if x['res']['g'] else '❌'} {x['jug']} a {nf(apostada(x)[0])}" for x in hs[:8]))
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
    return f"☀️ Buenos días. Hoy es {DIAS[L.weekday()]}, {L.day} de {MESES[L.month - 1]}.\n\n" + "\n\n".join(out) + f"\n\n{WEB}index.html"


def main():
    ahora = datetime.now(timezone.utc)
    if "--ver" in sys.argv:
        print(mensaje(ahora) or "(hoy no se mandaría nada)")
        return
    L = ahora.astimezone(MADRID)
    if not 8 <= L.hour < 14 or lee("datos/manana.json", {}).get("dia") == L.date().isoformat():
        return
    if not (os.environ.get("TELEGRAM_TOKEN") and os.environ.get("TELEGRAM_CHAT")):
        return
    x = mensaje(ahora, mis_apuestas())
    if not x:
        print("Mañana: hoy no hay nada que contar")
        return
    from telegram import manda
    if manda(x[:4000]):
        MARCA.write_text(json.dumps({"dia": L.date().isoformat()}), encoding="utf-8")
        print("Mañana: mensaje enviado")


if __name__ == "__main__":
    main()
