# Literature Micro-Visual V3.0.2

## 第三个 BAT：无画面文字的微观视觉短片草稿

**版本：** V3.0.2
**状态：** FROZEN — 当前唯一有效实施规格
**项目目录：** E:\Agent\WeChat\Video
**BAT：** Run_Literature_Micro_Visual.bat
**CLI：** run-literature-micro-visual
**上位文档：** docs/LITERATURE_MICRO_VISUAL_V3.0.1.md

> V3.0.2 取代 V3.0.1 作为第三个 BAT 的实施基线。V3.0 与 V3.0.1 仅作为历史版本保留，不删除、不覆盖。

---

## 1. 产品目标

Google Flow 只生成：
1. 一个连续、无文字的微观摄影画面；
2. 纯器乐背景音乐。

从已通过原有内容 QA 的 Article Summary 中选出的**唯一一句中文**，不再进入 Flow，而是填写到**视频号草稿的实际视频标题字段**。

新数据流：

```
Article Summary -> Sentence Selection -> Flow (no text) -> Draft title -> Save draft -> Readback
```

视频中不显示任何文字。标题只出现在视频号草稿的标题字段中。

---

## 2. 与 V3.0.1 的差异

| 项 | V3.0.1 | V3.0.2 |
|---|---|---|
| Flow 画面文字 | Flow 生成中文原句 | 禁止任何画面文字 |
| 选中句用途 | display_text 送入 Flow | draft_title 写入视频号标题字段 |
| evidence_metadata | 只进台账 | 不变 |
| 草稿标题来源 | 已有 channels_title / summary_title | 选中的摘要原句 |
| 标题回读 | 仅草稿存在 | 还需标题与 draft_title 完全一致 |

---

## 3. Prompt Builder

### 3.1 输入边界

Flow Prompt 只允许包含：
- 英文视觉场景描述；
- 强制无文字约束；
- 固定参数（15 秒、9:16、720p、数量 1）。

禁止传给 Flow：
- draft_title / 选中句 / 任何中文；
- article_title / summary_title / core_thesis；
- claims / source_excerpt；
- article_id / source_article_sha256；
- 任何备用字幕、隐藏文字或文字图层指令。

### 3.2 强制无文字约束

Prompt 必须包含（英文等价表述）：
- No visible text.
- No typography.
- No captions or subtitles.
- No title cards.
- No labels or annotations.
- No letters, words, numbers or symbols.
- No logos, watermarks or UI overlays.
- No pseudo-text or decorative glyphs.

### 3.3 验证

程序必须验证：
- Prompt 中不包含 draft_title；
- Prompt 中不包含任何中文字符；
- Prompt 中不包含证据字段或文章标题；
- Prompt 只有视觉场景与无文字约束；
- 不生成备用字幕或隐藏文字层。

这是输入约束，不声称生成式模型在数学意义上永不产生文字。不增加 OCR/VLM/视频文字 QA。

---

## 4. 句子选择（draft_title）

选择器从合格 Article Summary 中选出一条完整原句，仅作为 draft_title：
- 必须与摘要原句一致；
- 保留 claim_ids 与 source_excerpt 证据关联；
- 优先简短、独立、易理解；
- 不拼接相邻句子；
- 不改写、扩写、润色、截断；
- 不追加尺寸、机理、性能或结论；
- 不适合标题时跳过，不编造。

选中句不得传入 Flow。

---

## 5. 草稿标题字段

第三个任务专用上传入口必须：
1. 把 draft_title 写入视频号创建页的**实际视频标题字段**（现有 `title_input` 选择器，独立于描述字段）；
2. 不写入描述、标签或发布文案字段作为标题替代；
3. 不追加 hashtags、Emoji、前缀、摘要或其他文案；
4. 不改写、不截断；
5. 回读时验证草稿标题与 draft_title **逐字一致**，且草稿对应当前 Job；
6. 缺少标题回读证据时绝不返回 `DRAFT_SAVED`。

保留账号、Profile、run_dir、MP4 SHA、Job 去重、重复标题保护、单次可信保存动作等安全条件。不改变前两个 BAT 的上传器规则。

---

## 6. 台账与版本追溯

`runtime/micro_visual_jobs.jsonl` 为 append-only 独立台账，记录：
- article_id、source_article_sha256；
- draft_title、draft_title_sha256、selected_text_source；
- claim_ids、source_excerpt（仅内部）；
- flow_model、参数、flow_prompt_sha256、prompt_builder_sha256；
- downloaded_mp4_path / sha256；
- draft_state、verified_draft；
- 生成 / 结果定位 / 下载 / 草稿四段状态。

状态定义沿用 V3.0.1；`BLOCKED_FLOW_DOWNLOAD` 仅表示下载受阻，不推断视频不存在。

---

## 7. 已有结果恢复

第一次真实生成已被用户确认存在。允许使用已修复的结果定位器按 aria-label 卡片 + hover 菜单定位，并通过 Reuse prompt 与历史 Prompt 精确匹配来确认 Job 归属；只有匹配成功才下载到该 Job 独立目录，记录 SHA-256。不重新生成、不上传草稿。

---

## 8. 冻结声明

本规格保留 V3.0/V3.0.1 的质量与安全边界，但取消 Flow 画面文字职责。任何新版本必须显式记录原因与测试依据。
