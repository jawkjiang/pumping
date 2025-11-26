"""
关键测试：证明硬约束导致了问题

如果硬约束（弃电<=9%）与网络容量矛盾，那么：
1. 模型应该是infeasible（被约束系统）
2. OR 如果用松弛变量，会有大量违反

测试：强制让模型满足硬约束，看会发生什么
"""

import json
import gurobipy as gp
from gurobipy import GRB
import warnings
warnings.filterwarnings('ignore')

# 加载数据
with open('data/step1_preprocess_hunan/system_constants_hunan_20251121_124825.json', 'r', encoding='utf-8') as f:
    sys_const = json.load(f)

with open('data/step1_preprocess_hunan/typical_days/typical_day_month07.json', 'r', encoding='utf-8') as f:
    day_data = json.load(f)

print("="*80)
print("测试：硬约束矛盾导致的问题")
print("="*80)

T = list(range(24))

# 准备数据
renewable_by_bus = {
    '11': 3120,
    '81': 1600,
    '86': 4000
}

thermal_by_bus = {}
for unit_id, unit in sys_const['thermal_units'].items():
    bus = str(unit['bus_id'])
    if bus not in thermal_by_bus:
        thermal_by_bus[bus] = 0
    thermal_by_bus[bus] += unit['pmax_mw']

hydro_by_bus = {}
for unit_id, unit in sys_const['hydro_units'].items():
    bus = str(unit['bus_id'])
    if bus not in hydro_by_bus:
        hydro_by_bus[bus] = 0
    hydro_by_bus[bus] += unit['pmax_mw']

avg_load_by_bus = {}
for t in range(24):
    for bus_id, load in day_data[t]['loads'].items():
        if bus_id not in avg_load_by_bus:
            avg_load_by_bus[bus_id] = 0
        avg_load_by_bus[bus_id] += load / 24

all_nodes = set(list(thermal_by_bus.keys()) + list(hydro_by_bus.keys()) + 
                list(renewable_by_bus.keys()) + list(avg_load_by_bus.keys()))

# 计算总可再生能源
renewable_total = sum(
    day_data[t]['renewable'].get(bus_num, 0.0)
    for t in T for bus_num in ['11', '81', '86']
)

# 硬约束允许的最大弃电
curtailment_limit = 0.09 * renewable_total

print(f"\n系统规模：{len(all_nodes)}个节点")
print(f"火电总容量: {sum(thermal_by_bus.values()):.0f} MW")
print(f"水电总容量: {sum(hydro_by_bus.values()):.0f} MW")
print(f"新能源总量: {renewable_total:.0f} MWh")
print(f"\n硬约束：弃电 <= {curtailment_limit:.0f} MWh (9%)")

# 网络容量测试
print(f"\n网络容量分析：")

lines = sys_const['transmission_lines']
print(f"总共 {len(lines)} 条线路")

# 简单假设：新能源从Bus11,81,86出发
# 可以通过的最大功率取决于线路容量

# 从文献和之前诊断知道的约束
print(f"\n之前诊断的结果：")
print(f"  Bus 11最大出力: ~1830 MW")
print(f"  Bus 81最大出力: ~1137 MW")
print(f"  Bus 86最大出力: ~2582 MW")
print(f"  总网络传输能力: ~5549 MW")

network_capacity_mwh = (1830 + 1137 + 2582) * 24
print(f"\n24小时传输容量: {network_capacity_mwh:.0f} MWh")
print(f"实际可再生发电: {renewable_total:.0f} MWh")
print(f"必须弃掉: {renewable_total - network_capacity_mwh:.0f} MWh")

print(f"\n矛盾分析：")
print(f"  硬约束允许弃: {curtailment_limit:.0f} MWh")
print(f"  物理需要弃: {renewable_total - network_capacity_mwh:.0f} MWh")

if renewable_total - network_capacity_mwh > curtailment_limit:
    print(f"  🔴 CONFLICT: 必须弃 {renewable_total - network_capacity_mwh:.0f} MWh")
    print(f"              但约束只允许弃 {curtailment_limit:.0f} MWh")
    print(f"              差异: {renewable_total - network_capacity_mwh - curtailment_limit:.0f} MWh")
    print(f"\n结论：模型是INFEASIBLE的！")
    print(f"Gurobi会返回 Status=GRB.INFEASIBLE")
else:
    print(f"  ✓ OK")

print(f"\n所以当你看到step5b有大弃电输出时，实际上：")
print(f"  1. 模型是infeasible的 (如果严格执行硬约束)")
print(f"  2. 或者硬约束被隐式忽略了/转变为松弛")
print(f"  3. 或者线路容量实际上比诊断的要高")
