"""Con qué mano juega cada jugador (diestro / zurdo).

Fuente: las listas de jugadores de Jeff Sackmann (las mismas que usa Tennis Abstract), en GitHub:
  JeffSackmann/tennis_atp/atp_players.csv y JeffSackmann/tennis_wta/wta_players.csv
Se emparejan con nuestras fichas por apellido + inicial del nombre (y país si hay dudas).
Resultado: datos/manos.json  {id_flashscore: "L" | "R"}. Se rehace como mucho una vez por semana.
Uso: python3 scripts/manos.py [--forzar]
"""
import csv, io, json, sys, unicodedata, urllib.request
from datetime import datetime, timezone
from pathlib import Path

RAIZ = Path(__file__).resolve().parent.parent
SALIDA = RAIZ / "datos" / "manos.json"
FUENTES = {"hombres": "JeffSackmann/tennis_atp", "mujeres": "JeffSackmann/tennis_wta"}


def bajar(repo):
    """Busca en el repositorio el CSV de jugadores (rama por defecto y nombre del fichero) y lo baja."""
    if repo.startswith("file://"):
        with urllib.request.urlopen(repo, timeout=60) as r:
            return r.read().decode("utf-8", "replace")
    def js(url):
        with urllib.request.urlopen(urllib.request.Request(url, headers={"User-Agent": "tenis-elo"}), timeout=60) as r:
            return json.load(r)
    rama = js(f"https://api.github.com/repos/{repo}").get("default_branch", "master")
    arbol = js(f"https://api.github.com/repos/{repo}/git/trees/{rama}")["tree"]
    cand = [x["path"] for x in arbol if x["path"].endswith("players.csv")]
    if not cand:
        raise RuntimeError(f"no hay *players.csv en {repo}@{rama}: {[x['path'] for x in arbol][:15]}")
    url = f"https://raw.githubusercontent.com/{repo}/{rama}/{cand[0]}"
    print("Manos: bajando", url)
    with urllib.request.urlopen(url, timeout=120) as r:
        return r.read().decode("utf-8", "replace")
# país (como lo da Flashscore) -> código IOC, solo para deshacer empates de nombre
IOC = {"Argentina": "ARG", "Australia": "AUS", "Austria": "AUT", "Belgium": "BEL", "Bolivia": "BOL", "Brazil": "BRA", "Bulgaria": "BUL",
       "Canada": "CAN", "Chile": "CHI", "China": "CHN", "Colombia": "COL", "Croatia": "CRO", "Czech Republic": "CZE", "Czechia": "CZE",
       "Denmark": "DEN", "Ecuador": "ECU", "Finland": "FIN", "France": "FRA", "Georgia": "GEO", "Germany": "GER", "Great Britain": "GBR",
       "United Kingdom": "GBR", "Greece": "GRE", "Hungary": "HUN", "India": "IND", "Israel": "ISR", "Italy": "ITA", "Japan": "JPN",
       "Kazakhstan": "KAZ", "Korea": "KOR", "South Korea": "KOR", "Mexico": "MEX", "Moldova": "MDA", "Netherlands": "NED",
       "New Zealand": "NZL", "Norway": "NOR", "Paraguay": "PAR", "Peru": "PER", "Poland": "POL", "Portugal": "POR", "Romania": "ROU",
       "Russia": "RUS", "Serbia": "SRB", "Slovakia": "SVK", "Slovenia": "SLO", "Spain": "ESP", "Sweden": "SWE", "Switzerland": "SUI",
       "Taiwan": "TPE", "Chinese Taipei": "TPE", "Tunisia": "TUN", "Turkey": "TUR", "Ukraine": "UKR", "USA": "USA",
       "United States": "USA", "Uruguay": "URU", "Belarus": "BLR", "Bosnia and Herzegovina": "BIH", "Cyprus": "CYP",
       "Dominican Republic": "DOM", "Egypt": "EGY", "Estonia": "EST", "Hong Kong": "HKG", "Indonesia": "INA", "Ireland": "IRL",
       "Latvia": "LAT", "Lithuania": "LTU", "Luxembourg": "LUX", "Monaco": "MON", "Morocco": "MAR", "Philippines": "PHI",
       "South Africa": "RSA", "Thailand": "THA", "Uzbekistan": "UZB", "Venezuela": "VEN", "Vietnam": "VIE", "Lebanon": "LBN"}


def norm(t):
    t = unicodedata.normalize("NFD", t or "").encode("ascii", "ignore").decode().lower()
    return " ".join(t.replace("-", " ").replace("'", "").split())


def main():
    forzar = "--forzar" in sys.argv
    if SALIDA.exists() and not forzar:
        try:
            d = json.loads(SALIDA.read_text(encoding="utf-8"))
            if (datetime.now(timezone.utc) - datetime.fromisoformat(d["hora"])).days < 7:
                print("Manos: datos de esta semana, no se rehacen.")
                return
        except Exception:
            pass
    indice = json.load(open(RAIZ / "docs" / "jugadores" / "indice.json", encoding="utf-8"))["jugadores"]
    manos = {}
    for sexo, url in FUENTES.items():
        try:
            texto = bajar(url)
        except Exception as ex:
            print("Aviso manos: no se pudo bajar", url, ex)
            continue
        claves = {}
        for p in csv.DictReader(io.StringIO(texto)):
            h = (p.get("hand") or "").upper()
            if h not in ("L", "R") or not p.get("name_last"):
                continue
            k = (norm(p["name_last"]), norm(p.get("name_first"))[:1])
            claves.setdefault(k, []).append((h, p.get("ioc"), p.get("dob") or ""))
        n = 0
        for fila in indice:
            pid, nombre, pais, sx = fila[0], fila[1], fila[2], fila[3]
            if sx != sexo or " " not in nombre:
                continue
            tok = nombre.split()
            ini_i = next((i for i, t in enumerate(tok) if t.endswith(".") and len(t) <= 3), None)
            if not ini_i:
                continue
            ape, ini = " ".join(tok[:ini_i]), tok[ini_i]
            cand = claves.get((norm(ape), norm(ini)[:1]))
            if not cand:
                continue
            if len(cand) > 1:
                c2 = [c for c in cand if c[1] == IOC.get(pais)]
                if len(c2) >= 1:
                    cand = sorted(c2, key=lambda c: c[2], reverse=True)  # el más joven, si quedan varios del mismo país
                elif len({c[0] for c in cand}) > 1:
                    continue  # nombre repetido con manos distintas: mejor no adivinar
            manos[pid] = cand[0][0]
            n += 1
        print(f"Manos {sexo}: {n} jugadores emparejados")
    if manos:
        SALIDA.write_text(json.dumps({"hora": datetime.now(timezone.utc).isoformat(), "manos": manos}), encoding="utf-8")
        print(f"Manos guardadas: {len(manos)} ({sum(1 for v in manos.values() if v == 'L')} zurdos)")


if __name__ == "__main__":
    main()
