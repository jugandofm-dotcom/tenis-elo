"""Manda a Telegram los avisos nuevos de docs/alertas.json (clave 'dinero'), una sola vez cada uno.
De 0:00 a 8:00 no manda nada (silencio.py): lo de la noche sale junto en el mensaje de buenos días; si a las 10 no ha salido, suelto.
TELEGRAM_AMIGOS (opcional): ids de otras personas separados por comas. Solo reciben los avisos, nunca los mensajes de buenos días y de la noche, que llevan tus apuestas.
Secretos: TELEGRAM_TOKEN y TELEGRAM_CHAT. Si faltan, no hace nada. --prueba manda un mensaje de comprobación."""
import json, os, re, sys, urllib.error, urllib.parse, urllib.request
from datetime import datetime, timezone
from pathlib import Path

RAIZ = Path(__file__).resolve().parent.parent
ENVIADOS = RAIZ / "datos" / "telegram_enviados.json"


from combinar import WEB  # noqa: E402
import silencio  # noqa: E402


def manda(texto, chat=None):
    d = urllib.parse.urlencode({"chat_id": chat or os.environ["TELEGRAM_CHAT"].strip(), "text": texto, "disable_web_page_preview": "true"}).encode()
    try:
        with urllib.request.urlopen(f"https://api.telegram.org/bot{os.environ['TELEGRAM_TOKEN'].strip()}/sendMessage", data=d, timeout=30) as r:
            return json.load(r).get("ok", False)
    except urllib.error.HTTPError as ex:
        pista = {401: "el token no es correcto", 404: "el token no es correcto", 400: "el Id de TELEGRAM_CHAT no es correcto o no has pulsado Iniciar en el bot",
                 403: "no has pulsado Iniciar en el bot"}.get(ex.code, "")
        print(f"Telegram: error {ex.code} {'(amigo: que pulse Iniciar en el bot o revisa su id)' if chat else pista}")
    except Exception as ex:
        print("Telegram: no se pudo enviar:", type(ex).__name__)
    return False


def manda_seguro(texto):
    """Para el rastreo: de noche o si faltan las claves, no hace nada."""
    return manda(texto) if not silencio.callado() and os.environ.get("TELEGRAM_TOKEN") and os.environ.get("TELEGRAM_CHAT") else False


def leer_enviados():
    try:
        return json.loads(ENVIADOS.read_text(encoding="utf-8"))
    except (OSError, ValueError):
        return {}


def nocturnos():
    """Los avisos (partido|jugador) que salieron hoy en horas de silencio."""
    import historial
    hoy = datetime.now(silencio.MADRID).date()
    return {x["k"] for x in historial.leer() if silencio.de_noche(x["v"]) and datetime.fromisoformat(x["v"]).astimezone(silencio.MADRID).date() == hoy}


def main():
    if not (os.environ.get("TELEGRAM_TOKEN") and os.environ.get("TELEGRAM_CHAT")):
        print("Telegram: faltan TELEGRAM_TOKEN o TELEGRAM_CHAT; no se envía")
        return
    if "--prueba" in sys.argv:
        print("Telegram: prueba", "enviada" if manda("🎾 Funciona. Aquí te llegarán los avisos de cuotas en cuanto salgan.") else "fallida")
        return
    ya = leer_enviados()
    if silencio.callado():
        print("Telegram: horas de silencio; lo nuevo saldrá por la mañana")
        return
    ahora = datetime.now(timezone.utc)
    L = ahora.astimezone(silencio.MADRID)
    try:
        saludo = json.loads((RAIZ / "datos" / "manana.json").read_text(encoding="utf-8")).get("dia") == L.date().isoformat()
    except (OSError, ValueError):
        saludo = False
    espera = nocturnos() if L.hour < 10 and not saludo else set()   # irán en el mensaje de buenos días
    t = lambda s: datetime.fromisoformat(s.replace("Z", "+00:00"))
    ya = {k: v for k, v in ya.items() if t(v) > ahora}
    n = m = 0
    L = [a for a in json.loads((RAIZ / "docs" / "alertas.json").read_text(encoding="utf-8")).get("dinero", []) if t(a["inicio"]) > ahora]
    texto = lambda a: a["titulo"] + "\n\n" + a["texto"].replace(" · ", "\n") + (f"\n\nAbrir en {a['casa']}: {a['url']}" if a.get("url") else "") + (f"\n\nVer el partido: {WEB}index.html#m{a['d']['mid']}\n\nApuntar si entraste o ya había bajado: {WEB}avisos.html#historial" if (a.get("d") or {}).get("mid") else "")
    for a in L:
        if a["id"] in ya or (a.get("d") and f"{a['d']['mid']}|{a['d']['jug']}" in espera):
            continue
        if manda(texto(a)):
            ya[a["id"]] = a["inicio"]; n += 1
    # los amigos no tienen mensaje de buenos días: los de la noche les llegan sueltos a partir de las 8
    amigos = [x for x in re.split(r"[,;\s]+", os.environ.get("TELEGRAM_AMIGOS") or "") if re.fullmatch(r"\d{5,15}", x)]
    for k, chat in enumerate(amigos):
        for a in L:
            c = f"amigo{k}:{a['id']}"
            if c not in ya and manda(texto(a), chat):
                ya[c] = a["inicio"]; m += 1
    ENVIADOS.write_text(json.dumps(ya, ensure_ascii=False), encoding="utf-8")
    print(f"Telegram: {n} avisos enviados" + (f", {m} a {len(amigos)} amigos" if amigos else ""))


if __name__ == "__main__":
    main()
