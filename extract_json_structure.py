"""
JSON结构提取工具 - 用于向LLM展示数据结构而非完整数据
"""

def extract_json_structure(obj, max_array_items=2, max_depth=10, current_depth=0):
    """
    提取JSON对象的结构，用示例值替代实际数据
    
    Args:
        obj: 要提取结构的对象
        max_array_items: 数组中保留的示例项数
        max_depth: 最大递归深度
        current_depth: 当前递归深度
        
    Returns:
        结构化的JSON模式
    """
    if current_depth >= max_depth:
        return "..."
    
    if isinstance(obj, dict):
        if not obj:
            return {}
        structure = {}
        for key, value in obj.items():
            structure[key] = extract_json_structure(
                value, max_array_items, max_depth, current_depth + 1
            )
        return structure
        
    elif isinstance(obj, list):
        if not obj:
            return []
        # 只保留前N项作为示例
        samples = obj[:max_array_items]
        structure = [
            extract_json_structure(item, max_array_items, max_depth, current_depth + 1)
            for item in samples
        ]
        if len(obj) > max_array_items:
            structure.append(f"... ({len(obj) - max_array_items} more items)")
        return structure
        
    elif isinstance(obj, (int, float)):
        return f"<{type(obj).__name__}>"
    elif isinstance(obj, str):
        return f"<string: '{obj[:20]}...'>" if len(obj) > 20 else f"<string: '{obj}'>"
    elif isinstance(obj, bool):
        return "<boolean>"
    elif obj is None:
        return None
    else:
        return f"<{type(obj).__name__}>"


def print_json_schema(result, output_file=None):
    """
    打印JSON结构模式
    
    Args:
        result: API返回的完整结果
        output_file: 可选的输出文件路径
    """
    import json
    
    schema = extract_json_structure(result, max_array_items=2, max_depth=8)
    
    schema_str = json.dumps(schema, indent=2, ensure_ascii=False)
    
    # 添加说明
    header = """
================================================================================
                        API响应JSON结构模式
================================================================================

说明：
- <int>/<float>: 数值类型
- <string>: 字符串类型
- <boolean>: 布尔类型
- "... (N more items)": 表示数组中还有N个相同结构的元素

完整结构：
"""
    
    footer = """
================================================================================
数据规模：
- PSH站点: 3-5个
- 典型日: 10天
- 每日小时: 24小时
- 迭代历史: 5-100条

节省Token技巧：
向其他LLM传递时，只发送需要的部分：
  result['typical_day_results'][0]['hourly_dispatch']  # 仅第一天时序
  result['iteration_history']                          # 仅收敛历史
  result['psh_configuration']                          # 仅PSH配置
================================================================================
"""
    
    output = header + schema_str + footer
    
    print(output)
    
    if output_file:
        with open(output_file, 'w', encoding='utf-8') as f:
            f.write(output)
        print(f"\n结构模式已保存至: {output_file}")


if __name__ == "__main__":
    # 示例：从最新的JSON文件提取结构
    from pathlib import Path
    import json
    
    # 查找最新的结果文件
    result_dir = Path("data/step5_multidim")
    if result_dir.exists():
        json_files = list(result_dir.glob("multiday_benders_result_*.json"))
        if json_files:
            latest_file = max(json_files, key=lambda p: p.stat().st_mtime)
            print(f"读取文件: {latest_file}\n")
            
            with open(latest_file, 'r', encoding='utf-8') as f:
                result = json.load(f)
            
            print_json_schema(
                result, 
                output_file="data/step5_multidim/json_structure_schema.txt"
            )
        else:
            print("未找到结果文件")
    else:
        print(f"目录不存在: {result_dir}")
