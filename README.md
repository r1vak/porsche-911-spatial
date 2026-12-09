# porsche-911-spatial

Multi-engine 2.5D spatial & parallax study exploring how far separated layered plates (`assets/`) can be pushed across three rendering approaches: **GSAP + 2.5D DOM**, **WebGL2 / Three.js**, and **headless Blender (`bpy`)**.

## Variants

| Variant | Engine | Contact Sheet |
| --- | --- | --- |
| `scene.html` + `variant_a_inspector/` | Interactive Inspector + GSAP / WebGL2 | ![Variant A](variant_a_inspector/sheet_a.png) |
| `variant_b_spatial/` | Three.js / WebGL2 spatial bullet-time pass | ![Variant B](variant_b_spatial/sheet_b.png) |
| `variant_c_blender/` | Headless Blender `bpy` layered glass slabs (`porsche_layers.blend`) | ![Variant C](variant_c_blender/sheet_c.png) |

## Running Locally

Serve the repository over HTTP to inspect the browser scenes (`scene.html`, `variant_a_inspector/index.html`, `variant_b_spatial/index.html`):

```bash
python3 -m http.server 8090
```

Synthesize the procedural WAV soundtracks:

```bash
npm run audio
npm run audio:variants
```

Render the Blender glass-slab variant headlessly (requires Blender 4.x / 5.x):

```bash
blender -b -P variant_c_blender/scene_c.py
```

## License

[MIT](LICENSE)
