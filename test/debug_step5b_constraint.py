"""
直接运行step5b中的subproblem求解逻辑，并打印所有关键变量
"""

import json
import sys
sys.path.insert(0, '.')

from step5b_hunan_benders import HunanBendersOptimizer

# 初始化优化器
optimizer = HunanBendersOptimizer(
    system_constants_file='data/step1_preprocess_hunan/system_constants_hunan_20251121_124825.json',
    data_dir='data/step1_preprocess_hunan/typical_days'
)

# 加载7月数据
with open('data/step1_preprocess_hunan/typical_days/typical_day_month07.json', 'r', encoding='utf-8') as f:
    month_data = json.load(f)

print("调试step5b的subproblem求解")
print("="*80)

# 获取renewable_buses
renewable_buses = set()
for hour_data in month_data:
    renewable_buses.update(hour_data['renewable'].keys())

print(f"\nrenewable_buses: {renewable_buses}")
print(f"Type of renewable_buses elements: {[type(x).__name__ for x in renewable_buses]}")

# 计算renewable_total（按步5b的方式）
T = range(24)
renewable_total = sum(
    month_data[t]['renewable'].get(str(bus_num), 0.0)
    for t in T for bus_num in renewable_buses
)

print(f"\nrenewable_total from step5b logic: {renewable_total:.0f} MWh")

# 硬约束限制
curtailment_limit = 0.09 * renewable_total
print(f"Curtailment hard constraint limit (9%): {curtailment_limit:.0f} MWh")

# 对比本应约束的总量
actual_renewable_total = sum(
    month_data[t]['renewable'].get(bus_num, 0.0)
    for t in T for bus_num in ['11', '81', '86']
)
print(f"\nActual renewable generation (369120 MWh) vs constraint limit: {curtailment_limit:.0f} MWh")

if curtailment_limit < actual_renewable_total:
    print(f"Difference: {actual_renewable_total - curtailment_limit:.0f} MWh MUST be curtailed")
