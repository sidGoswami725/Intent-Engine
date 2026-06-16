# Frontend — Components, Structure, Style & Format

## Overview

The frontend is a **no-build, single-page React app**. It runs directly in the browser using CDN-loaded React 18, ReactDOM, and Babel standalone for JSX transpilation. There is no Webpack, Vite, or npm involved — opening `index.html` is enough.

All styling is done with **Tailwind CSS** (CDN version), supplemented by a small set of global `@keyframes` animations defined in `index.html`. The font stack is **Inter** (body) and **Playfair Display** (serif headings, unused currently), both loaded from Google Fonts.

---

## File Structure

```
frontend/
├── index.html          ← Entry point: loads all scripts, configures Tailwind
├── data.js             ← Demo fixture data (hardcoded backend response shapes)
├── api.js              ← All fetch calls to backend (port 8000) and context engine (port 8001)
├── tweaks-panel.jsx    ← Floating dev panel for live UI tweaks (accent, speed, density)
├── ui.jsx              ← Shared primitive components + utility helpers
├── home.jsx            ← Home/intent screen (IntentSurface + EntryCard + Calendar panel)
├── engine.jsx          ← "Thinking" animation screen (EngineMoment)
├── decision.jsx        ← Decision result screen (DecisionView + WhyPanel)
├── overlays.jsx        ← Full-screen overlays: MagicLinkScreen, ConfirmView, ErrorView
└── app.jsx             ← Root App component + TopBar + phase state machine
```

Scripts load in this order: `data.js` → `api.js` → `tweaks-panel.jsx` → `ui.jsx` → `home.jsx` → `engine.jsx` → `decision.jsx` → `overlays.jsx` → `app.jsx`.

---

## App State Machine (`app.jsx`)

The `App` component owns a `phase` state that drives which screen is shown:

```
intent → thinking → decision → confirmed
                 ↘ error
```

| Phase | Screen rendered |
|-------|----------------|
| `intent` | `IntentSurface` (home screen) |
| `thinking` | `EngineMoment` (loading animation) |
| `decision` | `DecisionView` (bundle result) |
| `confirmed` | `ConfirmView` (order placed) |
| `error` | `ErrorView` (unassembled/failure) |

The `thinking` phase resolves when **both** conditions are met: (a) the API call returns (`resolved = true`) and (b) the animation finishes (`animDone = true`). This prevents the UI from snapping straight to results before the animation completes.

---

## Components

### `TopBar` (`app.jsx`)

Sticky dark navigation bar.

- **Background:** `#131921` (Amazon dark navy)
- **Height:** 58px
- **Left:** Logo mark (accent-colored checkmark icon) + "Intent Engine" wordmark + "intent-to-commerce" subtitle
- **Right:** `PersonaSwitcher` + "engine online" indicator + `FIXTURE_MODE` badge when fixtures are active
- The accent color is a CSS custom property (`--accent`) that propagates through the whole tree

---

### `IntentSurface` (`home.jsx`)

The main home screen. Max width 820px, centered.

**Sections (top to bottom):**
1. **Eyebrow pill** — small rounded pill: "Intent → one explained decision, in seconds"
2. **Hero headline** — "What do you need?" (40px on mobile, 52px on desktop, extrabold)
3. **Subheading** — descriptive sentence in muted `#52606B`
4. **Search input row** — rounded-2xl white card with a search icon, rotating placeholder, text input, and "Resolve" button
5. **Demo chips** — quick-fill buttons below the input ("Try: pasta dinner for 4 tonight", etc.)
6. **Calendar sync status** — shown briefly after syncing, green checkmark pill
7. **Calendar events panel** — grid of event cards, shown after sync if `showCalPanel = true`
8. **Three entry cards** — `EntryCard` grid (Type / Magic Link / Calendar)
9. **Divider tagline** — "Three ways in — one engine, one decision"

**Input behavior:**
- Placeholder cycles through `DEMO_INPUTS` every 2.8s
- Enter key submits
- "Resolve" button styled with accent color when input has content, grey when empty

---

### `EntryCard` (`home.jsx`)

Reusable card button for the three input modes.

```
┌──────────────────────────────┐
│  [icon]              TAG     │
│                              │
│  Title                       │
│  Description sentence        │
└──────────────────────────────┘
```

- White background, `#E2E6E8` border
- Rounded-2xl, p-4
- Icon in a dark `#232F3E` rounded-xl badge (top-left)
- Tag label in small uppercase muted text (top-right)
- Hover: border darkens, subtle shadow appears
- Loading state: opacity-70, cursor-wait, icon pulses

---

### Calendar Events Panel (`home.jsx`)

A 1–2 column grid of event cards shown after calendar sync.

Each card shows:
- Intent label in orange (`#FF9900`) with a calendar icon
- Event title (bold, truncated)
- Date and attendees count
- Entity pills (up to 4) in amber: `bg-[#FFF3DF]`, `border-[#F6D79B]`, `text-[#7A5200]`
- "Resolve →" appears on hover for events with a detected intent
- Disabled/greyed out for events with no intent

---

### `EngineMoment` (`engine.jsx`)

The "thinking" state shown while the API call is in-flight.

- Dark pill spinner badge: "Resolving your intent" / "Scanning the link" / "Resolving calendar event"
- User's query displayed in large quoted text
- **Pipeline stepper** — 4 steps: Intent → Constraints → Deciding → Bundle
  - Steps animate forward over ~1 second (pace depends on `engineSpeed` tweak)
  - Active step: accent color circle, slightly scaled up
  - Complete step: dark `#232F3E` with white checkmark
  - Connecting lines fill in as steps complete
- **IntentSpec chips** — crystallize in one by one once the API response arrives: shows `category`, `goal_type`, `servings`, dietary flags, budget, etc.
  - Chips pop in with a scale+opacity animation

**Speed multipliers** (from TweaksPanel):
| Setting | Multiplier |
|---------|-----------|
| instant | 0.35× |
| fast | 1× (default) |
| cinematic | 1.7× |

---

### `DecisionView` (`decision.jsx`)

The main results screen. Two-column layout on desktop (1.35:1 ratio), stacked on mobile.

**Left panel — The Bundle:**
- Header: "The engine's decision" label + bundle title + item count
- Item list: each product shows `ProductThumb` + title + star rating + review count + price + `StockBadge` + `EtaChip` + dietary/provides chips
- Footer: total price, delivery ETA, "Confirm" button (accent colored, full-width, rounded-full)
- Lock icon note: "One tap. No browsing, no cart to assemble."

**Right panel — WhyPanel:**
- "Why this decision" header
- LLM explanation text (fades in with 700ms delay)
- **Why this — selected** section: green header, each selected item shown with its slot name, SKU, and reason chips (green tone)
- **Why not that — rejected** section: red header, each rejected item with its SKU and rejection reason in a pink-tinted box
- Optional "runners-up" toggle for items rejected by score (not hard filters)
- **Constraints satisfied** section: green checkmarks for each satisfied constraint

**Staggered reveal animation:** bundle panel fades up first, then WhyPanel, then explanation text.

---

### `WhyPanel` (`decision.jsx`)

Embedded in `DecisionView`'s right column.

- Max height 58vh, internally scrollable with styled scrollbar
- Three sections separated visually: selected (green), rejected (red), constraints (dark)
- Rejection reasons distinguish hard-filter failures from score-based runner-ups
- Runner-ups are collapsed behind a toggle to reduce noise

---

### `MagicLinkScreen` (`overlays.jsx`)

Full-screen overlay for the Magic Link feature.

- Covers the entire viewport with `#EAEDED` background, `fadeIn` animation
- Sticky dark header with link icon and "Magic Link" title + "Close" button
- URL input field identical in style to the home search bar
- Loading state: orange spinning icon, "Scanning…" button label, "Scraping content…" pulse
- Error message in red box if extraction fails
- **"How it works"** 3-step card grid (Paste / Scrape / Resolve), numbered steps in accent color
- Works-with pills: YouTube recipe, DIY blog, Fitness guide

---

### `ConfirmView` (`overlays.jsx`)

Confirmation screen after placing a mock order.

- Centered, max-width 460px
- Large green checkmark circle (`#E7F4EE` background, `#067D62` icon)
- "That was one tap." headline
- White card with 4 rows: Order ID (monospace), Status (green dot), Arrives, Charged amount
- "Resolve another need" button (dark, rounded-full, arrow icon)

---

### `ErrorView` (`overlays.jsx`)

Shown on 422 or any failed request.

- Amber warning circle icon
- "Couldn't assemble a bundle" headline
- `detail` message from the API or error object
- "Back to start" button (dark, rounded-full)

---

### `PersonaSwitcher` (`ui.jsx`)

Compact pill group in the TopBar for switching user personas.

- Guest pill: slightly wider (text "Guest")
- A / B / C pills: 28×28px circular buttons
- Active: accent background, dark text, subtle shadow
- Inactive: translucent white border, white/60 text
- Clicking a persona fires `onSwitch` which updates `INTENT_API.setActiveUser()` and re-runs the last intent with the new persona if on the decision screen

Persona definitions come from `INTENT_DATA.personas` (in `data.js`):
| Label | user_id | Profile |
|-------|---------|---------|
| Guest | null | Anonymous, no X-User-Id header |
| A | user_a | Alex — Premium, Apple/Logitech affinity |
| B | user_b | Blake — Budget, low-price focus |
| C | user_c | Charlie — New user, cold-start |

---

### `TweaksPanel` (`tweaks-panel.jsx`)

A floating, draggable developer panel (bottom-right corner). Not part of the normal user flow — it's activated by the host/parent frame via `postMessage`.

**Controls exposed:**
- **Accent color** — 5 presets: `#FF9900` (default Amazon orange), `#FEBD69`, `#E47911`, `#0F9D58`, `#2A6FDB`
- **Engine pace** — segmented control: instant / fast / cinematic
- **Show timing** — toggle for "decided in Xms" display in DecisionView
- **Card density** — compact or regular (affects product item padding)

All values stored in `TWEAK_DEFAULTS` at the top of `app.jsx`. The `useTweaks()` hook manages state and posts changes upstream for live-edit tooling.

---

## Shared UI Primitives (`ui.jsx`)

### `ProductThumb`
Category-tinted placeholder image (since `image_url` is always null in the backend).

| Category | Background | Icon color | Icon glyph |
|----------|-----------|-----------|-----------|
| electronics | `#EAF1F8` | `#1E5BA8` | bolt (lightning) |
| grocery | `#EAF4EE` | `#0A7A4B` | leaf |
| travel | `#F1ECF8` | `#6A3FB0` | plane |
| fitness | `#FBEEE9` | `#C25A2B` | spark (radial lines) |
| default | `#EDEFF1` | `#52606B` | box |

Renders a colored rectangle with a diagonal stripe pattern, the glyph centered, and the subcategory name as a tiny monospace label in the bottom-right corner.

### `Stars`
Star rating bar using SVG clip masking. Renders 5 grey stars with an orange overlay clipped to the percentage rating. Accessible via `aria-label`.

### `Chip`
Pill badge for constraints, reasons, and labels.

| Tone | Background | Text | Border |
|------|-----------|------|--------|
| neutral | `#F2F4F5` | `#37444D` | `#E2E6E8` |
| ink | `#232F3E` | white | `#232F3E` |
| gold | `#FFF3DF` | `#7A5200` | `#F6D79B` |
| green | `#E7F4EE` | `#067D62` | `#BFE6D5` |
| blue | `#EAF1F8` | `#1E5BA8` | `#CFE0F1` |

### `StockBadge`
Handles both string (`"in_stock"` / `"out_of_stock"` / `"limited"`) and boolean values from fixtures for backward compatibility.

### `EtaChip`
Blue chip displaying delivery time. Uses `fmtEta()` to format minutes as "45 min", "1h 30m", "2 hr", etc.

### Utility functions

| Function | Description |
|----------|-------------|
| `money(n, cur)` | Formats with `Intl.NumberFormat`, falls back to `$X.XX` |
| `fmtEta(min)` | Minutes → human-readable string |
| `fmtCount(n)` | Formats large numbers with commas |
| `fmtDateTime(iso)` | ISO string → "Mon, Jun 15, 3:00 PM", handles non-ISO fallback |

---

## Design System

### Color palette

| Token | Hex | Usage |
|-------|-----|-------|
| Page background | `#EAEDED` | Body, main area |
| TopBar | `#131921` | Navigation bar |
| Card background | `#FFFFFF` | All white cards |
| Card border | `#E4E8EA` | Default card borders |
| Primary text | `#0F1111` | Headings, prices |
| Secondary text | `#52606B` | Descriptions, subtitles |
| Muted text | `#8A97A0` | Labels, placeholders |
| Accent (default) | `#FF9900` | Buttons, active states, highlights |
| Success green | `#067D62` | Stock badges, selected reasons |
| Error amber | `#B5852A` | Error icon |
| Reject red | `#B23B3B` | Rejected section header |
| Dark button | `#232F3E` | Secondary buttons, entry card icons |

### Typography

- **Font:** Inter (400, 500, 600, 700, 800 weights)
- **Headline sizes:** 52px (hero), 40px (mobile hero), 32px (overlay hero), 28px (confirm)
- **Body:** 17px subheading, 15px standard, 13–14px secondary
- **Labels/chips:** 10.5–13px, often uppercase with letter-spacing

### Animations (defined in `index.html`)

| Name | Description | Used in |
|------|-------------|---------|
| `fadeUp` | Opacity 0→1 + translateY 9px→0 | General reveal |
| `fadeIn` | Opacity 0→1 | Overlay screens |
| `riseIn` | Opacity + scale(.985)→normal | Panel entrance |
| `crystal` | Scale(.82) + blur(3px) → normal | Intent chips |
| `pop` | Scale(.4)→1 | Small pop-in elements |
| `slideLeft` | translateX(100%)→0 | Drawer panels |

All animations respect `prefers-reduced-motion` (duration collapses to 0.01ms).

### Spacing and shape

- Border radius: `rounded-2xl` (16px) for major cards and inputs, `rounded-xl` (12px) for product rows, `rounded-full` for pills and confirm button
- Standard card shadow: `shadow-[0_12px_40px_rgba(19,25,33,0.08)]`
- Input focus shadow: `shadow-[0_10px_36px_rgba(19,25,33,0.10)]`
- Max content width: 1140px (decision view), 820px (home), 680px (engine moment), 640px (magic link)

---

## API Layer (`api.js`)

The `window.INTENT_API` object exposes all fetch calls. Key behaviors:

- **`FIXTURE_MODE`** (`?fixtures=1`): skips live API calls and returns hardcoded fixture data from `data.js`. Falls back to fixtures automatically if a live call fails (but not on 422).
- **Persona headers**: when a persona is active, every `/intent`, `/ambient/simulate`, and `/intent/context-signal` call includes `X-User-Id: <user_id>`.
- **Context Engine polling**: `startContextPolling(5000)` polls `/intent/latest` every 5 seconds. Falls back from SSE to polling automatically if the EventSource fails.
- **`postContextSignal(signal)`**: used for both magic link results and calendar event predictions. Sends `{ intent, entities, event_type, people_count, source_url }` to `POST /intent/context-signal`.
- **Fallback chain** for link/calendar: if `postContextSignal` fails, `app.jsx` falls back to `postIntent` with a plain-text query built from the signal.

---

## Data Layer (`data.js`)

`window.INTENT_DATA` provides:
- **Fixture responses** matching the exact backend `IntentResponse` shape: `{ intent_spec, bundle }`
- **`matchTyped(text)`**: fuzzy-matches typed input to a fixture
- **`ambientByEvent(event)`**: returns the fixture matching the event type
- **`pageFixture()`**: returns the page/recipe fixture
- **`personas`**: array of persona objects used by `PersonaSwitcher`

Fixture data covers: pasta dinner, MacBook charger, vegan pasta, page recipe, London flight, rain forecast, team offsite snacks, running kit, movie night.
