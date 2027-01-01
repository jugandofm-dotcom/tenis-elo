"""Antes de mandar un aviso, pide a OddsPapi la cuota exacta de ese partido en las casas ESPAÑOLAS del usuario
(Winamax.es, bet365.es, Betfair.es, Betway.es, Codere.es) y el enlace directo. Una consulta por partido; como mucho MAX_DIA al día.

Si después de confirmar ninguna casa paga la mínima, el aviso se queda en silencio. Sin clave o sin cupo, sale como siempre.
En el cálculo diario se usa como programa (python scripts/confirma.py) sobre docs/alertas.json."""
import json
import os
import sys
import time
from datetime import datetime, timedelta, timezone
from pathlib import Path
from urllib.parse import urlparse

sys.path.insert(0, str(Path(__file__).resolve().parent))
import oddspapi as OP  # noqa: E402

RAIZ = Path(__file__).resolve().parent.parent
RUTA = RAIZ / "datos" / "confirma.json"
CASAS = {"winamax.es": "Winamax", "bet365.es": "bet365", "betfair.es": "Betfair", "betway.es": "Betway", "codere.es": "Codere"}
MAX_DIA, VALE_MIN = 8, 180
MAX_RESTO = 4   # de esas 8, como mucho 4 para avisos que ya vemos en otra lista; el resto se guarda para bet365, que solo se puede ver así
T = lambda s: datetime.fromisoformat(s.replace("Z", "+00:00"))


def leer():
    try:
        return json.loads(RUTA.read_text(encoding="utf-8"))
    except (OSError, ValueError):
        return {}


def nuevo(C, ahora):
    return {"dia": ahora.date().isoformat(), "n": 0, "b": 0, "bt": C.get("bt"), "listas": 0, "fx": {},
            "p": {k: v for k, v in (C.get("p") or {}).items() if ahora - T(v["t"]) < timedelta(days=2)}}


def _enlace(slug, u):
    """Solo se acepta un enlace https a la web de esa misma casa."""
    try:
        p = urlparse(u or "")
        return u if p.scheme == "https" and (p.hostname == slug or p.hostname.endswith("." + slug)) and len(u) < 300 and not any(c in u for c in " \"'<>") else None
    except (ValueError, AttributeError):
        return None


def _partido(C, mid, ini, ahora):
    """[fixtureId, nombre1, nombre2, torneo] de OddsPapi. La lista de partidos se pide como mucho 2 veces al día."""
    if mid in C["fx"]:
        return C["fx"][mid]
    if C["listas"] >= 2 or (C.get("ult_lista") and ahora - T(C["ult_lista"]) < timedelta(hours=4)):
        return None
    d = ahora.date()
    fx = OP._get("fixtures", sportId=12, **{"from": d.isoformat(), "to": (d + timedelta(days=2)).isoformat()})
    C["listas"] += 1
    C["ult_lista"] = ahora.isoformat()
    for f in fx if isinstance(fx, list) else []:
        fs = (f.get("externalProviders") or {}).get("flashscoreId")
        if fs and (f.get("startTime") or "9") >= ahora.isoformat()[:16]:
            C["fx"][fs] = [f["fixtureId"], f.get("participant1Name"), f.get("participant2Name"), f.get("tournamentId")]
    return C["fx"].get(mid)


def aplicar(crudo, ahora):
    if not os.environ.get("ODDSPAPI_KEY"):
        return 0
    C, dia, n = leer(), ahora.date().isoformat(), 0
    if C.get("dia") != dia:
        C = nuevo(C, ahora)
    try:
        por = {}
        for a in crudo:
            if a.get("mid") and a.get("jug") and a.get("val") and a.get("min") and " vs " in (a.get("partido") or "") and T(a["inicio"]) > ahora + timedelta(minutes=3):
                por.setdefault(a["mid"], []).append(a)
        # primero los de Pinnacle y los del modelo
        for mid, g in sorted(por.items(), key=lambda kv: min("qmkprtvd".find(a["id"][0]) % 9 for a in kv[1])):
            v = C["p"].get(mid)
            if all(a.get("conf") for a in g):
                continue
            bet = any(a.get("bet") and not a.get("conf") for a in g)
            if not v or ahora - T(v["t"]) > timedelta(minutes=5 if bet else VALE_MIN):
                if C["n"] >= MAX_DIA or not bet and C.get("resto", 0) >= MAX_RESTO or OP._uso()["n"] >= OP.LIMITE - 2:
                    continue
                fx = _partido(C, mid, g[0]["inicio"], ahora)
                if not fx:
                    continue
                A, B = g[0]["partido"].split(" · ")[0].split(" vs ", 1)
                orden = OP._orden({"participant1Name": fx[1], "participant2Name": fx[2]}, A, B)
                if orden is None:
                    continue
                d = OP._get("odds", fixtureId=fx[0])
                C["n"] += 1
                C["resto"] = C.get("resto", 0) + (not bet)
                cs, url = {}, {}
                for slug, b in ((d.get("bookmakerOdds") if isinstance(d, dict) else None) or {}).items():
                    if slug in CASAS and not b.get("suspended") and b.get("bookmakerIsActive") is not False:
                        q = OP._leer(b).get("g")
                        if q and q[0] > 1 and q[1] > 1:
                            cs[CASAS[slug]] = q if orden else [q[1], q[0]]
                            if _enlace(slug, b.get("fixturePath")):
                                url[CASAS[slug]] = b["fixturePath"]
                v = C["p"][mid] = {"t": ahora.isoformat(), "c": cs, "u": url, "j": [A, B]}
                n += 1
            if not v["c"]:
                continue
            for a in g:
                if a.get("conf") == v["t"] or a["jug"] not in v["j"]:
                    continue
                l = v["j"].index(a["jug"])
                op = {k: c[l] for k, c in v["c"].items()}
                if not a.get("bet") and a.get("casa") and a["casa"] not in op and a.get("cuota"):
                    op[a["casa"]] = a["cuota"]   # Sportium y Versus no están aquí: vale lo que vimos
                if not op:
                    continue
                a["casa"], a["cuota"] = max(op.items(), key=lambda kv: kv[1])
                a["cs"] = {**(a.get("cs") or {}), **op}
                a["conf"], a["val"] = v["t"], a["cuota"] >= a["min"] and a["cuota"] <= 4.5
                if "Winamax" in v["c"]:
                    a["wmx"], a["wes"] = v["c"]["Winamax"][l], 1
                    if a["wmx"] >= a["min"]:
                        a["wv"] = 1
                a["urls"] = v["u"]
        return n
    finally:
        RUTA.write_text(json.dumps(C, ensure_ascii=False, separators=(",", ":")), encoding="utf-8")


def main():
    from combinar import combinar
    p = RAIZ / "docs" / "alertas.json"
    al = json.loads(p.read_text(encoding="utf-8"))
    n = aplicar(al.get("dinero_crudo") or [], datetime.now(timezone.utc))
    al["dinero"] = combinar(al.get("dinero_crudo") or [])
    p.write_text(json.dumps(al, ensure_ascii=False), encoding="utf-8")
    import historial
    historial.registrar(al["dinero"])
    print(f"Confirmar: {n} partidos consultados")


if __name__ == "__main__":
    main()
