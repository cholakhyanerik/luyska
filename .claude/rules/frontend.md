---
paths:
  - "src/luyska/templates/**"
  - "src/luyska/static/**"
---

# Frontend and design (rule 15)

- No frameworks, no bundlers: Jinja server-side rendering, plain HTML, CSS and ES modules in
  `static/`. Leaflet + OpenStreetMap via one `<script>` tag (pinned version + SRI hash).
- **Follow the design system.** Colours, spacing, radii and type scale are CSS custom properties
  in `static/css/tokens.css` (created by the design-tokens task). Never hard-code values that a
  token covers. When touching a page, improve UI/UX if you can — within the system.
- Mobile-first: most visitors come from phones and Telegram links. Core flows (address check,
  subscribe) work without JS; JS adds autocomplete and the map (progressive enhancement).
- Accessibility: WCAG AA contrast, real `<label>`s, visible focus, keyboard navigation, correct
  `lang` per page.
- Performance: `defer` scripts, small CSS, no layout shift, cache headers on static files;
  aim for LCP < 2.5 s on 4G and Lighthouse ≥ 90.
- CSP-ready: no inline scripts or `onclick`; data via `data-*` attributes.
- Positioning in copy: "power at your address" first, then "everything in one bot" (light,
  water, gas). See the competitor notes in `docs/`.
