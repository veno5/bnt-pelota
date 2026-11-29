"""Publica los resultados oficiales finalizados y conserva las ediciones anteriores."""
import json
import re
from datetime import datetime, timedelta
from html import escape
from pathlib import Path
from urllib.parse import urlencode, quote
from urllib.request import urlopen
from zoneinfo import ZoneInfo

PUBLIC = Path(__file__).resolve().parents[1] / "public"
ARCHIVE = PUBLIC / "jornadas"
DOMAIN = "https://bnt-pelota.pages.dev"
RD = ZoneInfo("America/Santo_Domingo")
MONTHS = "enero febrero marzo abril mayo junio julio agosto septiembre octubre noviembre diciembre".split()
NAMES = { "Aguilas Cibaenas": "Águilas Cibaeñas" }
EDITORIAL = {
    "2026-11-28": ("Tres derrotas arriba dejan la punta compartida",
        "Licey y Estrellas entraron con 19–13 y ambos perdieron. El Escogido tenía la oportunidad de alcanzarlos, pero cayó ante las Águilas. Así, los dos líderes terminaron con 19–14 y los Leones con 18–15, a un juego. El resultado más apretado fue el de La Romana: los Toros remontaron un 0–2, empataron en el quinto y tomaron la ventaja definitiva en el séptimo."),
    "2026-11-27": ("Licey alcanza a las Estrellas en la cima",
        "Después de la jornada del miércoles, las Estrellas tenían un triunfo más que el Licey. El viernes cambiaron dos cosas a la vez: los Toros derrotaron a las Estrellas y los Tigres resolvieron temprano frente a los Gigantes. El resultado combinado dejó a verdes y azules con idéntico 19–13. Escogido quedó a un juego de ambos tras borrar una desventaja de tres carreras en Santiago."),
    "2026-11-25": ("Las Estrellas abren distancia en un duelo directo",
        "El 14–3 sobre Licey tuvo valor doble en la pelea por la punta: al cierre, los verdes tenían 19 victorias y los azules 18, ambos con 31 partidos disputados. El encuentro quedó cuesta arriba para Licey antes de su primera carrera: las Estrellas anotaron cuatro en la segunda entrada, dos en la tercera y dos más en la cuarta. El otro extremo de la jornada fue el 3–1 de los Gigantes, que sostuvieron la ventaja desde el segundo episodio.")
}

def fecha(value):
    year, month, day = map(int, value.split("-"))
    return f"{day} de {MONTHS[month-1]} de {year}"

def name(side):
    raw = side["team"]["name"]
    return escape(NAMES.get(raw, raw))

def page(title, body):
    return f'''<!doctype html><html lang="es-DO"><head><meta charset="utf-8"><meta name="viewport" content="width=device-width, initial-scale=1"><title>{title} | BNT Pelota Dominicana</title><link rel="stylesheet" href="/jornadas/lectura.css"></head><body class="pagina"><main class="lectura"><nav><a href="/">BNT Pelota Dominicana</a><a href="/jornadas/">Jornadas anteriores</a></nav>{body}<nav><a href="/#posiciones">Posiciones</a><a href="/#calendario">Calendario</a><a href="/guia-pelota.html">Guía de béisbol</a></nav></main></body></html>'''

def game_text(g):
    away, home = [g["teams"][key] for key in ("away","home")]
    score = f'{name(away)} {away["score"]} · {name(home)} {home["score"]}'
    winner = "away" if away["score"] > home["score"] else "home"
    other = "home" if winner == "away" else "away"
    totals = {"away":0, "home":0}
    swing = None
    deficit = 0
    for inning in g.get("linescore", {}).get("innings", []):
        for side in ("away", "home"):
            previous = totals[winner] - totals[other]
            runs = inning.get(side, {}).get("runs") or 0
            totals[side] += runs
            margin = totals[winner] - totals[other]
            deficit = max(deficit, -margin)
            if previous <= 0 < margin:
                half = "alta" if side == "away" else "baja"
                swing = f'la {half} de la entrada {inning["num"]}'
    detail = ""
    if swing and totals == {"away":away["score"], "home":home["score"]}:
        team = name(g["teams"][winner])
        comeback = f"Tras estar abajo por {deficit}, " if deficit else ""
        detail = f"{comeback}{team} tomó la ventaja definitiva en {swing}."
    return score, detail

def write_day(day, games):
    scores = [game_text(game) for game in games]
    closest = min(games, key=lambda g: abs(g["teams"]["away"]["score"]-g["teams"]["home"]["score"]))
    title, lead = EDITORIAL.get(day, (f"Jornada del {fecha(day)}", "El menor margen entre los partidos finalizados de la fecha se dio en este encuentro: "+game_text(closest)[0]+"."))
    parts = []
    for game, (score, detail) in zip(games, scores):
        parts.append(f'<section><h2>{score}</h2><p>{detail}</p><small>{escape(game["venue"]["name"])} · <a href="https://www.mlb.com/gameday/{int(game["gamePk"])}">Ficha MLB</a></small></section>')
    url = DOMAIN + "/jornadas/" + day + "/"
    share = "https://wa.me/?text=" + quote(title+" "+url, safe="")
    body = f'<small>La jornada BNT · {fecha(day)}</small><h1>{title}</h1><p>{lead}</p>{"".join(parts)}<p><small>Resultados y entradas: MLB Stats API. Solo se incluyen encuentros finalizados.</small></p><a href="{share}">Compartir por WhatsApp</a>'
    dest = ARCHIVE/day
    dest.mkdir(exist_ok=True)
    (dest/"index.html").write_text(page(title, body))
    return title, lead, scores

def render(data, now):
    today = now.date().isoformat()
    editions = {}
    upcoming = []
    for entry in data["dates"]:
        day = entry["date"]
        games = entry["games"]
        finals = [g for g in games if g["status"]["detailedState"] in ("Final","Game Over","Completed Early") and all(isinstance(t.get("score"), int) for t in g["teams"].values())]
        if finals and day <= today:
            editions[day] = write_day(day, finals)
        for game in games:
            start = datetime.fromisoformat(game["gameDate"].replace("Z","+00:00")).astimezone(RD)
            if start > now and game["status"]["abstractGameState"] == "Preview":
                upcoming.append((start,game))
    dates = sorted((p.parent.name for p in ARCHIVE.glob("????-??-??/index.html")), reverse=True)
    if not dates or dates[0] not in editions:
        raise ValueError("La fuente no confirmó la edición más reciente; se conserva la publicación anterior.")
    latest = dates[0]
    title, lead, scores = editions[latest]
    links = []
    for d in dates:
        article = (ARCHIVE/d/"index.html").read_text()
        headline = re.search(r'<h1>(.*?)</h1>',article).group(1)
        links.append(f'<li><small>{fecha(d)}</small><br><a href="/jornadas/{d}/">{headline}</a></li>')
    (ARCHIVE/"index.html").write_text(page("Jornadas anteriores", '<h1>Jornadas anteriores</h1><ul>'+''.join(links)+'</ul>'))
    schedule = ""
    if upcoming:
        upcoming.sort(key=lambda item:item[0])
        first = upcoming[0][0].date()
        lines = [f'<li>{name(g["teams"]["away"])} en {name(g["teams"]["home"])} · {start:%H:%M}</li>' for start,g in upcoming if start.date()==first]
        schedule = f'<h2>En calendario · {fecha(first.isoformat())}</h2><small>Hora de República Dominicana</small><ul>{"".join(lines)}</ul>'
    block = f'<small>Última jornada confirmada · {fecha(latest)}</small><h2>{title}</h2><p>{lead}</p><ul>'+''.join(f'<li>{score}</li>' for score,_ in scores)+f'</ul><a href="/jornadas/{latest}/">Leer el análisis por partido</a>{schedule}<p><small>Consulta de MLB Stats API: {fecha(today)}, {now:%H:%M} (RD).</small></p>'
    index = PUBLIC/"index.html"
    index.write_text(re.sub(r'<!--jornada-->.*?<!--fin-jornada-->', lambda _: '<!--jornada-->'+block+'<!--fin-jornada-->',index.read_text(),flags=re.S))
    sitemap = PUBLIC/"sitemap.xml"
    base = re.sub(r'\s*<url><loc>https://bnt-pelota.pages.dev/jornadas/.*?</url>', '', sitemap.read_text(),flags=re.S)
    base = re.sub(r'(<loc>https://bnt-pelota.pages.dev/</loc><lastmod>).*?(</lastmod>)',lambda m:m[1]+today+m[2],base)
    urls = ["/jornadas/"] + [f"/jornadas/{d}/" for d in dates]
    sitemap.write_text(base.replace("</urlset>",''.join(f'  <url><loc>{DOMAIN}{p}</loc></url>\n' for p in urls)+'</urlset>'))

if __name__ == "__main__":
    now = datetime.now(RD)
    known = sorted(p.parent.name for p in ARCHIVE.glob("????-??-??/index.html"))
    start = min(known[-1], (now.date()-timedelta(days=7)).isoformat()) if known else "2026-11-25"
    query = urlencode(dict(sportId=17, leagueId=131,startDate=start,endDate=(now.date()+timedelta(days=7)).isoformat(),hydrate="linescore"))
    with urlopen("https://statsapi.mlb.com/api/v1/schedule?"+query,timeout=45) as response:
        render(json.load(response),now)
