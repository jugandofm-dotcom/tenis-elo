"""Pick argumentado de cada partido: por dónde puede ir, por quién se decanta la app y por qué, y qué lo puede estropear.
Todo sale de datos y de frases fijas; no usa Claude ni gasta Apify. Quién gana lo marcan las cuotas (aciertan más que nuestro modelo); los datos
de los jugadores sirven para explicarlo y para contar lo que va en contra. Salida: docs/datos/argumentos.json {mid: {...}}."""
import json
from datetime import date, datetime
from pathlib import Path

RAIZ = Path(__file__).resolve().parent.parent
RUTA = RAIZ / "docs" / "datos" / "argumentos.json"
pc = lambda x: f"{x * 100:.0f}%"
nf = lambda x, d=1: f"{x:.{d}f}".replace(".", ",")


def _datos(l, n, f, g, sx, sup, hoy, pr, torneo):
    """Lo que tiene a favor el jugador l (0 o 1) frente al otro: [(peso, frase)]. Solo lo que dicen los números con muestra suficiente."""
    import analisis as AN
    import contexto as CX
    import info as IN
    import perfil as PF
    yo, riv, N, R = f[l], f[1 - l], n[l], n[1 - l]
    V = []
    dias = lambda p: (hoy - date.fromisoformat(p[0])).days
    U = lambda x: [p for p in x["partidos"] if p[12] != "walkover" and p[14] is not None and 0 <= dias(p) <= 365]
    a, b = U(yo)[:10], U(riv)[:10]
    ex = lambda u: (sum(p[10] for p in u), sum(p[14] for p in u) / 100)
    if len(a) >= 6:
        w, e = ex(a)
        if w - e >= 1:
            V.append((1 + (w - e) / 2, f"{N} ha ganado {w} de sus últimos {len(a)}, y las casas esperaban {nf(e)}"))
    if len(b) >= 6:
        w, e = ex(b)
        if e - w >= 1:
            V.append((.9 + (e - w) / 2, f"{R} ha ganado solo {w} de sus últimos {len(b)}, y las casas esperaban {nf(e)}"))
    en = lambda x: [p[10] for p in x["partidos"] if p[12] != "walkover" and 0 <= dias(p) <= 365 and p[3] == sup]
    sa, sb = en(yo), en(riv)
    es = {"hard": "pista dura", "clay": "tierra", "grass": "hierba"}.get(sup, "esta pista")
    if len(sa) >= 8 and len(sb) >= 8 and sum(sa) / len(sa) - sum(sb) / len(sb) >= .1:
        V.append((1.1, f"En {es}, en el último año: {N} {sum(sa)}-{len(sa) - sum(sa)} y {R} {sum(sb)}-{len(sb) - sum(sb)}"))
    w, d = AN.h2h(yo["id"], riv["id"])
    if w > d:
        V.append((.8 + .2 * (w - d), f"Ha ganado {w} de los {w + d} partidos entre los dos desde 2025" if w + d > 1 else f"{N} ganó el único partido entre los dos desde 2025"))
    rc = IN.rivales_comunes(yo, riv, hoy)
    if rc and rc["n"] >= 2 and (rc["dif_juegos"] or 0) >= .06:
        V.append((1.3, f"Contra los {rc['n']} rivales que han tenido en común, {N} ganó un {rc['dif_juegos'] * 100:.0f}% más de juegos"))
    if pr:
        h = (pr["hold_a"], pr["hold_b"])
        if h[l] - h[1 - l] >= .05:
            V.append((1 + (h[l] - h[1 - l]) * 5, f"Por saque y resto, {N} debería mantener su saque más a menudo: {pc(h[l])} contra {pc(h[1 - l])}"))
    pa, pb = PF.presion(yo, hoy), PF.presion(riv, hoy)
    if pa and pb and pa["n"] >= 12 and pb["n"] >= 12:
        k = (pa["salvados"][2] or 0) - (pb["salvados"][2] or 0)
        if k >= .05 and pa["salvados"][1] >= 60 and pb["salvados"][1] >= 60:
            V.append((.7, f"{N} salva el {pc(pa['salvados'][2])} de las bolas de break; {R}, el {pc(pb['salvados'][2])}"))
        k = (pa["convertidos"][2] or 0) - (pb["convertidos"][2] or 0)
        if k >= .05 and pa["convertidos"][1] >= 60 and pb["convertidos"][1] >= 60:
            V.append((.7, f"{N} aprovecha el {pc(pa['convertidos'][2])} de sus bolas de break; {R}, el {pc(pb['convertidos'][2])}"))
    c = IN.cansancio(riv, hoy)
    if c["motivos"]:
        V.append((1, f"{R} llega con carga: {' y '.join(c['motivos'][:2])}"))
    t = CX.tras_llegar_lejos(riv, torneo, sup, hoy)
    if t and t["malo"]:
        V.append((1.2, f"{R} {t['txt']}"))
    m = [x for x in riv.get("mto") or [] if 0 <= (hoy - date.fromisoformat(x[0][:10])).days <= 21]
    if m or any(p[12] == "retirada" and not p[10] and 0 <= dias(p) <= 21 for p in riv["partidos"][:3]):
        V.append((2, f"{R} llega con dudas físicas: se retiró o pidió al médico en las últimas tres semanas"))
    return sorted(V, key=lambda z: -z[0])


def _mercado(mk):
    """Lo que esperan las casas de la duración: (probabilidad de 3 sets, línea de juegos más igualada)."""
    v = [(1 / x[0]) / (1 / x[0] + 1 / x[1]) for x in (mk.get("sets25") or {}).values() if x and x[0] and x[1]]
    t = [(abs(q - .5), ln) for ln, q, _ in (mk.get("alt") or {}).get("t", []) if q]
    return (sum(v) / len(v) if len(v) >= 2 else None), (min(t)[1] if t and min(t)[0] < .12 else None)


def partido(f, pick, movido, hoy=None):
    import analisis as AN
    import contexto as CX
    import estilo as ES
    import info as IN
    mk, r, c = f.get("mk") or {}, f["r"], f["c"]
    hoy = hoy or datetime.fromisoformat(r["startTime"].replace("Z", "+00:00")).date()
    ids = [(r.get(k) or {}).get("playerId") for k in ("player1", "player2")]
    n = [f["A"]["nombre"], f["B"]["nombre"]]
    F = [AN.ficha(i) if i else None for i in ids]
    q, de = (mk["justa"], "cuotas") if mk.get("justa") is not None else (c.get("prob_A"), "datos")
    if q is None:
        return None
    l = 0 if q >= .5 else 1
    p = max(q, 1 - q)
    sx = "mujeres" if r.get("tour") in ("wta", "challenger-women") else "hombres"
    sup = {"carpet": "hard"}.get(r.get("surface"), r.get("surface") or "hard")
    largo = r.get("tour") == "atp" and any(k in f["torneo"].lower() for k in ("australian open", "french open", "wimbledon", "us open")) and "qualif" not in (r.get("tournamentStage") or "").lower()
    pr = None
    if all(F):
        pr = IN.proyeccion(IN.sr_jugador(ids[0], sx, sup), IN.sr_jugador(ids[1], sx, sup), sup, f.get("vel"))
    # --- por dónde puede ir
    G = []
    J, _ = ES.perfiles(hoy.isoformat())
    T = [J.get(i) for i in ids]
    if all(T):
        art = [x["tipo"].split(",")[0].lower() for x in T]
        if art[0] == art[1]:
            G.append(f"Juegan a algo parecido: nuestros datos ven a los dos como «{art[0]}».")
        else:
            G.append(f"Choque de estilos: {n[0]}, «{art[0]}»; {n[1]}, «{art[1]}».")
    if pr:
        h = (pr["hold_a"], pr["hold_b"])
        k = 0 if h[0] >= h[1] else 1
        if min(h) >= .78:
            G.append(f"Deberían mandar los saques: {n[0]} mantendría el suyo el {pc(h[0])} de las veces y {n[1]} el {pc(h[1])}. Pocas roturas, y una puede decidir el set.")
        elif abs(h[0] - h[1]) >= .05:
            G.append(f"{n[k]} debería sufrir menos con su saque ({pc(h[k])} de juegos ganados contra {pc(h[1 - k])}). {n[1 - k]} necesita empezar sirviendo bien para no ir a remolque.")
        elif max(h) <= .7:
            G.append(f"Habrá roturas por los dos lados: {n[0]} mantendría su saque el {pc(h[0])} de las veces y {n[1]} el {pc(h[1])}. Un break de ventaja no cerrará el set.")
        else:
            G.append(f"Parecidos al saque: {n[0]} lo mantendría el {pc(h[0])} de las veces y {n[1]} el {pc(h[1])}.")
    t3, ln = (None, None) if largo else _mercado(mk)
    if t3 is not None or ln:
        x = []
        if t3 is not None:
            x.append(f"que se vaya a tres sets el {pc(t3)} de las veces")
        if ln:
            x.append(f"unos {nf(ln)} juegos")
        G.append(f"Las casas esperan {' y '.join(reversed(x))}.")
    S = [CX.perfil_sets(x, hoy) if x else None for x in F]
    if all(S):
        gg = [(s["s1g"][0] / s["s1g"][1] if s["s1g"][1] >= 8 else None, s["s1p"][0] / s["s1p"][1] if s["s1p"][1] >= 8 else None) for s in S]
        k = l
        if gg[1 - l][1] is not None and gg[1 - l][1] <= .2:
            s = S[1 - l]["s1p"]
            G.append(f"El primer set pesa mucho: cuando {n[1 - l]} lo pierde, solo remonta {s[0]} de {s[1]}.")
        elif gg[k][1] is not None and gg[k][1] >= .35:
            s = S[k]["s1p"]
            G.append(f"Perder el primer set no le hunde: {n[k]} ha remontado {s[0]} de {s[1]} en el último año.")
        elif gg[k][0] is not None and gg[k][0] >= .85:
            s = S[k]["s1g"]
            G.append(f"Si {n[k]} gana el primer set, suele cerrarlo: {s[0]} de {s[1]} en el último año.")
    # --- por qué y qué va en contra
    pro = _datos(l, n, F, None, sx, sup, hoy, pr, f["torneo"]) if all(F) else []
    con = _datos(1 - l, n, F, None, sx, sup, hoy, pr, f["torneo"]) if all(F) else []
    mv = movido(mk) * (1 if l == 0 else -1)
    if mv >= 2:
        pro.insert(0, (2, f"Las cuotas se han movido hacia {n[l]} {nf(mv)} puntos desde que abrieron"))
    elif mv <= -2:
        con.insert(0, (2, f"Las cuotas se han movido hacia {n[1 - l]} {nf(-mv)} puntos desde que abrieron"))
    por, contra = [x for _, x in pro[:3]], [x for _, x in con[:2]]
    if all(F):
        ult = [(hoy - date.fromisoformat(x["partidos"][0][0])).days if x.get("partidos") else None for x in F]
        if all(u is not None and u >= 21 for u in ult):
            contra.append(f"Los dos llevan parados un tiempo en nuestros datos ({ult[0]} y {ult[1]} días): cuesta saber cómo llegan")
        else:
            for k, u in enumerate(ult):
                if u is not None and u >= 60:
                    contra.append(f"{n[k]} vuelve tras {u} días sin partidos en nuestros datos")
        for k, x in enumerate(F):
            m = sum(1 for z in x["partidos"] if (hoy - date.fromisoformat(z[0])).days <= 365)
            if m < 15:
                contra.append(f"De {n[k]} solo tenemos {m} {'partido' if m == 1 else 'partidos'} en un año: sus números valen menos")
    fz = "sin muchas dudas" if p >= .8 else "con claridad" if p >= .68 else "con algo de ventaja" if p >= .6 else "por poco" if p >= .55 else "casi a cara o cruz"
    out = {"n": n[l], "p": round(p, 3), "de": de, "fz": fz, "g": [x.replace("..", ".") for x in G[:4]], "por": por, "con": contra[:3]}
    # --- cómo encaja la apuesta con ese pronóstico
    if isinstance(pick, list) and pick:
        E = []
        for x in pick:
            if x["fam"] in ("tot", "s25"):
                a = "corto" if x.get("sel") == "under" else "largo"
                t = f"No depende de quién gane, sino de que el partido sea {a}."
            elif x.get("jid") == ids[l]:
                t = "Va con el favorito." if x["fam"] == "ganador" else f"Va con {n[l]}, mi pronóstico." if x["fam"] == "set1" or x.get("lin", 0) > 0 else f"Va con {n[l]}, pero no basta con que gane: tiene que hacerlo con margen."
            elif x["fam"] == "hcp" and x.get("lin", 0) > 0:
                t = f"Veo más probable que gane {n[l]}, pero esta puede salir aunque {n[1 - l]} pierda por poco."
            else:
                t = f"Ojo: va contra mi pronóstico. Veo más probable que gane {n[l]}, pero a esta cuota los números respaldan más a {n[1 - l]}."
            E.append(t.replace("..", "."))
        out["enc"] = E
    return out


def escribir(filas, N, movido):
    out = {}
    for f in filas:
        m = f["r"].get("matchId")
        if not m or not f["r"].get("startTime"):
            continue
        try:
            a = partido(f, N.get(m), movido)
        except Exception as ex:
            print("Aviso argumento:", m, type(ex).__name__, ex)
            continue
        if a:
            out[m] = a
    RUTA.write_text(json.dumps(out, ensure_ascii=False, separators=(",", ":")), encoding="utf-8")
    print(f"Argumentos: {len(out)} partidos")
