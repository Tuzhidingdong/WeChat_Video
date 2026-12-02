# Antigravity prompt: acquire the newest Slot 1 article from 「成核生长」

## Why this step exists

BAT 3 runs on the Antigravity / WeChat_Video computer. The old WeChat_control
computer is separate, so BAT 3 must not read its data/daily_runs folder, copy
its slot1.md, or depend on its private files.

Use Antigravity's own /browser subagent to discover the official public-account
homepage and capture the newest published Slot 1 article. The main Antigravity
agent then writes the captured content into this computer's local intake folder.
The Python pipeline only validates and consumes that hand-off; it does not
control the public-account browser.

## Required browser task

Run this prompt in the active Antigravity conversation:

\`\`\`text
/browser Find the official WeChat public-account homepage for the exact account
name 「成核生长」 and inspect its published-article list. This is a READ-ONLY
source-acquisition task. Do not use any WeChat_control files, old computer
paths, copied browser profiles, cookies, tokens, private APIs, or prior daily
run artifacts.

Identify the account from the visible official homepage. Confirm the account
name is exactly 「成核生长」. Also confirm that the account's own public
article links visibly belong to WeChat biz ID MzIyMjY1ODkwMA==. Do not infer
account identity from a search snippet or an article title alone.

Find the newest published article belonging to this project's Slot 1 editorial
series. Slot 1 means a literature-paper translation / research-paper reading
article, corresponding to article_type=literature_translation and
editorial_pillar_id=literature_manuscript. It is NOT a general science
popularization article.

Start from the homepage's newest-post list and inspect posts in the visible
newest-to-oldest order. Open each recent candidate as needed and read enough
of its actual article content to classify it. Record every intervening post
before the selected one as classification="other" and give a short evidence-
based reason. Select the FIRST post in that newest-first sequence that is
unambiguously a Slot 1 literature-paper article. Do not select by title alone.
Do not use the date of a draft, a local file timestamp, or a remembered article.

For the selected post, capture the exact visible title, publication date (and
time only when the page actually displays it), the observed public article URL,
and the complete article body. Record exact source excerpts that prove why the
article is a literature-paper translation / research-paper reading article.

Copy the article body faithfully into Markdown. Do not summarize, paraphrase,
translate again, simplify, or silently omit paragraphs, equations, tables,
figure captions, limitations, references, or scientific qualifications. Keep
paragraph and heading order. If a paragraph or table cannot be captured, mark
the capture incomplete and STOP.

Download every inline original article figure/image that is part of the article
body. Do not use screenshots as substitutes for original images, do not create
or redraw images, and do not use unrelated cover art as a scientific figure.
For each downloaded image, note its exact caption/context and original source.
If any inline image cannot be downloaded or matched to the article, report the
missing item and STOP rather than silently continuing.

Use ordinary visual browser interaction and your own multimodal understanding.
Do not write or use CSS selectors, XPath, Playwright locators, DOM-query code,
custom JavaScript, or fixed coordinate rules to find posts, links, or controls.
Do not ask the project to hardcode a page locator. If the page cannot be
understood visually, report the blocker instead of guessing.

Return a structured acquisition report containing:
- exact observed account name and observed biz ID;
- homepage URL and confirmation that the visible post order is newest-first;
- each inspected post in order: title, publication date, public article URL,
  classification (other or slot1_literature_translation), and reason;
- the selected post's exact title, date, URL, article ID (mid + "_0"), and why
  it is the first Slot 1 post in the list;
- one or more verbatim excerpts from the selected article that support the
  Slot 1 classification;
- whether the entire article body was captured;
- number of inline images found, number downloaded, and any omissions;
- capture timestamp with timezone.

Read-only boundary: do not like, follow, subscribe, comment, message, edit,
publish, or change account settings. Do not click any publishing or editing
control. Stop after the page has been observed and the capture material is
ready.
\`\`\`

## Local hand-off format

The /browser subagent is responsible for browser observation and the article
capture. Do not assume it can write directly into the project workspace: some
Antigravity browser surfaces run in an isolated context. After the subagent
returns, the main Antigravity agent must transfer the captured article body and
downloaded original images into the local WeChat_Video workspace using the
supported hand-off/download path, then write the package files below. Use the
actual current workspace path, not a path on the old WeChat_control computer.
Never copy browser cookies, tokens, profile data or other authentication
material as part of this transfer. Do not use scripts or locators to rediscover
the page; the browser task above is performed by the /browser subagent through
natural-language instructions and its own visual understanding.

\`\`\`text
runtime/antigravity_article_intake/
  latest.json
  captures/<capture_id>/
    article.json
    article.md
    images.json
    images/
      IMG01.jpg
      IMG02.png
      ...
\`\`\`

Use a fresh unique capture_id (8–100 characters; letters, digits, underscore
and hyphen only). Never overwrite an existing capture directory. Keep the
article body and downloaded images local; do not commit them to GitHub.

### article.json

Write this object, filling every placeholder from the actual browser
observation. Do not invent missing values.

\`\`\`json
{
  "schema_version": 1,
  "account_name": "成核生长",
  "editorial_slot": 1,
  "article_type": "literature_translation",
  "editorial_pillar_id": "literature_manuscript",
  "publication_status": "PUBLISHED",
  "appmsgid": "<observed article URL mid>",
  "article_id": "<observed article URL mid>_0",
  "title": "<exact published title>",
  "published_at": "<exact displayed ISO date/time, or YYYY-MM-DD if only a date is displayed>",
  "canonical_url": "<observed https://mp.weixin.qq.com/s URL>",
  "canonical_url_verified": true,
  "url_provenance": {
    "endpoint": "<observed official account homepage URL>",
    "field_path": "Antigravity /browser: visible official homepage post link",
    "verified_at": "<capture timestamp with timezone>",
    "read_only": true
  },
  "source_provenance": {
    "capture_method": "antigravity_browser",
    "capture_id": "<same capture_id>",
    "captured_at": "<capture timestamp with timezone>",
    "account_home_url": "<observed official account homepage URL>",
    "observed_account_name": "成核生长",
    "observed_account_biz_id": "MzIyMjY1ODkwMA==",
    "account_homepage_identity_verified": true,
    "homepage_order_newest_first": true,
    "latest_slot1_verified": true,
    "selected_position": 2,
    "inspected_recent_posts": [
      {
        "title": "<post title>",
        "published_at": "<displayed date/time>",
        "canonical_url": "<observed public article URL>",
        "classification": "other",
        "classification_reason": "<why this post is not Slot 1, based on its content>"
      },
      {
        "title": "<selected exact title>",
        "published_at": "<same date/time as article.published_at>",
        "canonical_url": "<same URL as article.canonical_url>",
        "classification": "slot1_literature_translation",
        "classification_reason": "<why the actual content is a literature-paper translation / research-paper reading article>"
      }
    ],
    "slot1_classification_evidence": [
      "<verbatim excerpt from article.md, at least 12 characters>",
      "<another verbatim excerpt where available>"
    ],
    "body_capture": {
      "complete": true,
      "character_count": 0,
      "head_excerpt": "<verbatim first 20+ characters from article.md>",
      "tail_excerpt": "<verbatim last 20+ characters from article.md>"
    },
    "image_capture": {
      "expected_inline_image_count": 0,
      "captured_inline_image_count": 0
    }
  }
}
\`\`\`

The inspected_recent_posts array must contain the actual posts inspected from
newest to oldest, not just the selected article. selected_position is
one-based. The selected post must be the first item classified
slot1_literature_translation. Every post before it must be classified other,
with a reason. Do not put unknown or uninspected posts before the selected
article.

For a date-only publication label, preserve YYYY-MM-DD; do not invent a
midnight publication time. For a timestamp, include its actual timezone offset.
The mid value must come from the observed public article URL. The canonical
article URL must contain the same __biz and mid; do not construct an article
URL from a title or guessed ID. Do not save cookies, tokens, pass_ticket,
authentication parameters, or browser profile data.

### article.md

- Preserve the full article body in its original language and order.
- Include a Markdown image reference for every inline original image:
  ![exact caption or concise source context](images/IMG01.jpg)
- The paths in these references must match images.json exactly.
- Do not include the account homepage list or the acquisition report in the
  article body.

### images.json

\`\`\`json
{
  "images": [
    {
      "image_id": "IMG01",
      "file": "images/IMG01.jpg",
      "image_aspect": 1.5,
      "caption": "<exact article caption or source-grounded context>",
      "context": "<where the image appears and what the article says about it>",
      "source_url": "<observed original public image URL>"
    }
  ]
}
\`\`\`

Use an empty images array only when the article genuinely has no inline
images. image_aspect must be measured from the downloaded file's actual pixel
dimensions. Do not guess it.

### latest.json

Write this pointer only after all package files are complete and checked:

\`\`\`json
{
  "schema_version": 1,
  "capture_id": "<same capture_id>",
  "captured_at": "<same capture timestamp>",
  "article_id": "<same article_id>",
  "package_dir": "captures/<capture_id>",
  "article_markdown_sha256": "<SHA-256 of the exact article.md bytes>"
}
\`\`\`

Calculate the SHA-256 from the saved file bytes, not from a copied in-memory
string. Verify that every Markdown image reference exists locally, every file
listed in images.json exists, the number of references equals the number of
captured inline images, and the beginning and ending excerpts match article.md.
Only then write latest.json.

## What the Python pipeline does next

BAT 3 reads only runtime/antigravity_article_intake/latest.json and the package
it points to. It verifies:

- exact account name and configured public-account biz ID;
- the selected article URL's biz ID and mid, and article_id = mid + _0;
- the homepage order and that the selected post is the first Slot 1 post in the
  inspected newest-first trace;
- fresh capture time (maximum age: 24 hours);
- complete article-body beginning/end evidence and exact source SHA-256;
- Slot 1 classification excerpts are present in the article;
- all inline image references match downloaded local image files.

Missing, stale, ambiguous or incomplete source evidence blocks BAT 3. The
pipeline never falls back to the old computer's daily_runs or to an older
article. If the newest Slot 1 article was already processed, it skips rather
than silently reusing an older article.
