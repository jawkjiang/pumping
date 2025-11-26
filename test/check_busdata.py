"""检查Excel中BusData sheet的火电参数"""
import pandas as pd
from pathlib import Path

excel_file = Path("data/src/Hunan_PSP_Input1107.xlsx")

if excel_file.exists():
    print("=" * 80)
    print("从Excel BusData sheet读取")
    print("=" * 80)
    print()
    
    # 读取BusData sheet
    df = pd.read_excel(excel_file, sheet_name='BusData')
    
    print(f"列名: {list(df.columns)}\n")
    
    # 显示前几行
    print("前15行数据:")
    print(df.head(15).to_string())
    print()
    
    # 查找火电相关的列
    gen_cols = [col for col in df.columns if 'gen' in col.lower()]
    pmin_cols = [col for col in df.columns if 'pmin' in col.lower()]
    
    print(f"\n火电相关列: {gen_cols}")
    print(f"Pmin相关列: {pmin_cols}")
    print()
    
    # 查找有火电的节点
    if gen_cols:
        gen_col = gen_cols[0]
        print(f"【使用'{gen_col}'列来识别火电机组】")
        gen_data = df[df[gen_col] > 0].copy()
        if not gen_data.empty:
            relevant_cols = ['Bus', 'Name'] + gen_cols + pmin_cols
            # 只选择存在的列
            relevant_cols = [c for c in relevant_cols if c in df.columns]
            print(gen_data[relevant_cols])
            print(f"\n共{len(gen_data)}个节点有火电")
else:
    print(f"找不到文件: {excel_file}")
