# LangGraph 基金申请书撰写系统 — 实现计划

## Context

本项目从零搭建一个基于 LangGraph 的基金申请书交互式撰写系统。核心诉求：利用 LangGraph 的**子图、中断(Human-in-the-Loop)、检查点**能力，构建一个分步生成、可反复打磨、状态可回溯的智能写作流水线。用户输入自然语言研究主题，系统自动检索文献，逐章节生成申请书内容，每章节都经过用户审核和修改循环，最终整合成完整稿件。

## 技术栈

| 项目 | 选择 |
|------|------|
| 语言 | Python |
| 框架 | LangGraph |
| LLM | qwen3.6-plus (DashScope OpenAI 兼容 API) |
| 检索 | Semantic Scholar API |
| UI | Streamlit |
| 持久化 | MemorySaver (内存检查点，会话结束即释放) |

## 章节结构（8 个独立生成-审核节点）

1. 一、立项依据
2. 二、1、研究目标
3. 二、2、拟解决的关键科学问题
4. 二、3、研究内容
5. 二、4、技术路线
6. 二、5、特色与创新点
7. 二、6、年度研究计划及预期成果
8. 三、研究基础

## 项目目录结构

```
LangGraph_project/
├── requirements.txt
├── src/
│   ├── __init__.py
│   ├── config/
│   │   ├── __init__.py
│   │   └── settings.py          # API密钥、模型名、章节顺序、论文数量等
│   ├── state/
│   │   ├── __init__.py
│   │   └── schemas.py           # TypedDict 状态定义（核心数据契约）
│   ├── prompts/
│   │   ├── __init__.py
│   │   ├── chapter_prompts.py   # 8个章节的 prompt 模板（按章节编号索引）
│   │   └── system_prompts.py    # 系统级角色设定 prompt
│   ├── llm/
│   │   ├── __init__.py
│   │   └── client.py            # DashScope OpenAI 兼容 LLM 调用封装
│   ├── services/
│   │   ├── __init__.py
│   │   ├── intent_parser.py     # LLM 提取研究主题和关键词
│   │   └── paper_retrieval.py   # Semantic Scholar API 调用 + 引用格式化
│   ├── graph/
│   │   ├── __init__.py
│   │   ├── nodes.py             # 所有节点函数（生成/审核/修订/路由等）
│   │   ├── subgraph.py          # 参数化章节子图（一个子图服务8个章节）
│   │   └── main_graph.py        # 主图编排 + 编译
│   ├── utils/
│   │   ├── __init__.py
│   │   ├── citation_checker.py  # 引用完整性校验
│   │   └── formatter.py         # 最终文档格式化拼装
│   └── ui/
│       ├── __init__.py
│       └── app.py               # Streamlit 前端
└── tests/
    └── ...
```

## 状态模式设计

### `ProposalState` (主图状态)

- **用户输入层**: `user_input`, `research_topic`, `keywords`
- **文献层**: `papers` (列表), `formatted_references` (格式化引用串)
- **章节数据层**: `chapters` (dict[章节编号 → ChapterData])，每个 ChapterData 包含 `draft`, `version`, `conversation_history`, `approved`
- **流控层**: `current_chapter`, `completed_chapters`, `all_chapters_complete`, `next_action`
- **中断层**: `interrupt_payload` (当前待审核的草稿信息)
- **终稿层**: `full_proposal`, `global_review_feedback`, `global_review_approved`

### `ChapterSubgraphState` (子图状态 — 共享键模式)

子图使用与主图相同的 key 名（通过共享子集），这样 `main_builder.add_node("chapter_subgraph", compiled_subgraph)` 时状态能直接传播。

## 图架构

### 主图节点流

```
START → parse_intent → retrieve_papers → route_next_chapter ──┐
       (解析意图)        (文献检索)         (找下一个空章节)    │
                                                                ▼
                                                       chapter_subgraph
                                                       (章节子图循环)
                                                                │
                                                        ◄───────┘
                                                        │ (所有完成)
                                                        ▼
                                               finalize_proposal → global_review → END
                                               (整合全文)        (终审中断)
```

### 章节子图（参数化复用）

```
entry → generate_draft → review_node(interrupt) → route_decision
                             ▲                          │
                             │                    ┌─────┴─────┐
                             │               "ok/通过"     修改意见
                             │                    │           │
                             │         mark_complete    revise_draft
                             │                    │           │
                             │                    │      ──→ review_node
                             ▼                    ▼
                       subgraph END         subgraph END
```

## 关键 LangGraph 特性

### 1. 中断 (Human-in-the-Loop)
- `interrupt_before=["review_node", "global_review"]` 在编译时注册
- `review_node` 内调用 `interrupt(payload)` 抛出草稿信息
- Streamlit 捕获中断，展示草稿给用户
- 用户回复后通过 `app.invoke(Command(resume=user_decision), config)` 恢复

### 2. 子图注册
- 子图编译后作为主图的一个节点注册
- 通过共享键模式，子图输出直接更新主图状态
- 子图的中断冒泡到主图

### 3. Command API
- `Command(goto="...")` — 节点返回时路由到指定节点
- `Command(resume=...)` — 从中断恢复，传入用户决定
- `Command(update={...}, goto="...")` — 同时更新状态和路由

### 4. 检查点 (MemorySaver)
- 主图和子图共用一个 `MemorySaver` 实例
- 支持中断恢复和版本回退

## 分步实施顺序

### 阶段 1：基础设施（约 1 小时）
1. 创建全部目录和 `__init__.py`
2. 编写 `requirements.txt`（langgraph, langchain-openai, streamlit, requests 等）
3. `src/config/settings.py` — 全局配置
4. `src/llm/client.py` — LLM 调用封装
5. `src/state/schemas.py` — TypedDict 状态定义

### 阶段 2：服务层（约 1 小时）
1. `src/services/intent_parser.py` — LLM 提取主题和关键词
2. `src/services/paper_retrieval.py` — Semantic Scholar API + 引用格式化
3. `src/prompts/chapter_prompts.py` — 8 个章节 prompt 模板
4. `src/prompts/system_prompts.py` — 系统角色设定

### 阶段 3：子图实现（约 2 小时）
1. `src/graph/nodes.py` — 5 个节点函数：
   - `generate_draft_node` — 根据 current_chapter 生成初稿
   - `review_node` — 调用 `interrupt()` 等待审核
   - `route_review_decision_node` — 解析用户决定并路由
   - `mark_chapter_complete_node` — 标记章节完成
   - `revise_draft_node` — 根据反馈修改草稿
2. `src/graph/subgraph.py` — 组装子图并编译
3. 测试子图各节点

### 阶段 4：主图实现（约 1.5 小时）
1. `src/graph/nodes.py` 新增 4 个节点函数：
   - `parse_intent_node` — 调用 intent_parser
   - `retrieve_papers_node` — 调用 paper_retrieval
   - `route_next_chapter_node` — 路由逻辑（找下一个空章节）
   - `finalize_proposal_node` — 整合全文 + 引用校验
   - `global_review_node` — 终审中断 + 处理修改意见
2. `src/graph/main_graph.py` — 组装主图、注册子图、编译

### 阶段 5：Streamlit UI（约 2 小时）
1. `src/ui/app.py` — 实现 5 个阶段界面：
   - 输入阶段（文本区 + 提交）
   - 文献检索展示（论文列表）
   - 章节审核循环（进度条 + 草稿展示 + 反馈输入框 — 核心界面）
   - 全文预览 + 终审
   - 导出（Markdown/Word）
2. 与 LangGraph 的中断恢复机制对接

### 阶段 6：优化（约 1 小时）
1. Prompt 调优
2. Token 控制（已写章节摘要限制在 200 字）
3. 对话历史超过 5 条时压缩为摘要
4. 错误处理

## 验证方式

1. **单元测试**：测试 intent_parser 输出格式、paper_retrieval 返回结构、citation_checker 校验逻辑
2. **图集成测试**：不启动 Streamlit，直接通过 `app.invoke()` 模拟完整流程，验证 8 个章节都正确生成-中断-审核-通过
3. **UI 端到端**：启动 Streamlit，手动完成一次完整的申请书撰写流程，确认每个章节都能正常生成、审核、修改
