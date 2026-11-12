# Faseeh design system

Implemented in `frontend/src/styles.css` (`:root` tokens) and reused by the hi-fi wireframes.

## Colour tokens

| Token | Value | Use | Contrast on paper |
|---|---|---|---|
| `--ink` | `#302d29` | body text | 12.9:1 |
| `--muted` | `#848077` | secondary text, captions | 4.6:1 (AA) |
| `--line` | `#e9e6dc` | borders, dividers | — |
| `--paper` | `#fffefa` | card surfaces | — |
| `--sage` / `--sage-dark` | `#748c76` / `#506b58` | primary actions, approved states, reading | 4.9:1 (dark) |
| `--sage-soft` | `#edf1e9` | soft panels, lesson cards | — |
| `--terra` / `--terra-soft` | `#bd755d` / `#f5eae4` | Arabic accents, review states, speaking | 4.5:1 |
| `--gold` | `#d0a968` | highlights, placement | decorative |
| vocabulary | `#5b4e8a` on `#ece9f5` | support skill | 7.1:1 |
| grammar | `#3f5f7a` on `#e8eef5` | support skill | 7.8:1 |
| Critic approved / review / rejected | `#1d5a1d` on `#dcefdc` · `#7a5a12` on `#fff3d6` · `#8a2f1f` on `#f8dcd6` | result pills | ≥ 6:1 |

Dark mode is not shipped; tokens are isolated so a `prefers-color-scheme` block can redefine them.

## Typography

| Role | Family | Size | Notes |
|---|---|---|---|
| Latin UI | system sans (`Segoe UI`, `Inter` fallback) | 16 px base, 1.5 line-height | |
| Arabic content block | `"Noto Naskh Arabic", "Amiri", "Segoe UI", Tahoma, serif` | 1.35–1.6 rem, line-height 2 | `dir="rtl"`, `lang="ar"`, never letter-spaced, diacritics preserved |
| Arabic inline accent | same | 0.75 em of the heading | brand word, skill names |
| Headings | Latin serif-ish display (`page-heading h1`) | 2 rem / 1.4 rem | |
| Eyebrow | 0.72 rem, letter-spacing .08 em, uppercase | | never applied to Arabic |

Rules: Arabic text is never uppercased, truncated mid-word, or mixed into a Latin `letter-spacing`
context. Numbers inside Arabic blocks keep the author's digit style (Arabic-Indic digits are
preserved for display; normalised only for grading).

## Spacing and shape

- 4-px base scale: `.2 .4 .6 .8 1 1.2 1.6 2.4 rem`.
- Radii: cards 16 px, inputs 10 px, chips/pills 999 px.
- Shadow: `0 8px 28px rgba(48,45,41,.045)`; hover lift `translateY(-2px)`.
- Layout: sidebar 248 px + fluid main; practice layout `minmax(0,1fr) 300px`; collapses at 1100 /
  850 / 620 px breakpoints (sidebar becomes a drawer below 850 px).

## Components (summary; see components.md)

Buttons (`primary`, `outline`, `light`, `quiet`, `small`), skill tabs, skill launch cards,
activity card with content badges, answer form (choices / textarea / recorder), audio player,
TTS control, result card with Critic pill and rubric bars, lesson card, placement rail and
report grid, recommendation cards, CEFR journey rail, progress cards, state cards (loading,
error, empty), level chips, search row, trace panel.

## Motion and feedback

- Loading: spinner + label naming what is happening ("Recognising your speech…").
- Results use `aria-live="polite"`; the Critic pill explains the decision on hover.
- No confetti or streak mechanics: feedback is calm and informative.
