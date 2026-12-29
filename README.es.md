<a href="https://motionforge-gamma.vercel.app/taller/quant-vol-stack">
<picture>
  <source media="(prefers-color-scheme: dark) and (prefers-reduced-motion: reduce)" srcset="docs/readme/banner-dark.webp">
  <source media="(prefers-reduced-motion: reduce)" srcset="docs/readme/banner-light.webp">
  <source type="image/avif" media="(prefers-color-scheme: dark)" srcset="docs/readme/banner-dark.avif">
  <source type="image/avif" srcset="docs/readme/banner-light.avif">
  <source media="(prefers-color-scheme: dark)" srcset="docs/readme/banner-dark.webp">
  <img src="docs/readme/banner-light.webp" width="100%" alt="Doce láminas translúcidas en fila, cada una la densidad t de Student ajustada para un horizonte: alta y estrecha a 3 minutos, baja y ancha a 14, partida por el precio a batir en una mitad cian (Up) y otra naranja (Down).">
</picture>
</a>

# Quant Vol Stack

**Volatilidad HAR y una t de Student para poner precio a los mercados Up/Down de 5 y 15 minutos de Polymarket, con un simulador de dinero ficticio para probarlo sin hacerse trampas.**

<sub>La imagen es el modelo: una lámina por horizonte, de 3 a 14 minutos antes del cierre, con las colas y las escalas de <a href="models/model.json"><code>models/model.json</code></a>. El precio a batir parte cada lámina en Up (cian) y Down (naranja).</sub>

[In English](README.md) &nbsp;·&nbsp; [Ábrelo en 3D](https://motionforge-gamma.vercel.app/taller/quant-vol-stack): gíralo, páralo y mira de cerca [el presente](https://motionforge-gamma.vercel.app/taller/quant-vol-stack#1), [una lámina por minuto](https://motionforge-gamma.vercel.app/taller/quant-vol-stack#2), [las colas gordas](https://motionforge-gamma.vercel.app/taller/quant-vol-stack#3), [el precio a batir](https://motionforge-gamma.vercel.app/taller/quant-vol-stack#4) y [si gana dinero](https://motionforge-gamma.vercel.app/taller/quant-vol-stack#5). O [ponle precio tú](https://motionforge-gamma.vercel.app/taller/quant-vol-stack#precio), con las colas del modelo.

| Pregunta | Respuesta, por ahora |
|---|---|
| ¿Acierta el modelo? | Sí: una pérdida logarítmica un **6–7 % mejor** que la del modelo ingenuo, en 1,51 M de decisiones que no había visto |
| ¿Gana al mercado? | **No.** Con las reglas congeladas, en 7 días nuevos (10.752 mercados) la ventaja que había encontrado desapareció: −0,0 % por dólar, intervalo del 90 % [−10, +8]. [La historia](docs/CASE_STUDY.es.md) |
| ¿Usa dinero real? | No. Solo lee datos públicos y simula |

> [!WARNING]
> **Solo simula.** Es una cuenta de dinero ficticio: el código lee datos públicos del mercado y
> nunca firma ni envía órdenes, ni guarda claves, ni toca una cartera. Nada de esto es consejo financiero.

## Qué es

Un modelo HAR sobre la varianza realizada de 1 minuto prevé cuánto se puede mover el precio de una criptomoneda antes de que cierre una ventana de 5 o 15 minutos.
Una t de Student convierte esa previsión en P(Up), que se compara con el libro de órdenes de Polymarket, con la comisión ya descontada.
Un simulador actúa sobre esa comparación con dinero ficticio y lo enseña en un panel en vivo; un backtest y una repetición con libros de órdenes grabados lo evalúan.

## Verlo

**[Abre el panel en el navegador](https://motionforge-gamma.vercel.app/demo/quant/panel.html?lang=es)**: el de verdad, sin instalar nada, con tres minutos de datos inventados.
Esa copia es algo anterior: todavía nombra la fuente del precio que había hasta noviembre.

<p>
<a href="https://motionforge-gamma.vercel.app/demo/quant/panel.html?lang=es">
<picture>
  <source media="(prefers-reduced-motion: reduce) and (max-width: 600px)" srcset="docs/assets/dashboard-tall-es.webp">
  <source media="(prefers-reduced-motion: reduce)" srcset="docs/assets/dashboard-wide-es.webp">
  <source type="image/avif" media="(max-width: 600px)" srcset="docs/assets/dashboard-tall-es.avif">
  <source type="image/avif" srcset="docs/assets/dashboard-wide-es.avif">
  <source media="(max-width: 600px)" srcset="docs/assets/dashboard-tall-es.webp">
  <img src="docs/assets/dashboard-wide-es.webp" width="100%" alt="El núcleo del panel: a la izquierda, lo que entra en el modelo; en el centro, un toro de hilos con un punto por mercado; a la derecha, la fórmula con los valores de ahora y lo que decide.">
</picture>
</a>
</p>

## Ponerlo en marcha

Python 3.11 o más. En Windows, la segunda línea es `.venv\Scripts\activate`.

```bash
python -m venv .venv
source .venv/bin/activate
pip install -r requirements.txt
pytest -q
```

```bash
# datos inventados, sin red
python -m volstack demo \
  --speed 10 --open

# mercado real, dinero ficticio
python -m volstack paper --open
```

El panel se abre en `http://127.0.0.1:8766` (demo) o en `:8765` (paper), en español o en inglés:
sale en el idioma del navegador, y un botón de la cabecera lo cambia. Lo que enseña cada parte, en la [guía](docs/GUIA.md).

En Windows, `scripts\simulador.bat` crea el entorno, instala lo necesario y arranca `paper` con un doble clic.
`paper` solo simula mientras está abierto. El saldo ficticio vive en `runs/account.json`, y también lo que se compró antes de cerrarlo:
la próxima vez que se abre, se liquida con el resultado de Polymarket.

- `python -m volstack paper --markets btc-15m,btc-5m,eth-15m`<br>Varios mercados con una sola cuenta ficticia (`--reset-balance` empieza de cero).
- `python -m volstack fit`<br>Ajusta HAR y t de Student con las barras de 1 min de BTC en Bitstamp (se descargan de GitHub) → `models/model.json`.
- `python -m volstack backtest`<br>Backtest de calibración, mes a mes hacia delante → `reports/backtest_report.html`.
- `python -m volstack replay --hf-root <carpeta>`<br>La estrategia contra libros de órdenes grabados, con `--latency`.
- `python -m volstack price --S … --K … --tau …`<br>Pone precio a un contrato a mano (`--tau`, en segundos).

`paper` necesita los datos públicos de Polymarket, que no está disponible en todas partes; donde no lo esté,
usa `replay` con los libros grabados ([polydata5/polymarket-updown-5m-ws](https://huggingface.co/datasets/polydata5/polymarket-updown-5m-ws), CC-BY-4.0).

## Arquitectura

- **Variables** (`volstack/features.py`). Varianza de cada minuto (Garman–Klass) y varianza realizada en 1, 5, 15 min y más atrás.
- **Volatilidad** (`volstack/har.py`). Una regresión HAR por horizonte (1–14 min) sobre el logaritmo de la varianza, con la corrección de Duan; por defecto mira 1, 5, 15, 60, 240 y 1440 min atrás, y la hora del día.
- **Precio** (`volstack/pricing.py`, `model.py`). t de Student con la cola ν y la escala c ajustadas por horizonte; se liquida con la media de 60 s (TWAP) → `prob_up`.
- **Comisiones y entrada** (`volstack/fees.py`, `strategy.py`). Comisión `rate·p·(1−p)` según el `feeSchedule` de cada mercado; reglas de valor y de cierre de par; Kelly fraccionado, con topes por operación y por mercado.
- **Datos de mercado (solo lectura)** (`volstack/feeds.py`, `polymarket.py`). Operaciones y libro de Binance; mercados, libros por websocket y resultados de Polymarket. El precio en vivo de Chainlink, con el que se liquida, pide cuenta desde el 30 de noviembre de 2026, así que se calcula con el de Binance: su [error típico](reports/gap_study.md) es de 0,5 puntos básicos.
- **Simulador** (`volstack/paper.py`, `account.py`, `dashboard.html`). Todos los mercados a 4 Hz, compras contra el libro, una cuenta ficticia y el panel por websocket.
- **Evaluación** (`volstack/backtest.py`, `report.py`, `replay.py`). Backtest hacia delante con informe en HTML; repetición contra libros de órdenes grabados.
  [Una prueba](tests/test_backtest.py) cambia todos los precios a partir de un minuto y comprueba que ninguna decisión anterior se mueve.

<details>
<summary>Las dos ecuaciones</summary>

**HAR** ([Corsi, 2009](https://doi.org/10.1093/jjfinec/nbp001)), un ajuste por mínimos cuadrados para cada horizonte τ:

$$\ln\frac{RV_{\text{fwd}}(\tau)}{\tau} = \beta_0 + \sum_k \beta_k \ln\frac{RV_k}{k}$$

más un término para la hora del día y otro para el fin de semana.

**Precio con la t de Student**

$$p_{\text{Up}} = 1 - T_\nu\left(\frac{\ln(K/S) - \mu_\tau}{s_\tau}\right)$$

$$s_\tau = c \sqrt{v_\tau \cdot \frac{\nu-2}{\nu}}$$

Reglas de entrada: la de **valor** compra cuando el valor del modelo − (ask + comisión) pasa de un umbral; la de **cierre de par** compra
el otro lado cuando el coste medio del par Up + Down, comisiones incluidas, queda por debajo de 1 $ menos un margen.

</details>

## Resultados

Backtest de calibración con las barras de 1 minuto de BTC/USD en Bitstamp, del 1 abr 2025 al 27 nov 2026. El modelo se
vuelve a ajustar cada mes, solo con datos anteriores a ese mes: **1,51 M** de decisiones que no había visto (813.414 a 15 minutos y 697.220 a 5).
Cuanto menor es la pérdida logarítmica, mejores son las probabilidades.

**Mercados de 15 minutos**

| Modelo | Pérdida log. | Brier |
|---|---:|---:|
| ingenuo (volatilidad de 30 días, normal) | 0,4772 | 0,1545 |
| volatilidad EWMA + normal | 0,4717<br>−1,15&nbsp;% | 0,1518 |
| HAR ampliado + normal | 0,4627<br>−3,04&nbsp;% | 0,1507 |
| HAR(1,5,15) + t de Student | 0,4489<br>−5,93&nbsp;% | 0,1496 |
| **HAR ampliado + t de Student** | **0,4480**<br>**−6,13&nbsp;%** | **0,1494** |

**Mercados de 5 minutos**

| Modelo | Pérdida log. | Brier |
|---|---:|---:|
| ingenuo (volatilidad de 30 días, normal) | 0,4629 | 0,1487 |
| volatilidad EWMA + normal | 0,4504<br>−2,70&nbsp;% | 0,1440 |
| HAR ampliado + normal | 0,4444<br>−4,01&nbsp;% | 0,1432 |
| HAR(1,5,15) + t de Student | 0,4312<br>−6,86&nbsp;% | 0,1426 |
| **HAR ampliado + t de Student** | **0,4304**<br>**−7,02&nbsp;%** | **0,1424** |

El porcentaje debajo de cada pérdida la compara con la del modelo ingenuo.

Último ajuste, por horizonte: índice de cola ν de 3,04 (1 min) a 4,24 (14 min); R² del HAR de 0,553 a 0,764.
Las colas gordas ayudan más que mirar más atrás: con una distribución normal, el HAR ampliado se queda más o menos en la mitad de la mejora.

El mejor modelo gana al ingenuo y al EWMA en **cada uno de los 20 meses**, a 15 y a 5 minutos: míralo [mes a mes](reports/backtest.md#month-by-month) (en inglés).

Fuente: [`reports/backtest.md`](reports/backtest.md), de `python -m volstack backtest`. Gráficos: `scripts/readme_charts.py`.
Datos: barras de 1 min de BTC/USD en Bitstamp, de [ff137/bitstamp-btcusd-minute-data](https://github.com/ff137/bitstamp-btcusd-minute-data).

<picture>
  <source media="(max-width: 600px) and (prefers-color-scheme: dark)" srcset="docs/assets/backtest-tall-es-dark.svg">
  <source media="(max-width: 600px)" srcset="docs/assets/backtest-tall-es-light.svg">
  <source media="(prefers-color-scheme: dark)" srcset="docs/assets/backtest-wide-es-dark.svg">
  <img src="docs/assets/backtest-wide-es-light.svg" width="100%" alt="Dos gráficos. La pérdida logarítmica frente al modelo ingenuo según los minutos que quedan: los dos modelos con t de Student mejoran desde un 1,8 % a catorce minutos hasta más de un 10 % a un minuto, y los que usan una normal no pasan del 4,2 %. La calibración: el modelo con t de Student se queda a 1 punto, más o menos, de lo que pasa, en cualquier probabilidad, y el ingenuo se desvía hasta 5.">
</picture>

### Las reglas de entrada, en días que no habían visto

Un [estudio de la ventaja](reports/edge_study.md) con dos semanas de noviembre eligió las reglas de entrada, y la mejor daba un +10,2 % por dólar.
Aplicada sin tocar nada a 7 días posteriores (14–21 dic 2026), dio un −0,0 %, y las reglas que trae el simulador un +1,3 %, con un intervalo del 90 % de [−10, +12].
En esos días el precio del mercado tuvo mejor pérdida logarítmica que el modelo: cuando los dos discrepaban mucho, casi siempre se equivocaba el modelo.

<picture>
  <source media="(max-width: 600px) and (prefers-color-scheme: dark)" srcset="docs/assets/holdout-tall-es-dark.svg">
  <source media="(max-width: 600px)" srcset="docs/assets/holdout-tall-es-light.svg">
  <source media="(prefers-color-scheme: dark)" srcset="docs/assets/holdout-wide-es-dark.svg">
  <img src="docs/assets/holdout-wide-es-light.svg" width="100%" alt="Lo que da por dólar cada una de cinco reglas de entrada. En el estudio de noviembre, las reglas C, D y E dieron un 5,3, un 10,2 y un 7,1 %; en 7 días nuevos de diciembre dieron menos 0,9, menos 0,0 y 0,3 %, con intervalos del 90 % que incluyen el cero. La que trae el simulador dio un 1,3 %, entre menos 10 y 12. La regla A, sin corregir, perdió un 8,2 % en el estudio y un 9,6 % en los días nuevos.">
</picture>

[Una ventaja del +10 % que no existía](docs/CASE_STUDY.es.md) lo cuenta desde el principio. El informe completo, con las comprobaciones de robustez y lo que queda reservado para una prueba final, está en [`reports/holdout.md`](reports/holdout.md).

**Lo que el backtest no demuestra:** que se gane dinero en Polymarket. Estar bien calibrado no es tener ventaja sobre el libro. El simulador
compra contra el libro que acaba de leer, sin latencia ni cola, así que es optimista; solo opera como taker; y
el modelo se entrena con Bitstamp mientras los mercados se liquidan con Chainlink, y eso importa cuando S está cerca de K.
Los filtros de entrada de `paper` salen del estudio, y la comprobación de arriba no los respalda.

## Aviso

Es un proyecto de investigación y simulación. Todos los saldos, compras y resultados que enseña son simulados, con dinero
ficticio; el código solo lee datos públicos del mercado y nunca envía órdenes. Las cifras del backtest y del simulador no
predicen ganancias reales, y nada de este repositorio es consejo financiero, de inversión ni de trading.
Los mercados de predicción están restringidos en algunos países; comprueba las normas del tuyo.

## Licencia

[MIT](LICENSE) © 2026 Carlos López Parga.

<sub>Colores y medidas del panel: <a href=".design/DESIGN.md"><code>.design/DESIGN.md</code></a>.</sub>

---

<sub>De <a href="https://github.com/carloslopezparga">Carlos López Parga</a> · <a href="https://www.linkedin.com/in/carloslopezparga">LinkedIn</a> · la imagen es una <a href="https://github.com/carloslopezparga/carloslopezparga/tree/main/scripts/blender">escena de Blender escrita en Python</a></sub>
