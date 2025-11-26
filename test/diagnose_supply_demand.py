"""
分析现象：为什么必然产生大量弃电

从step5b的最优解出发，看看：
1. 各区域的供需情况
2. 是否存在某个区域火电无法到达
3. 或者是线路容量限制了火电的输送
"""

import json
import numpy as np
from pathlib import Path

# 加载系统数据
with open('data/step1_preprocess_hunan/system_constants_hunan_20251121_124825.json', 'r', encoding='utf-8') as f:
    sys_const = json.load(f)

with open('data/step1_preprocess_hunan/typical_days/typical_day_month07.json', 'r', encoding='utf-8') as f:
    day_data = json.load(f)

print("="*80)
print("分析7月（场景7）的供需不匹配问题")
print("="*80)

# 统计各区域的资源
# 火电分布
thermal_by_bus = {}
for unit_id, unit in sys_const['thermal_units'].items():
    bus = str(unit['bus_id'])
    if bus not in thermal_by_bus:
        thermal_by_bus[bus] = 0
    thermal_by_bus[bus] += unit['pmax_mw']

# 水电分布
hydro_by_bus = {}
for unit_id, unit in sys_const['hydro_units'].items():
    bus = str(unit['bus_id'])
    if bus not in hydro_by_bus:
        hydro_by_bus[bus] = 0
    hydro_by_bus[bus] += unit['pmax_mw']

# 新能源分布（固定值）
renewable_by_bus = {
    '11': 3120,  # MW
    '81': 1600,
    '86': 4000
}

# 计算各节点平均负荷
avg_load_by_bus = {}
for t in range(24):
    for bus_id, load in day_data[t]['loads'].items():
        if bus_id not in avg_load_by_bus:
            avg_load_by_bus[bus_id] = 0
        avg_load_by_bus[bus_id] += load / 24

print("\n地区分析：")
print("-" * 80)
print(f"{'节点':>4} {'火电(MW)':>10} {'水电(MW)':>10} {'新能源(MW)':>12} {'平均负荷(MW)':>14} {'余缺':>10}")
print("-" * 80)

all_buses = set(list(thermal_by_bus.keys()) + list(hydro_by_bus.keys()) + 
                list(avg_load_by_bus.keys()) + list(renewable_by_bus.keys()))

supply_deficit = {}  # 节点的供给与需求差异

for bus_id in sorted(all_buses, key=lambda x: -avg_load_by_bus.get(x, 0)):
    thermal_cap = thermal_by_bus.get(bus_id, 0)
    hydro_cap = hydro_by_bus.get(bus_id, 0)
    renewable_cap = renewable_by_bus.get(bus_id, 0)
    load = avg_load_by_bus.get(bus_id, 0)
    
    # 本地可用供给（不考虑跨网输送）
    local_supply = thermal_cap + hydro_cap + renewable_cap
    deficit = load - local_supply
    supply_deficit[bus_id] = deficit
    
    if abs(load) > 1 or abs(local_supply) > 1:  # 只显示有意义的节点
        deficit_str = f"{deficit:+.0f}" if abs(deficit) > 1 else "-"
        print(f"{bus_id:>4} {thermal_cap:>10.0f} {hydro_cap:>10.0f} {renewable_cap:>12.0f} {load:>14.0f} {deficit_str:>10}")

# 统计全网的供需
print("\n全网统计:")
total_thermal_cap = sum(thermal_by_bus.values())
total_hydro_cap = sum(hydro_by_bus.values())
total_renewable_cap = sum(renewable_by_bus.values())
total_load = sum(avg_load_by_bus.values())

print(f"  火电总容量:   {total_thermal_cap:>10.0f} MW")
print(f"  水电总容量:   {total_hydro_cap:>10.0f} MW")
print(f"  新能源容量:   {total_renewable_cap:>10.0f} MW")
print(f"  总供给可能:   {total_thermal_cap + total_hydro_cap + total_renewable_cap:>10.0f} MW")
print(f"  平均负荷:     {total_load:>10.0f} MW")
print(f"  供给/负荷:    {(total_thermal_cap + total_hydro_cap + total_renewable_cap) / total_load if total_load > 0 else 0:>10.1%}")

# 关键分析：供给缺口最大的节点
print(f"\n{'='*80}")
print("问题区域分析：供给缺口最大的节点")
print(f"{'='*80}")

top_deficit = sorted([(bus_id, deficit) for bus_id, deficit in supply_deficit.items() 
                     if deficit > 100], key=lambda x: -x[1])[:10]

print(f"\n需要外部供给的节点（缺口 > 100 MW）:")
for bus_id, deficit in top_deficit:
    # 找到这个节点的名字
    bus_info = sys_const['buses'].get(bus_id, {})
    bus_name = bus_info.get('bus_name', '未知')
    print(f"  Bus {bus_id}: {bus_name:10s} - 需要外部供给 {deficit:>7.0f} MW")

# 分析：这些缺口的电力来自哪里？
print(f"\n{'='*80}")
print("诊断结论")
print(f"{'='*80}")

total_deficit = sum(d for d in supply_deficit.values() if d > 0)
total_surplus = sum(abs(d) for d in supply_deficit.values() if d < 0)

print(f"\n系统内部需要远距离传输的功率:")
print(f"  缺电区域总缺口:  {total_deficit:>7.0f} MW")
print(f"  富电区域总盈余:  {total_surplus:>7.0f} MW")
print(f"  需要跨网输送:    {max(total_deficit, total_surplus):>7.0f} MW")

# 关键问题
print(f"\n核心问题:")
print(f"  • 新能源集中在 Bus 11, 81, 86（缺电区域！），而这些节点本身负荷也大")
print(f"  • 火电分散在多个地方，需要通过网络汇聚到新能源节点，再疏散到全网")
print(f"  • 如果网络不足以承载这样的双向功率流，就会出现瓶颈")
print(f"  • 弃电 = 新能源无法离开发电节点 = 网络拓扑限制")
