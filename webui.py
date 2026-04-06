import os
import tempfile
import gradio as gr
from agent import create_chart, evaluate_chart
from chart_improve import parse_feedback, apply_adjustments, auto_improve_code

TEMP_DIR = tempfile.gettempdir()


def generate_chart(request: str, excel_file, enable_eval: bool = True):
    if not request.strip():
        return None, "请输入图表需求", "", {}
    
    excel_path = None
    if excel_file is not None:
        excel_path = excel_file.name
    
    result = create_chart(
        request=request,
        excel_path=excel_path,
        thread_id="webui"
    )
    
    if result['success']:
        evaluation = {}
        if enable_eval:
            try:
                evaluation = evaluate_chart(result['image_path'])
            except:
                pass
        
        eval_text = f"### AI 评分: {evaluation.get('score', '?')}/10\n\n"
        eval_text += f"**总体评价**: {evaluation.get('overall', 'N/A')}\n\n"
        
        if evaluation.get('improvements'):
            eval_text += "**改进建议**:\n"
            for imp in evaluation['improvements'][:3]:
                eval_text += f"- {imp}\n"
        
        return result['image_path'], eval_text, result.get('code', ''), evaluation
    else:
        return None, f"生成失败: {result.get('error', '未知错误')}", "", {}


def improve_chart_with_feedback(feedback: str, current_code: str, current_eval: dict, chart_type: str):
    if not feedback.strip():
        return None, "请输入反馈意见"
    
    if not current_code:
        return None, "还没有生成图表"
    
    parsed = parse_feedback(feedback, chart_type)
    new_code = apply_adjustments(current_code, parsed['adjustments'])
    
    response = f"### 已解析反馈\n\n"
    response += f"**用户意图**: {parsed['reason']}\n\n"
    response += f"**调整参数**: {parsed['adjustments']}\n\n"
    response += "完整改进需重新生成图表"
    
    return new_code, new_code, response


def auto_improve(current_code: str, current_eval: dict, chart_type: str):
    if not current_eval or not current_eval.get('improvements'):
        return current_code or "", "没有可用的改进建议"
    
    improvements = current_eval['improvements']
    new_code = auto_improve_code(current_code, improvements, chart_type)
    
    response = f"### 已应用 {len(improvements)} 条改进建议\n\n"
    for i, imp in enumerate(improvements, 1):
        response += f"{i}. {imp}\n"
    
    return new_code, new_code, response


def create_ui():
    with gr.Blocks(
        title="智能图表生成器",
        theme=gr.themes.Soft(),
        css=".output-image {max-height: 500px; object-fit: contain;}"
    ) as app:
        gr.Markdown("# 智能图表生成器\n基于 LangGraph + 通义千问 | 自然语言生成、AI 评价、多轮改进")
        
        state_code = gr.State("")
        state_eval = gr.State({})
        state_chart_type = gr.State("柱状图")
        
        with gr.Row():
            with gr.Column(scale=1):
                gr.Markdown("### 输入")
                
                request_input = gr.Textbox(
                    label="图表需求",
                    placeholder="例如：生成2024年各季度销售额柱状图",
                    lines=3
                )
                
                excel_input = gr.File(
                    label="Excel 文件（可选）",
                    file_types=[".xlsx", ".xls", ".csv"]
                )
                
                eval_checkbox = gr.Checkbox(label="启用 AI 评价", value=True)
                
                gen_btn = gr.Button("生成图表", variant="primary", size="lg")
                
                gr.Markdown("---")
                gr.Markdown("### 改进")
                
                feedback_input = gr.Textbox(
                    label="自然语言反馈",
                    placeholder="例如：柱子太细、颜色太淡",
                    lines=2
                )
                
                with gr.Row():
                    improve_btn = gr.Button("应用反馈", variant="secondary")
                    auto_btn = gr.Button("自动改进", variant="secondary")
            
            with gr.Column(scale=1):
                gr.Markdown("### 输出")
                
                image_output = gr.Image(
                    label="生成的图表",
                    type="filepath",
                    elem_classes=["output-image"]
                )
                
                eval_output = gr.Markdown(label="AI 评价", value="尚未生成图表")
                
                code_output = gr.Code(
                    label="生成代码",
                    language="python",
                    lines=10
                )
        
        gr.Markdown("### 示例")
        gr.Examples(
            examples=[
                ["生成各季度收入对比柱状图", None],
                ["生成销售额折线图，带数据点标记", None],
                ["生成年龄分布饼图", None],
            ],
            inputs=[request_input, excel_input]
        )
        
        def on_generate(request, excel_file, enable_eval):
            image, eval_text, code, evaluation = generate_chart(request, excel_file, enable_eval)
            chart_type = "柱状图" if "柱" in request or "bar" in request.lower() else "折线图"
            return image, eval_text, code, code, evaluation, chart_type
        
        gen_btn.click(
            fn=on_generate,
            inputs=[request_input, excel_input, eval_checkbox],
            outputs=[image_output, eval_output, code_output, state_code, state_eval, state_chart_type]
        )
        
        def on_improve(feedback, code, evaluation, chart_type):
            new_code, response = improve_chart_with_feedback(feedback, code, evaluation, chart_type)
            return new_code, new_code, response
        
        improve_btn.click(
            fn=on_improve,
            inputs=[feedback_input, state_code, state_eval, state_chart_type],
            outputs=[code_output, state_code, eval_output]
        )
        
        def on_auto_improve(code, evaluation, chart_type):
            new_code, response = auto_improve(code, evaluation, chart_type)
            return new_code, new_code, response
        
        auto_btn.click(
            fn=on_auto_improve,
            inputs=[state_code, state_eval, state_chart_type],
            outputs=[code_output, state_code, eval_output]
        )
    
    return app


if __name__ == "__main__":
    app = create_ui()
    app.launch(server_name="127.0.0.1", server_port=7860, share=False, show_error=True)
