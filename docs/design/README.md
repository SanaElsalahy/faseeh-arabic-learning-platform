# Faseeh design artifacts

Hi-fi design documentation for the Faseeh (فصيح) learner experience. The React frontend in
[`frontend/`](../../frontend/) implements this system; the Streamlit dashboard in
[`app/demo/`](../../app/demo/) is a developer tool and does not follow it.

| Artifact | File |
|---|---|
| Information architecture, navigation model, screen inventory | [information-architecture.md](information-architecture.md) |
| User journeys (new learner, returning learner, teacher reviewer) | [user-journeys.md](user-journeys.md) |
| User flows per screen (Mermaid) and the agent interaction flow | [user-flows.md](user-flows.md) |
| Design system: tokens, typography (Arabic + Latin), colour, spacing, components | [design-system.md](design-system.md) |
| Component specifications and states | [components.md](components.md) |
| Hi-fi wireframes of the 14 screens (desktop + mobile), interactive HTML | [wireframes/faseeh-hifi-wireframes.html](wireframes/faseeh-hifi-wireframes.html) |

Open the wireframes file in a browser. It is self-contained (no build step), uses the same
tokens as `frontend/src/styles.css`, and renders Arabic right-to-left with English left-to-right.

## Principles

1. **Four skills first.** Reading, Writing, Listening and Speaking are the primary navigation and
   the dashboard's launch cards. Vocabulary and Grammar are support skills reached from the
   dashboard and the sidebar's "Support" group.
2. **Honest data.** Every number on screen comes from the learner's own approved attempts; empty
   states say so. Content is labelled *approved dataset content*, *team draft* or *demonstration item*.
3. **Mixed-direction typography.** Arabic blocks are `dir="rtl"` `lang="ar"` with a Naskh-style
   face at 1.3-1.6× the Latin size and a longer line-height; English guidance stays LTR.
4. **The agents are visible, not magic.** Results carry the Critic decision and an expandable
   trace of the Supervisor graph; speaking results say what was measured and what was not.
5. **Accessible by default.** WCAG AA contrast on all text tokens, keyboard-reachable controls,
   `aria-pressed`/`aria-current` on tabs and navigation, live regions for results.
