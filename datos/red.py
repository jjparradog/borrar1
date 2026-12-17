"""Pedidos HTTP con reintentos. Solo datos públicos: sin cuentas ni claves."""
import json, time, urllib.error, urllib.request

AGENTE = "jtrading-papel/1.0 (datos publicos)"


def pedir(url, intentos=4, espera=2.0, crudo=False, metodo="GET", cuerpo=None):
    datos = json.dumps(cuerpo).encode() if cuerpo is not None else None
    ultimo = None
    for i in range(intentos):
        req = urllib.request.Request(url, data=datos, method=metodo,
                                     headers={"User-Agent": AGENTE, "Content-Type": "application/json"})
        try:
            with urllib.request.urlopen(req, timeout=30) as r:
                b = r.read()
                return b.decode() if crudo else json.loads(b)
        except urllib.error.HTTPError as e:
            ultimo = f"HTTP {e.code}"
            if e.code in (400, 401, 403, 404, 451):  # bloqueo o pedido malo: no sirve reintentar
                break
        except Exception as e:  # red caída, tiempo agotado
            ultimo = type(e).__name__
        time.sleep(espera * (i + 1))
    raise RuntimeError(f"{url.split('?')[0]} -> {ultimo}")
