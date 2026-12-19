"""Junta los avisos de mercado del mismo jugador en uno solo con 🔥 según cuántos tipos distintos coinciden.
Tipos: ⏱️ empieza a entrar dinero (t, v), 🐢 casa rezagada (r), 💡 paga más que Pinnacle (p), 💸 dinero fuerte (d).
El id cambia cuando sube el número de avisos, así la app vuelve a sonar si la jugada se refuerza."""


def vale(rank, superficie):
    """Según 2 años de datos, el dinero que entra solo acierta con jugadores top 250 y fuera de hierba."""
    try:
        return 0 < int(rank) <= 250 and superficie != "grass"
    except (TypeError, ValueError):
        return False


def extra(p_lado, superficie):
    """🔥 de más: el dinero entra en el favorito o en pista dura (donde más acertó)."""
    return (p_lado or 0) >= 0.5 or superficie == "hard"


def combinar(lista):
    grupos, sueltos = {}, []
    for a in lista:
        if a.get("mid") and a.get("jug"):
            grupos.setdefault((a["mid"], a["jug"]), []).append(a)
        else:
            sueltos.append(a)
    out = []
    for (mid, jug), g in grupos.items():
        tipos = {a["id"].split("-")[0].replace("v", "t") for a in g}
        n = len(tipos)
        fuego = min(n + any(a.get("extra") for a in g), 3)
        vistos, partes = set(), []
        for a in g:
            t = a["id"].split("-")[0].replace("v", "t")
            if t not in vistos:
                vistos.add(t)
                partes.append(a["titulo"])
        mins = [a["min"] for a in g if a.get("min")]
        mn = f" · Entra solo a {max(mins):.2f}".replace(".", ",") + " o más" if mins else ""
        out.append({"id": f"c-{mid}-{n}-{jug}", "inicio": g[0]["inicio"],
                    "titulo": f"{jug}: {n} aviso{'s' if n > 1 else ''} a favor {'🔥' * fuego}",
                    "texto": " · ".join(partes) + (" · 🔥 extra: favorito o pista dura" if fuego > min(n, 3) else "") + mn + (f" — {g[0]['partido']}" if g[0].get("partido") else "")})
    return out + sueltos
