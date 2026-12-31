"""Lee los cuadros oficiales en PDF (protennislive.com para ATP y Challenger, wtafiles.wtatennis.com para WTA y WTA 125)."""
import re
import subprocess

from ranking import llano

MARCAS = r"(?:Q|WC|LL|PR|SE|S|NG|JR|JE|CO|ALT|Alt|A|ITF|JA|SR|AL|W|L|P|AC|AP|CC|TE)"
NOMBRE = re.compile(rf"^\s*(\d{{1,3}})\s+(?:({MARCAS})(?=[\s\d])\s*)?(?:(\d{{1,2}})\s+)?(?:({MARCAS})\s+)?(\S.*)$")
FECHAS = re.compile(r"(\d{1,2})\s+([A-Z][a-z]+)\s+[—–-]|([A-Z][a-z]+)\s+(\d{1,2})(?:,?\s*\d{4})?\s*[—–-]")


def texto(ruta):
    return subprocess.run(["pdftotext", "-layout", str(ruta), "-"], capture_output=True, timeout=60).stdout.decode("utf-8", "ignore")


def lee(t):
    """{"titulo", "ciudad", "fechas", "cuadro": [((APELLIDO, Nombre) | "bye" | "q", cabeza de serie, marca)]} o None si no es un cuadro entero.
    El cuadro va en orden: 1 juega con 2, el ganador con el de 3-4, etc."""
    L = [x for x in t.replace("\f", "\n").split("\n")]
    cab = [x.strip() for x in L if x.strip()][:7]
    f = next((i for i, x in enumerate(cab) if FECHAS.search(x)), None)
    if f is None or f < 1:
        return None
    cab = [cab[0], cab[f - 1], cab[f]]
    F, sig = {}, 1
    for x in L:
        m = NOMBRE.match(x)
        if not m or int(m[1]) != sig:
            continue
        r = re.split(r"\s{2,}", m[5].strip())[0]
        if re.match(r"(?i)bye\b", r):
            n = "bye"
        elif re.match(r"(?i)(qualifier|lucky|q/ll|special exempt|tba|tbd|to be)", r):
            n = "q"
        elif "," in r and r.split(",")[0].upper() == r.split(",")[0]:
            ap, nom = r.split(",", 1)
            n = (ap.strip().lstrip("0123456789"), re.sub(r"(^|\s+)[A-Z]{3}$", "", nom.strip()).replace("…", "").strip())
        elif "…" in r and r.split("…")[0].upper() == r.split("…")[0]:
            n = (r.split("…")[0].strip() + "…", "")
        else:
            continue
        pegado = re.match(r"\d{1,2}(?=[A-Z])", r)   # «1ZVEREV, Alexander»: el número de cabeza de serie pegado al apellido
        F[sig] = (n, int(m[3] or pegado[0]) if m[3] or pegado else None, m[2] or m[4] or "")
        sig += 1
    n = len(F)
    if n not in (8, 16, 32, 64, 128):
        return None
    return {"titulo": cab[0], "ciudad": cab[1], "fechas": cab[2], "cuadro": [F[i + 1] for i in range(n)]}


class Nombres:
    """(APELLIDO, Nombre) del cuadro -> nuestro jugador. `J`: [(id, "Apellido N.", último partido)]"""

    def __init__(s, J):
        s.J = []
        for j, n, u in J:
            w = n.split()
            k = next((i for i, x in enumerate(w) if i and x.endswith(".")), len(w))
            s.J.append((llano(" ".join(w[:k])).split(), llano(" ".join(w[k:]).replace("-", " ")).split(), j, u))

    def busca(s, ap, nom):
        corta, A, N = ap.endswith("…"), llano(ap.rstrip("…")).split(), llano(nom.replace("-", " ")).split()
        c = []
        for a, ini, j, u in s.J:
            if corta:
                x, y = " ".join(A), " ".join(a)
                if not (y.startswith(x) or x.startswith(y)):
                    continue
                p = 3
            elif a == A:
                p = 3
            elif a and A and (a == A[:len(a)] or a == A[-len(a):] or A == a[:len(A)] or A == a[-len(A):] or "".join(a) == "".join(A)):
                p = 2
            else:
                continue
            if N and ini:
                if not N[0].startswith(ini[0]) and not ini[0].startswith(N[0]):
                    if any(x.startswith(i) for x in N for i in ini):   # a veces usan el segundo nombre: «Vallejo D.» es Adolfo Daniel
                        c.append((p - 2, u or "", j))
                    continue
                p += .5 * len(ini[0]) + (.4 if len(ini) > 1 and len(N) > 1 and N[1].startswith(ini[1]) else -.2 if (len(ini) > 1) != (len(N) > 1) else 0)
            c.append((p, u or "", j))
        c.sort(reverse=True)
        return c[0][2] if c else None


def wikipedia(w):
    """Cuadro de un Grand Slam (128) a partir del texto de su página de Wikipedia. Mismo formato que `lee`."""
    F = []
    for sec in re.split(r"\{\{\s*16TeamBracket", w)[1:]:
        for i in range(1, 17):
            m = re.search(rf"\|\s*RD1-team{i:02d}\s*=([^\n]*)", sec)
            c = re.search(rf"\|\s*RD1-seed{i:02d}\s*=([^\n]*)", sec)
            if not m:
                return None
            k = re.search(r"\[\[([^\]|]+)(?:\|([^\]]+))?\]\]", m[1])
            c = re.sub(r"[^\w]", " ", c[1] if c else "").split()
            if k:
                todo = re.sub(r"\s*\(.*?\)", "", k[1]).strip()
                ap = (k[2] or todo).strip().split(" ", 1)[-1]
                n = (ap, todo)
            else:
                n = "q"
            F.append((n, next((int(x) for x in c if x.isdigit()), None), next((x for x in c if not x.isdigit()), "")))
    return F if len(F) == 128 and sum(not isinstance(x[0], str) for x in F) >= 90 else None
