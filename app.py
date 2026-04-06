import streamlit as st
import os
from agent import create_chart, evaluate_chart
from chart_improve import parse_feedback, apply_adjustments

st.set_page_config(page_title="智能图表生成器", layout="wide")

st.title("智能图表生成器")
st.caption("基于 LangGraph + 通义千问 | 自然语言生成图表")

if "code" not in st.session_state:
    st.session_state.code = ""
if "image_path" not in st.session_state:
    st.session_state.image_path = None
if "chart_type" not in st.session_state:
    st.session_state.chart_type = "柱状图"

with st.sidebar:
    st.header("输入")
    request = st.text_area("图表需求", "生成2024年各季度销售额柱状图", height=80)
    excel_file = st.file_uploader("上传 Excel（可选）", type=["xlsx", "xls", "csv"])
    enable_eval = st.checkbox("启用 AI 评价", value=True)
    
    if st.button("生成图表", type="primary"):
        with st.spinner("生成中..."):
            excel_path = None
            if excel_file:
                excel_path = f"/tmp/{excel_file.name}"
                with open(excel_path, "wb") as f:
                    f.write(excel_file.getvalue())
            
            result = create_chart(request, excel_path)
            
            if result["success"]:
                st.session_state.image_path = result["image_path"]
                st.session_state.code = result["code"]
                st.session_state.chart_type = result.get("chart_type", "柱状图")
                st.success("生成成功！")
            else:
                st.error(f"失败: {result['error']}")
    
    st.divider()
    st.header("改进")
    feedback = st.text_input("自然语言反馈", placeholder="例如：柱子太细")
    
    if st.button("应用反馈"):
        if feedback and st.session_state.code:
            parsed = parse_feedback(feedback, st.session_state.chart_type)
            new_code = apply_adjustments(st.session_state.code, parsed["adjustments"])
            st.session_state.code = new_code
            st.info(f"已调整: {parsed['adjustments']}")
        else:
            st.warning("请先生成图表或输入反馈")

# 主区域
col1, col2 = st.columns([2, 1])

with col1:
    if st.session_state.image_path and os.path.exists(st.session_state.image_path):
        st.image(st.session_state.image_path, use_column_width=True)
    else:
        st.info("生成的图表将显示在这里")

with col2:
    if st.session_state.code:
        with st.expander("生成代码", expanded=False):
            st.code(st.session_state.code, language="python")
        
        if enable_eval and st.session_state.image_path:
            with st.spinner("评价中..."):
                try:
                    eval_result = evaluate_chart(st.session_state.image_path)
                    st.metric("AI 评分", f"{eval_result.get('score', '?')}/10")
                    st.write(eval_result.get("overall", ""))
                    if eval_result.get("improvements"):
                        st.write("改进建议:")
                        for imp in eval_result["improvements"][:3]:
                            st.write(f"- {imp}")
                except:
                    pass
