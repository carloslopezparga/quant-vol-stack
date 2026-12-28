# Sistema de diseño · quant-vol-stack

Sistema común de los repos de Carlos, aplicado aquí al hero del README (`docs/hero.svg`) y al panel del
simulador (`volstack/dashboard.html`). Oscuro, sobrio, un solo acento cálido.

## Tokens

| Token | Valor | Uso |
|---|---|---|
| Fondo | `#0b0b0b` | fondo de página y del hero |
| Tinta | `#f2ede6` | texto principal |
| Tinta 2 | `#bdb5aa` | texto secundario, etiquetas |
| Tinta 3 | `#a39c92` | pies, notas, ejes |
| Acento | `#d9a441` (ámbar) | marca, selección, foco, aviso de simulación |
| Acento claro | `#efd29b` | texto sobre fondos con tinte ámbar |
| Trazo | `1px rgba(242,237,230,.14)` | bordes de tarjetas y separadores |
| Trazo fuerte | `1px rgba(242,237,230,.26)` | bordes interiores que necesitan más presencia |
| Radio | `18px` | superficies de primer nivel (paneles, cabecera, tarjetas de mercado, hero) |
| Radio interior | `9px` o menos | cajas dentro de un panel (los radios bajan al anidar) |
| Titulares | **Syne** (600–700) | título del hero, marca `volstack`, títulos de panel |
| Texto | **Instrument Sans** (400–600) | subtítulos, pies, notas, avisos |
| Datos | JetBrains Mono, cifras tabulares | precios, P&L, tablas, gráficos (excepción deliberada, ver abajo) |

Contraste (WCAG 2.x) sobre `#0b0b0b`: tinta 16,9 · tinta 2 9,7 · tinta 3 7,2 · ámbar 8,8. En el panel
renderizado (`demo`, 1440 px), el texto en tinta 2 y 3 queda en ~9:1 de mediana y ~4,6:1 en el peor caso
visto (filas seleccionadas con tinte ámbar). Mínimo exigido: 4,5:1.

## En el panel (`volstack/dashboard.html`)

Solo CSS: el tema por defecto («ámbar») de `:root` usa estos tokens. Nombres de variable:

| Variable | Token |
|---|---|
| `--bg`, `--bgc` | fondo |
| `--tx`, `--tx2`, `--tx3` | tinta, tinta 2, tinta 3 |
| `--ac`, `--ac-rgb`, `--act` | acento, acento claro |
| `--ln`, `--rim` / `--ln2` | trazo / trazo fuerte |
| `--rad` / `--rad2` | radio / radio interior |
| `--display`, `--sans`, `--mono` | Syne, Instrument Sans, JetBrains Mono |

Reglas:

- **Las cifras se quedan en mono.** Es un terminal de datos: columnas alineadas y números tabulares
  importan más que la uniformidad tipográfica. Syne va en la marca y en los títulos de panel; Instrument
  Sans en pies (`.cap`), notas (`.mnote`) y avisos (`.banner`).
- **Colores semánticos intactos.** Verde = Up / ganancia, rojo = Down / pérdida, amarillo = umbral,
  cian = mercado. No son decoración: no se sustituyen por el acento.
- **El tema «azul»** (botón de la cabecera) sigue como alternativa y no forma parte del sistema.
- Syne ensancha mucho con el peso: en mayúsculas pequeñas, 600; en móvil, menos espaciado entre letras.
  Más ancho que eso parte la cabecera o corta títulos a 375 px.

## En el hero (`docs/hero.svg`)

1200 × 400, alineado a la izquierda: título en Syne 700 con los guiones en ámbar, subtítulo en dos niveles,
una Student-t frente a una normal (las colas gordas son el resultado principal del backtest) y una fila con
los hechos del modelo y el aviso «Simulation only» en ámbar. Sin animación. Las fuentes van incrustadas
como subconjuntos WOFF2 porque GitHub muestra el SVG como `<img>`, que no carga fuentes externas.

## Fuera del sistema (a propósito)

- `volstack/dashboard_glass.html` (`/glass`): el panel anterior, se conserva tal cual.
- `reports/backtest_report.html`: generado por `report.py`.
- Imágenes de `docs/assets/`: los gráficos de resultados (`backtest-*.svg`, `stability-*.svg`, `holdout-*.svg`, de `scripts/readme_charts.py`)
  van en claro y oscuro con los colores de GitHub, para leerse dentro del README. Los SVG de terminal siguen
  con la paleta anterior (`scripts/make_terminal_assets.py`). `dashboard-*` es el núcleo del panel, filmado sobre la grabación
  de `scripts/record_demo.py`.
