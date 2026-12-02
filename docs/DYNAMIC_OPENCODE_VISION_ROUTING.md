# Dynamic OpenCode Vision Routing

This module ports the dynamic vision-routing pattern used by
`Tuzhidingdong/WeChat_control` PRs #30/#33/#37 into WeChat_Video. It is
intended for local, read-only screenshot interpretation (for example, mapping
Flow result cards and hover controls).

## What it does

1. Queries the active project's live OpenCode Model API on every invocation:
   `opencode api --standalone GET /api/model?location[directory]=<project-root>`.
   It does not use a hard-coded model name, public catalogue, stale cache, or
   provider-specific model list.
2. Requires an explicit provider and model identity and carries the exact
   `provider/model` ID through to the CLI.
3. Admits only models whose current metadata declares image input via
   `capabilities.input` (with legacy `modalities.input` compatibility).
4. Admits only models whose input, output, cache-read, and cache-write prices
   are all explicitly zero in every advertised price tier. Missing or
   unparseable price fields are unknown and excluded. Paid fallback is always
   rejected.
5. Ranks candidates from a provider-qualified local registry: verified image
   support, fewer consecutive failures, lower call count, lower average
   latency, and cooldown state affect order. A model known to reject image
   input is excluded until explicitly reset by an operator.
6. Sends the supplied image with `opencode run --file <image>`. The CLI gets a
   deny-all tool permission config; this module never clicks the browser or
   executes model-proposed actions. A timed-out process must be confirmed
   stopped before another candidate is attempted.

The registry contains only model IDs and outcome metadata. It does not store
screenshots, screenshot contents, prompts, API credentials, Cookies, or tokens.
The live model catalogue is sanitized in memory and is not persisted by this
module.

## Optional local policy

Copy this example to `config/opencode_vision_policy.json` to restrict the
dynamic candidates to an explicit set of currently available, provider-qualified
IDs. Leave `allowed_model_ids` empty to allow every model that is dynamically
discovered and passes the free/image checks. Do not add hard-coded model names
to application code.

## Python usage

```python
from pathlib import Path
from wechat_video.opencode_vision_router import run_vision_model

result = run_vision_model(
    project_root=Path("."),
    image_path=Path("outputs/flow_cards_cropped.png"),
    prompt=(
        "Inspect the visible Flow result cards and hover controls. "
        "Return JSON with tile index, visible control label, pixel bounding box, "
        "confidence, and unknown where unclear. Do not infer hidden text. "
        "Do not click or operate anything."
    ),
)
print(result["model_id"])
print(result["assistant_text"])
print(result["attempts"])
```

## Flow screenshot handling

Before calling the model, crop screenshots to only the relevant card/control
area. Do not include account names or IDs, browser address bars, cookies,
tokens, article text, or the full frozen Flow prompt. Image input is sent by the
configured OpenCode provider to its model endpoint.

Treat the model response as a visual hypothesis, not browser authority. For
each proposed button location, independently verify with Playwright:
- `document.elementFromPoint` / `elementsFromPoint` identifies a visible,
  interactable DOM element at that location;
- role, aria-label, title, and visible text agree with the claimed control;
- the element belongs to the expected `flow-grid-tile-container`;
- the bounding box is inside the corresponding card.

Only DOM-confirmed controls may be used by later automation. Unknown or
ambiguous controls remain unknown; do not guess a selector or click a nearby
button. Reuse-prompt text is compared locally against the frozen prompt and is
never sent to the vision model. No Generate, Download, Upload, Save, Publish,
Schedule, or delete action is performed by this diagnostic module.
