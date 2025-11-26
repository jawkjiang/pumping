"""
简单计算：step5b中的硬约束到底限制了多少弃电
"""

import json

with open('data/step1_preprocess_hunan/typical_days/typical_day_month07.json', 'r', encoding='utf-8') as f:
    month_data = json.load(f)

print("计算step5b硬约束的影响")
print("="*80)

# 获取renewable_buses
renewable_buses = set()
for hour_data in month_data:
    renewable_buses.update(hour_data['renewable'].keys())

print(f"\nrenewable_buses: {renewable_buses}")

# 计算renewable_total（按步5b的方式）
T = range(24)
renewable_total = sum(
    month_data[t]['renewable'].get(str(bus_num), 0.0)
    for t in T for bus_num in renewable_buses
)

print(f"\nrenewable_total from step5b logic: {renewable_total:.0f} MWh")

# 硬约束限制：弃电率 ≤ 9%
curtailment_limit = 0.09 * renewable_total
utilization_min = 0.91 * renewable_total

print(f"\nHard constraint (from step5b line 755):")
print(f"  renewable_utilization <= 0.09 * {renewable_total:.0f}")
print(f"  => curtailment_total <= {curtailment_limit:.0f} MWh")
print(f"  => renewable_actual >= {utilization_min:.0f} MWh")

# 这意味着什么？
print(f"\n这意味着：")
print(f"  最少必须用掉: {utilization_min:.0f} MWh (91%)")
print(f"  最多只能弃: {curtailment_limit:.0f} MWh (9%)")

# 对比网络容量
print(f"\n根据之前的诊断：")
print(f"  Bus 11 can export: 1830 MW × 24h = 43920 MWh")
print(f"  Bus 81 can export: 1137 MW × 24h = 27288 MWh")
print(f"  Bus 86 can export: 2582 MW × 24h = 61968 MWh")
print(f"  Total network capacity: {43920+27288+61968} MWh")
print(f"\n  Renewable generation: {renewable_total:.0f} MWh")
print(f"  Network can handle: {43920+27288+61968} MWh")
print(f"  Must curtail at least: {renewable_total - (43920+27288+61968):.0f} MWh")

print(f"\nBUT hard constraint says can curtail only {curtailment_limit:.0f} MWh")
print(f"  => This is INFEASIBLE!")
print(f"  => Hard constraint is too tight!")
print(f"\n结论：硬约束（弃电 <= 9%）与网络容量矛盾！")
print(f"  If network can only handle 133176 MWh")
print(f"  But must accept 336884 MWh (91% of total)")
print(f"  Then model is INFEASIBLE!")
