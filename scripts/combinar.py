"""Avisos de mercado para el móvil. Se juntan por jugador y solo suenan si alguna de tus casas paga al menos lo que vale la
apuesta ("val"). Tres motivos posibles:
  📉 bajada: el modelo prevé que la cuota baje (m)
  💸 dinero: ya está entrando dinero en él (t, v, d)
  🏷️ precio: una casa se ha quedado atrás o paga más que Pinnacle (r, p, k)
Los que no tienen valor se siguen apuntando en papel, pero no molestan. El id cambia si se suma un motivo: la app vuelve a sonar."""

FAMILIA = {"m": "📉", "t": "💸", "v": "💸", "d": "💸", "r": "🏷️", "p": "🏷️", "k": "🏷️"}
TEXTO = {"📉": "la cuota debería bajar", "💸": "está entrando dinero", "🏷️": "esa casa paga de más"}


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
        mins = [a["min"] for a in g if a["id"].startswith("m-")] or [a["min"] for a in g if a.get("min")]
        mn = f" · Entra solo a {max(mins):.2f}".replace(".", ",") + " o más" if mins else ""
        cu = f"{mejor['cuota']:.2f}".replace(".", ",")
        out.append({"id": f"c-{mid}-{len(fam)}-{jug}", "inicio": g[0]["inicio"], "titulo": f"{''.join(fam)} {jug} a {cu} en {mejor['casa']}",
                    "texto": (" y ".join(TEXTO[x] for x in fam)).capitalize() + mn + (f" · {g[0]['partido']}" if g[0].get("partido") else "")})
    return out + sueltos
