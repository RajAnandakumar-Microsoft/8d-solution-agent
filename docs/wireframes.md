# 8D PoC — PowerPoint Add-in Wireframes

---

## Screen 1 — PowerPoint with Ribbon Entry

```
┌─────────────────────────────────────────────────────────────────────────────────────────┐
│  File   Home   Insert   Design   Transitions   Animations   Review   View  │ 8D Assistant│ ← Custom tab
│─────────────────────────────────────────────────────────────────────────────────────────│
│  [ 🤖 Open 8D Assistant ]                                                               │
│   Launch the AI coaching pane                                                           │
└─────────────────────────────────────────────────────────────────────────────────────────┘
│                                                         │                               │
│  SLIDE PANEL          ACTIVE SLIDE (MAIN CANVAS)        │   ← Task pane opens here      │
│  ┌──────┐             ┌─────────────────────────────┐   │   after ribbon click          │
│  │  D1  │             │                             │   │                               │
│  │──────│             │  D3 – Root Cause Analysis   │   │                               │
│  │  D2  │             │                             │   │                               │
│  │──────│             │  • Cause: Contamination in  │   │                               │
│  │ [D3] │ ◄ active    │    line 4 bearing           │   │                               │
│  │──────│             │  • 5-Why: Not started       │   │                               │
│  │  D4  │             │  • Fishbone: [placeholder]  │   │                               │
│  │──────│             │                             │   │                               │
│  │  D5  │             └─────────────────────────────┘   │                               │
│  └──────┘                                               │                               │
└─────────────────────────────────────────────────────────────────────────────────────────┘
```

---

## Screen 2 — Task Pane: Step Detected (Initial Load)

```
┌─────────────────────────────┐
│  🤖  8D Assistant           │  ← Task pane header
│─────────────────────────────│
│  Active Step                │
│  ┌─────────────────────────┐│
│  │  D3 · Root Cause        ││  ← Auto-detected from slide content
│  │  Analysis               ││    (user can override via dropdown)
│  │  [Change step ▼]        ││
│  └─────────────────────────┘│
│                             │
│  Slide Completeness         │
│  ████████░░░░░░░  55%       │  ← Heuristic score based on gaps found
│                             │
│  ─── Agent Assessment ────  │
│                             │
│  I can see you have a cause │
│  identified, but I have     │
│  some questions before we   │
│  can validate this:         │
│                             │
│  ❓ Has this root cause been │
│    validated with evidence, │
│    or is it still           │
│    hypothetical?            │
│                             │
│  ❓ Have you completed 5-Why │
│    analysis to confirm the  │
│    chain of causation?      │
│                             │
│  [ Answer these questions ] │  ← scrolls to chat input
│─────────────────────────────│
│  💬 Type your response...   │
│  [───────────────────] [▶]  │
└─────────────────────────────┘
```

---

## Screen 3 — Task Pane: Active Conversation

```
┌─────────────────────────────┐
│  🤖  8D Assistant           │
│─────────────────────────────│
│  D3 · Root Cause  [Change▼] │
│                             │
│  ─── Conversation ─────── ▲│
│                             │
│  🧑 You:                    │
│  The root cause is a worn   │
│  bearing seal — confirmed   │
│  by maintenance inspection  │
│  on 2026-03-08.             │
│                             │
│  🤖 Assistant:              │
│  Good — you have physical   │
│  confirmation. A few more   │
│  things to strengthen D3:   │
│                             │
│  • Why did the seal wear    │
│    prematurely? What was    │
│    the escape point?        │
│  • Is this an isolated      │
│    event or systemic?       │
│  • Have you documented the  │
│    detection gap (D4)?      │
│                     ────── ▼│
│─────────────────────────────│
│  💬 Type your response...   │
│  [───────────────────] [▶]  │
└─────────────────────────────┘
```

---

## Screen 4 — Task Pane: AI-Suggested Draft with Insert/Edit/Discard

```
┌─────────────────────────────┐
│  🤖  8D Assistant           │
│─────────────────────────────│
│  D3 · Root Cause  [Change▼] │
│                             │
│  ─── Conversation ─────── ▲│
│  ...                        │
│                     ────── ▼│
│                             │
│  ─── ⚠ AI-Suggested Draft ──│  ← Always labelled
│  ┌─────────────────────────┐│
│  │ Root Cause Statement:   ││
│  │                         ││
│  │ "Worn bearing seal in   ││
│  │ Line 4, caused by       ││
│  │ insufficient lubrication││
│  │ interval (90d vs. 30d   ││
│  │ OEM spec). Confirmed by ││
│  │ maintenance inspection  ││
│  │ 2026-03-08."            ││
│  │                         ││
│  │ ⚠ AI-suggested — review  ││
│  │   before inserting      ││
│  └─────────────────────────┘│
│                             │
│  [ ✏ Edit ]  [ ✅ Insert ]  │  ← Insert uses Office.js to write to slide
│  [ 🗑 Discard ]             │
│─────────────────────────────│
│  💬 Type your response...   │
│  [───────────────────] [▶]  │
└─────────────────────────────┘
```

---

## Screen 5 — Task Pane: Step Navigator (All 8 Disciplines)

```
┌─────────────────────────────┐
│  🤖  8D Assistant           │
│─────────────────────────────│
│  8D Progress                │
│                             │
│  ✅  D1 · Team Formation    │
│  ✅  D2 · Problem Statement │
│  ▶   D3 · Root Cause        │  ← Current step highlighted
│  ○   D4 · Root Cause Escape │
│  ○   D5 · Corrective Action │
│  ○   D6 · Implement & Valid.│
│  ○   D7 · Preventive Action │
│  ○   D8 · Closure           │
│                             │
│  [ Go to D3 Guidance ]      │
│─────────────────────────────│
│  💬 Type your response...   │
│  [───────────────────] [▶]  │
└─────────────────────────────┘
```

---

## Screen 6 — Task Pane: Ambiguous Step (Clarification Request)

```
┌─────────────────────────────┐
│  🤖  8D Assistant           │
│─────────────────────────────│
│  Step Detection             │
│                             │
│  ⚠  I wasn't certain which  │
│  8D step this slide covers. │
│                             │
│  Which step are you working │
│  on right now?              │
│                             │
│  ○  D2 · Problem Statement  │
│  ○  D3 · Root Cause Analysis│
│  ○  D4 · Escape Point       │
│                             │
│  [ Confirm Step ]           │
│                             │
│─────────────────────────────│
│  💬 Type your response...   │
│  [───────────────────] [▶]  │
└─────────────────────────────┘
```

---

## Layout Summary

```
┌────────────────────────────────────────────────────────────────────────┐
│  PowerPoint Window                                                     │
│                                                                        │
│  [Ribbon: Home | Insert | ... | 8D Assistant Tab]                     │
│                                                                        │
│  ┌───────────┬─────────────────────────────┬────────────────────────┐ │
│  │           │                             │  TASK PANE             │ │
│  │  Slide    │   Main Slide Canvas         │  ┌──────────────────┐  │ │
│  │  Thumb-   │                             │  │ Step Header      │  │ │
│  │  nails    │   [User works here]         │  │ Completeness Bar │  │ │
│  │           │                             │  │ Agent Messages   │  │ │
│  │  D1 ✅    │                             │  │ Draft + Actions  │  │ │
│  │  D2 ✅    │                             │  │ Chat Input       │  │ │
│  │  D3 ▶     │                             │  └──────────────────┘  │ │
│  │  D4 ○     │                             │  320px wide (fixed)    │ │
│  └───────────┴─────────────────────────────┴────────────────────────┘ │
└────────────────────────────────────────────────────────────────────────┘
```

---

## Key UX Principles

| Principle | Implementation |
|---|---|
| Agent never writes to slides | All insertions require explicit user click on **[Insert]** |
| All AI content is labelled | ⚠ "AI-suggested" badge on every draft |
| Human controls step | Auto-detect + user override via dropdown |
| One question at a time | Agent asks the most critical gap question, not a list dump |
| Ambiguity resolved first | Step clarification UI shown before any guidance is generated |
| No final answers | Agent uses hedged, questioning language; never declarative root causes |
