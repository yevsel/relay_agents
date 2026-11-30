# Relay Agents — design notes

## What this screen is for

The signed-in dashboard has one job: **get a small-business owner from "no bot" to
"my assistant can answer a real question" in two steps.**

1. Connect a Telegram bot (the required action).
2. Add knowledge (files or a webpage).

Everything else is secondary. The dashboard is a setup flow first and a document
manager second. It is not a marketing page.

## Audience and theme

Audience: non-technical business owners. They need plain language, large readable
type, and one obvious next action.

Light theme is a decision, not a default: the product is content-first and the
audience reads it in daylight, on phones, often while doing something else.

## Palette

| Token | Value | Role |
|---|---|---|
| `--paper` | `#f6f6f1` | page ground, warm neutral |
| `--surface` | `#ffffff` | cards and inputs |
| `--surface-2` | `#f1f2ec` | quiet fills, help panels |
| `--ink` | `#1c221c` | primary text |
| `--muted` | `#5c665b` | secondary text (AA at 14px) |
| `--line` | `#dfe3da` | hairlines |
| `--green` | `#2f5a3a` | brand + primary action |
| `--green-soft` | `#e8efe4` | completed / connected state |
| `--clay` | `#9a5b32` | the single accent: current required step and errors |

Two cores (green, warm neutral) plus one accent (clay). The accent appears only on
the "Required" tag and error text. Green is reserved for the primary action, the
current nav row, and completed states.

## Typography

- Display: **Manrope** — geometric but warm, used for the brand and headings only.
- Body: **DM Sans** — humanist, wide apertures, good at 14–15px on small screens.

Chosen for the product's friendly, non-technical character; neither is used as a
default "AI product" pairing. No monospace headings, no wide-tracked uppercase labels.

Scale: 32/22/18 headings, 15 body, 14 controls, 13 meta, 12.5 minimum. Nothing below
12.5px. Interactive rows are at least 44px tall.

## Shape, elevation, motion

- Radii: 8 (controls), 12 (cards), 16 (feature panel). No pill-shaped everything.
- Shadow: only on surfaces that float above the page (toast, row menu, mobile sheet).
  Cards sit flat with a hairline border.
- Motion: the toast enters, the mobile sheet slides in. One-shot, purposeful. No
  pulses, no glow, no decorative loops. `prefers-reduced-motion` disables both.
- No glass, no grid texture, no gradient. The hero is removed entirely.

## Structure

- Sidebar shell is designed, not left at the starter value: grouped destinations,
  the current row marked with solid green (survives icon-only), and below 900px it
  becomes a real sheet with a trigger, Escape to close, and focus returned to the
  trigger.
- Removed: dead "Email support" nav, the static "All systems operational" pill, the
  glowing "SETUP IN PROGRESS" dot, the marketing hero, the duplicate empty
  knowledge-base card, the dead help icon button, and the template footer.
- Step 2 does not render fake disabled inputs while locked. It shows one honest line
  with a link back to step 1.
- Every empty/loading/error state names the cause and the next action.

## Vocabulary

- **Workspace** — the account that owns bots and documents.
- **Assistant** — the AI that answers.
- **Telegram bot** — the connection the owner creates with BotFather.
- **Knowledge base** — the files and pages the assistant answers from.

## Iconography

Small hand-picked inline SVG set, one stroke weight. The brand mark is two relay
chevrons (`»`) — messages passed along — not a sparkle. Unicode glyphs used as icons
were removed. External-link arrows appear only on links that leave the app.

## Public homepage

The homepage at `/` has one job: explain the product and send the right person to
**Start setup** (registration) or **Sign in**. The dashboard lives at `/app` and is
not the homepage.

- One H1 and one primary action. No second headline, no eyebrow, no "AI-powered"
  copy, no logo bar, no invented testimonials.
- The product moment is a clearly labelled example Telegram conversation, not a
  device mockup. The caption names where the answers come from.
- The page follows the real product story: what it answers from (documents and
  public pages), the two setup steps, then how each workspace stays separate.
  There is no pricing and no FAQ invented to fill a template.
- Sections alternate between a text column and a content column; source types are
  a definition list rather than identical feature cards. Only the setup steps carry
  large numerals.
- The clay accent marks the example label. Green stays on actions and completed
  states. No gradient, glow, grid texture, or decorative status dot.
- Auth is optional on `/`. Keycloak `check-sso` runs in a hidden iframe with a
  local `silent-check-sso.html`, so a signed-in visitor sees **Open dashboard**
  without a redirect and a logged-out visitor simply reads the page.
- Below 900px the nav keeps the brand and the auth action; the two anchor links
  drop rather than becoming a hamburger menu. The hero stacks, the chat example
  goes full width, and source rows become one column.
