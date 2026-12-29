# .design

Diseño del panel del simulador, fuera de su código.

| Archivo | Qué es |
|---|---|
| `DESIGN.md` | tokens (color, tipografía, radios, trazo), cómo se aplican al panel y qué queda fuera |
| `README.md` | esto |

El sistema vive en `volstack/dashboard.html`: los tokens están en `:root`, al principio del `<style>`.

## Comprobar el panel

```bash
python -m volstack demo --speed 10 --open     # datos inventados, sin red de mercado: http://127.0.0.1:8766
```

Mirar a 1440 px y a 375 px: cabecera en una línea en escritorio, sin scroll horizontal en móvil, títulos de
panel sin cortar, y el botón de tema (ámbar / azul) funcionando. Si cambia algo, hay que mirarlo en los dos
idiomas: en inglés los textos miden otra cosa.
