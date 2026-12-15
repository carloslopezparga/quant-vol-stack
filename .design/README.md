# .design

Diseño del repo, fuera del código del simulador.

| Archivo | Qué es |
|---|---|
| `DESIGN.md` | tokens (color, tipografía, radios, trazo), cómo se aplican al panel y al hero, y qué queda fuera |
| `README.md` | esto |

## Piezas que usan el sistema

- `docs/hero.svg`: hero del README. Se genera con `scripts/make_hero.py`; no se edita a mano.
- `volstack/dashboard.html`: panel del simulador. Los tokens están en `:root`, al principio del `<style>`.

## Regenerar el hero

```bash
pip install fonttools brotli          # solo para este script; no está en requirements.txt
python scripts/make_hero.py
```

Descarga Syne e Instrument Sans de `github.com/google/fonts` a `data/fonts/` (ignorado por git), fija los
pesos, recorta cada fuente a los glifos que usa el texto y las incrusta en el SVG. El script comprueba el
contraste de los colores y que los textos no se pisen; si cambias un texto y algo no cabe, falla.

Fuentes: Syne (© 2017 The Syne Project Authors) e Instrument Sans (© 2022 The Instrument Sans Project
Authors), ambas bajo SIL Open Font License 1.1, sin nombres reservados. Los subconjuntos conservan sus
registros de copyright y licencia.

## Comprobar el panel

```bash
python -m volstack demo --speed 10 --open     # datos inventados, sin red de mercado: http://127.0.0.1:8766
```

Mirar a 1440 px y a 375 px: cabecera en una línea en escritorio, sin scroll horizontal en móvil, títulos de
panel sin cortar, y el botón de tema (ámbar / azul) funcionando.
