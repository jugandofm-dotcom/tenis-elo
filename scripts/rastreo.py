"""Entre mirada y mirada del vigía, sigue a Pinnacle gratis (PinnFeed) cada 2,5 minutos o más.

Cuando Pinnacle se mueve 1,5 puntos o más desde la última vez que miramos TUS casas, termina y pide una mirada (TOCA pin):
así solo se paga a Apify cuando hay algo que buscar. Si PinnFeed falla o no trae nuestros partidos, se comporta como antes
(TOCA extra cada 14 minutos con partidos a 3 h o menos).
Uso: python scripts/rastreo.py <hora de fin en segundos unix>. Imprime TOCA pin | TOCA bet | TOCA guarda | TOCA extra | NADA.
"""
import json
import os
import sys
import time
from datetime import datetime, timezone
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent))
import pinnfeed as PF  # noqa: E402
import vigia as V  # noqa: E402

TMP = Path(os.environ.get("RASTREO_TMP", "/tmp"))
MEMO, TOCA = TMP / "rastreo.json", TMP / "rastreo_toca.json"
HORAS, SALTO, SEPARA, TOPE_DIA = 16, 1.5, 300, 930


def _lee(p, d):
    try:
        return json.loads(p.read_text(encoding="utf-8"))
    except (OSError, ValueError):
        return d


def prob(g):
    return (1 / g[0]) / (1 / g[0] + 1 / g[1])


def movidos(base, pins, cerca, ts):
    """Partidos en los que Pinnacle se ha movido SALTO puntos o más desde la base y la cuota del que sube es apostable."""
    out = []
    for m, g in pins.items():
        p, b = prob(g), base.get(m)
        if not b:
            base[m] = [p, ts]
            continue
        d = (p - b[0]) * 100
        lado = 0 if d > 0 else 1
        if abs(d) >= SALTO and 1.25 <= g[lado] <= 4.2 and m in cerca:
            out.append({"mid": m, "lado": lado, "pts": round(abs(d), 1), "p": round(p if lado == 0 else 1 - p, 4), "min": round((ts - b[1]) / 60)})
    return out


def main(fin, ahora=time.time, duerme=time.sleep):
    M = _lee(MEMO, {"base": {}, "mirada": 0, "ciega": ahora()})
    TOCA.unlink(missing_ok=True)
    usadas, fallos, pf = 0, 0, bool(os.environ.get("PINNFEED_KEY"))
    if pf:
        try:
            usadas = (PF._get("account").get("usage") or {}).get("restRequestsToday") or 0
        except Exception as ex:  # noqa: BLE001
            print("Rastreo: no pude leer el uso de PinnFeed:", type(ex).__name__)

    def sale(que):
        MEMO.write_text(json.dumps(M), encoding="utf-8")
        print(que, flush=True)

    while True:
        ts = ahora()
        if ts >= fin:
            return sale("NADA")
        dt = datetime.fromtimestamp(ts, timezone.utc)
        cerca = V.proximos(dt, HORAS)
        if not cerca:
            return sale("NADA")
        espera, cubre = 150, 0
        if pf and fallos < 3 and usadas < TOPE_DIA:
            try:
                evs = PF.eventos()
                pag = max(1, -(-len(evs) // 200))
                usadas += pag
                espera = max(150, 120 * pag)   # con más páginas, menos veces: nunca más de 720 al día
                pins = PF.cruza(evs, cerca)
                cubre, fallos = len(pins) / len(cerca), 0
                if PF.vale():   # bet365 sigue a Pinnacle con horas de retraso: se busca en cada vuelta
                    try:
                        import bet365
                        if bet365.foto(cerca, pins, dt):
                            return sale("TOCA guarda")
                        hay = bet365.busca(pins, dt, M.setdefault("bya", []))
                    except Exception as ex:  # noqa: BLE001
                        hay = []
                        print("Rastreo: bet365:", type(ex).__name__, ex)
                    if hay:
                        print("Rastreo: bet365 se ha quedado atrás:", ", ".join(cerca[x["mid"]][1 + x["lado"]] for x in hay))
                        TOCA.write_text(json.dumps(hay), encoding="utf-8")
                        return sale("TOCA bet")
                mv = movidos(M["base"], pins, cerca, ts)
                if mv and ts - M["mirada"] >= SEPARA:
                    print(f"Rastreo: Pinnacle se mueve en {len(mv)} partidos:", ", ".join(f"{cerca[x['mid']][1 + x['lado']]} +{x['pts']}" for x in mv))
                    TOCA.write_text(json.dumps(mv), encoding="utf-8")
                    for m, g in pins.items():   # base nueva: lo que veremos ahora en tus casas
                        M["base"][m] = [prob(g), ts]
                    M["mirada"] = M["ciega"] = ts
                    return sale("TOCA pin")
            except Exception as ex:  # noqa: BLE001
                fallos += 1
                print("Rastreo: PinnFeed no responde:", type(ex).__name__, getattr(ex, "code", ""))
        # miradas a ciegas: cada 14 min como siempre; si Pinnacle cubre casi todo, la mitad (si no se mueve, casi nunca hay nada)
        if ts - M["ciega"] >= (1680 if cubre >= .6 else 840):
            M["ciega"] = ts
            if V.proximos(dt, 3):
                return sale("TOCA extra")
        duerme(min(espera, max(1, fin - ts)))


if __name__ == "__main__":
    main(float(sys.argv[1]))
