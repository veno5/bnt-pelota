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
    "2026-12-21": ("Escogido se afirma en segundo y Licey gana el duelo directo",
        "El Escogido anotó cinco veces en el segundo y venció 8–5 a las Águilas para quedar con 27–22, un triunfo por delante del Licey. Los Tigres vencieron a las Estrellas, que siguieron en la cima con 29–20. En La Romana, los Toros decidieron el juego con ocho carreras en el quinto y ganaron 12–2 a los Gigantes."),
    "2026-11-28": ("Tres derrotas arriba dejan la punta compartida",
        "Licey y Estrellas entraron con 19–13 y ambos perdieron. El Escogido tenía la oportunidad de alcanzarlos, pero cayó ante las Águilas. Así, los dos líderes terminaron con 19–14 y los Leones con 18–15, a un juego. El resultado más apretado fue el de La Romana: los Toros remontaron un 0–2, empataron en el quinto y tomaron la ventaja definitiva en el séptimo."),
    "2026-11-27": ("Licey alcanza a las Estrellas en la cima",
        "Después de la jornada del miércoles, las Estrellas tenían un triunfo más que el Licey. El viernes cambiaron dos cosas a la vez: los Toros derrotaron a las Estrellas y los Tigres resolvieron temprano frente a los Gigantes. El resultado combinado dejó a verdes y azules con idéntico 19–13. Escogido quedó a un juego de ambos tras borrar una desventaja de tres carreras en Santiago."),
    "2026-11-25": ("Las Estrellas abren distancia en un duelo directo",
        "El 14–3 sobre Licey tuvo valor doble en la pelea por la punta: al cierre, los verdes tenían 19 victorias y los azules 18, ambos con 31 partidos disputados. El encuentro quedó cuesta arriba para Licey antes de su primera carrera: las Estrellas anotaron cuatro en la segunda entrada, dos en la tercera y dos más en la cuarta. El otro extremo de la jornada fue el 3–1 de los Gigantes, que sostuvieron la ventaja desde el segundo episodio.")
}
CRONICAS = {
    851419: "Rainer Núñez abrió el marcador con un jonrón solitario en el tercero. Los Toros pasaron de 2–0 a 10–0 en un quinto episodio de ocho carreras. Ismael Alcántara conectó dos dobles productores en esa entrada y terminó con tres imparables y tres remolcadas. Thayron Liranzo también bateó tres hits y cerró la cuenta de los Toros con un jonrón en el sexto.",
    851535: "Un rodado de Franchy Cordero empujó la primera de cinco carreras del Escogido en el segundo. Cordero conectó un jonrón de dos carreras en el tercero y remolcó otra con un sencillo en el séptimo, para sumar cuatro impulsadas. Las Águilas redujeron la distancia a 7–4 en el sexto, pero el sencillo de Cordero amplió el margen antes de la última carrera de Santiago.",
    851442: "Korey Lee rompió el 0–0 con un sencillo en el quinto. La entrada terminó con siete carreras del Licey, entre ellas dos en un doble de Gustavo Núñez y tres en otro de Ronny Mauricio. Ambos equipos conectaron ocho hits. La diferencia estuvo en el racimo del quinto, pues las Estrellas anotaron una en el sexto y otra en el octavo.",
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
    if away["score"] == home["score"]:
        return score, ""
    winner = "away" if away["score"] > home["score"] else "home"
    other = "home" if winner == "away" else "away"
    totals = {"away":0, "home":0}
    swing = None
    biggest = (0, None)
    deficit = 0
    for inning in g.get("linescore", {}).get("innings", []):
        for side in ("away", "home"):
            previous = totals[winner] - totals[other]
            runs = inning.get(side, {}).get("runs") or 0
            totals[side] += runs
            margin = totals[winner] - totals[other]
            deficit = max(deficit, -margin)
            half = "alta" if side == "away" else "baja"
            inning_label = f'la {half} de la entrada {inning["num"]}'
            if side == winner and runs > biggest[0]:
                biggest = (runs, inning_label)
            if previous <= 0 < margin:
                swing = inning_label, totals[winner], totals[other]
    detail = ""
    if swing and totals == {"away":away["score"], "home":home["score"]}:
        team = name(g["teams"][winner])
        inning_label, winner_runs, other_runs = swing
        comeback = ""
        if deficit:
            runs = "una carrera" if deficit == 1 else f"{deficit} carreras"
            comeback = f"Tras estar abajo por {runs}, "
        detail = f"{comeback}{team} tomó la ventaja definitiva en {inning_label} y dejó el marcador {winner_runs}–{other_runs} al terminar su turno al bate."
        if biggest[0] > 1 and biggest[1] != inning_label:
            detail += f" Su mayor producción fue de {biggest[0]} carreras en {biggest[1]}."
    return score, detail

def game_context(game):
    decisions = game.get("decisions", {})
    pitching = [f'{label}: {escape(player["fullName"])}' for key, label in (
        ("winner", "Ganó"), ("loser", "Perdió"), ("save", "Salvó")
    ) if (player := decisions.get(key)) and player.get("fullName")]
    records = []
    for side in ("away", "home"):
        team = game["teams"][side]
        record = team.get("leagueRecord", {})
        if isinstance(record.get("wins"), int) and isinstance(record.get("losses"), int):
            records.append(f'{name(team)} {record["wins"]}–{record["losses"]}')
    pitching_line = f'<p>{" · ".join(pitching)}</p>' if pitching else ""
    records_line = f'<p>Récord tras el juego: {" · ".join(records)}</p>' if len(records) == 2 else ""
    return pitching_line + records_line

def write_day(day, games):
    scores = [game_text(game) for game in games]
    margins = [abs(game["teams"]["away"]["score"] - game["teams"]["home"]["score"]) for game in games]
    leading_score, leading_detail = scores[margins.index(max(margins))]
    lead = f"{leading_score}. {leading_detail}"
    if min(margins) < max(margins):
        lead += f" El marcador más ajustado fue {scores[margins.index(min(margins))][0]}."
    title, lead = EDITORIAL.get(day, (f"Jornada del {fecha(day)}", lead.strip()))
    parts = []
    for game, (score, detail) in zip(games, scores):
        game_id = int(game["gamePk"])
        detail = CRONICAS.get(game_id, detail)
        summary = f"<p>{detail}</p>" if detail else ""
        parts.append(f'<section><h2>{score}</h2>{summary}{game_context(game)}<small>{escape(game["venue"]["name"])} · <a href="https://www.mlb.com/gameday/{game_id}">Ficha MLB</a></small></section>')
    url = DOMAIN + "/jornadas/" + day + "/"
    share = "https://wa.me/?text=" + quote(title+" "+url, safe="")
    body = f'<small>La jornada BNT · {fecha(day)}</small><h1>{title}</h1><p>{lead}</p>{"".join(parts)}<p><small>Datos de los juegos publicados por MLB Stats API. Solo se incluyen encuentros finalizados.</small></p><a href="{share}">Compartir por WhatsApp</a>'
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
        schedule = f'<div id="jornada-programada"><h2>En calendario · {fecha(first.isoformat())}</h2><small>Hora de República Dominicana</small><ul>{"".join(lines)}</ul></div>'
    block = f'<small>Última crónica publicada · {fecha(latest)}</small><h2>{title}</h2><p>{lead}</p><a class="enlace-cronica" href="/jornadas/{latest}/">Leer la crónica de la jornada</a><ul>'+''.join(f'<li>{score}</li>' for score,_ in scores)+f'</ul>{schedule}<p><small>Consulta de MLB Stats API: {fecha(today)}, {now:%H:%M} (RD).</small></p>'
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
    query = urlencode(dict(sportId=17, leagueId=131,startDate=start,endDate=(now.date()+timedelta(days=7)).isoformat(),hydrate="linescore,decisions"))
    with urlopen("https://statsapi.mlb.com/api/v1/schedule?"+query,timeout=45) as response:
        render(json.load(response),now)
