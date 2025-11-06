"""
直接跟踪step3中Day 188的求解结果
查看各变量实际取值
"""
import pandas as pd
import numpy as np
from step3_baseModelVerify import PowerSystemModel
import json

# 创建模型
system_model = PowerSystemModel(
    system_constants_path="step1_systemConstants_20251030_204710.json",
    network_topology_path="network_topology.json",
    timeseries_data_path="data/step1_preprocess/step1_timeseriesData_20251030_204710.csv"
)

# 求解Day 188
day = 188
result = system_model.solve_single_day_simple(day)

print(f"\n{'='*70}")
print(f"Day {day} 求解结果详细追踪")
print(f"{'='*70}")
print(f"求解状态: {'成功' if result['feasible'] else '失败'}")
print(f"目标函数值: {result.get('objective', 0):.2f} 元")

if result['feasible']:
    if 'details' in result:
        df = result['details']
        df.to_csv('day188_detailed_solution.csv', index=False)
        print(f"\n详细结果已保存至: day188_detailed_solution.csv")
    else:
        print("\n[!] solve_single_day_simple不返回详细变量值")
        print(f"可用信息: {list(result.keys())}")
else:
    print(f"求解失败: {result.get('reason', '未知')}")
