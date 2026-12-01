# Literature Micro-Visual V3.0.3

## 第三个 BAT：无画面文字的微观视觉短片草稿

**版本：** V3.0.3
**状态：** 新实施规格 — 等待 PR #12 本地生产验收
**项目目录：** E:\Agent\WeChat\Video
**BAT：** Run_Literature_Micro_Visual.bat
**CLI：** run-micro-visual-unified
**上位文档：** docs/LITERATURE_MICRO_VISUAL_V3.0.2.md

> V3.0.3 在 V3.0.2 基础上把 Planner 数据契约改为科研证据与独立标题候选，彻底移除 BAT 3 的口播稿生成/校验职责。V3.0.2 作为历史冻结版本保留，不删除、不覆盖。

---

## 1. 产品目标

第三个 BAT 生成一个 15 秒、9:16 的连续微观视觉短片：
1. 一个有科研依据的微观场景；
2. 纯器乐背景音乐；
3. 视频号草稿标题字段中的一条独立中文标题。

视频无配音、无旁白、无对白、无歌词、无字幕、无画面文字。

BAT 3 不生成一分钟讲解稿，也不生成口播分段、字幕文本、配音停顿或阅读视频时间轴。

新的数据流：

```
最新科研文章
    ↓
科学事实与原文证据（claims + source_excerpt）
    ↓
独立标题候选（title_candidates）
    ↓
视觉主题提取（一个连续可表现的科学现象）
    ↓
英文 Flow 提示词（无文字 + 纯器乐）
    ↓
Flow 生成 15 秒视频
    ↓
下载视频 + 写入独立草稿标题 + 保存 + 回读验证
```

科学事实和来源证据用于科研内容分析与视觉主题提取；标题候选只用于视频号草稿标题，不传入 Flow。

### 1.1 科研内容输入

BAT 3 使用专用的 evidence-only Planner 契约：
- claims：有原文段落定位的科学事实；
- core_thesis / thesis_claim_ids：核心发现及其证据关联；
- title_candidates：6–16 字的独立中文草稿标题候选及其 claim 关联。

程序从 source_ref.paragraph_index 自动提取精确 source_excerpt，并校验文章 ID、文章 SHA、claim 关联和标题候选。标题必须有 6–16 个汉字，并满足视频号标题字段 6–16 字总长度限制。不得生成或要求 speech_units、spoken_text、display_text、pause_after_ms、beats 或任何一分钟口播字数范围。

### 1.2 视频目标

- 时长：15 秒。
- 画幅：9:16 竖屏。
- 分辨率：按配置与账号可用选项执行。
- 一个连续微观场景。
- 无任何画面文字。
- 纯器乐背景音乐。
- 无人声、无配音、无旁白、无对白、无歌词。

Flow 不接收中文标题、科学结论、claims、source excerpts 或文章元数据；只接收经过证据支持的英文视觉场景描述和固定生成约束。

## 2. 与 V3.0.2 的差异

| 项 | V3.0.2 | V3.0.3 |
|---|---|---|
| Flow 画面文字 | 禁止任何画面文字 | 保持禁止任何画面文字 |
| 科研内容 Planner | 沿用旧 Article Summary 结构 | 独立 evidence-only 内容契约 |
| 标题来源 | 从摘要句子中选择 | 独立 title_candidates，逐条关联 claim |
| 质量门禁 | 继承口播稿式字段和字数检查 | 只检查来源、claim、原文摘录和标题候选 |
| Flow 音频 | 纯器乐、禁止人声 | 保持纯器乐、禁止人声 |
| 标题回读 | 标题与 draft_title 完全一致 | 保持逐字一致和草稿归属验证 |

---

## 3. Prompt Builder

### 3.1 输入边界

Flow Prompt 只允许包含：
- 英文视觉场景描述；
- 强制无文字约束；
- 固定参数（15 秒、9:16、720p、数量 1）。

禁止传给 Flow：
- draft_title / 选中句 / 任何中文；
- article_title / core_thesis；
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

## 4. 独立标题候选（draft_title）

标题候选由 BAT 3 的科研内容 Planner 直接生成，不从口播稿、speech_units 或摘要讲解段落中提取。

每个候选必须：
- 包含 6–16 个汉字，且总长度不超过视频号标题字段限制；
- 简洁准确，表达一项真实科研发现或可观察现象；
- 关联一个或多个已有 claim；
- 能通过 claim → source_excerpt 回溯到文章证据；
- 不改写、不拼接、不截断、不添加原文没有的数字、机理或结论。

选择器在合格候选中选择一个标题，并记录 title_candidate_id、claim_ids、source_excerpt_references 和标题 SHA。配置的 draft_title_override 必须与某个已验证候选逐字一致，否则跳过，不允许绕过证据链。

标题仅写入视频号草稿标题字段，不发送给 Flow，不显示在视频画面中。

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
- draft_title、draft_title_sha256、title_candidate_id、title source；
- claim_ids、source_excerpt（仅内部）；
- flow_model、参数、flow_prompt_sha256、prompt_builder_sha256；
- downloaded_mp4_path / sha256；
- draft_state、verified_draft；
- 生成 / 结果定位 / 下载 / 草稿四段状态。

状态定义沿用 V3.0.1；`BLOCKED_FLOW_DOWNLOAD` 仅表示下载受阻，不推断视频不存在。

---

## 7. 已有结果恢复

第一次真实生成已被用户确认存在。恢复时逐张读取可见结果卡的 Reuse prompt，并按历史冻结 Prompt 计算相似度。**所有相似度不低于 0.70 的卡片都必须纳入候选，不再只处理最高分或最高分并列卡片**；低于门槛的卡片排除。对每张候选卡重新核验 prompt、单独绑定该卡自己的 More options 菜单，在各自独立目录下载 Original size MP4，记录 SHA-256 并完成媒体校验。所有候选视频全部下载并校验通过后，再逐条上传到视频号草稿箱；标题追加独立序号（A、B、C…）以便人工区分，每条单独 Save 并回读草稿列表。不得再次 Generate，不得 Publish / Schedule / 分享，不得覆盖已有候选目录或旧草稿。

---

## 8. 冻结声明

本规格保留证据溯源、视觉主题真实性、Flow 无文字约束、单次可信生成及草稿回读安全边界；明确不包含配音稿、TTS、字幕或口播字数门槛。任何新版本必须显式记录原因与验收依据。
