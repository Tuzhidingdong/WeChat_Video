# Antigravity /browser Flow UI Diagnostics

## Purpose

Use Antigravity's own `/browser` browser subagent to inspect the live Flow
result grid with its built-in visual/multimodal browser perception. Do not add a
separate vision-model router, model catalogue, image transport adapter, or
hard-coded model ID to this project.

This playbook is deliberately an operator/subagent workflow, not a Python API:
`/browser` is invoked from the active Antigravity conversation and its
specialized browser subagent owns the browser session.

## Important: identify the actual browser backend first

Antigravity documents two distinct `/browser` backends:

- **Antigravity App, personal Google account, v2.30+**: the browser subagent
  runs inside the App's built-in side-panel browser. Its cookie profile is
  persistent per Antigravity account and is isolated from the user's normal
  Chrome/Edge profile. It supports pausing for a user sign-in handoff and
  resuming afterwards.
- **Antigravity IDE v2.6+, Antigravity CLI, or supported business/enterprise
  App mode**: `/browser` attaches through Chrome DevTools MCP to an already
  running local **Google Chrome v144+** with remote debugging enabled. It uses
  that Chrome profile. It does not attach to the old Microsoft Edge profile.

Before inspecting Flow, determine which backend is active from Antigravity's
Browser settings/status. Never assume that a logged-in Edge session is visible
to the built-in browser or Chrome backend.

If Flow is not already signed in within the active `/browser` backend:

1. Stop before inspecting the project grid.
2. Let Antigravity pause and hand control to the user for the normal sign-in
   process (built-in App mode), or ask the user to establish the normal signed-in
   Chrome session (Chrome DevTools mode).
3. Resume only after the user confirms the intended Flow account and project
   are visible.
4. Never copy cookies, tokens, local storage, browser profiles, or authentication
   files between browsers. Never silently switch accounts or reopen/restart
   the previous Edge uploader/Flow processes.

## Read-only inspection target

- Existing Flow project ID:
  `d8d339ad-f84f-4098-8383-d942e6a15b3c`
- Existing Flow project/session only. Find it in the active signed-in browser
  session; do not guess or construct a project URL.
- Expected grid: nine existing result cards.
- Goal: discover what each card looks like and which visible hover controls
  actually exist, especially the control previously assumed to be named
  `Reuse prompt`.

## Invocation

Run this in the active Antigravity conversation, not in a shell and not through
a Python model API:

```text
/browser Inspect the already-open, signed-in Google Flow project with ID
d8d339ad-f84f-4098-8383-d942e6a15b3c. First confirm the visible project ID and
that the intended account is already signed in. Do not create, generate, extend,
resume, download, upload, save, publish, schedule, share, or delete anything.

Capture the initial result grid. There should be nine existing result cards.
For each card, hover it and inspect the controls that actually appear. Capture
a separate screenshot of the card and its hover state. Use your browser
subagent's native visual/multimodal perception to identify card boundaries,
icons, buttons, tooltips, and visible labels. Report each card's index, visible
control name/label, approximate screenshot-pixel bounding box, confidence, and
unknown where unclear.

Do not infer a video's identity from its thumbnail or from repeated prompt
text. Do not click a More options menu or any control that may change content.
Hover and inspect only. For each control, also report the browser's native
element/accessible information when available (role, accessible name, title,
visible text, element type, and owning card). Distinguish what you saw visually
from what the page's accessible/element inspection confirms.

Pay special attention to whether Reuse prompt is actually present, whether it
appears only on hover, whether it has an icon or a different accessible label,
whether a tooltip appears, and which card owns the control. If a control is
ambiguous, report unknown rather than guessing.

Save screenshots as Antigravity browser artifacts and produce a concise
structured report. Stop after observation. Do not invoke the project's
continue_micro_visual_run function or any production automation.
```

## Evidence to collect

For every tile, record:

- Stable tile index in the current visual grid (top-to-bottom, left-to-right).
- Card rectangle in screenshot pixels.
- Each hover-visible control: icon appearance, visible label, tooltip, role,
  accessible name, title, element type, approximate rectangle, and owner card.
- Whether a native element/accessible snapshot confirms the visual observation.
- Confidence and any ambiguity, with `unknown` allowed.
- Screenshot artifact reference for the default grid and each hovered card.

Do not invent coordinates, labels, accessible names, or DOM relationships.
Coordinates are relative to the exact screenshot and must not be reused after
a viewport/scroll/layout change. If the active browser backend does not expose
an element inspection capability, say so and report the visual observation
separately rather than pretending a DOM check passed.

## Safety boundary

This task is read-only observation. Allowed: navigate to the already-existing
project if necessary, scroll, hover, inspect page snapshots/accessibility
information, and capture screenshots.

Forbidden: Generate, Extend, Resume, Reuse, Download, Upload, Save, Publish,
Schedule, Share, Delete, overwrite drafts, alter project settings, or change
the user's account/session. Do not call `continue_micro_visual_run`.

Do not include account names/IDs, browser address-bar contents, credentials,
cookies, tokens, full prompts, article text, or other private content in
screenshots committed to GitHub. Keep screenshots cropped to the card/control
area. Do not copy browser profile data or authentication material.

## Completion criteria

Return only when:

1. The active `/browser` backend and sign-in state are identified.
2. The existing project ID is confirmed.
3. The default grid and all nine card hover states are captured, or the exact
   blocking card/backend condition is reported.
4. Each visible control has a visual observation and, where supported, native
   accessibility/element evidence.
5. The real reason the previous `Reuse prompt` locator found no accessible
   prompt control is explained by current evidence, or remains explicitly
   unresolved.
6. All forbidden action counts are zero.

No source code changes are part of this diagnostics step. If a later code change
is needed, base it only on the observed labels/element ownership and keep it
separate and minimal.
