"""
检查Day 188的功率守恒
验证：总发电 = 总负荷 (在整个系统层面)
"""
import pandas as pd
from pathlib import Path

# 读取Day 188详细结果
if Path('day188_detailed_solution.csv').exists():
    df = pd.read_csv('day188_detailed_solution.csv')
else:
    print("未找到day188_detailed_solution.csv，请先运行trace_day188_step3.py")
    exit(1)

print("="*70)
print("Day 188 功率守恒检查")
print("="*70)

# 计算总量
total_load = df['load'].sum()
total_thermal = df['thermal'].sum()
total_hydro = df['hydro_h1'].sum() + df['hydro_h2'].sum()
total_renewable_actual = df['renewable_actual_b3'].sum() + df['renewable_actual_b6'].sum()
total_load_shed = df['load_shed'].sum()

total_generation = total_thermal + total_hydro + total_renewable_actual
effective_load = total_load - total_load_shed

print(f"\n总发电量: {total_generation:.2f} MWh")
print(f"  火电: {total_thermal:.2f} MWh")
print(f"  水电: {total_hydro:.2f} MWh")
print(f"  可再生: {total_renewable_actual:.2f} MWh")

print(f"\n总负荷: {total_load:.2f} MWh")
print(f"切负荷: {total_load_shed:.2f} MWh")
print(f"有效负荷: {effective_load:.2f} MWh")

print(f"\n功率不平衡: {total_generation - effective_load:.2f} MWh")

if abs(total_generation - effective_load) > 1.0:
    print("\n⚠️ 发现功率守恒定律被违反!")
    print("   问题: 总发电不等于有效负荷")
    print("   原因: 跳过参考节点B1的功率平衡约束，允许B1注入/吸收任意功率")
else:
    print("\n✓ 功率守恒")
