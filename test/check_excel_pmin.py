"""检查Excel中的原始火电最小出力参数"""
import pandas as pd
from pathlib import Path

excel_file = Path("data/src/Hunan_PSP_Input1107.xlsx")

if excel_file.exists():
    print("=" * 80)
    print("从Excel读取火电机组参数")
    print("=" * 80)
    print()
    
    # 读取Excel
    xls = pd.ExcelFile(excel_file)
    print(f"Sheet列表: {xls.sheet_names}\n")
    
    # 读取第一个sheet（通常是bus/节点数据）
    df = pd.read_excel(excel_file, sheet_name=0)
    
    print(f"列名: {list(df.columns)}\n")
    
    # 显示前几行
    print("前10行数据:")
    print(df.head(10))
    print()
    
    # 查找火电相关的列
    if 'Gen' in df.columns:
        print("【火电相关数据】")
        gen_data = df[df['Gen'] > 0][['Bus', 'Name', 'Gen']].copy()
        if not gen_data.empty:
            gen_data.columns = ['Bus', 'Name', 'Pmax(MW)']
            print(gen_data)
            print()
            print(f"共{len(gen_data)}台火电机组")
    else:
        print("未找到'Gen'列")
        print("可用的可能性:")
        for col in df.columns:
            if 'gen' in col.lower() or 'p' in col.lower():
                print(f"  - {col}")
                
else:
    print(f"找不到文件: {excel_file}")
