# 可视化图表生成 Agent

> 基于 LangGraph 状态机架构的自然语言图表生成系统

## 项目概述

本项目实现了一个**多步骤自主规划**的图表生成 Agent，能够：
- 理解模糊的自然语言数据需求
- 自主选择最合适的图表类型
- 生成高质量 Matplotlib 代码并渲染
- 支持多轮对话式修正（带状态持久化）

## 技术栈

| 层次 | 技术 |
|------|------|
| Agent 框架 | **LangGraph** (StateGraph + 条件边) |
| 状态管理 | LangGraph Checkpoint (MemorySaver) |
| LLM | GPT-4o / Claude Sonnet |
| 可视化 | Matplotlib + Seaborn |
| 会话记忆 | 线程级 Checkpoint 持久化 |

## 架构设计 — LangGraph 状态机

```
用户: "生成近7天销售额折线图"
         ↓
┌─────────── 状态流转 ──────────────┐
│                                   │
│  [understand]                     │  ← 理解需求，选择图表类型
│       ↓                           │
│  [generate_code]                  │  ← LLM 生成 Matplotlib 代码
│       ↓                           │
│  [render] ── 成功？ ──→ [END]    │
│       │ 否                        │
│       ↓                           │
│  [revise] ── 最多3次重试 ──→ [END]
│       ↓                           │
│   重新 render                      │
└───────────────────────────────────┘
```

**LangGraph 核心特性展示：**
- `StateGraph` — 定义节点与边的状态机
- `add_conditional_edges` — 条件分支（成功/失败/重试）
- `MemorySaver` — Checkpoint 机制，支持多轮对话状态恢复
- 节点间通过共享 `ChartState` 传递数据

## 运行方式

```bash
# 安装依赖
pip install -r requirements.txt

# 配置 API Key
cp .env.example .env
# 编辑 .env 填入 OPENAI_API_KEY

# 运行
python agent.py
```


> **可视化图表生成 Agent（LangGraph）** 
> - 基于 LangGraph StateGraph 构建多步骤自主规划 Agent，通过条件边控制流程分支与错误重试
> - 使用 Checkpoint 机制实现多轮对话状态持久化，支持用户逐步修正图表需求
> - LLM 自主理解模糊需求、选择图表类型、生成可执行 Matplotlib 代码并渲染输出
> - 相比传统方案，将"描述需求 → 生成图表"的周期从手动编码 15min 缩短至 10s

## 关键代码片段

```python
# 定义 Agent 状态
class ChartState(TypedDict):
    user_request: str       # 原始需求
    chart_type: str        # 图表类型
    python_code: str        # 生成的代码
    generated_image: str    # Base64 图像
    error_message: str      # 错误信息
    iteration: int         # 重试计数

# 构建状态机图
builder = StateGraph(ChartState)
builder.add_node("understand", node_understand)
builder.add_node("generate_code", node_generate_code)
builder.add_node("render", node_render_chart)
builder.add_node("revise", node_revise)

# 条件边：失败时重试，成功时结束
builder.add_conditional_edges(
    "render",
    should_stop,
    {"done": END, "continue": "revise"}
)

graph = builder.compile(checkpointer=MemorySaver())
result = graph.invoke(initial_state)
```

## 对比 LangChain

| 特性 | LangChain Agent | LangGraph（本项目） |
|------|-----------------|-------------------|
| 流程控制 | 隐式，依赖 Agent 内部逻辑 | **显式状态机，可视化流程** |
| 多步骤确定性 | 弱 | **强，节点间状态精确流转** |
| 错误重试 | 困难 | **条件边+计数器，精确可控** |
| 会话记忆 | 需要额外配置 | **Checkpoint 内置支持** |
| 面试可展示性 | 一般 | **⭐ 强 — 能画出完整状态图** |
