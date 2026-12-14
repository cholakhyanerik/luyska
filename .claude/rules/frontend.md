---
paths:
  - "src/luyska/templates/**"
  - "src/luyska/static/**"
  - "src/luyska/web/og.py"
---

# Frontend and design (rule 15)

**The design system is `docs/design-system.pdf` — «Dashboard ’69» v1.0.3.** It is mandatory for
the site, the bot, emails and OG (share) images. When code and the PDF disagree, the PDF wins.
**Order of authority inside the PDF (p. 2):** written rules → `tokens.css` and base CSS
(pp. 26–27) → mockups. Mockups show layout and hierarchy with sample data; take sizes, colours
and copy from the rules, the tokens and the strings table (p. 24), never from a mockup. A
D-entry in `docs/decisions.md` is needed only to depart from a written rule (or the tokens /
base CSS); a mockup that differs from a rule is not a departure — follow the rule, log nothing.
The summary below covers daily work; open the PDF for components (pp. 17–18), screens
(pp. 19–22), channels (p. 23), copy (p. 24), contrast tables (p. 8), `tokens.css` (p. 26), base
CSS (p. 27) and the review checklist (p. 28). Bot message format: `.claude/rules/bot.md`.

## Design system in short
- **Dark only:** `color-scheme: dark`, no light theme, no toggle, no `prefers-color-scheme`.
  Brightest colour is Ivory `#EEE6D3`, never `#FFF`. `<meta name="theme-color" content="#0D0C0A">`.
- **One menu, top only (pp. 13–14).** Every desktop header: wordmark, five items, language
  switch and sign-in «Մուտք» (pp. 13, 22; it arrives with site login, LUY-054). Panels open on
  `:hover` / `:focus-within`, close 150 ms after the pointer leaves, Esc closes. Below 1024 px or
  `(hover: none)`: a «ՄԵՆՅՈՒ» button in the header, panel drops from the top (`<details>`) with
  the same items in the same order, then the language switch and sign-in. The phone panel never
  shows «Ստուգել հասցեն» — p. 13 only allows it, we leave it out (D-020). Items with panels are
  `<button aria-expanded>` (JS sets `aria-expanded`; without JS the menu still works). No
  navigation sidebars, side drawers, bottom navigation bars or nested flyouts. Action panels
  are not navigation and are allowed: the two-button bar (Follow · Report) at the bottom of the
  phone address result (p. 21) and the map's left panel / phone bottom sheet (p. 22).
- **The Line (pp. 15, 27):** every link and button draws a line under its text on hover,
  `:focus-visible` and `:active` (touch) — 180 ms, left to right. 2 px for menu links, the current
  menu page (`aria-current="page"`, always shown) and buttons; 1 px for text links. Links inside
  running text: dotted line at rest, solid on hover, focus and `:active`. Disabled elements never
  show it. No colour-only hover, no lift, no shadows.
- **Images:** zoom inside a fixed frame, `scale(1.06)`, 400 ms, only when the pointer is on the
  image itself, only with `(hover: hover) and (pointer: fine)`. Original image at rest. Never
  zoom logos, icons, avatars, the map, charts or the gauge.
- **One font:** Google Sans, weights 400/500/700, self-hosted woff2 (latin, latin-ext, cyrillic,
  armenian) with `OFL.txt`. No italics, no second font. Times use `tabular-nums`. Google Sans
  has no Armenian ․ (U+2024): write abbreviations with a period (պող., փ.).
- **Colour means state:** amber `#F0B340` = planned + focus ring, red `#F0634B` = emergency,
  green `#8CBF7B` = all clear. Never decoration, always paired with a word or icon. Amber is
  never a button fill; red marks only the "I have no power" button and destructive actions; red
  fills carry dark (Asphalt) text — ivory on red fails AA.
- **One primary button per screen (pp. 13, 17, 20):** the main action (Check, Follow) — ivory
  fill, Asphalt label. Alternatives are secondary (Control border, ivory label) or text buttons.
  The header's «Ստուգել հասցեն» is secondary (outline), optional, and only on pages other than
  home — the home page's primary is the address form's «Ստուգել» (pp. 13, 19). Sizes (p. 17):
  48 default, 56 hero, 40 dense (desktop), 64 for the home hero address field; on phones
  primary buttons are full width and 56 px tall (p. 21). Short labels where space is tight:
  `place.follow_short` «Հետևել»,
  `report.no_power_short` «Լույս չկա» (p. 24).
- **Chips show state only (pp. 17, 20):** planned, emergency, no outage, possibly yours,
  restored. The source is text («Աղբյուր՝ ena.am»), never a chip.
- **UPPERCASE (p. 10)** only for overlines, menu items, buttons and chips — short labels of at
  most four words. Headings in sentence case; no full stops in headings and buttons.
- **Brand marks (pp. 12, 21, 23):** wordmark «ԼՈՒՅՍ ԿԱ՞» at a font size of 16 px or more; the
  email header uses 16 px. The 24-hour gauge only on a single address result and share images,
  220 px on phones; lists use the ruler.
- **Only tokens from `tokens.css`.** Body text 17 px or larger, WCAG AA contrast, tap targets
  48 px or larger. Ranges use an en dash (10:00–17:00), dates dd.mm.yyyy, 24-hour time.
  Exceptions (p. 28): media-query breakpoints (CSS cannot use variables there); emails and OG images
  cannot read CSS variables, so they reuse the token values — never new ones.
- **Copy (p. 24):** calm and factual. Alerts (bot and email) always use one order — the answer,
  then place, then time, then kind + source (p. 23); pages lead with the answer too.
- **Minimal:** hairlines, no gradients (the solid `linear-gradient(currentColor …)` that draws
  The Line is not a gradient), no illustrations. The double stripe at most once per screen.
- Focus ring: 2 px amber outline, offset 3 px, plus The Line. `prefers-reduced-motion`: no
  zoom, no slide; the line and panels appear instantly.
- Emails (p. 23): dark, max width 600 px, `<meta name="color-scheme" content="dark">`, inline
  styles, body in the bot order as the p. 23 email sample shows, one button, unsubscribe per
  place. OG images: 1200 × 630, dark, generated per page in the page language.

## Build
- No frameworks, no bundlers: Jinja server-side rendering, plain HTML, CSS and ES modules in
  `static/`. Leaflet + OpenStreetMap via one `<script>` tag (pinned version + SRI hash), only on
  the map page; tiles darkened with the CSS filter from p. 27.
- When touching a page, improve UI/UX if you can — within the design system.
- Mobile-first: most visitors come from phones and Telegram links. Core flows (address check,
  subscribe) work without JS; JS adds autocomplete and the map (progressive enhancement).
- Accessibility: WCAG 2.2 AA, real `<label>`s, visible focus, keyboard navigation, correct `lang`
  per page, state never shown by colour alone.
- Performance: `defer` scripts; `tokens.css` first, then one CSS file for base + components
  (< 30 KB gzip); no layout shift; cache headers on static files; aim for LCP < 2.5 s on 4G
  and Lighthouse ≥ 90.
- CSP-ready: no inline scripts or `onclick`; data via `data-*` attributes.
- Positioning in copy: "power at your address" first, then "everything in one bot" (power,
  water, gas). See the competitor notes in `docs/`.
