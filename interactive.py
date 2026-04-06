import os
import sys
from dotenv import load_dotenv

load_dotenv()

from agent import create_chart, TEMP_DIR
from chart_improve import parse_feedback, apply_adjustments, auto_improve_code


def interactive_session():
    print("=" * 60)
    print("智能图表生成器")
    print("=" * 60)
    print("\n命令:")
    print("  改进 [反馈] - 根据反馈调整")
    print("  评价       - 重新评价")
    print("  代码       - 查看代码")
    print("  重新       - 生成新图表")
    print("  退出       - 结束")
    print("=" * 60)
    
    thread_id = "interactive"
    current_result = None
    current_code = None
    current_chart_type = None
    excel_path = None
    
    print("\n数据来源:")
    print("  1. 模拟数据")
    print("  2. 本地 Excel")
    mode = input("\n请选择 (1/2): ").strip()
    
    if mode == "2":
        excel_path = input("输入 Excel 路径: ").strip().strip('"\'')
        if not os.path.exists(excel_path):
            print(f"文件不存在: {excel_path}")
            return
    
    while True:
        print("\n" + "-" * 60)
        user_input = input("你: ").strip()
        
        if not user_input:
            continue
        
        if user_input.lower() in ['退出', 'exit', 'quit', 'q']:
            print("\n再见！")
            break
        
        if user_input in ['代码', 'code']:
            if current_code:
                print("\n" + "=" * 60)
                print("当前代码:")
                print("=" * 60)
                print(current_code)
            else:
                print("还没有生成图表")
            continue
        
        if user_input in ['重新', 'new']:
            user_input = input("\n输入新需求: ").strip()
            if not user_input:
                continue
        
        if user_input.startswith('改进') or user_input.startswith('调整'):
            feedback = user_input.replace('改进', '').replace('调整', '').strip()
            
            if not feedback:
                feedback = input("输入反馈意见: ").strip()
            
            if not current_code:
                print("还没有生成图表，请先生成")
                continue
            
            print(f"\n正在根据反馈调整图表...")
            parsed = parse_feedback(feedback, current_chart_type or "柱状图")
            print(f"解析: {parsed['adjustments']}")
            print(f"意图: {parsed['reason']}")
            
            new_code = apply_adjustments(current_code, parsed['adjustments'])
            current_code = new_code
            
            print("\n完整改进需要重新运行 create_chart()")
            print(f"调整后的代码预览:\n{new_code[:400]}...")
            continue
        
        if user_input in ['评价', 'eval']:
            if current_result and current_result.get('image_path'):
                from agent import evaluate_chart
                print("\n正在重新评价...")
                eval_result = evaluate_chart(current_result['image_path'])
                print(f"评分: {eval_result.get('score', '?')}/10")
                print(f"总体: {eval_result.get('overall', 'N/A')}")
            else:
                print("还没有生成图表")
            continue
        
        print("\n正在生成图表...\n")
        
        result = create_chart(
            request=user_input,
            excel_path=excel_path,
            thread_id=thread_id
        )
        
        current_result = result
        current_code = result.get('code')
        current_chart_type = result.get('chart_type')
        
        print("\n" + "=" * 60)
        if result['success']:
            print(f"生成成功！")
            print(f"图表类型: {result.get('chart_type', 'N/A')}")
            print(f"图片路径: {result.get('image_path', 'N/A')}")
        else:
            print(f"失败: {result['error']}")
        print("=" * 60)


if __name__ == "__main__":
    try:
        interactive_session()
    except KeyboardInterrupt:
        print("\n\n会话已中断")
    except Exception as e:
        print(f"\n错误: {e}")
