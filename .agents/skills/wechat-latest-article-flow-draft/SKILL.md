---
name: wechat-latest-article-flow-draft
description: Reads the newest published article on the official WeChat account 成核生长, turns its main idea into one short Chinese draft title and one English Google Flow prompt, then generates one 15-second vertical video, downloads it, and saves it as an unpublished WeChat Channels draft. Use only when the user explicitly asks to make or run the latest-article micro-visual video; do not use for the one-minute narrated article workflow.
---

# WeChat latest article → Flow → unpublished draft

## Goal

Turn the single newest published article on the official public account 「成核生长」 into one silent, text-free, 15-second vertical micro-visual video, download the MP4, and save it as an unpublished Channels draft.

This Skill replaces the old BAT 3 launcher workflow. It is a direct Antigravity browser task. Do not invoke a BAT file, the old Python unified pipeline, a Planner CLI, or the old article-intake package.

## Non-negotiable simplifications

- Read **the newest published article**, regardless of whether it is science popularization, a research-paper explanation, a literature-reading article, or another article type.
- Do not classify articles as Slot 1, Slot 2, literature translation, popularization, or any other editorial category. The newest article wins.
- Do not collect or save the complete article body, publication-time metadata, all original images, image manifests, paragraph indexes, excerpts, SHA packages, or a multi-post classification history.
- Read the article in the browser and keep only the understanding needed to make the video. Inline figures may be viewed for context, but do not download or archive them.
- Produce exactly one final Chinese draft title and one English Flow prompt. The title is metadata for the Channels draft only; it must never appear inside the generated video.
- Use the active Antigravity browser session and its visual understanding. Do not use CSS/XPath/Playwright locators, DOM queries, custom JavaScript, fixed screen coordinates, external vision routers, copied cookies, or copied browser profiles.
- Never fall back to an older article, a cached article, `runtime/antigravity_article_intake`, old `daily_runs`, an old prompt, an old video, or an existing Flow result card.

## Execution authorization and safety

This Skill is intended for an explicit user request to run the complete workflow. That request authorizes **one** Flow generation, one download of that newly generated result, one upload, and one Save Draft action for the account 「成核生长」.

It does not authorize Publish, Schedule, Share, Delete, editing/deleting an existing draft, or overwriting an existing video/draft.

- Check the signed-in Flow account and the signed-in Channels account before spending credits or uploading. The visible Channels account name must be exactly 「成核生长」.
- If either site needs login, stop at the normal login screen and ask the user to sign in manually. Do not enter credentials, copy session data, switch accounts silently, or create a replacement browser profile.
- If the Flow project below is unavailable or its identity cannot be confirmed, stop. Do not create a new project or guess another project.
- Before generating, check the draft list for an exact title collision. If that title already exists, stop without generating or overwriting anything.
- Click Generate once only. If submission status is uncertain, inspect the current page and existing result first; never click Generate again to resolve uncertainty.
- If an upload or Save Draft result is uncertain, perform read-only draft-list reconciliation. Do not upload or save a second time.
- Keep the browser visible when the user needs to log in or resolve a page-level blocker.

## Workflow

### 1. Find the newest article

1. Open the official WeChat public-account page for the exact account name 「成核生长」 in the active Antigravity browser.
2. Confirm the visible account name. Do not rely on search snippets, similar account names, or a remembered article.
3. Inspect the published-article list and identify the newest **published** article by the visible publication order/date. Ignore drafts and do not mistake a pinned older post for the newest article; compare visible publication dates when needed.
4. Open that one article. Do not inspect older articles to find a preferred category.
5. Read the article's actual content from beginning to end, scrolling as needed. Use visible inline figures only when they help explain the article. Do not save the body or images.
6. If the page is inaccessible, incomplete, ambiguous about which post is newest, or the content cannot be read, stop and report the exact blocker. Do not use an older article or cached material.

### 2. Understand the article and create the title

Extract only a compact working understanding in memory:

- the article's central point;
- the main material, system, process, or phenomenon;
- the most visually explainable change or interaction;
- the important scientific condition or qualification that must not be distorted.

Choose one visual idea that can be understood as a single continuous shot. Do not turn the article into a multi-scene summary or invent a mechanism simply to make the video more dramatic.

Write exactly one Chinese Channels short title:

- normally 6–16 Chinese characters;
- concrete, readable, and faithful to the article;
- no exaggerated claim or unsupported result;
- no hashtags, quotation marks, or decorative symbols.

Do not ask the user to choose among a list of title candidates. Use the best evidence-supported title.

### 3. Write the Flow prompt

Write one complete **English-only** prompt. It must describe a single coherent scientific visualization grounded in the article:

1. the main subject/material/system;
2. the one physical or scientific phenomenon being shown;
3. the visible change/motion over the 15 seconds;
4. camera movement and scene composition;
5. lighting, scale, and material appearance appropriate to the subject.

Keep the visualization simple enough to read immediately. Prefer one continuous shot and one focal phenomenon. Preserve the article's real direction of change, relative relationships, and stated conditions. Do not invent numerical values, mechanisms, structures, or outcomes.

The prompt must explicitly require:

- 15-second single continuous shot;
- portrait 9:16 composition;
- cinematic, high-quality scientific visualization;
- subtle instrumental background music only;
- no voice, speech, narration, vocals, or dialogue;
- absolutely no visible text of any kind: no words, Chinese characters, letters, numbers, labels, captions, subtitles, formulas, UI, logos, or watermarks;
- no title card, split screen, collage, or unrelated scenes.

The English prompt must contain no Chinese title or other Chinese text. Do not include the draft title in the prompt. The title is only for the Channels metadata.

### 4. Prepare the existing Flow project

1. Open Google Flow in the already authenticated browser.
2. Confirm the current project ID is `d8d339ad-f84f-4098-8383-d942e6a15b3c`. Use this existing project; do not create a replacement project.
3. Confirm the Flow workspace is signed in. If not, stop for manual user login.
4. Visually set or confirm:
   - model: **Omni Flash 1.2**, when that exact option is available;
   - duration: **15 seconds**;
   - aspect ratio: **9:16**;
   - resolution: **720p**;
   - output count: **1**.
5. Paste the newly written English prompt into the prompt composer. Do not use “Reuse prompt” or any existing result card to populate the prompt.
6. Visually re-check the prompt and all settings before submission.

If any required setting is unavailable or the project identity does not match, stop and report it. Do not silently substitute another model, duration, ratio, resolution, project, or old prompt.

### 5. Generate and download exactly one video

1. Submit Generate exactly once.
2. Wait for the newly submitted generation to reach a visible completed state. Match it to the current submission by the live project view; do not infer success from an old card or thumbnail alone.
3. If generation is still running, continue observing that same job. If the result is ambiguous or the UI loses the job, stop and report the state; do not submit again.
4. Download only the newly completed result at 720p using the visible Flow download control.
5. Save the unmodified MP4 under a new, unique local folder:
   `outputs/micro_visual_skill_runs/<YYYYMMDD_HHMMSS>/final.mp4`
6. Save the exact chosen title to `draft_title.txt` and the exact submitted English prompt to `flow_prompt.txt` in the same folder. Do not create an article archive, image folder, source package, or extra manifests.
7. Verify that the MP4 exists, is non-empty, and is playable. If a local media inspector or ffprobe is available, confirm its duration and dimensions without transcoding or modifying the file. Report any verification that could not be performed.

Never download an old Flow result or reuse an MP4 from a previous run.

### 6. Upload and save an unpublished Channels draft

1. Open the official WeChat Channels creator platform in the authenticated browser.
2. Confirm the visible account is exactly 「成核生长」 before selecting the MP4.
3. Check the existing draft list for the exact title again. If a matching draft now exists, do not overwrite or upload another copy; report the collision.
4. Start one new video upload and select the exact `final.mp4` created in Step 5.
5. Enter the chosen title in the short-title field, and enter the **exact same text** as the short title into the description field (`描述`). Keep the video free of on-screen text. Leave other optional metadata empty unless the platform requires them.
6. Wait until the platform visibly confirms the upload is complete and the video preview is present.
7. Click **Save Draft** once. Do not click Publish, Schedule, or any equivalent release control.
8. Return to the draft list and verify a new unpublished draft matching the exact title and newly uploaded video. A button click or success toast alone is not sufficient proof.
9. If the saved state is uncertain, inspect the draft list without clicking Save or Upload again.

### 7. Report the result

Give a short, plain-language report containing only:

- the newest article's visible title and public link;
- the generated Channels draft title;
- the Flow settings used;
- the local MP4 path;
- whether the Channels upload completed;
- whether the unpublished draft was independently found in the draft list;
- any blocker or verification limitation.

Do not reproduce the full article, create a long capture report, or attach article images. State clearly if the workflow stopped before generation, after generation, after download, or after upload.

## Do not use these legacy paths

- `Run_Literature_Micro_Visual.bat` or any other BAT as a launcher for this workflow;
- `wechat_video.cli run-micro-visual-unified`;
- `continue_micro_visual_run`;
- the old Slot 1 article capture prompt or `runtime/antigravity_article_intake`;
- the old Python Flow/uploader browser selectors or machine-specific Edge profile paths.

If the native Antigravity browser cannot perform a required visible interaction or local file hand-off, stop and report the exact limitation. Do not silently fall back to the legacy BAT/CLI or locator automation.
