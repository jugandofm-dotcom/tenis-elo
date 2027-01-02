"""Avisos de mercado para el móvil. Se juntan por jugador y solo suenan si alguna de tus casas paga al menos lo que vale la
apuesta ("val"). Tres motivos posibles:
  🆕 acaba de abrir y el modelo prevé que baje (o): el único que suena
  🔷 Pinnacle se está moviendo hacia él y una de tus casas aún paga más (q)
  📉 bajada: el modelo prevé que la cuota baje (m)
  💸 dinero: ya está entrando dinero en él (t, v, d)
  🏷️ precio: una casa se ha quedado atrás o paga más que Pinnacle (r, p, k)
Los que no tienen valor se siguen apuntando en papel, pero no molestan. El id cambia si se suma un motivo: la app vuelve a sonar."""

FAMILIA = {"o": "🆕", "q": "🔷", "m": "📉", "t": "💸", "v": "💸", "d": "💸", "r": "🏷️", "p": "🏷️", "k": "🏷️"}
ETIQUETA = {"🆕": "RECIÉN ABIERTA", "🔷": "PINNACLE SE MUEVE", "📉": "MODELO", "🏷️": "PRECIO", "💸": "DINERO"}   # quién da el aviso; manda el primero
TEXTO = {"🆕": "acaba de abrir", "🔷": "Pinnacle se está moviendo hacia ahí", "📉": "la cuota debería bajar", "💸": "está entrando dinero", "🏷️": "esa casa paga de más"}


PREFERIDA = "Winamax"   # la casa del usuario: si paga la mínima, manda sobre las demás aunque otra pague algo más


CIRCUITO = {"atp": "ATP", "wta": "WTA", "challenger-men": "Challenger", "challenger-women": "WTA 125"}
PISTA = {"hard": "dura", "clay": "tierra", "grass": "hierba", "carpet": "moqueta"}


def torneo(r):
    """'Brisbane (ATP, dura)' a partir de la fila de un partido de la fuente."""
    if not r or not r.get("tournament"):
        return None
    d = [CIRCUITO.get(r.get("tour")), "cubierta" if r.get("indoor") else PISTA.get(r.get("surface"))]
    d = ", ".join(x for x in d if x)
    return r["tournament"] + (f" ({d})" if d else "")


WEB = "https://jugandofm-dotcom.github.io/tenis-elo/"


# Desde el 2 de enero de 2027 solo suena 🆕 (apertura.py), y sin dinero hasta ver si da tiempo a coger las cuotas: los 📉 llegaban horas después de abrir (-3,7%
# de valor) y los 🔷/🏷️ vuelan en segundos. El resto se apunta, pero no suena. Se mide a la cuota que había al rato (historial.py, c5).
PRUEBA = True
PAUSA = True   # 2 de enero de 2027: el usuario pide parar los avisos. Nada suena (ni a él ni a los amigos); se siguen apuntando. Para reanudar: False
INICIO = "2027-01-02T11:00:00"


def suena(a):
    if PAUSA:
        return False
    return not PRUEBA or "🆕" in ((a.get("d") or {}).get("fam") or [])


def info(r):
    """Lo que hace falta para apuntar una apuesta desde un aviso: ids de los dos jugadores, circuito, pista y torneo."""
    if not r:
        return None
    i = [(r.get(k) or {}).get("playerId") or r.get(k + "Id") for k in ("player1", "player2")]
    return {"ids": i, "c": CIRCUITO.get(r.get("tour")), "s": "cubierta" if r.get("indoor") else PISTA.get(r.get("surface")), "t": r.get("tournament")} if all(i) else None


def vale(rank, superficie):
    """El dinero que entra (5+ pts) solo acierta con jugadores top 250 y fuera de hierba (2025-26, los cuatro semestres)."""
    try:
        return 0 < int(rank) <= 250 and superficie != "grass"
    except (TypeError, ValueError):
        return False


def combinar(lista):
    grupos, sueltos = {}, []
    for a in lista:
        if a.get("mid") and a.get("jug"):
            grupos.setdefault((a["mid"], a["jug"]), []).append(a)
        else:
            sueltos.append(a)
    out = []
    for (mid, jug), g in grupos.items():
        g = [a for a in g if a.get("val") and a.get("cuota")]
        if not g:
            continue
        fam = [x for x in TEXTO if x in {FAMILIA.get(a["id"].split("-")[0]) for a in g}]
        mejor = max(g, key=lambda a: a["cuota"])
        # la mínima la pone el motivo más fiable: la previsión si la hay; si no, la más exigente
        mins = [a["min"] for a in g if a["id"].startswith("o-")] or [a["min"] for a in g if a["id"].startswith("m-")] or [a["min"] for a in g if a.get("min")]
        mn = f" · {'Valdría a' if PRUEBA else 'Entra solo a'} {max(mins):.2f}".replace(".", ",") + " o más" if mins else ""
        cu = f"{mejor['cuota']:.2f}".replace(".", ",")
        # Winamax: el último precio visto (a["wmx"], lo pone el vigía o la foto) o el del propio aviso
        w = next((a["wmx"] for a in g if a.get("wmx")), None) or next((a["cuota"] for a in g if a["casa"] == PREFERIDA), None)
        llega = bool(w and mins and w >= max(mins))
        nw = f"{w:.2f}".replace(".", ",") if w else ""
        # Winamax manda si llega a la mínima, salvo que otra pague un 5% más o mejor
        casa, pag = (PREFERIDA, nw) if llega and w >= .95 * mejor["cuota"] else (mejor["casa"], cu)
        conf = " (confirmada)" if any(a.get("wes") for a in g) else ""
        urls = next((a["urls"] for a in g if a.get("urls")), {})
        # siempre las dos: qué casa paga más y qué paga Winamax
        if w and (w >= mejor["cuota"] or mejor["casa"] == PREFERIDA):
            extra = f" · Paga más: Winamax {nw} {'✅' if llega else '❌ no llega'}{conf}"
        else:
            extra = f" · Paga más: {mejor['casa']} {cu} · Winamax: " + (f"{nw} {'✅' if llega else '❌ no llega'}{conf}" if w else "sin dato, míralo")
        # qué otras casas valen (para repartir) y si la mejor canta: paga un 6% más que cualquier otra
        cs = {}
        for a in g:
            cs.update(a.get("cs") or {})
        cs[mejor["casa"]] = mejor["cuota"]
        if w:
            cs[PREFERIDA] = w
        cj = lambda x: f"{x:.2f}".replace(".", ",")
        paga = w if casa == PREFERIDA and w else mejor["cuota"]
        otras = sorted(((o, k) for k, o in cs.items() if k != casa), reverse=True)
        buenas = [f"{k} {cj(o)}" for o, k in otras if mins and o >= max(mins)]
        dis = f" · También vale en: {', '.join(buenas[:3])}" if buenas else ""
        if len(otras) > 1 and paga > 1.06 * otras[0][0]:
            dis = f" · ⚠️ Canta: {casa} paga mucho más que las demás (la siguiente, {otras[0][1]} {cj(otras[0][0])}" + (", que también vale: más discreta)" if buenas else ")")
        # si Winamax llega (o llegó alguna vez) el id cambia: el móvil vuelve a sonar una sola vez
        pw = "w" if llega or any(a.get("wv") for a in g) else ""
        eti = "PINNACLE Y MODELO" if {"🔷", "📉"} <= set(fam) else next(v for k, v in ETIQUETA.items() if k in fam)
        por = [next((a["por"] for a in g if a.get("por") and FAMILIA.get(a["id"].split("-")[0]) == x), TEXTO[x]) for x in fam]
        por[0] = por[0][:1].upper() + por[0][1:]
        tor = next((a["tor"] for a in g if a.get("tor")), None)
        dato = {"mid": mid, "jug": jug, "partido": g[0].get("partido"), "tor": tor, "fam": fam, "casa": mejor["casa"], "cuota": mejor["cuota"], "wmx": w,
                "min": max(mins) if mins else 1.01, "i": next((a["i"] for a in g if a.get("i")), None)}   # para el historial
        out.append({"id": f"c-{mid}-{len(fam)}{pw}-{jug}", "d": dato, **({"url": urls[casa], "casa": casa} if urls.get(casa) else {}), "inicio": g[0]["inicio"], "titulo": f"{'🧪 EN PRUEBA, sin dinero · ' if PRUEBA else ''}{''.join(fam)} {eti} · {jug} a {pag} en {casa}",
                    "texto": ("No apuestes: solo estamos midiendo si funciona · " if PRUEBA else "") + (extra + mn + dis)[3:] + " · " + " y ".join(por).replace("pinnacle", "Pinnacle") + (f" · {tor}" if tor else "") + (f" · {g[0]['partido']}" if g[0].get("partido") else "")})
    return out + sueltos
