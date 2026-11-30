# PR #9 B06 quote 与 article.md 不匹配：事后只读取证

任务：仅用本次运行已产生的产物，定位 `BLOCKED_ARTICLE_SOURCE`（`B06 quote is not an exact excerpt from article.md.`）的准确原因。未重跑 BAT/CLI/Planner，未调用模型或外部服务，未改代码。

## 结论：**已证实 —— Planner 改写了原文（LaTeX→Unicode）并截断尾句**

失败不是 validator 归一规则缺陷、不是取错段落/图片说明、不是原文被预处理截断，而是 **Planner 输出的 `quote` 字段不是 article.md 的逐字原文**：
1. 把原文的 LaTeX 上标 `$^{2+}$` 改写为 Unicode `²⁺`；
2. 把原文的 LaTeX 数学定界 `$…$` 去掉，并把 ASCII 连字符 `-` 改写为 Unicode 减号 `−`（U+2212）；
3. 在 `（−0.23 eV）` 处截断，丢弃原文尾句 `，表明PDA骨架中的含氧、含氮官能团对Sn$^{2+}$具有强烈的捕获能力（图5a）。`。

归一化器只去空白（`\s+`），不会做上述字符/定界符转换，因此 `norm(quote)` 不是 `norm(article.md)` 的子串，校验如实在 Generate 之前 fail-closed。

---

## 1. 基线与来源

| 项 | 值 |
|---|---|
| 运行源码 HEAD | `489e38febd4ff8aae7c53dbbac4d2050574a34e3` |
| 隔离 worktree | `C:\Users\Administrator\AppData\Local\Temp\opencode\pr9-bat-run-20261129` |
| article package | `runtime\upstream_article_packages\100000884_0\20261124T145207-d1e7fee3\`，article_id `100000884_0`，source_run_id `20261124T145207-d1e7fee3` |
| `article.md` SHA-256 | `0f3456a638798e44eef071d6710bd9644b727aab619dcb05cfe0ce5f9511b7f2`（与任务给定值一致） |
| package 其它文件 | `article.json` `bdabb4b4…2017c9`、`images.json` `15537bd8…743743`、5 张图片（sha 见取证输出） |
| 失败位置 | `src/wechat_video/article_source.py:403-406`：`if not quote or _normalize_source_text(quote) not in source_text: raise ArticleSourceError(...)`；经 `micro_visual_article_source.py:360` 包装为 `BLOCKED_ARTICLE_SOURCE` |

**同一篇文章/同一 package：是。** B06 的引文内容对应 article.md 第 52 行的 DFT 段落，article_id/source_run_id/package 路径均属本次运行；没有跨文章或跨 package 引用。

## 2. B06 原始输出（来自本次 Planner session，非推断）

本次 Planner session `ses_dd83b86a7ffeCe7lf6Ci5ruNAF`（agent `micro-visual-content-planner`，model `opencode-go/hungerg-free`，目录为该隔离 worktree）的最终 assistant text part 已只读提取自本机 OpenCode 会话存储（只读 `mode=ro` 查询，仅查该 session）：

- 来源：`C:\Users\Administrator\.local\share\opencode\opencode.db` → `session_part`（message `msg_227c47b64001nRpAkiaxV6aKXx`，ordinal 1，type `text`）。
- 原始 part 文件 SHA-256：`0d0df00955fce0e8622b9d7eb74d00a43e40da4ea28e22a90c800dcfc27bd2e3`（保存在 scratch：`b06_session_part_2.txt`）。
- 解析出的 Planner JSON SHA-256（规范化序列化）：`f6aae64e85915e833508c9bc627a021f0899afa4243ae685df46a52decbe3aae`。

B06 完整字段：
```json
{
  "beat_id": "B06",
  "unit_id": "U06",
  "kind": "quote",
  "headline": "计算揭示更强的锡离子吸附",
  "claim_ids": ["C7"],
  "quote": "计算结果显示，Sn²⁺在2DMeso-PDA纳米片上的吸附能为−6.06 eV，显著强于其在裸Sn上的吸附能（−0.23 eV）"
}
```
`kind=quote`，使用的是 `quote` 字段（不是 `body` fallback）。

## 3. 原文最接近的对应句段（article.md 第 52 行，最小必要摘录）

```
计算结果显示，Sn$^{2+}$在2DMeso-PDA纳米片上的吸附能为$-6.06$ eV，显著强于其在裸Sn上的吸附能（$-0.23$ eV），表明PDA骨架中的含氧、含氮官能团对Sn$^{2+}$具有强烈的捕获能力（图5a）。
```
该句 SHA-256：`6004fcf39ab257211df07419bc4cc46d224dec302813e07bdd51270fbdb60774`。

## 4. 归一器与实际对比

实际归一器（`article_source.py:187-189`）：
```python
def _normalize_source_text(value: str) -> str:
    value = value.replace("\u3000", " ")
    return re.sub(r"\s+", "", value)
```
只去空白，不做 Unicode/LaTeX 规范等价转换。

归一化后：
- quote：`计算结果显示，Sn²⁺在2DMeso-PDA纳米片上的吸附能为−6.06eV，显著强于其在裸Sn上的吸附能（−0.23eV）`
- article：`计算结果显示，Sn$^{2+}$在2DMeso-PDA纳米片上的吸附能为$-6.06$eV，显著强于其在裸Sn上的吸附能（$-0.23$eV），表明PDA骨架中的含氧、含氮官能团对Sn$^{2+}$具有强烈的捕获能力（图5a）。`
- `norm(quote) in norm(article)` = **False**。

**第一个不一致位置：归一化串下标 9（0-based）**，即公共前缀 `计算结果显示，Sn` 之后：
- quote 字符：`²`（U+00B2）
- article 字符：`$`（U+0024，`$^{2+}$` 的起始）

逐段差异（difflib opcodes，归一化后）：
| quote 段 | article 段 | 性质 |
|---|---|---|
| `²⁺` | `$^{2+}$` | Planner 把 LaTeX 上标改写为 Unicode 上标 |
| `−` | `$-` | Planner 去掉 `$`，并把 ASCII `-` 改写为 Unicode 减号 U+2212 |
| （无） | `$` | article 中 `$-6.06$` 的闭合 `$` 被 Planner 去掉 |
| `−` | `$-` | 同上，`−0.23` vs `$-0.23$` |
| （无） | `$` | 同上闭合 `$` |
| （无） | `，表明PDA骨架中的含氧、含氮官能团对Sn$^{2+}$具有强烈的捕获能力（图5a）。` | Planner 截断尾句 |

字符码点实测：quote 含 `²`(U+00B2)、`⁺`(U+207A)、`−`(U+2212)、`-`(U+002D)；article 含 `$`(U+0024)、`-`(U+002D)，不含 `²⁺/−` 的 Unicode 形式。

## 5. 归类、证据强度与排除项

| 候选原因 | 判定 | 证据 |
|---|---|---|
| Planner 改写/拼接 | **成立（主因）** | 原始 Planner JSON 中 quote 含 `²⁺`、`−`、无 `$`，与原文 `$^{2+}$`、`$-6.06$` 不同；有完整 session 输出 SHA。 |
| 原文被截断或预处理差异 | **截断成立（次因，发生在 Planner 侧）** | quote 止于 `（−0.23 eV）`，原文同句继续 `，表明PDA骨架…（图5a）。`；article.md SHA 与任务给定一致，未被改动。 |
| 引用了错误段落/图片说明 | **排除** | 内容对应第 52 行 DFT 段落（图片说明在第 50 行且为 Markdown 链接，文本不同）；同一 article_id/package。 |
| validator 的归一规则问题 | **不成立（就本例）** | 归一器按设计只去空白；输入确非逐字原文，拒绝正确。是否应扩展等价转换属设计取舍，不是本例的直接成因。 |

证据强度：**高（proven）**——原始 Planner 输出（session part + SHA）、原文文件（SHA 给定并实测一致）、实际归一器源码、确定性 diff 四项齐全；未推断、未伪造 B06 内容。

## 6. 对生产门禁的最小修复建议（不得放宽为语义相似，不得删除 quote 来源验证）

1. **保持严格逐字校验**：`_normalize_source_text(quote) in source_text` 的门禁不删除、不放宽为“语义相近/包含数字即通过”。
2. **在 Planner 输出契约处前移校验**：prompt 已明确要求「程序从 article.md 抽取 exact excerpt，不要把长摘录抄进 JSON」。对 `kind=quote`，要求模型只给出定位信息（如 `source_ref.paragraph_index`）或给出**逐字** `quote`；在 `planner_summary_adapter`/`micro_visual_content_summary` 落盘前用同一归一器做一次 exact 检查，不合格立即 fail-closed 并给出可操作的 canonical diff，而不是等 Flow 之后才失败（本例在 Flow 前已失败，但错误诊断文本不足）。
3. **若要支持 LaTeX/Unicode 等价**：只能采用**显式、双向、受控的规范映射**（例如同时对两侧做 `$` 定界去除、`$^{2+}$`→`²⁺`、U+2212→U+002D），且映射必须由测试固定；禁止以正则泛化“看起来像”的模糊匹配。映射后仍要求精确子串。
4. **改进错误信息**：在 `ArticleSourceError` 中附带第一个不一致位置的短上下文（quote 侧/article 侧各 ≤40 字）与归一器版本，便于定位；不得输出整篇原文。

## 7. 只读与未变更声明

- 未运行 BAT、任何生产 CLI、Flow、微信、Edge 自动化、网络请求、模型调用、Generate、上传、Save、Publish。
- 未重跑 Planner；B06 内容来自本次运行已存在的 session part，只读 `mode=ro` 查询 OpenCode DB，仅访问该 session，未读取其他 session 内容。
- 未修改/创建/删除工作区里的任何生产状态、Job、ledger、dedup、article package、配置或代码；诊断产物仅写入 scratch 与独立诊断分支。
- 原始工作区 `C:\Users\Administrator\AppData\Local\Temp\opencode\micro-visual-phase1` 仍为 HEAD `cb60536ea2b6afc29a861f58ce5e17ad4fef2487`、分支 `unified-micro-visual-bat-20261128`、git status **37 项**，开始/结束只读核对一致，完全未触碰。
- 未读取/导出/上传 Cookie、Token、账号 ID、浏览器 Profile、其他 session 内容或其他文章全文；报告仅含判定所需最短摘录。

报告正文（不含本行）SHA-256: `94a76b73cfc771f4b224a88ea53b4f373d8a502e458a7683073c30fc68c11799`
