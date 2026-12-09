# tenis-elo

Modelo Elo propio para calcular cuotas de valor en tenis (ATP, Challenger, WTA y WTA 125).

## Qué hay aquí

| Carpeta | Contenido |
|---|---|
| `datos/partidos/` | Resultados de cada mes (`AAAA-MM.csv`) con estadísticas de saque y cuotas de cierre. Se actualiza solo cada día. |
| `scripts/descargar.py` | Descarga los resultados de los últimos 3 días desde Apify (Flashscore) y los añade sin duplicar. |
| `.github/workflows/` | Las tareas automáticas que GitHub ejecuta cada día. |

## Cómo funciona la descarga

- Cada día a las 06:23 (hora de España) GitHub ejecuta `descargar.py`.
- Pide los últimos 3 días, así un día fallido no deja huecos (la fuente solo llega a 7 días atrás).
- Si falla tres veces seguidas, GitHub envía un correo de aviso.
- Coste aproximado: unos céntimos al mes del crédito gratuito de Apify.
- La clave de Apify está guardada cifrada como secreto `APIFY_TOKEN`, nunca en el código.

## Columnas de los resultados

Formato parecido al de Jeff Sackmann: `w_` son las estadísticas del ganador y `l_` las del perdedor
(`svpt` puntos al saque, `1stIn` primeros saques dentro, `1stWon`/`2ndWon` puntos ganados con 1.º/2.º saque,
`SvGms` juegos al saque, `bpSaved`/`bpFaced` bolas de break salvadas/enfrentadas).
`estado` puede ser `completo`, `retirada` o `walkover`.
