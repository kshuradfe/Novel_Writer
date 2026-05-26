---
name: novel-writer-humanize-prompt-and-sampling
overview: 系统性重写 writer/critic/architect 的 system & user prompt，移除"恐惧扫描式"禁令清单、注入"叙述者人格 (narrator_persona)"与人类作家心智的非线性创作机制；同时在 config 集中差异化采样参数（writer 高温、critic 低温），让生成更具个性、不规则与人味。
todos:
  - id: config-sampling
    content: 在 config.py 集中新增 TEMP_WRITER/CRITIC/ARCHITECT/REWRITER/STRUCTURED 等采样参数与 STYLE_PROMPT 心法补充
    status: completed
  - id: common-mindset
    content: 重写 common.py 的 CORE_NARRATIVE_PRINCIPLES 与 HUMAN_WRITER_DIRECTIVE，禁令式改心法式，新增非线性创作心智段
    status: completed
    dependencies:
      - config-sampling
  - id: architect-persona
    content: 扩展 architect.py 的 tool schema、system prompt 与 schema hint，生成 narrator_persona；调用注入 TEMP_ARCHITECT
    status: completed
    dependencies:
      - common-mindset
  - id: memory-persona
    content: 在 NovelMemory dataclass 新增 narrator_persona 字段，同步 to_dict/from_dict 与 to_macro_context，确保向后兼容
    status: completed
    dependencies:
      - architect-persona
  - id: writer-rewrite
    content: 重写 writer.py 的 system/user prompt，移除思考清单、加入语言不规则化与认知局限段、注入 narrator_persona 与 TEMP_WRITER
    status: completed
    dependencies:
      - memory-persona
  - id: critic-soften
    content: 软化 critic.py 系统提示，把文体项降为 advice 不再触发 major/hard fail，保留逻辑硬把关，调用注入 TEMP_CRITIC
    status: completed
    dependencies:
      - common-mindset
  - id: peripheral-temps
    content: 在 rewriter.py / outline_adjuster.py / summarizer.py / continuity.py / story_analyzer.py 调用处统一注入对应温度参数
    status: completed
    dependencies:
      - config-sampling
  - id: verify-and-sample
    content: 用现有任务跑一章对照样本，对比 chapter_02 风格变化，调优温度默认值与心法措辞
    status: completed
    dependencies:
      - writer-rewrite
      - critic-soften
      - peripheral-temps
---

## 产品概述

深度优化小说写作智能体的提示词体系与生成策略，让 writer/critic/architect 的产出从"克制工整、比喻密度均匀、节奏规整"的 AI 安全文体，转向具有真实人味、个体口吻、不规则节奏与认知局限的拟人化创作。改造严格控制在最小侵入：以提示词重写为主，仅在引入"叙述者人格 (narrator_persona)" 这一项上做最小幅度的 schema/memory 字段扩展，不新增 agent、不改 pipeline 顺序、不增加 LLM 调用次数。

## 核心功能

- **采样参数差异化**：在 `config.py` 集中配置 writer/critic/architect/rewriter 等不同角色的 temperature 与 top_p，可被环境变量覆盖。writer 偏高（生成创造性），critic 偏低（评判稳定性），architect 中偏高（结构 + 人格创造）。
- **共享原则去禁令化**：把 `CORE_NARRATIVE_PRINCIPLES` 与 `HUMAN_WRITER_DIRECTIVE` 从"禁止-必须"清单改写成"作家心法"叙事，保留底线但去掉恐惧扫描式表述，让模型不再为规避禁令而退到安全中位。
- **Writer 提示重塑**：移除每章 5 条打勾式"思考清单"模板；引入"非线性创作心智"段落（灵感优先、边写边偏、允许推翻、允许停顿）；引入"语言不规则化"段落（破碎句、未完成句、自言自语、口语介入、比喻密度起伏）；引入"角色认知局限"段落（视点角色不知道作者知道的、允许误判与跳跃）。
- **Critic 软化**：把"修辞过载 / 陈词滥调 / 情绪震惊词超额 / 廉价反转词"等纯文体项从可触发 hard fail 的 issues 降级为 advice/soft 评价，不再计入 major 严重度，不阻挡章节通过；保留逻辑/连续性/伏笔/角色一致性的硬性把关。
- **Narrator Persona 注入**：架构师在生成蓝图时一并产出本书叙述者人格（口癖、节奏偏好、句式偏好、避讳词、视角态度），写入 `NovelMemory.narrator_persona`，writer 每章 system prompt 自动注入，使整本书拥有稳定且个性化的叙述声音。
- **回退能力**：所有新增项支持环境变量关闭，温度参数有合理默认 fallback，不破坏现有任务的恢复路径。

## 技术栈

- 沿用项目现有栈：Python 3 + FastAPI + Anthropic SDK 兼容客户端（含 MiniMax 路由）。
- 不引入新依赖，所有改动落在 `backend/` 内部。
- 配置层沿用 `config.py` + `python-dotenv` 模式，新增配置项全部走 `os.getenv` 并提供默认值。

## 实施策略

### 总体思路

问题根源诊断：实际产出 chapter_02.md 文本水准较高，但呈现"过度对称排比 + 均匀比喻密度 + 规整呼吸节奏 + 三段式反复"，这是模型在面对约 25 条"禁止/必须"指令后退到的安全工整中位文体。优化必须从两端发力：

1. **减少禁令密度**：把禁止式表述改写成鼓励式心法，把硬性频次规则降级为软评价。
2. **打开生成空间**：通过 temperature 提升 + persona 锚点 + 不规则化指令，让模型敢于写出破碎句、长复合句、口语跳跃、密度不均匀的文本。

### 关键技术决策

- **采样参数集中在 config**（按 q1）：writer 默认 0.95 / top_p 0.95，critic 默认 0.3 / top_p 0.9，architect 0.8 / top_p 0.9，rewriter 0.7 / top_p 0.9，summarizer/continuity/analyzer 等结构化抽取类 0.2。所有值由环境变量覆盖。
- 选择依据：writer 用 fast 模型，长文本生成下默认温度往往偏低，0.95 能显著打破 mode 塌陷；critic 评判需稳定，温度低于 0.4；architect 的 tool 输出对结构稳定性敏感但人格生成需要创造性，取折中。
- **禁令转心法（按 q3）**：保留 CORE 中的"叙事诚实、白描节制、伏笔执行、角色名一致性"四条为硬底线（这些影响逻辑可读性），其余"察觉悖论""震惊词频次""廉价悬疑词"改为 critic 软提示，不再硬 fail。
- **Narrator Persona 最小侵入实现（按 q4 + 受 q2 约束）**：仅扩展 architect 的 tool schema 顶层一个字段、`NovelMemory` dataclass 一个字段、writer system prompt 一段注入。不新增 agent、不增加 LLM 调用。
- **Writer 思考清单移除**：当前 5 条 □ 项本身就是模板化最强的开场，直接删除，改成一句"开始之前，让自己安静地想一下这一章你最想留给读者的那一刻"，更接近人类作家的实际工作状态。

### 性能与可靠性

- 改动不涉及任何热路径变更，无额外 LLM 调用，不影响吞吐。
- temperature 提升可能略微增加 critic 的 retry 概率（writer 偏离更大），但 critic 软化后这部分被吸收，整体重写次数预期不增加甚至下降。
- 所有新增字段都有 None/空字符串 fallback；旧任务从磁盘恢复时不存在 `narrator_persona` 字段时，writer 端走"无人格注入"路径。

## 执行要点

- **保持向后兼容**：`NovelMemory.from_dict` / `to_dict` 必须容忍 `narrator_persona` 缺失，老任务恢复后行为完全不变。
- **温度参数注入位置**：仅在每个 agent 实际调用 `client.messages.create` / `client.messages.stream` 处注入；不改 `RoutedClient` 抽象本身。
- **MiniMax 兼容性**：MiniMax Anthropic-兼容接口对 `temperature` 与 `top_p` 都支持，可直接传参；如未来某 provider 不接受需在 `llm_tools` 层做参数过滤（本次不做，留为后续点）。
- **日志**：沿用现有 `AgentTraceLogger`，不新增字段。如需调试温度影响可临时把 temperature 写入 `meta`，但默认不写，避免日志噪音。
- **不动 patch_plan 锚点机制**：rewriter 的 exact_text patch 仍然保留，因为去掉文体硬规则后，patch_plan 主要承载逻辑/伏笔/连续性修复，而这些恰恰是 patch 该解决的。
- **STYLE_PROMPT 顶层补充**：在 `config.STYLE_PROMPT` 末尾追加 1-2 句"语言不规则化"心法，对未启用 narrator_persona 的旧任务也能受益。

## 架构设计

不新增模块。改动落在以下既有文件中，按"配置 → 共享原则 → 三个核心 agent → 周边 agent 同步 → memory → 持久化兼容"顺序展开。

```mermaid
flowchart LR
    cfg[config.py 新增 TEMP_* / TOP_P_*] --> arch[architect.py]
    cfg --> wr[writer.py]
    cfg --> cr[critic.py]
    cfg --> rw[rewriter.py]
    cfg --> peri[outline_adjuster / summarizer / continuity / story_analyzer]
    common[common.py 心法重写] --> wr
    common --> cr
    common --> arch
    arch -- narrator_persona --> mem[memory/store.py NovelMemory]
    mem -- 注入 --> wr
```

## 目录结构

```
backend/
├── config.py                              # [MODIFY] 新增按 agent 角色分组的 temperature/top_p 配置项；STYLE_PROMPT 末尾补充"语言不规则化"心法
├── agents/
│   ├── common.py                          # [MODIFY] 重写 CORE_NARRATIVE_PRINCIPLES 与 HUMAN_WRITER_DIRECTIVE，从禁止式改为心法式；保留 4 条硬底线，其余降级为软建议；新增"非线性创作心智"段落
│   ├── writer.py                          # [MODIFY] 重写 WRITER_SYSTEM_PROMPT_BASE：移除 5 条思考清单、新增"语言不规则化""角色认知局限""叙述者声音"段落、注入 narrator_persona；write_chapter 调用 stream 时注入 TEMP_WRITER/TOP_P_WRITER；build_writer_prompts 增加 persona 注入逻辑
│   ├── critic.py                          # [MODIFY] 软化 CRITIC_SYSTEM_PROMPT：把"修辞过载/陈词滥调/震惊词频次/廉价反转词/察觉悖论"等文体项明确标注为 advice 级别，不计 major、不阻挡 pass；保留逻辑/连续性/伏笔/角色名硬把关；critique_chapter 与 _critique_via_text_json 调用注入 TEMP_CRITIC/TOP_P_CRITIC
│   ├── architect.py                       # [MODIFY] tool schema 顶层新增 narrator_persona 对象字段（voice/tics/pace/avoid/perspective_bias）；ARCHITECT_SYSTEM_PROMPT 增加生成 narrator_persona 的指引；BLUEPRINT_SCHEMA_HINT 同步；_request_blueprint_text / call_tool_structured 调用注入 TEMP_ARCHITECT
│   ├── rewriter.py                        # [MODIFY] 同步注入 TEMP_REWRITER 到 messages.create 调用，避免 rewriter 默认温度偏离整体策略
│   ├── outline_adjuster.py                # [MODIFY] LLM 调用注入 TEMP_STRUCTURED（结构化抽取类低温）
│   ├── summarizer.py                      # [MODIFY] 同上，TEMP_STRUCTURED
│   ├── continuity.py                      # [MODIFY] 同上，TEMP_STRUCTURED
│   └── story_analyzer.py                  # [MODIFY] 同上，TEMP_STRUCTURED
└── memory/
    └── store.py                           # [MODIFY] NovelMemory dataclass 新增 narrator_persona: dict | None = None 字段；to_dict / from_dict 同步；to_macro_context 中可选地展示 persona 摘要（受开关控制）
```

## 关键代码结构

仅给出新增的 narrator_persona schema 形态（其余均为提示词文本重写，不需要代码契约）：

```text
narrator_persona := {
  "voice": str,             # 一段 60-120 字的叙述口吻自画像，第一人称
  "tics": [str, ...],       # 习惯性句式或词汇癖好（3-6 条），例如"喜欢用单字短句作段落"
  "pace": str,              # 节奏偏好，例如"慢热、重感官、不爱推动"
  "avoid": [str, ...],      # 主动回避的写法（3-6 条），例如"不写心理总结句"
  "perspective_bias": str   # 视角倾向，例如"贴近视点角色，但保留克制的旁观距离"
}
```

注：以上字段全部可选，writer 注入时只渲染非空字段；critic 不强制要求 architect 必须生成此字段，缺失时整条段落不进入 prompt。