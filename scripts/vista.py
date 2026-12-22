"""Piezas visuales de la pantalla de partido: iconos, filas que se despliegan, accesos y pista de la cabecera."""
import html
import re

ICONOS = {
    "cuota": "M4 17l5-6 4 3 7-9M15 5h5v5", "casas": "M4 10h16M5 10l1.5-5h11L19 10M6 10v9h12v-9M10 19v-5h4v5", "lista": "M5 6h14M5 12h14M5 18h14",
    "vivo": "M12 12h.01M8.5 8.5a5 5 0 0 0 0 7M15.5 8.5a5 5 0 0 1 0 7M5.6 5.6a9 9 0 0 0 0 12.8M18.4 5.6a9 9 0 0 1 0 12.8",
    "perfil": "M12 3l8 6-3 10H7L4 9zM12 8l4 3-1.5 4h-5L8 11z", "subida": "M5 19V11M12 19V5M19 19v-5", "diana": "M12 4a8 8 0 1 0 0 16 8 8 0 0 0 0-16zM12 9a3 3 0 1 0 0 6 3 3 0 0 0 0-6z",
    "presion": "M5 17a8 8 0 1 1 14 0M12 14l4-5", "sets": "M4 6h16v12H4zM12 6v12M4 12h16", "cara": "M8 7a3 3 0 1 0 0 6 3 3 0 0 0 0-6zM16 7a3 3 0 1 0 0 6 3 3 0 0 0 0-6zM3 19c.500-3 2.5-4 5-4s4 1 4 4M12 19c0-3 1.5-4 4-4s4.5 1 5 4",
    "bola": "M12 4a8 8 0 1 0 0 16 8 8 0 0 0 0-16zM6.5 6.5c3 3 3 8 0 11M17.5 6.5c-3 3-3 8 0 11", "comun": "M9 7a5 5 0 1 0 0 10A5 5 0 0 0 9 7zM15 7a5 5 0 1 0 0 10 5 5 0 0 0 0-10z",
    "semana": "M5 6h14v14H5zM5 10h14M9 4v4M15 4v4", "sitio": "M12 21c4-5 6-8 6-11a6 6 0 0 0-12 0c0 3 2 6 6 11zM12 8a2 2 0 1 0 0 4 2 2 0 0 0 0-4z",
    "pila": "M4 8h14v8H4zM20 11v2M7 11v2M10 11v2", "meta": "M6 21V4h11l-2 4 2 4H6", "libro": "M5 5h6l1 1 1-1h6v13h-6l-1 1-1-1H5zM12 6v13", "calc": "M6 4h12v16H6zM9 8h6M9 12h.01M12 12h.01M15 12h.01M9 16h.01M12 16h.01M15 16h.01",
    "enlace": "M10 14l9-9M14 5h5v5M18 13v6H5V6h6", "resumen": "M4 5h7v7H4zM13 5h7v4h-7zM13 11h7v8h-7zM4 14h7v5H4z", "jugador": "M12 5a3.5 3.5 0 1 0 0 7 3.5 3.5 0 0 0 0-7zM5 20c.600-4 3.4-5 7-5s6.4 1 7 5",
}
e = html.escape
nf = lambda x, d=2: f"{x:.{d}f}".replace(".", ",")


def sprite():
    return "<svg width='0' height='0' style='position:absolute' aria-hidden='true'>" + "".join(
        f"<symbol id='i-{k}' viewBox='0 0 24 24'><path d='{d}'/></symbol>" for k, d in ICONOS.items()) + "</svg>"


def ico(k):
    return f"<svg class='ic' aria-hidden='true'><use href='#i-{k}'/></svg>"


def sin_titulo(h):
    """Quita el primer título del bloque: ya lo lleva la fila."""
    return re.sub(r"<h4>.*?</h4>", "", h, count=1, flags=re.S)


def fila(clave, icono, titulo, resumen, cuerpo, abierta=False):
    """Un tema del partido: icono, título y la respuesta corta; al tocar salen todos los datos."""
    if not cuerpo:
        return ""
    return (f"<details class='sx' data-k='{clave}'{' open' if abierta else ''}><summary>{ico(icono)}<span class='sxt'><b>{titulo}</b>"
            f"{f'<small>{resumen}</small>' if resumen else ''}</span></summary><div class='sxb'>{sin_titulo(cuerpo)}</div></details>")


def acceso(tab, clave, icono, etiqueta, valor, detalle=""):
    """Cuadro del resumen que lleva a su tema."""
    if not valor:
        return ""
    return f"<button type='button' class='tl2' data-ir='{tab}|{clave}'>{ico(icono)}<span>{etiqueta}</span><b>{valor}</b>{f'<small>{detalle}</small>' if detalle else ''}</button>"


PISTA = ("<svg class='cort' viewBox='0 0 390 170' preserveAspectRatio='none' aria-hidden='true'><path vector-effect='non-scaling-stroke' "
         "d='M14 12H376V158H14zM14 30H376M14 140H376M104 30V140M286 30V140M104 85H286'/><path class='red' vector-effect='non-scaling-stroke' d='M195 4V166'/></svg>")


def sup_clase(sup):
    s = (sup or "").lower()
    return "cub" if "cubierta" in s else "tie" if "tierra" in s else "hie" if "hierba" in s else "dur"


def pastillas(casas, lado, minima):
    """Lo que paga cada una de tus casas a ese jugador: en verde las que llegan a la mínima. Winamax siempre sale."""
    v = sorted(((c, x[lado]) for c, x in casas.items() if x and x[lado]), key=lambda x: (x[0] != "Winamax", -x[1]))
    if not any(c == "Winamax" for c, _ in v):
        v.insert(0, ("Winamax", None))
    return "<div class='pas'>" + "".join(
        f"<span class='{'si' if o and minima and o >= minima - 1e-9 else 'nd' if not o else ''}'>{e(c)} <b>{nf(o) if o else 'míralo'}</b></span>" for c, o in v) + "</div>"
