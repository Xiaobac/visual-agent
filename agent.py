import os
import json
import base64
import tempfile
import re
from typing import TypedDict
from dotenv import load_dotenv

from langgraph.graph import StateGraph, END
from langgraph.checkpoint.memory import MemorySaver
from langchain_core.messages import HumanMessage
from langchain_openai import ChatOpenAI

load_dotenv()

TEMP_DIR = tempfile.gettempdir()


def read_excel_data(file_path: str, sheet_name: str = None) -> dict:
    import pandas as pd
    
    try:
        if sheet_name:
            df = pd.read_excel(file_path, sheet_name=sheet_name)
        else:
            df = pd.read_excel(file_path)
        
        total_rows = len(df)
        warning = None
        aggregation_hint = None
        
        if total_rows > 5000:
            warning = f"数据量较大（{total_rows}行），建议聚合"
            aggregation_hint = "建议：按时间段聚合"
        elif total_rows > 500:
            warning = f"数据量较多（{total_rows}行），可能需要聚合"
            aggregation_hint = "可选：按时间段聚合"
        
        if total_rows > 100:
            sample_df = df.sample(n=min(100, total_rows), random_state=42)
            sample = sample_df.values.tolist()
        else:
            sample = df.head(10).values.tolist()
        
        numeric_cols = df.select_dtypes(include=['number']).columns.tolist()
        
        date_cols = []
        for col in df.columns:
            if 'date' in col.lower() or '日期' in col or 'time' in col.lower() or '时间' in col:
                date_cols.append(col)
        
        return {
            "success": True,
            "columns": list(df.columns),
            "sample": sample,
            "shape": df.shape,
            "dtypes": {col: str(dtype) for col, dtype in df.dtypes.items()},
            "file_path": file_path,
            "total_rows": total_rows,
            "numeric_cols": numeric_cols,
            "date_cols": date_cols,
            "warning": warning,
            "aggregation_hint": aggregation_hint
        }
    except Exception as e:
        return {"success": False, "error": str(e)}


class ChartState(TypedDict):
    request: str
    clarified: str
    chart_type: str
    code: str
    image: str
    error: str
    retry_count: int
    excel_path: str
    excel_data: dict


def get_llm(model: str = None):
    if model:
        if model.startswith("qwen"):
            return ChatOpenAI(
                model=model,
                temperature=0,
                openai_api_base="https://dashscope.aliyuncs.com/compatible-mode/v1",
                openai_api_key=os.getenv("DASHSCOPE_API_KEY", "")
            )
        elif model.startswith("claude"):
            from langchain_anthropic import ChatAnthropic
            return ChatAnthropic(model=model, temperature=0)
        else:
            return ChatOpenAI(model=model, temperature=0)
    
    if os.getenv("DASHSCOPE_API_KEY"):
        return ChatOpenAI(
            model="qwen-plus",
            temperature=0,
            openai_api_base="https://dashscope.aliyuncs.com/compatible-mode/v1",
            openai_api_key=os.getenv("DASHSCOPE_API_KEY")
        )
    elif os.getenv("ANTHROPIC_API_KEY"):
        from langchain_anthropic import ChatAnthropic
        return ChatAnthropic(model="claude-sonnet-4-20250514", temperature=0)
    elif os.getenv("OPENAI_API_KEY"):
        return ChatOpenAI(model="gpt-4o", temperature=0)
    else:
        raise ValueError("未找到 API Key")


def parse_json(text: str) -> dict:
    match = re.search(r'```json\s*(.*?)\s*```', text, re.DOTALL)
    if match:
        text = match.group(1)
    
    if '{' in text and '}' in text:
        text = text[text.find('{'):text.rfind('}')+1]
    
    try:
        return json.loads(text)
    except:
        return {}


UNDERSTAND_PROMPT = """你是数据可视化专家。分析用户需求，选择最合适的图表类型。

可用图表：折线图、柱状图、饼图、散点图、热力图、箱线图、堆叠柱状图、面积图、雷达图、漏斗图

用户需求：{request}

{excel_context}

返回 JSON（只返回JSON）：
{{
    "chart_type": "图表类型",
    "clarified": "更清晰的需求描述",
    "data_desc": "数据结构描述"
}}
"""

CODE_PROMPT = """生成 Matplotlib 图表代码。

图表类型：{chart_type}
需求：{clarified}

{data_info}

**大数据量处理规则**：
- 如果数据 > 5000 行，必须聚合（groupby + sum/mean）
- 优先按时间列聚合：df.groupby(pd.Grouper(key='时间列', freq='D/W/M')).sum()
- 或按类别聚合：df.groupby('类别列').agg({{'数值列': 'sum'}})
- 折线图采样：df.sample(n=500) 或 df.iloc[::N] 每N行取一行

**必须严格遵守的模板**：
```python
import matplotlib.pyplot as plt
import numpy as np
import pandas as pd

# 中文字体设置（必须）
plt.rcParams['font.sans-serif'] = ['SimHei', 'Microsoft YaHei']
plt.rcParams['axes.unicode_minus'] = False

# 读取数据
df = pd.read_excel('{excel_path}')

# 大数据量处理（如果有 > 5000 行）
# df = df.groupby('时间列').sum()  # 按时间聚合
# df = df.sample(n=1000)  # 或采样

# 绑图
plt.figure(figsize=(12, 6))
# 在这里添加绑图代码

plt.title('图表标题')
plt.xlabel('X轴')
plt.ylabel('Y轴')
plt.legend()
plt.grid(True, alpha=0.3)
plt.tight_layout()
plt.savefig('{save_path}', dpi=150)
```

要求：
1. 数据量大时必须聚合，不要直接绑定原始数据
2. 使用 pd.read_excel() 读取
3. 中文标签必须设置字体
4. 只返回代码，不要解释。
"""


def node_understand(state: ChartState) -> ChartState:
    print(f"\n[understand] 原始需求: {state['request']}")
    
    excel_context = ""
    if state.get("excel_data"):
        data = state["excel_data"]
        if data.get("success"):
            excel_context = f"""
Excel 数据信息：
- 文件路径：{data.get('file_path')}
- 列名：{data.get('columns')}
- 数据形状：{data.get('shape')}（{data.get('total_rows')}行）
- 数值列：{data.get('numeric_cols')}
- 时间列：{data.get('date_cols')}
- 数据类型：{data.get('dtypes')}
- 前5行数据：{data.get('sample')}
"""
            if data.get("warning"):
                excel_context += f"\n{data.get('warning')}\n{data.get('aggregation_hint')}"
        else:
            excel_context = f"Excel 读取失败：{data.get('error')}"
    
    llm = get_llm()
    resp = llm.invoke([HumanMessage(content=UNDERSTAND_PROMPT.format(
        request=state["request"],
        excel_context=excel_context
    ))])
    
    parsed = parse_json(resp.content)
    state["clarified"] = parsed.get("clarified", state["request"])
    state["chart_type"] = parsed.get("chart_type", "柱状图")
    
    print(f"[understand] 图表类型: {state['chart_type']}")
    print(f"[understand] 澄清需求: {state['clarified']}")
    
    if state.get("excel_data", {}).get("warning"):
        print(f"[understand] {state['excel_data']['warning']}")
    
    return state


def node_generate(state: ChartState) -> ChartState:
    print(f"\n[generate] 生成 {state['chart_type']} 代码...")
    
    save_path = os.path.join(TEMP_DIR, "chart_output.png")
    
    data_info = ""
    data_sample = ""
    excel_path = state.get("excel_path", "")
    
    if state.get("excel_data"):
        data = state["excel_data"]
        if data.get("success"):
            data_info = f"""
Excel 数据：
- 文件：{data.get('file_path')}
- 列名：{data.get('columns')}
- 数据类型：{data.get('dtypes')}
- 数据量：{data.get('total_rows')} 行
- 数值列：{data.get('numeric_cols')}
- 时间列：{data.get('date_cols')}
"""
            if data.get("warning"):
                data_info += f"\n{data.get('warning')}\n{data.get('aggregation_hint')}"
            
            data_sample = f"前10行：{data.get('sample')[:3]}..."
    else:
        data_info = "请使用模拟数据（模拟2024年12个月的销售数据）"
        data_sample = "模拟数据"
    
    llm = get_llm()
    resp = llm.invoke([HumanMessage(content=CODE_PROMPT.format(
        chart_type=state["chart_type"],
        clarified=state["clarified"],
        data_info=data_info,
        data_sample=data_sample,
        excel_path=excel_path,
        save_path=save_path
    ))])
    
    code = resp.content
    if "```python" in code:
        code = code.split("```python")[1].split("```")[0].strip()
    elif "```" in code:
        code = code.split("```")[1].split("```")[0].strip()
    
    state["code"] = code
    print(f"[generate] 代码长度: {len(code)} 字符")
    
    return state


def node_render(state: ChartState) -> ChartState:
    print(f"\n[render] 执行代码...")
    
    import matplotlib
    matplotlib.use('Agg')
    
    code = state["code"]
    save_path = os.path.join(TEMP_DIR, "chart_output.png")
    
    safe_builtins = {
        "print": print,
        "range": range,
        "len": len,
        "list": list,
        "dict": dict,
        "str": str,
        "int": int,
        "float": float,
        "True": True,
        "False": False,
        "None": None,
        "min": min,
        "max": max,
        "sum": sum,
        "enumerate": enumerate,
        "zip": zip,
        "__import__": __import__,
    }
    
    safe_globals = {"__builtins__": safe_builtins}
    
    try:
        exec(compile(code, "<chart>", "exec"), safe_globals, {})
        
        if os.path.exists(save_path):
            with open(save_path, "rb") as f:
                state["image"] = base64.b64encode(f.read()).decode("utf-8")
            state["error"] = ""
            print(f"[render] 成功！图片大小: {len(state['image'])} 字节")
        else:
            state["error"] = "图片文件未生成"
            print(f"[render] 文件不存在")
            
    except Exception as e:
        state["error"] = str(e)
        state["retry_count"] = state.get("retry_count", 0) + 1
        print(f"[render] 错误: {e}")
    
    return state


def node_revise(state: ChartState) -> ChartState:
    print(f"\n[revise] 第 {state['retry_count']} 次修正...")
    
    llm = get_llm()
    resp = llm.invoke([HumanMessage(content=f"""代码执行失败，请修正。

错误：{state['error']}

当前代码：
```python
{state['code']}
```

请返回修正后的完整代码（用 ```python 包裹）。只返回代码，不要解释。
""")])
    
    code = resp.content
    if "```python" in code:
        code = code.split("```python")[1].split("```")[0].strip()
    elif "```" in code:
        code = code.split("```")[1].split("```")[0].strip()
    
    state["code"] = code
    return state


def should_retry(state: ChartState) -> str:
    if state.get("image"):
        return "done"
    if state.get("retry_count", 0) >= 3:
        return "done"
    return "revise"


def build_graph():
    builder = StateGraph(ChartState)
    
    builder.add_node("understand", node_understand)
    builder.add_node("generate", node_generate)
    builder.add_node("render", node_render)
    builder.add_node("revise", node_revise)
    
    builder.set_entry_point("understand")
    builder.add_edge("understand", "generate")
    builder.add_edge("generate", "render")
    
    builder.add_conditional_edges(
        "render",
        should_retry,
        {"done": END, "revise": "revise"}
    )
    
    builder.add_edge("revise", "render")
    
    return builder.compile(checkpointer=MemorySaver())


def create_chart(request: str, excel_path: str = None, thread_id: str = "default") -> dict:
    graph = build_graph()
    config = {"configurable": {"thread_id": thread_id}}
    
    excel_data = None
    if excel_path:
        print(f"\n[读取 Excel] {excel_path}")
        excel_data = read_excel_data(excel_path)
        if excel_data.get("success"):
            print(f"  成功读取 {excel_data['total_rows']} 行数据")
            print(f"  列名: {excel_data['columns']}")
        else:
            print(f"  读取失败: {excel_data.get('error')}")
    
    initial_state: ChartState = {
        "request": request,
        "clarified": "",
        "chart_type": "",
        "code": "",
        "image": "",
        "error": "",
        "retry_count": 0,
        "excel_path": excel_path or "",
        "excel_data": excel_data or {}
    }
    
    result = graph.invoke(initial_state, config=config)
    
    if result.get("image"):
        save_path = os.path.join(TEMP_DIR, f"chart_{thread_id}.png")
        img_data = base64.b64decode(result["image"])
        with open(save_path, "wb") as f:
            f.write(img_data)
        print(f"\n图片已保存: {save_path}")
    
    return {
        "success": bool(result.get("image")),
        "image_path": os.path.join(TEMP_DIR, f"chart_{thread_id}.png") if result.get("image") else None,
        "chart_type": result.get("chart_type"),
        "code": result.get("code"),
        "error": result.get("error")
    }


if __name__ == "__main__":
    print("=" * 50)
    print("可视化图表 Agent (LangGraph)")
    print("=" * 50)
    print("\n模式选择：")
    print("  1. 单账号分析")
    print("  2. 批量采集（预设账号）")
    print("  3. 自定义搜索")
    print("  4. 对话模式")
    
    mode = input("\n请选择 (1/2/3/4): ").strip()
    
    if mode == "1":
        account = input("输入账号名（如 LangChainAI）: ").strip()
        print(f"\n正在分析 @{account} 的推文...\n")
        result = create_chart(account)
        print("-" * 50)
        print(result)
        
    elif mode == "2":
        print(f"\n将采集以下账号: {', '.join(['A', 'B', 'C'])}")
        confirm = input("确认开始？(y/n): ").strip().lower()
        if confirm == 'y':
            result = create_chart("批量采集")
            print("\n" + "=" * 50)
            print(result)
        else:
            print("已取消")
            
    elif mode == "3":
        query = input("输入搜索关键词: ").strip()
        agent = build_graph()
        result = agent.invoke({"input": f"搜索：{query}，总结关键信息"})
        print("\n" + "-" * 50)
        print(result.get("output", "无结果"))
        
    elif mode == "4":
        print("\n进入对话模式（输入 'quit' 退出）")
        agent = build_graph()
        
        while True:
            user_input = input("\n你: ").strip()
            if user_input.lower() in ['quit', 'exit', 'q']:
                print("再见！")
                break
            
            if not user_input:
                continue
            
            result = agent.invoke({"input": user_input})
            print(f"\nAgent: {result.get('output', '无响应')}")
    
    else:
        print("无效选择")
