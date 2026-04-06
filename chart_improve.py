import os
import json
import re
from dotenv import load_dotenv
from langchain_core.messages import HumanMessage
from langchain_openai import ChatOpenAI

load_dotenv()

FEEDBACK_PARSE_PROMPT = """解析用户对图表的反馈。

反馈："{feedback}"
图表类型：{chart_type}

返回 JSON：
{{
    "adjustments": {{
        "bar_width": "柱子宽度 (0.1-1.0)",
        "line_width": "线条宽度 (1-10)",
        "marker_size": "数据点大小 (1-20)",
        "color_scheme": "配色 (blue/orange/green/red/rainbow/dark)",
        "show_legend": "是否显示图例 (true/false)",
        "show_grid": "是否显示网格 (true/false)",
        "figsize_scale": "图表尺寸缩放 (0.5-2.0)"
    }},
    "reason": "用户意图"
}}

示例：
- "柱子太细" → {{"bar_width": "0.8"}}
- "线条太粗" → {{"line_width": "2"}}
"""

AUTO_IMPROVE_PROMPT = """根据评价建议优化图表代码。

原代码：
```python
{original_code}
```

评价建议：
{improvements}

图表类型：{chart_type}

要求：保持图表类型不变，应用建议，代码简洁可运行。

只返回改进后的完整代码。
"""


def get_llm():
    return ChatOpenAI(
        model="qwen-plus",
        temperature=0,
        openai_api_base="https://dashscope.aliyuncs.com/compatible-mode/v1",
        openai_api_key=os.getenv("DASHSCOPE_API_KEY")
    )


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


def parse_feedback(feedback: str, chart_type: str) -> dict:
    llm = get_llm()
    
    resp = llm.invoke([HumanMessage(content=FEEDBACK_PARSE_PROMPT.format(
        feedback=feedback,
        chart_type=chart_type
    ))])
    
    parsed = parse_json(resp.content)
    
    adjustments = parsed.get("adjustments", {})
    result = {}
    
    for key, value in adjustments.items():
        if value and value not in ["null", ""]:
            try:
                if key in ["bar_width", "figsize_scale"]:
                    result[key] = float(value)
                elif key in ["line_width", "marker_size"]:
                    result[key] = int(float(value))
                elif key in ["show_legend", "show_grid"]:
                    result[key] = value.lower() == "true"
                else:
                    result[key] = value
            except:
                pass
    
    return {"adjustments": result, "reason": parsed.get("reason", "")}


def apply_adjustments(code: str, adjustments: dict) -> str:
    if "bar_width" in adjustments:
        width = adjustments["bar_width"]
        if "width=" in code:
            code = re.sub(r'width=\d+\.?\d*', f'width={width}', code)
        else:
            code = re.sub(r'plt\.bar\(', f'plt.bar(width={width}, ', code, count=1)
    
    if "line_width" in adjustments:
        lw = adjustments["line_width"]
        code = re.sub(r'linewidth=\d+\.?\d*', f'linewidth={lw}', code)
    
    if "marker_size" in adjustments:
        ms = adjustments["marker_size"]
        code = re.sub(r'markersize=\d+\.?\d*', f'markersize={ms}', code)
    
    if "color_scheme" in adjustments:
        scheme = adjustments["color_scheme"]
        color_maps = {
            "blue": "#1f77b4",
            "orange": "#ff7f0e",
            "green": "#2ca02c",
            "red": "#d62728",
            "rainbow": "plt.cm.rainbow",
            "dark": "#2c3e50"
        }
        if scheme in color_maps:
            color = color_maps[scheme]
            code = re.sub(r"color=['\"]#?\w+['\"]", f"color='{color}'", code, count=1)
    
    if "show_legend" in adjustments:
        if adjustments["show_legend"]:
            if "plt.legend()" not in code:
                code = code.replace("plt.grid(", "plt.legend()\nplt.grid(")
        else:
            code = code.replace("plt.legend()", "# plt.legend()")
    
    if "show_grid" in adjustments:
        if not adjustments["show_grid"]:
            code = code.replace("plt.grid(True", "plt.grid(False")
    
    if "figsize_scale" in adjustments:
        scale = adjustments["figsize_scale"]
        match = re.search(r'figsize=\((\d+\.?\d*),\s*(\d+\.?\d*)\)', code)
        if match:
            old_x = float(match.group(1))
            old_y = float(match.group(2))
            new_x, new_y = old_x * scale, old_y * scale
            code = code.replace(
                f"figsize=({match.group(1)}, {match.group(2)})",
                f"figsize=({new_x:.1f}, {new_y:.1f})"
            )
    
    return code


def auto_improve_code(original_code: str, improvements: list, chart_type: str) -> str:
    llm = get_llm()
    
    improvement_text = "\n".join([f"- {imp}" for imp in improvements])
    
    resp = llm.invoke([HumanMessage(content=AUTO_IMPROVE_PROMPT.format(
        original_code=original_code,
        improvements=improvement_text,
        chart_type=chart_type
    ))])
    
    code = resp.content
    if "```python" in code:
        code = code.split("```python")[1].split("```")[0].strip()
    elif "```" in code:
        code = code.split("```")[1].split("```")[0].strip()
    
    return code


if __name__ == "__main__":
    print("图表改进模块测试")
    
    test_cases = [
        ("柱子太细了", "柱状图"),
        ("线条太粗", "折线图"),
        ("颜色太淡", "柱状图"),
        ("图表太小", "柱状图"),
    ]
    
    for feedback, chart_type in test_cases:
        print(f"\n反馈: '{feedback}' ({chart_type})")
        result = parse_feedback(feedback, chart_type)
        print(f"解析: {result['adjustments']}")
