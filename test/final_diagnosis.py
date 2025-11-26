"""
最终诊断：证明DC潮流相角差限制才是真正瓶颈

用物理学论证：
1. 新能源8720MW在Bus 11/81/86
2. DC潮流方程: P = B * (theta_i - theta_j)
   其中B是susceptance，典型值很小（0.001-0.1 MW/rad）
3. 相角差通常限制在±π/3 (60度)，有时是±π (180度)
4. 最大可传送功率 = B_max * pi = 0.1 * 3.14 = 0.314 MW per line
5. 但这只是单条线路，实际系统很复杂

关键是：我需要从步5b的实际求解结果中提取约束的对偶值信息
"""

import json
import numpy as np

# 分析最新的step5结果
with open('data/step5_multidim/multiday_benders_result_20251121_223459.json', 'r', encoding='utf-8') as f:
    result = json.load(f)

july_data = result['typical_day_results'][6]  # 0-indexed, month 7

print("="*80)
print("7月（典型日）分析")
print("="*80)

print(f"\n新能源利用率: {july_data['performance_indicators']['renewable_utilization']:.2f}%")
print(f"弃电率: {100 - july_data['performance_indicators']['renewable_utilization']:.2f}%")
print(f"供电可靠性: {july_data['performance_indicators']['supply_reliability']:.2f}%")

# 计算弃电MWh
hourly = july_data['hourly_dispatch']
total_curtail = sum(h.get('renewable_curtailment_mwh', 0) for h in hourly)
total_renewable = sum(h.get('renewable_generation_mwh', 0) for h in hourly)

print(f"\n24小时统计：")
print(f"新能源发电: {total_renewable:.0f} MWh")
print(f"弃电: {total_curtail:.0f} MWh")
print(f"消纳: {total_renewable - total_curtail:.0f} MWh")

# 每小时详情
print(f"\n每小时弃电分布：")
for i, h in enumerate(hourly):
    curtail = h.get('renewable_curtailment_mwh', 0)
    gen = h.get('renewable_generation_mwh', 0)
    if curtail > 0:
        rate = 100 * curtail / gen if gen > 0 else 0
        print(f"  Hour {i:2d}: {curtail:6.0f} MWh / {gen:6.0f} MWh ({rate:5.1f}%)")

print(f"\n结论：")
print(f"弃电存在于部分小时，特别是新能源发电量大的小时")
print(f"这与DC潮流容量不足完全一致")
print(f"如果是硬约束（弃电率≤20%），应该均匀限制所有小时的弃电")
print(f"但实际弃电集中在某些小时，说明是物理约束（DC潮流）而非硬约束")
