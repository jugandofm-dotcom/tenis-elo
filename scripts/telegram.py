"""Manda a Telegram los avisos nuevos de docs/alertas.json (clave 'dinero'), una sola vez cada uno.
De 0:00 a 8:00 no manda nada (silencio.py): lo de la noche sale junto en el mensaje de buenos días; si a las 10 no ha salido, suelto.
Amigos: INVITADOS lleva la huella (sha256) de su @usuario en minúsculas. Cuando pulsan Iniciar en el bot, se apunta su id, cifrado
con el token porque el repositorio es público. Para quitar a alguien, borrar su huella. TELEGRAM_AMIGOS (opcional): más ids, separados por comas. Solo reciben los avisos, nunca los mensajes de buenos días y de la noche, que llevan tus apuestas.
Secretos: TELEGRAM_TOKEN y TELEGRAM_CHAT. Si faltan, no hace nada. --prueba manda un mensaje de comprobación."""
import hashlib, hmac, json, os, re, sys, urllib.error, urllib.parse, urllib.request
from datetime import datetime, timezone
from pathlib import Path

RAIZ = Path(__file__).resolve().parent.parent
ENVIADOS = RAIZ / "datos" / "telegram_enviados.json"
AMIGOS = RAIZ / "datos" / "telegram_amigos.json"
INVITADOS = {"c74ba394c9a37ef10cb54276fd7caf983f67eb0b9cee518d2281b12933f5e8f4"}


from combinar import PRUEBA, WEB, suena  # noqa: E402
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


def _clave(uso, h):
    return hmac.new(os.environ["TELEGRAM_TOKEN"].strip().encode(), f"{uso}:{h}".encode(), hashlib.sha256).digest()


def cifra(h, chat):
    c = bytes(a ^ b for a, b in zip(str(chat).zfill(20).encode(), _clave("id", h))).hex()
    return c + _clave("ok", h + c).hex()[:16]


def descifra(h, x):
    c, firma = x[:40], x[40:]
    if not hmac.compare_digest(_clave("ok", h + c).hex()[:16], firma):
        return None   # cambió el token: tendrá que pulsar Iniciar otra vez
    return str(int(bytes(a ^ b for a, b in zip(bytes.fromhex(c), _clave("id", h)))))


def novedades():
    with urllib.request.urlopen(f"https://api.telegram.org/bot{os.environ['TELEGRAM_TOKEN'].strip()}/getUpdates", timeout=30) as r:
        return json.load(r).get("result", [])


def invitados():
    """{huella: id} de los invitados que ya han pulsado Iniciar. Nunca escribe nombres ni ids en el registro."""
    try:
        g = json.loads(AMIGOS.read_text(encoding="utf-8"))
    except (OSError, ValueError):
        g = {}
    R = {h: i for h in INVITADOS if h in g and (i := descifra(h, g[h]))}
    if INVITADOS - set(R):
        try:
            for u in novedades():
                m = u.get("message") or {}
                h = hashlib.sha256(((m.get("from") or {}).get("username") or "").lower().encode()).hexdigest()
                if h in INVITADOS and h not in R and (m.get("chat") or {}).get("type") == "private":
                    R[h] = str(m["chat"]["id"])
                    AMIGOS.write_text(json.dumps({k: cifra(k, v) for k, v in R.items()}), encoding="utf-8")
                    manda("✅ Ya estás dentro. Aquí te llegarán los avisos de cuotas de tenis en cuanto salgan (de 00:00 a 8:00 no se manda nada). El sistema está a prueba: no asegura ganancias.", R[h])
                    print("Telegram: un invitado nuevo ha entrado")
        except Exception as ex:
            print("Telegram: no se pudo mirar si hay invitados nuevos:", type(ex).__name__)
    return R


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
    espera = nocturnos() if not PRUEBA and L.hour < 10 and not saludo else set()   # irán en el mensaje de buenos días
    t = lambda s: datetime.fromisoformat(s.replace("Z", "+00:00"))
    ya = {k: v for k, v in ya.items() if t(v) > ahora}
    n = m = 0
    L = [a for a in json.loads((RAIZ / "docs" / "alertas.json").read_text(encoding="utf-8")).get("dinero", []) if t(a["inicio"]) > ahora and suena(a)]
    texto = lambda a: a["titulo"] + "\n\n" + a["texto"].replace(" · ", "\n") + (f"\n\nAbrir en {a['casa']}: {a['url']}" if a.get("url") else "") + (f"\n\nVer el partido: {WEB}index.html#m{a['d']['mid']}\n\nApuntar si entraste o ya había bajado: {WEB}avisos.html#historial" if (a.get("d") or {}).get("mid") else "")
    for a in L:
        if a["id"] in ya or (a.get("d") and f"{a['d']['mid']}|{a['d']['jug']}" in espera):
            continue
        if manda(texto(a)):
            ya[a["id"]] = a["inicio"]; n += 1
    # los amigos no tienen mensaje de buenos días: los de la noche les llegan sueltos a partir de las 8
    amigos = [x for x in re.split(r"[,;\s]+", os.environ.get("TELEGRAM_AMIGOS") or "") if re.fullmatch(r"\d{5,15}", x)]
    amigos = {**{str(k): x for k, x in enumerate(amigos)}, **{h[:8]: i for h, i in invitados().items()}}
    for k, chat in amigos.items():
        for a in L:
            c = f"amigo{k}:{a['id']}"
            if c not in ya and manda(texto(a), chat):
                ya[c] = a["inicio"]; m += 1
    ENVIADOS.write_text(json.dumps(ya, ensure_ascii=False), encoding="utf-8")
    print(f"Telegram: {n} avisos enviados" + (f", {m} a {len(amigos)} amigos" if amigos else ""))


if __name__ == "__main__":
    main()
