# Antigravity /browser: visually inspect existing Flow cards

## Goal

Use Antigravity's own /browser subagent and natural-language instructions to
inspect the existing Google Flow result grid. Let Antigravity find the cards
and their hover controls using its built-in visual/multimodal understanding.

Do not add locator code or another vision model. Do not use CSS selectors,
XPath, Playwright locators, DOM queries, accessibility-tree queries,
elementFromPoint, custom JavaScript, or fixed coordinates to find a card or
button. This is a prompt-led browser task, not a Python API.

## Browser session

Use the already available Antigravity /browser session. First identify
whether it is Antigravity App's built-in browser or the IDE/CLI Chrome backend.
Do not assume that it shares the old computer's Edge login:

- Antigravity App's built-in browser profile is separate from normal Chrome and
  Edge profiles.
- Antigravity IDE/CLI attaches to a local Chrome session; it does not attach to
  the old Microsoft Edge profile.

If the current browser is not signed in to the intended Google Flow account,
stop and use the normal sign-in handoff. Do not copy cookies, tokens, local
storage, or browser profile files. Do not restart the old Edge or change
accounts silently.

## Prompt

Run this directly in the active Antigravity conversation:

\`\`\`text
/browser Please visually inspect the existing Google Flow project whose
project ID is d8d339ad-f84f-4098-8383-d942e6a15b3c. Find the project through
the visible Flow interface in the currently signed-in browser session. Confirm
that the project ID shown by the interface matches exactly before inspecting
its existing results.

This is observation only. Do not create a project and do not generate,
extend, resume, reuse, download, upload, save, publish, schedule, share, delete,
or overwrite anything.

Use your own visual and multimodal understanding to find the result grid.
There should be nine existing result cards. First capture one screenshot of
the complete grid. Then visually find each card, hover it, and capture a
separate screenshot showing that card and the controls that appear on hover.
You must find the cards yourself from what you see; do not rely on supplied
CSS selectors, XPath, Playwright locators, DOM queries, accessibility-tree
queries, JavaScript, or fixed screen coordinates.

For each of the nine cards, report:
- its visual order in the current grid (top to bottom, left to right);
- the approximate card boundary in that card's screenshot;
- each control that visibly appears after hovering;
- the control's visible text or a plain description of its icon;
- any tooltip text that becomes visibly apparent without clicking;
- the approximate control position relative to that screenshot;
- whether the observation is clear or uncertain.

Pay special attention to the action previously assumed to be called
"Reuse prompt". Determine visually whether that action actually appears,
whether it only appears on hover, what visible label or icon it uses, and
which card it belongs to. Do not assume that a control is present just because
it was expected by old code. Do not click a menu to reveal more options. If a
control is hidden behind a menu or cannot be identified without clicking,
report it as unknown.

Do not identify a video by guessing from its thumbnail or repeated prompt
text. Do not guess a label, tooltip, position, or relationship. It is better
to say unknown than to invent an observation.

Save the initial grid screenshot and the nine hover screenshots as browser
artifacts. Produce a short report that links each screenshot artifact to the
corresponding card and its visible controls. Use approximate positions only
for explaining these screenshots; do not turn them into reusable coordinates
or locator rules.

Stop after observation. Do not run project code, BAT files, or
continue_micro_visual_run. Do not perform any production action.
\`\`\`

## Evidence to return

Capture the initial grid and all nine hover states, or identify the exact card
or browser limitation that prevented a capture. For every screenshot, include
the visual card order, visible controls, visible tooltip text if any, rough
screenshot-relative positions, confidence, and unknowns.

The evidence is visual only. Do not claim that a DOM locator, accessibility
name, element ownership, or page structure was inspected. Do not invent such
evidence.

## Safety boundary

Allowed: open the existing project through the visible UI, scroll, hover, and
capture screenshots.

Forbidden: Generate, Extend, Resume, Reuse, Download, Upload, Save, Publish,
Schedule, Share, Delete, overwrite drafts, alter project settings, or change
the user's account/session. Do not call continue_micro_visual_run.

Do not commit account identifiers, address-bar contents, credentials, cookies,
tokens, full prompts, article text, or browser profile data. Screenshots
committed as diagnostics must be cropped to the relevant card/control area and
must not reveal private content.

## Completion

Report one of:

- VISUAL_DIAGNOSIS_COMPLETE: all nine cards and their visible hover states
  were captured, with the old "Reuse prompt" assumption confirmed or corrected
  by what was actually visible.
- VISUAL_DIAGNOSIS_PARTIAL: exact cards/states captured and exact missing
  evidence identified.
- BLOCKED_BROWSER_SESSION: browser backend, sign-in, project, or session
  access prevented safe observation.

All production action counts must remain zero. Stop after delivering the
read-only evidence.
