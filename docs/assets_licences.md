# Assets, Fonts & Icons Licence Inventory

Inventory of visual assets, typography, and icon libraries bundled in `public/assets/`, `public/`, and `frontend/`.

> **Important Notice:** Raster images and brand plates generated or cropped during UI authoring are marked `unknown, owner must confirm` until the repository owner confirms generation terms, third-party inspiration clearance, and redistribution rights.

---

## 1. Raster Images & Brand Graphics (`public/assets/`)

| File | Usage | Origin | Licence / Confirmation Status |
|---|---|---|---|
| `public/assets/logo-64.png` | Navbar / footer 64px EcoLens icon | Cropped/resized from user-supplied / AI-authored leaf emblem | `unknown, owner must confirm` |
| `public/assets/logo-192.png` | Navbar 192px EcoLens icon | Same | `unknown, owner must confirm` |
| `public/assets/logo-512.png` | Desktop app / PWA 512px icon | Same | `unknown, owner must confirm` |
| `public/assets/hero-aaa-plate.jpg` | Daylight theme landing hero backdrop | Derived/composed from user-supplied UI reference plate | `unknown, owner must confirm` |
| `public/assets/og-ecolens.jpg` | OpenGraph / Twitter social preview image (`1200×630`) | Cropped from `public/assets/hero-aaa-plate.jpg` | `unknown, owner must confirm` |
| `public/assets/hero-night-plate.jpg` | Night theme landing hero backdrop | Derived/composed from user-supplied night reference plate | `unknown, owner must confirm` |
| `public/assets/hero-forest.jpg` | Forest canopy scene (`/examples/`, hero texture) | AI-generated artwork (Nano Banana / `image-generator`) | `unknown, owner must confirm` |
| `public/assets/hero-renewable.jpg` | Solar & wind energy showcase slide | AI-generated artwork (`image-generator`) | `unknown, owner must confirm` |
| `public/assets/hero-supply.jpg` | Industrial supply chain showcase slide | AI-generated artwork (`image-generator`) | `unknown, owner must confirm` |
| `public/assets/hero-circular.jpg` | Circular economy & recycling slide | AI-generated artwork (`image-generator`) | `unknown, owner must confirm` |
| `public/assets/canopy-hydrology.jpg` | Forest watershed header (`/methodology/`) | AI-generated artwork (`image-generator`) | `unknown, owner must confirm` |
| `public/assets/canopy-lab.jpg` | Materials lab visual (`/why-ecolens.html` / cards) | AI-generated artwork (`image-generator`) | `unknown, owner must confirm` |
| `public/assets/ev-cutaway-3d.jpg` | EV battery & powertrain anatomy diagram | AI-generated technical artwork (`image-generator`) | `unknown, owner must confirm` |
| `public/assets/reel-agriculture.jpg` | Vertical farming / agri-food showcase slide | AI-generated artwork (`image-generator`) | `unknown, owner must confirm` |
| `public/assets/reel-construction.jpg` | Mass timber construction showcase slide | AI-generated artwork (`image-generator`) | `unknown, owner must confirm` |
| `public/assets/reel-industrial.jpg` | Semiconductor / precision fab showcase slide | AI-generated artwork (`image-generator`) | `unknown, owner must confirm` |
| `public/assets/step-botanical-impact.jpg` | Landing process anatomy visual | AI-generated artwork (`image-generator`) | `unknown, owner must confirm` |
| `public/assets/tmpl-ammonia-plant.jpg` | Ammonia & urea template preview card | AI-generated artwork (`image-generator`) | `unknown, owner must confirm` |
| `public/assets/tmpl-artisan-bakery.jpg` | Sliced wheat bread template preview card | AI-generated artwork (`image-generator`) | `unknown, owner must confirm` |
| `public/assets/tmpl-corrugated-packaging.jpg` | Corrugated packaging template preview card | AI-generated artwork (`image-generator`) | `unknown, owner must confirm` |

---

## 2. Fonts & Vector Icons (`public/` & `frontend/`)

| Asset / Library | Files Referencing | Source | Licence |
|---|---|---|---|
| **Inter** typeface | `public/index.html`, `public/app.html`, `public/why-ecolens.html` (Google Fonts CDN) | Rasmus Andersson / Google Fonts | SIL Open Font License 1.1 (`OFL-1.1`, confirm CDN privacy/offline bundling if distributing offline) |
| **Manrope** typeface | Same | Mikhail Sharanda / Google Fonts | SIL Open Font License 1.1 (`OFL-1.1`) |
| **JetBrains Mono** typeface | Same | JetBrains / Google Fonts | SIL Open Font License 1.1 (`OFL-1.1`) |
| **Lucide Icons** (`lucide-react` `^0.511.0`) | Bundled via `frontend/package.json` into `public/app-dist/` | Lucide Contributors (`https://lucide.dev`) | ISC License (per npm package metadata; see `THIRD_PARTY_NOTICES.md`) |
| **Custom Minimal Leaf Cursor SVG & Canvas Diagrams** | `frontend/src/components/site/LeafCursor.tsx`, `ProductShowcase.tsx`, `ProductAnatomyExplorer.tsx` | Authored directly in repository source | `Apache-2.0` (project source; cursor shape adapted from user-supplied `01 Minimal Leaf Pointer` reference — `unknown, owner must confirm` if external asset) |
