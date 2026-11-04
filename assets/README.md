# assets/

Recursos visuales del proyecto.

| Archivo | Uso |
| --- | --- |
| `demo.gif` | GIF principal de la demo, referenciado desde el README |
| `demo.png` | Captura estática alternativa, si no hay GIF |

## Cómo publicar el GIF

1. Grabá la secuencia: línea base → alteración externa → detección en consola.
2. Guardá el archivo como `assets/demo.gif` (1280 × 720 o superior).
3. En el `README.md`, sección **Espacio para Demo**, reemplazá el bloque
   reservado por:

```markdown
![Demostración del flujo: línea base, alteración y detección](assets/demo.gif)
```

4. Subilo con `git add assets/demo.gif && git commit -m "docs: agrega demo en gif"`.
