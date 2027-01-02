# Mannequin Doll · 360° turntable

A stylized, ball-jointed 3D mannequin doll on a rotating turntable. Open `index.html`
in any modern browser: it is one self-contained file (Three.js is bundled in, so it
works offline).

- **Looks:** plain mannequin · Look 1 (plaid overshirt, grey lace slip dress, crew
  socks, sneakers) · Look 2 (baby-blue crop tee, black denim shorts, glasses).
- **Poses:** Stand, Lean, Wave, T-pose (animated transitions).
- **Controls:** drag to orbit, scroll or pinch to zoom, Space to pause the spin, 1/2/3
  to switch looks, and Front/Side/Back snaps. "Save PNG snapshot" downloads the view.
- **URL options:** `?look=mannequin|plaid|park&pose=stand|lean|wave|tpose&spin=0&angle=1.57`

Everything is procedural (lofted body parts, generated hair strands and canvas
textures): no photos or external assets are used.

## Rebuild

```bash
npm install
npm run build   # writes index.html from src/main.js + src/template.html
```
