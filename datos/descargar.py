#!/usr/bin/env python3
"""Baja y guarda los datos públicos de JTrading en datos/historico/.

Uso:
  python3 datos/descargar.py todo            # todo lo de abajo
  python3 datos/descargar.py velas           # BTC y ETH de Coinbase, 1h y 1d desde 2020 (+4h armado)
  python3 datos/descargar.py fred            # tasa de la Fed (DFF) e índice del dólar (DTWEXBGS)
  python3 datos/descargar.py oi              # interés abierto: Binance, Bybit y OKX (lo que responda)
  python3 datos/descargar.py liquidaciones   # liquidaciones reales recientes de OKX

Cada corrida es incremental: lee lo guardado, baja lo que falta y no repite filas.
Escribe datos/historico/estado.json con qué fuente respondió y hasta qué fecha hay datos.
Sin cuentas, sin claves, sin dinero. El mapa de fuentes está en datos/FUENTES.md.
"""
import csv, io, json, os, sys, time
from datetime import datetime, timedelta, timezone

AQUI = os.path.dirname(os.path.abspath(__file__))
sys.path.insert(0, os.path.dirname(AQUI))
from datos.red import pedir  # noqa: E402

HIST = os.path.join(AQUI, "historico")
DESDE = datetime(2020, 1, 1, tzinfo=timezone.utc)


def monedas_activas():
    """Lee datos/monedas.json; si no está, BTC y ETH."""
    ruta = os.path.join(AQUI, "monedas.json")
    try:
        return tuple(m["simbolo"] for m in json.load(open(ruta))["monedas"] if m.get("activa"))
    except (OSError, ValueError, KeyError):
        return ("BTC", "ETH")


MONEDAS = monedas_activas()
ESTADO = {}


def ahora():
    return datetime.now(timezone.utc)


def leer(ruta):
    if not os.path.exists(ruta):
        return {}
    with open(ruta) as f:
        r = csv.reader(f)
        cab = next(r, None)
        return {int(x[0]): x[1:] for x in r if x}, cab


def guardar(ruta, cab, filas):
    """filas: dict ts -> lista de valores. Escribe ordenado por ts."""
    os.makedirs(os.path.dirname(ruta), exist_ok=True)
    tmp = ruta + ".tmp"
    with open(tmp, "w", newline="") as f:
        w = csv.writer(f)
        w.writerow(cab)
        for ts in sorted(filas):
            w.writerow([ts, *filas[ts]])
    os.replace(tmp, ruta)


def cargar_filas(ruta):
    x = leer(ruta)
    return x[0] if x else {}


def anotar(clave, ok, filas=0, ultima=None, nota=""):
    ESTADO[clave] = {"ok": ok, "filas": filas, "hasta": ultima, "nota": nota,
                     "revisado": ahora().strftime("%Y-%m-%dT%H:%MZ")}
    print(f"[{'ok' if ok else 'falla'}] {clave}: {filas} filas {ultima or ''} {nota}", flush=True)


def fecha(ts):
    return datetime.fromtimestamp(ts, timezone.utc).strftime("%Y-%m-%d %H:%M") if ts else None


# ---------- Velas: Coinbase Exchange (público) ----------

def velas_coinbase(par, seg):
    ruta = os.path.join(HIST, "velas", f"{par}_{'1h' if seg == 3600 else '1d'}.csv")
    filas = cargar_filas(ruta)
    ini = datetime.fromtimestamp(max(filas), timezone.utc) if filas else DESDE
    fin = ahora()
    t = ini
    while t < fin:
        t2 = min(t + timedelta(seconds=seg * 300), fin)
        datos = pedir(f"https://api.exchange.coinbase.com/products/{par}/candles?granularity={seg}"
                      f"&start={t.isoformat()}&end={t2.isoformat()}")
        for ts, low, high, opn, close, vol in datos:
            if ts + seg <= fin.timestamp():  # solo velas cerradas
                filas[int(ts)] = [opn, high, low, close, vol]
        t = t2
        time.sleep(0.25)
    guardar(ruta, ["timestamp", "open", "high", "low", "close", "volume"], filas)
    return filas


def armar_4h(par, filas_1h):
    """4h a partir de 1h (Coinbase no da 4h). Solo bloques completos de 4 velas."""
    bloques = {}
    for ts in sorted(filas_1h):
        bloques.setdefault(ts - ts % 14400, []).append(filas_1h[ts])
    salida = {}
    for b, vs in bloques.items():
        if len(vs) < 4:
            continue
        o = float(vs[0][0]); h = max(float(v[1]) for v in vs); l = min(float(v[2]) for v in vs)
        c = float(vs[-1][3]); vol = sum(float(v[4]) for v in vs)
        salida[b] = [o, h, l, c, round(vol, 8)]
    guardar(os.path.join(HIST, "velas", f"{par}_4h.csv"), ["timestamp", "open", "high", "low", "close", "volume"], salida)
    return salida


def bajar_velas():
    for m in MONEDAS:
        par = f"{m}-USD"
        for seg in (3600, 86400):
            clave = f"velas coinbase {par} {'1h' if seg == 3600 else '1d'}"
            try:
                f = velas_coinbase(par, seg)
                anotar(clave, True, len(f), fecha(max(f)) if f else None)
                if seg == 3600:
                    f4 = armar_4h(par, f)
                    anotar(f"velas armadas {par} 4h", True, len(f4), fecha(max(f4)) if f4 else None)
            except Exception as e:
                anotar(clave, False, nota=str(e))


# ---------- Macro: FRED (público, sin clave) ----------

def bajar_fred():
    for serie in ("DFF", "DTWEXBGS"):
        try:
            txt = pedir(f"https://fred.stlouisfed.org/graph/fredgraph.csv?id={serie}", crudo=True)
            filas = {}
            for r in csv.DictReader(io.StringIO(txt)):
                d = r.get("observation_date") or r.get("DATE")
                v = r.get(serie)
                if d and v not in (None, "", "."):
                    ts = int(datetime.strptime(d, "%Y-%m-%d").replace(tzinfo=timezone.utc).timestamp())
                    filas[ts] = [v]
            guardar(os.path.join(HIST, "fred", f"{serie}.csv"), ["timestamp", serie], filas)
            anotar(f"fred {serie}", True, len(filas), fecha(max(filas))[:10] if filas else None)
        except Exception as e:
            anotar(f"fred {serie}", False, nota=str(e))


# ---------- Interés abierto (OI), cada hora, en USD ----------

def oi_binance(m):
    out, fin = {}, None
    for _ in range(2):  # Binance guarda solo los últimos 30 días
        url = f"https://fapi.binance.com/futures/data/openInterestHist?symbol={m}USDT&period=1h&limit=500"
        if fin:
            url += f"&endTime={fin}"
        datos = pedir(url)
        if not datos:
            break
        for d in datos:
            out[int(d["timestamp"]) // 1000] = [d["sumOpenInterestValue"]]
        fin = min(int(d["timestamp"]) for d in datos) - 1
        time.sleep(0.3)
    return out


def oi_bybit(m, precios):
    out, cursor = {}, ""
    for _ in range(4):
        url = (f"https://api.bybit.com/v5/market/open-interest?category=linear&symbol={m}USDT"
               f"&intervalTime=1h&limit=200" + (f"&cursor={cursor}" if cursor else ""))
        r = pedir(url)
        lista = (r.get("result") or {}).get("list") or []
        for d in lista:
            ts = int(d["timestamp"]) // 1000
            p = precios.get(ts)
            if p:
                out[ts] = [round(float(d["openInterest"]) * p, 2)]
        cursor = (r.get("result") or {}).get("nextPageCursor")
        if not cursor or not lista:
            break
        time.sleep(0.3)
    return out


def oi_okx(m):
    out, despues = {}, ""
    for _ in range(4):
        url = (f"https://www.okx.com/api/v5/rubik/stat/contracts/open-interest-history?instId={m}-USDT-SWAP"
               f"&period=1H&limit=100" + (f"&end={despues}" if despues else ""))
        r = pedir(url)
        datos = r.get("data") or []
        for ts, _oi, _ccy, usd in datos:
            out[int(ts) // 1000] = [usd]
        if not datos:
            break
        despues = min(int(x[0]) for x in datos) - 1
        time.sleep(0.3)
    return out


def bajar_oi():
    for m in MONEDAS:
        precios = {ts: float(v[3]) for ts, v in cargar_filas(os.path.join(HIST, "velas", f"{m}-USD_1h.csv")).items()}
        for fuente, fn in (("binance", lambda: oi_binance(m)), ("bybit", lambda: oi_bybit(m, precios)),
                           ("okx", lambda: oi_okx(m))):
            clave = f"oi {fuente} {m}"
            ruta = os.path.join(HIST, "oi", f"{fuente}_{m}_1h.csv")
            try:
                nuevo = fn()
                filas = cargar_filas(ruta)
                filas.update(nuevo)
                if filas:
                    guardar(ruta, ["timestamp", "oi_usd"], filas)
                anotar(clave, bool(nuevo), len(filas), fecha(max(filas)) if filas else None,
                       "" if nuevo else "respondió vacío")
            except Exception as e:
                anotar(clave, False, nota=str(e))


# ---------- Liquidaciones reales recientes: OKX (público) ----------

VALOR_CONTRATO = {"BTC": 0.01, "ETH": 0.1}  # BTC-USDT-SWAP y ETH-USDT-SWAP


def valor_contrato(m):
    """Cuánto de la moneda vale un contrato de OKX; lo pregunta a OKX si no está en la tabla."""
    if m not in VALOR_CONTRATO:
        r = pedir(f"https://www.okx.com/api/v5/public/instruments?instType=SWAP&instId={m}-USDT-SWAP")
        VALOR_CONTRATO[m] = float(r["data"][0]["ctVal"])
    return VALOR_CONTRATO[m]


def bajar_liquidaciones():
    for m in MONEDAS:
        clave = f"liquidaciones okx {m}"
        ruta = os.path.join(HIST, "liquidaciones", f"okx_{m}.csv")
        try:
            nuevas, antes = {}, ""
            for _ in range(10):
                url = (f"https://www.okx.com/api/v5/public/liquidation-orders?instType=SWAP&uly={m}-USDT"
                       f"&state=filled&limit=100" + (f"&after={antes}" if antes else ""))
                r = pedir(url)
                det = [d for x in (r.get("data") or []) for d in x.get("details", [])]
                if not det:
                    break
                for d in det:
                    ts = int(d["ts"])
                    px = float(d["bkPx"])
                    usd = float(d["sz"]) * valor_contrato(m) * px
                    # clave en ms + lado para no repetir; posSide long = se liquidó un largo
                    nuevas[ts * 10 + (1 if d.get("posSide") == "long" else 2)] = [
                        d.get("posSide") or d.get("side"), px, round(usd, 2)]
                antes = min(int(d["ts"]) for d in det)
                time.sleep(0.3)
            filas = cargar_filas(ruta)
            filas.update(nuevas)
            if filas:
                guardar(ruta, ["id_ts_ms", "lado", "precio", "usd"], filas)
            ult = fecha(max(filas) // 10000) if filas else None
            anotar(clave, bool(nuevas), len(filas), ult, "" if nuevas else "respondió vacío")
        except Exception as e:
            anotar(clave, False, nota=str(e))


def main():
    que = sys.argv[1] if len(sys.argv) > 1 else "todo"
    pasos = {"velas": bajar_velas, "fred": bajar_fred, "oi": bajar_oi, "liquidaciones": bajar_liquidaciones}
    for nombre in (pasos if que == "todo" else [que]):
        pasos[nombre]()
    ruta = os.path.join(HIST, "estado.json")
    viejo = json.load(open(ruta)) if os.path.exists(ruta) else {}
    viejo.update(ESTADO)
    os.makedirs(HIST, exist_ok=True)
    json.dump(viejo, open(ruta, "w"), indent=1, ensure_ascii=False, sort_keys=True)
    fallas = [k for k, v in ESTADO.items() if not v["ok"]]
    print(f"Listo. Fallaron: {fallas or 'ninguna'}")


if __name__ == "__main__":
    main()
