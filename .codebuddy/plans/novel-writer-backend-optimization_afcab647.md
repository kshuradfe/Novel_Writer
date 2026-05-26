---
name: novel-writer-backend-optimization
overview: 系统性优化 Novel_Writer 后端的上下文构造、Prompt 设计、重写机制（引入 Anthropic Tools 做局部精准修改）以及工程实践，缓解上下文过长导致注意力下降、提升 Critic→Rewriter 闭环的有效性。
todos:
  - id: introduce-tools-infra
    content: 在 common.py 与 RoutedClient 中加入 call_tool_structured 与 supports_tools 探测，建立 tools/JSON 双路 fallback 基础设施
    status: completed
  - id: critic-tools-and-slim
    content: 改造 critic 与 review_context：切 tools、新增 patch_plan/anchor 字段、仅保留上一章整章原文，其余前章只注状态摘要
    status: completed
    dependencies:
      - introduce-tools-infra
  - id: rewriter-patch-agent
    content: 使用 [subagent:code-explorer] 定位调用链后，新增 rewriter.py（replace_span/insert_after/delete_span tools）并改造 main.py 重写循环为 patch 优先、整章回落
    status: completed
    dependencies:
      - critic-tools-and-slim
  - id: writer-context-dedup
    content: Writer 上下文去重：消除 relevant_context 双重注入、按 scene_characters 过滤人物上下文、重写态上一稿原文移到 user prompt
    status: completed
    dependencies:
      - critic-tools-and-slim
  - id: prompt-master-slave
    content: 抽出 CORE_NARRATIVE_PRINCIPLES 单一来源，重写 STYLE_PROMPT/HUMAN_WRITER_DIRECTIVE/WRITER/CRITIC system prompt 为主从结构，运行时按 genre+function 渲染信息节奏分支
    status: completed
  - id: vector-chunk-and-bm25
    content: vector_store 切到段落级 chunk，snippet ≤ 400 字并带元数据；continuity 与 writer 共用一份检索结果
    status: completed
  - id: json-agents-to-tools
    content: 把 architect/character/summarizer/outline_adjuster/story_analyzer/craft_research 切到 tools 强结构化输出，删除大部分 _repair_xxx_text 路径并保留不支持 tools 的 fallback
    status: completed
    dependencies:
      - introduce-tools-infra
  - id: outline-adjuster-structured
    content: Critic 升级 outline_patch 结构化字段；outline_adjuster 不再传整章正文、降低 token 预算、仅在 patch 非空时调用
    status: completed
    dependencies:
      - critic-tools-and-slim
      - json-agents-to-tools
  - id: observability-and-memory-decay
    content: agent_logger 记录 usage tokens；memory.get_recent_context 按字段安全截断；unresolved_warnings/continuity_flags 加 TTL 衰减
    status: completed
  - id: tests-and-rollout-gates
    content: 补充单测覆盖 patch 命中/降级、tools fallback、context budget；用一个完整 8 章任务回归对比 token 用量与重写命中率
    status: completed
    dependencies:
      - rewriter-patch-agent
      - json-agents-to-tools
      - outline-adjuster-structured
---

## 用户需求

对智能体小说写作系统的后端进行整体诊断，输出一份**可执行的优化 plan**，重点回答四个关切：

1. 上下文是否过长导致模型注意力下降（哪些 agent 上下文最重，怎么瘦身）
2. Prompt 是否准确（是否存在重复、冲突、稀释、不可执行的指令）
3. Rewriter 是否能正常调用 tools 进行局部修改（当前是否在用 tools，怎么改）
4. 是否存在更好的工程实践（结构化输出、检索粒度、可观测性、provider 兼容）

## 输出形态

按"问题分类 -> 具体方案 -> 改动文件 -> 优先级 -> 风险"组织的优化 plan，不在本轮做任何代码改动。

## 诊断结论（基于已核对代码）

### 一、上下文过长问题（注意力稀释，P0）

**Critic 是最重的输入端**（`backend/agents/critic.py` + `backend/agents/review_context.py`）：

- `build_chapter_review_context` 把**前 3 章整章正文**全文塞进 user content（`review_context.py:34-46, 127-134`）
- 叠加 story_analysis brief、craft_research brief、`memory.to_macro_context()`、关系网络快照、上一章 ending_state、tail（≤900）、continuity_brief、待回收伏笔、**本章正文 2500-4000 字**、3 条尾部追加提醒
- 估算输入约 25-30k tokens，输出预算只有 `TOKEN_CRITIC=6000`，且必须严格 JSON
- 结果：注意力被前 3 章吞掉，本章质量审查反而被稀释

**Writer 上下文重复注入**：

- `relevant_contexts`（top-3 整章原文）在 `main.py:357-372` 同时被拼进 `relevant_context_text` 和 `continuity.build_continuity_brief` 的 `relevant_past_callbacks`（`continuity.py:95-96`），**同一批历史正文进 prompt 两次**
- `build_character_context_for_writer(visible_names=None)`（`writer.py:148-152`）全量展开**所有人物**及其关系/agenda，未按本章出场过滤

**向量检索粒度过粗**：

- `vector_store.py:36-41` 整章作为单个 document，无 chunking
- `query_relevant_context(n_results=3)` 直接返回 3 整章原文，单次注入 1 万+ 字

**Recent context 截断不安全**：

- `store.py:134-179` 用 `result[-max_chars:]` 末段截断，可能丢失第 N-2 章 ending_state 这类关键事实

### 二、Prompt 准确性问题（指令重复/冲突，P1）

**同一规则被重复 3-5 次**：

- "白描优先 / 信任读者 / 反察觉悖论 / 反震惊词 / 反过度解释" 在三处反复出现：
- `config.py STYLE_PROMPT`（叙事诚实性原则、普适叙事准则、伏笔执行硬规则）
- `agents/common.py HUMAN_WRITER_DIRECTIVE`（冰山理论、修辞节制、避免察觉悖论）
- `agents/writer.py WRITER_SYSTEM_PROMPT_BASE`（叙事诚实、视角与人物进入、镜头感与信息分层、绝对禁止）
- LLM 接收到大量同义指令，有效信息密度反而被自我稀释；critic 也存在同样情况（`critic.py CRITIC_SYSTEM_PROMPT` 与 `HUMAN_WRITER_DIRECTIVE` 强重叠）

**Writer system prompt 长度问题**：

- 重写态会把"修改模式 + 上一稿原文（2500-4000字）+ Critic 问题"全部塞进 system prompt（`writer.py:174-188`），system 体积失控

**信息节奏控制段落落在 user prompt**：按 genre+function 写了大量条件分支，但本章只命中其中一两条；保留全部分支在 prompt 里制造干扰

### 三、Rewriter 当前完全没有调用 tools（P0，用户明确关切）

**事实**：

- 全工程 grep `tools=` / `tool_use` / `tool_choice` **0 匹配**
- 不存在独立 Rewriter agent；所谓"重写"是 `main.py:387-402` 在 `attempt > 0` 时复用 `writer.write_chapter`，把整章从头流式重生成
- 即便 critic 给出的是局部段落问题，writer 也会**整章重写**，造成两个后果：

1. 上一稿已经成立的好段落可能被破坏
2. 章末统计、人物 Diff、伏笔回收要重新匹配

- Critic 输出的 `anti_ai_rewrites[].location` 是自由文本（`critic.py:113-137`），无法被代码精确定位，最终也是塞进 system prompt 让 writer "尽量执行"

### 四、结构化输出与稳定性（P1）

**JSON 输出走"自然语言要求 + 容错解析 + 修复 LLM"**：

- `common.py:73-220` 实现了 `escape_inner_quotes`、`truncation_repair`、`close_truncated_json` 多层降级
- 每个 JSON-output agent（critic / character / summarizer / outline_adjuster / story_analyzer / architect / craft_research）都有自己的 `_repair_xxx_text` 二次 LLM 调用
- Anthropic Tools API（`tools=[{name, input_schema}]` + `tool_choice={"type": "tool", "name": ...}`）原生支持强结构化输出，可消灭整套修复路径

### 五、其他工程实践问题（P2）

- **Outline_adjuster 调用偏重**：每次审稿通过都可能调用，传参含本章正文+全部未来 outline JSON+`TOKEN_ARCHITECT=20000`（`main.py:441-451`, `outline_adjuster.py:114-123`）
- **缺乏 token 可观测性**：`agent_logger` 不记 `usage.input_tokens/output_tokens`，无法定位真正的 token 大户
- **Provider 路由对 tools 的兼容**：`main.py RoutedClient` 直接用 anthropic SDK 调 minimax，引入 tools 前需验证 minimax 兼容端点是否支持 `tools/tool_use`，否则要做 fallback
- **`unresolved_warnings`、`continuity_flags` 缺时效衰减**，长篇会缓慢膨胀
- **Writer 重写时人物/伏笔指令不变化**：critic 报"伏笔 F003 兑现过早"，重写态只在 system 末尾加了一句话提醒，foreshadow 指令本身没有变更

---

## 优化方案（按优先级）

### P0-1：引入 Anthropic Tools，重构 Critic 与 Rewriter 为"locator + patcher"两步

**目标**：让 rewriter 真正能调 tools 做局部修改，停止整章重写。

**Critic 输出结构化定位**（`critic.py`）：

- 改用 Anthropic Tools，定义 `submit_review` tool，`input_schema` 直接对应当前 JSON schema
- 在 `issues[]` 与 `anti_ai_rewrites[]` 中新增 `anchor` 字段：`{"type": "exact_text" | "paragraph_index", "value": "..."}`，`exact_text` 是必须能在原文中精确匹配到的不超过 80 字片段
- 新增 `patch_plan` 字段，列出每条建议的 `op: "replace" | "insert_after" | "delete"` + `anchor` + `instruction`
- 删除 `_repair_review_text` 路径（tools 强制 JSON）

**新增 Rewriter agent**（`backend/agents/rewriter.py`，[NEW]）：

- 接收原稿 + critic 的 `patch_plan`
- 暴露三个 tools：`replace_span(anchor, new_text)`、`insert_after(anchor, new_text)`、`delete_span(anchor)`
- 引擎在本地执行 tool_use：anchor 用 `exact_text` 精确匹配（找不到则降级用 `paragraph_index`，再找不到才 fallback 整章重写）
- 章节级"全章重写"只在以下情况触发：① critic 判定 `score < 4`；② patch 数量超过阈值（如 > 6 条）；③ 多次 anchor 匹配失败

**Main 流程改造**（`main.py:342-482`）：

- `attempt > 0` 时优先走 rewriter 局部 patch
- 仅在 patch 不可行时回落到 `write_chapter` 整章重生成
- 将 patch 数量、命中率写入 `agent_trace`

**风险**：

- minimax 兼容端点 tools 支持需验证；在 `RoutedClient` 增加 `supports_tools(model)` 探测，不支持则保留旧 JSON 路径
- 局部 patch 后字数可能跌破 `MIN_CHAPTER_WORDS`，需在 rewriter 末尾做字数校验

### P0-2：Critic 上下文瘦身

**改造点**（`review_context.py` + `critic.py` + `main.py`）：

- 仅注入"上一章整章正文"（最新一章），前 N-2/N-3 章只保留 `summary + key_events + ending_state + continuity_flags + hanging_threads`（即 `_chapter_state_payload`），**不再注入整章原文**
- `long_range_callback` 由 vector store 返回，限制 ≤ 400 字 / 条
- user prompt 末尾的"如果文本偏离..."等 3 条提醒并入 system prompt 中"审稿原则"，避免在 user 末尾稀释模型注意
- 输出走 tools，删 `_repair_review_text`

**预期**：critic 输入从 25-30k tokens 降到约 8-12k。

### P0-3：Writer 上下文去重 + 人物上下文按场景过滤

**改造点**（`writer.py` + `main.py` + `character_context.py`）：

- `relevant_context_text` 与 `continuity_brief.relevant_past_callbacks` **二选一**（推荐保留在 continuity_brief，user prompt 不再独立注入）
- 向量返回的 snippet 在 `vector_store.py` 层面就裁切到 ≤ 400 字，并在前后加 chapter/scene 标签
- 在 outline 中新增可选字段 `scene_characters`（由 architect 输出，缺省时退化为全部）；`build_character_context_for_writer(visible_names=outline.scene_characters)` 按本章出场过滤
- 重写态的"上一稿原文"从 system prompt 移到 user prompt，降低 system 膨胀

### P1-1：Prompt 主从化重构（消除 3-5 倍重复）

**改造点**（`config.py` + `agents/common.py` + `writer.py` + `critic.py` + `architect.py`）：

- 抽出"核心叙事原则"`CORE_NARRATIVE_PRINCIPLES`（单一来源，约 600-800 字），放在 `agents/common.py`
- `STYLE_PROMPT`、`HUMAN_WRITER_DIRECTIVE`、`WRITER_SYSTEM_PROMPT_BASE`、`CRITIC_SYSTEM_PROMPT` 改为：`CORE_NARRATIVE_PRINCIPLES + 该 agent 1-2 条专属补充`
- `WRITER_USER_PROMPT_TEMPLATE` 中的"信息节奏控制"按 `genre + chapter_function` **运行时只渲染命中分支**，不再保留全部条件文本
- Writer/Critic 的"绝对禁止"段从条目化的具体禁忌（保留：震惊词频次、察觉悖论、混合人名）出发，去掉与核心原则重复的部分

### P1-2：Vector Store 切到段落级 chunk + 双路检索

**改造点**（`vector_store.py` + `continuity.py`）：

- `add_chapter` 切分到场景或段落（约 300-500 字 / chunk），元数据包含 `chapter_num`、`paragraph_index`、`is_dialogue` 等
- `query_relevant_context` 返回 `(chapter_num, snippet)` 元组，snippet ≤ 400 字
- 可选：增加本地 BM25 路径（无外部依赖时仍可工作），与 embedding 结果合并 reranking
- `VECTOR_CONTEXT_THRESHOLD` 降至 8 或随章节数自适应

### P1-3：JSON Agent 全面切到 Tools，删除修复路径

**改造范围**（保留 fallback）：

- `architect.py`、`character.py`、`summarizer.py`、`outline_adjuster.py`、`story_analyzer.py`、`craft_research.py`、`critic.py`：每个 agent 定义 1 个 `submit_xxx` tool 并 `tool_choice={"type":"tool","name":"submit_xxx"}`
- 在 `agents/common.py` 抽 `call_tool_structured(client, model, system, user, tool_def)` 公共函数，统一处理 `tool_use` block 的提取
- `RoutedClient` 暴露 `supports_tools(model)`；不支持时回落到现有 JSON + repair 路径
- 删除大部分 `_repair_xxx_text` 调用（保留 fallback 兼容）

### P1-4：Outline_adjuster 结构化 + 减重

**改造点**（`critic.py` + `outline_adjuster.py`）：

- Critic 的 `outline_adjustment_note` 升级为结构化：`outline_patch: [{chapter, fields_to_change: {...}, reason}]`
- `outline_adjuster` 不再传整章正文，仅传 critic 给的 patch + 摘要 + 当前后续 outline；token_max 从 `TOKEN_ARCHITECT=20000` 降到约 4-6k
- 仅当 `outline_patch` 非空时调用 adjuster

### P2-1：Token usage 监控与可观测性

**改造点**（`agent_logger.py` + 各 agent + `task_manager.py`）：

- `log_exchange` 接收 `usage={input_tokens, output_tokens, cache_read_tokens?}`，写入 `agent_trace.jsonl`
- 在每个 agent call 之后从 `response.usage` 取数（Anthropic SDK 原生支持）
- TaskManager 增加每章 `token_breakdown` 字段，前端可见

### P2-2：Memory 时效衰减与截断安全

**改造点**（`memory/store.py`）：

- `get_recent_context` 用按章节倒序聚合，逐字段取 fixed-budget，避免末段截断
- `unresolved_warnings` 引入 TTL：默认 5 章后自动降级为 minor 或淘汰；critic 通过 patch 关闭则立即移除
- `continuity_flags` 在写入下一章 ending_state 时按"是否仍被引用"做衰减

### P2-3：Provider 路由 graceful fallback

**改造点**（`main.py RoutedClient`）：

- 新增 `provider_capabilities`（`tools`, `streaming`, `cache_control`）字典，按 model 静态声明
- `call_tool_structured` 在不支持 tools 的 provider 上自动回落 JSON 模式
- 启动时探测：用一次极小 tool 调用确认能力，缓存到 record

---

## 收益估算（粗略，按当前默认配置）

| 项目 | 改动前 | 改动后预期 |
| --- | --- | --- |
| Critic 输入 tokens | ~25-30k | ~8-12k |
| Writer 重写：触发整章重生成的概率 | 100% | < 30%（其余走局部 patch） |
| 向量检索注入字数（top-3） | ~10-12k | ~1.2k（3×400） |
| JSON 失败重试 LLM 调用 | 每次失败一次额外 call | 接近 0 |
| 同一规则在 prompt 中的重复度 | 3-5x | 1x（核心）+ 各 agent 1-2 条补充 |


## 关键代码定位（[MODIFY] 摘要）

```
backend/
├── main.py                              # [MODIFY] 重写循环改为 patch 优先；接入 RoutedClient.supports_tools
├── config.py                            # [MODIFY] 抽出/精简 STYLE_PROMPT；新增 vector chunk/threshold/usage 开关
├── agents/
│   ├── common.py                        # [MODIFY] 新增 CORE_NARRATIVE_PRINCIPLES、call_tool_structured；HUMAN_WRITER_DIRECTIVE 瘦身
│   ├── critic.py                        # [MODIFY] 切 tools、加 patch_plan/anchor、user prompt 瘦身、删修复路径
│   ├── review_context.py                # [MODIFY] 仅保留上一章整章原文，其余只注状态摘要
│   ├── writer.py                        # [MODIFY] system 去重，重写态把上一稿原文移到 user；按 visible_names 过滤
│   ├── rewriter.py                      # [NEW]    locator+patcher，暴露 replace_span/insert_after/delete_span tools
│   ├── character_context.py             # [MODIFY] 严格按 visible_names 过滤，限制非 POV 字段
│   ├── character.py                     # [MODIFY] 切 tools，删 _repair_character_updates
│   ├── summarizer.py                    # [MODIFY] 切 tools，删修复路径
│   ├── architect.py                     # [MODIFY] 切 tools；outline 新增 scene_characters
│   ├── outline_adjuster.py              # [MODIFY] 切 tools；接收 outline_patch；不再传整章正文
│   ├── story_analyzer.py                # [MODIFY] 切 tools
│   ├── craft_research.py                # [MODIFY] 切 tools；为 web 抓取加超时/失败计数
│   ├── continuity.py                    # [MODIFY] relevant_past_callbacks 与 writer 的 relevant_context_text 二选一
│   └── agent_logger.py                  # [MODIFY] 记录 usage(input/output tokens)
├── memory/
│   ├── store.py                         # [MODIFY] get_recent_context 安全截断；unresolved_warnings TTL
│   └── vector_store.py                  # [MODIFY] 段落级 chunk；snippet ≤ 400 字；返回 (chapter_num, snippet)
└── tests/                               # [NEW/MODIFY] 新增 rewriter_patch、tools_fallback、context_budget 单测
```

## Agent Extensions

### SubAgent

- **code-explorer**
- Purpose: 在实施阶段对每个 P0/P1 子任务前精确定位调用链与受影响测试，避免遗漏（例如 critic patch_plan 字段变更后所有读取处、RoutedClient 在 stream/create 之外的调用点）
- Expected outcome: 输出受影响文件清单与函数签名差异，作为该子任务的实际改动范围