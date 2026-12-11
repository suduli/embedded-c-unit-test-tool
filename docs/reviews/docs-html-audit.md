# Docs HTML audit (TASK-018), 2026-12-11

Pages: the four in `docs/` and the nine in `docs/diagrams/`.

| Check | Before | After |
|---|---|---|
| `lang`, `<title>`, one `<h1>`, image alt text, relative links and anchors | all pass | unchanged |
| meta description | 0 of 13 | 13 of 13 |
| external network assets (Google Fonts) | 11 pages | none; the existing local font fallbacks apply |
| heading level skipped after `<h1>` | 11 pages (`h1` to `h3`) | the `h3` carries `aria-level="2"`; the tag and its styling are unchanged |
| text contrast (WCAG AA) | one small label at 4.46:1 on 11 pages | its colour lightened |

Contrast was measured from rendered styles in the default theme, over HTML text with flat
backgrounds. Not measured: SVG diagram text, gradient backgrounds, the other themes.

`index.html` and `components.html` are generated; their description comes from
`design/trace/trace_check.py`.

The diagram pages are Archify exports: regenerating them would undo these edits.
