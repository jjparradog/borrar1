# Mapa de fuentes de datos de JTrading

Todo es público y gratis, sin cuenta ni clave. Lo bajan `datos/descargar.py` y `datos/noticias.py`
(el trabajo diario de GitHub de este repo) a `datos/historico/`.
Qué respondió la última vez queda en `datos/historico/estado.json`.

| Dato | Fuente | Dónde queda | Frecuencia | Historia | Límites y notas |
|---|---|---|---|---|---|
| Velas BTC y ETH 1h y 1d | Coinbase Exchange, API pública de velas | `historico/velas/{BTC,ETH}-USD_{1h,1d}.csv` | diario, incremental | desde 2020 | 300 velas por pedido, unos 10 pedidos por segundo. Precio en USD, no USDT |
| Velas 4h | armadas con las de 1h | `historico/velas/*_4h.csv` | diario | desde 2020 | Coinbase no da 4h |
| Tasa de la Fed (DFF) | FRED, St. Louis Fed, descarga CSV | `historico/fred/DFF.csv` | diario | desde 1954 | sin clave por la descarga CSV |
| Índice amplio del dólar (DTWEXBGS) | FRED | `historico/fred/DTWEXBGS.csv` | diario (se publica semanal) | desde 2006 | |
| Interés abierto 1h (USD) | Binance futuros `openInterestHist` | `historico/oi/binance_*_1h.csv` | diario | solo 30 días hacia atrás; la historia se forma guardando cada día | Binance bloquea pedidos desde EE. UU.; los servidores de GitHub están allá, así que puede fallar |
| Interés abierto 1h | Bybit `v5/market/open-interest` | `historico/oi/bybit_*_1h.csv` | diario | unos días por corrida | en contratos; se pasa a USD con el cierre de 1h. También puede bloquear EE. UU. |
| Interés abierto 1h (USD) | OKX `rubik/stat/contracts/open-interest-history` | `historico/oi/okx_*_1h.csv` | diario | unos días por corrida | |
| Liquidaciones reales | OKX `public/liquidation-orders` | `historico/liquidaciones/okx_*.csv` | diario | solo lo reciente; la historia se forma guardando cada día | solo OKX, no todo el mercado. Sirve para calificar nuestro mapa |
| Fechas de la Fed (FOMC) | federalreserve.gov, calendario oficial | `historico/noticias.db`, tabla eventos | diario | los años que muestra la página (unos 5 hacia atrás) | página del gobierno de EE. UU. Hora: 2:00 pm de Nueva York, último día de la reunión |
| Fechas de IPC y empleo | bls.gov, calendario oficial de publicaciones | `historico/noticias.db`, tabla eventos | diario | el año en curso | 8:30 am de Nueva York. BLS suele bloquear programas; si falla queda anotado en estado.json |
| Titulares cripto | RSS de Cointelegraph, CoinDesk y Decrypt | `historico/noticias.db`, tabla noticias | diario | desde el arranque | solo título, enlace, fecha y fuente; no se copia el texto del artículo |
| Titulares en general | GDELT, API DOC (gratis y abierta) | `historico/noticias.db`, tabla noticias | diario | últimas 24 h por corrida | busca bitcoin o ethereum en inglés |

## Lo que no se usa y por qué

- **Mapa de liquidaciones de Coinglass.** Su API no tiene nivel gratis: el plan más
  barato cuesta 29 USD al mes y el mapa y el heatmap solo están en el plan
  Professional (699 USD al mes). Sus términos prohíben extraer datos de la página en
  bloque y usar los datos con fines comerciales sin autorización. Por eso no se baja
  su página.
- **Historia larga de interés abierto.** Ningún exchange la da gratis más allá de
  semanas. Por eso aquí se guarda cada día y la historia crece con el tiempo.

- **Yahoo Finance.** Sus términos no permiten bajar datos de forma automática, y no tiene API oficial gratis.
- **CryptoPanic.** Su API gratis pide abrir una cuenta para tener la clave. Se puede sumar si se abre la cuenta.
- **Puntaje de sentimiento de noticias.** Por ahora no: los titulares solo se guardan. Si se agrega, no sería
  determinístico y se marcaría así.
