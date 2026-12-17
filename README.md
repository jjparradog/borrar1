# jtrading_datos

Datos públicos de mercado, bajados una vez al día por GitHub Actions. Solo datos: aquí no hay
estrategias, señales ni cuentas, y no se usa ninguna clave.

- Velas de BTC y ETH (Coinbase, 1h, 4h y 1d desde 2020)
- Tasa de la Fed y dólar (FRED)
- Interés abierto (Binance, Bybit, OKX) y liquidaciones recientes (OKX)
- Calendario de la Fed, IPC y empleo de EE. UU., y titulares cripto (SQLite en `datos/historico/noticias.db`)

De dónde sale cada dato y sus límites: [datos/FUENTES.md](datos/FUENTES.md).
Qué respondió en la última corrida: `datos/historico/estado.json`.

Correrlo a mano: `python3 datos/descargar.py todo && python3 datos/noticias.py todo` (Python 3.10 o más, sin dependencias).
