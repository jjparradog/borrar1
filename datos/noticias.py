#!/usr/bin/env python3
"""Noticias y calendario macro, guardados en SQLite (datos/historico/noticias.db).

  python3 datos/noticias.py todo         # calendario + titulares
  python3 datos/noticias.py calendario   # FOMC (Fed), IPC y empleo (BLS)
  python3 datos/noticias.py titulares    # RSS de medios cripto y GDELT
  python3 datos/noticias.py ver BTC 20   # últimos 20 titulares de BTC

Dos partes:
  A. Calendario (determinístico): fechas y horas oficiales de eventos que mueven
     el mercado. El módulo punto0/calendario.py lo usa para "no entrar" cerca.
  B. Titulares: título, enlace, fecha y fuente, sin el texto del artículo. Se
     guardan para formar histórico; por ahora no se califican ni se usan para
     operar. Un puntaje de sentimiento, si se agrega, no sería determinístico.

Fuentes y por qué están (o no) en datos/FUENTES.md.
"""
import hashlib, html, json, os, re, sqlite3, sys, time
import xml.etree.ElementTree as ET
from datetime import datetime, timezone
from email.utils import parsedate_to_datetime
from zoneinfo import ZoneInfo

AQUI = os.path.dirname(os.path.abspath(__file__))
sys.path.insert(0, os.path.dirname(AQUI))
from datos.red import pedir  # noqa: E402

DB = os.path.join(AQUI, "historico", "noticias.db")
NY = ZoneInfo("America/New_York")
MESES = {m: i for i, m in enumerate(["january", "february", "march", "april", "may", "june", "july", "august",
                                      "september", "october", "november", "december"], 1)}
MES3 = {k[:3]: v for k, v in MESES.items()}

RSS = {
    "cointelegraph": "https://cointelegraph.com/rss",
    "coindesk": "https://www.coindesk.com/arc/outboundfeeds/rss/",
    "decrypt": "https://decrypt.co/feed",
}
ACTIVOS = {"BTC": r"\bbitcoin|\bbtc\b", "ETH": r"\bethereum|\bether\b|\beth\b", "SOL": r"\bsolana|\bsol\b"}

ESQUEMA = """
CREATE TABLE IF NOT EXISTS noticias (
  id TEXT PRIMARY KEY,          -- hash del enlace, evita repetidos
  fecha_utc TEXT NOT NULL,      -- publicación, ISO
  fuente TEXT NOT NULL,
  titulo TEXT NOT NULL,
  url TEXT NOT NULL,
  activos TEXT NOT NULL,        -- p. ej. 'BTC,ETH' o 'cripto'
  recogido_utc TEXT NOT NULL
);
CREATE INDEX IF NOT EXISTS noticias_fecha ON noticias(fecha_utc);
CREATE TABLE IF NOT EXISTS eventos (
  tipo TEXT NOT NULL,           -- FOMC, IPC, EMPLEO
  fecha_utc TEXT NOT NULL,      -- hora del anuncio, ISO
  fuente TEXT NOT NULL,
  PRIMARY KEY (tipo, fecha_utc)
);
"""


def conectar():
    os.makedirs(os.path.dirname(DB), exist_ok=True)
    c = sqlite3.connect(DB)
    c.executescript(ESQUEMA)
    return c


def _iso(dt):
    return dt.astimezone(timezone.utc).strftime("%Y-%m-%dT%H:%M:%SZ")


# ---------- A. Calendario ----------

def _texto(h):
    return html.unescape(re.sub(r"<[^>]+>", " ", h))


def fomc_fed():
    """Último día de cada reunión de la Fed; el comunicado sale a las 2:00 pm de Nueva York."""
    out = set()
    pag = pedir("https://www.federalreserve.gov/monetarypolicy/fomccalendars.htm", crudo=True)
    for bloque in re.split(r"(?=\d{4} FOMC Meetings)", pag):
        m = re.match(r"(\d{4}) FOMC Meetings", bloque)
        if not m:
            continue
        anio = int(m.group(1))
        pares = re.findall(r'fomc-meeting__month[^>]*>(.*?)</div>\s*<div[^>]*fomc-meeting__date[^>]*>(.*?)</div>', bloque, re.S)
        for mes_h, dia_h in pares:
            mes_t, dia_t = _texto(mes_h).strip().lower(), _texto(dia_h).strip()
            if "unscheduled" in dia_t.lower() or "notation" in dia_t.lower():
                continue
            dias = re.findall(r"\d{1,2}", dia_t)
            partes = mes_t.split("/")
            # "Apr/May 30-1": si el último día es menor que el primero, la reunión termina en el segundo mes
            cruza = len(partes) > 1 and len(dias) > 1 and int(dias[-1]) < int(dias[0])
            mes = (partes[-1] if cruza else partes[0]).strip()[:3]
            if mes not in MES3 or not dias:
                continue
            dt = datetime(anio, MES3[mes], int(dias[-1]), 14, 0, tzinfo=NY)
            out.add(("FOMC", _iso(dt), "federalreserve.gov"))
    return out


def bls(serie, tipo):
    """Fechas de publicación de BLS (IPC = cpi, empleo = empsit), 8:30 am de Nueva York."""
    out = set()
    pag = pedir(f"https://www.bls.gov/schedule/news_release/{serie}.htm", crudo=True)
    for mes, dia, anio, hora, ampm in re.findall(
            r"([A-Z][a-z]{2,8})\.?\s+(\d{1,2}),\s+(\d{4})\s*</td>\s*<td[^>]*>\s*(\d{1,2}:\d{2})\s*([AP]M)", pag):
        if mes[:3].lower() not in MES3:
            continue
        h, mi = map(int, hora.split(":"))
        h = h % 12 + (12 if ampm == "PM" else 0)
        dt = datetime(int(anio), MES3[mes[:3].lower()], int(dia), h, mi, tzinfo=NY)
        out.add((tipo, _iso(dt), "bls.gov"))
    return out


def calendario(c):
    estado = {}
    for nombre, fn in (("FOMC", fomc_fed), ("IPC", lambda: bls("cpi", "IPC")), ("EMPLEO", lambda: bls("empsit", "EMPLEO"))):
        try:
            filas = fn()
            c.executemany("INSERT OR IGNORE INTO eventos VALUES (?,?,?)", sorted(filas))
            estado[f"calendario {nombre}"] = {"ok": bool(filas), "filas": len(filas), "nota": "" if filas else "no se reconoció la página"}
        except Exception as e:
            estado[f"calendario {nombre}"] = {"ok": False, "filas": 0, "nota": str(e)}
        time.sleep(1)
    c.commit()
    return estado


# ---------- B. Titulares ----------

def _activos(titulo):
    t = titulo.lower()
    xs = [k for k, rx in ACTIVOS.items() if re.search(rx, t)]
    return ",".join(xs) or "cripto"


def _guardar(c, fuente, fecha, titulo, url):
    titulo = html.unescape(titulo or "").strip()
    url = (url or "").strip()
    if not titulo or not url.startswith("http"):
        return 0
    k = hashlib.sha1(url.encode()).hexdigest()[:16]
    cur = c.execute("INSERT OR IGNORE INTO noticias VALUES (?,?,?,?,?,?,?)",
                    (k, _iso(fecha), fuente, titulo, url, _activos(titulo), _iso(datetime.now(timezone.utc))))
    return cur.rowcount


def rss(c, fuente, url):
    raiz = ET.fromstring(pedir(url, crudo=True))
    n = 0
    for it in raiz.iter("item"):
        try:
            fecha = parsedate_to_datetime(it.findtext("pubDate"))
        except Exception:
            continue
        n += _guardar(c, fuente, fecha, it.findtext("title"), it.findtext("link"))
    return n


def gdelt(c):
    url = ("https://api.gdeltproject.org/api/v2/doc/doc?query=(bitcoin%20OR%20ethereum)%20sourcelang:english"
           "&mode=artlist&format=json&maxrecords=75&timespan=1d&sort=datedesc")
    n = 0
    for a in pedir(url).get("articles", []):
        try:
            fecha = datetime.strptime(a["seendate"], "%Y%m%dT%H%M%SZ").replace(tzinfo=timezone.utc)
        except Exception:
            continue
        n += _guardar(c, "gdelt:" + a.get("domain", ""), fecha, a.get("title"), a.get("url"))
    return n


def titulares(c):
    estado = {}
    for fuente, url in RSS.items():
        try:
            n = rss(c, fuente, url)
            estado[f"titulares {fuente}"] = {"ok": True, "filas": n, "nota": "nuevos"}
        except Exception as e:
            estado[f"titulares {fuente}"] = {"ok": False, "filas": 0, "nota": str(e)}
    try:
        n = gdelt(c)
        estado["titulares gdelt"] = {"ok": True, "filas": n, "nota": "nuevos"}
    except Exception as e:
        estado["titulares gdelt"] = {"ok": False, "filas": 0, "nota": str(e)}
    c.commit()
    return estado


def eventos(tipos=("FOMC", "IPC", "EMPLEO")):
    """Lista de (tipo, Timestamp UTC) guardados, para el módulo calendario."""
    if not os.path.exists(DB):
        return []
    import pandas as pd
    c = sqlite3.connect(DB)
    filas = c.execute(f"SELECT tipo, fecha_utc FROM eventos WHERE tipo IN ({','.join('?' * len(tipos))})", tipos).fetchall()
    return [(t, pd.Timestamp(f)) for t, f in filas]


def main():
    que = sys.argv[1] if len(sys.argv) > 1 else "todo"
    c = conectar()
    if que == "ver":
        act = sys.argv[2] if len(sys.argv) > 2 else "BTC"
        n = int(sys.argv[3]) if len(sys.argv) > 3 else 20
        for f, fu, t in c.execute("SELECT fecha_utc, fuente, titulo FROM noticias WHERE activos LIKE ? ORDER BY fecha_utc DESC LIMIT ?",
                                  (f"%{act}%", n)):
            print(f, fu, t)
        return
    estado = {}
    if que in ("todo", "calendario"):
        estado.update(calendario(c))
    if que in ("todo", "titulares"):
        estado.update(titulares(c))
    ruta = os.path.join(AQUI, "historico", "estado.json")
    viejo = json.load(open(ruta)) if os.path.exists(ruta) else {}
    hoy = datetime.now(timezone.utc).strftime("%Y-%m-%dT%H:%MZ")
    for k, v in estado.items():
        v["revisado"] = hoy
        print(f"[{'ok' if v['ok'] else 'falla'}] {k}: {v['filas']} {v['nota']}")
    viejo.update(estado)
    json.dump(viejo, open(ruta, "w"), indent=1, ensure_ascii=False, sort_keys=True)
    tot = c.execute("SELECT COUNT(*) FROM noticias").fetchone()[0]
    ev = c.execute("SELECT tipo, COUNT(*), MIN(fecha_utc), MAX(fecha_utc) FROM eventos GROUP BY tipo").fetchall()
    print(f"Titulares guardados: {tot}. Eventos: {ev}")


if __name__ == "__main__":
    main()
