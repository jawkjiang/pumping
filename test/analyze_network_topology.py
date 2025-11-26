"""
简单的网络拓扑分析：找出新能源节点到负荷中心的通道容量瓶颈
"""

import json
from pathlib import Path

# 加载数据
with open('data/step1_preprocess_hunan/system_constants_hunan_20251121_124825.json', 'r', encoding='utf-8') as f:
    sys = json.load(f)

# 新能源节点
renewable_nodes = {'11', '81', '86'}

# 负荷最大的节点
with open('data/step1_preprocess_hunan/typical_days/typical_day_month07.json', 'r', encoding='utf-8') as f:
    day_data = json.load(f)

# 计算各节点的平均负荷
avg_loads = {}
for t in range(24):
    for bus_id, load in day_data[t]['loads'].items():
        if bus_id not in avg_loads:
            avg_loads[bus_id] = 0
        avg_loads[bus_id] += load

# 排序并显示负荷最大的节点
sorted_loads = sorted(avg_loads.items(), key=lambda x: -x[1])

print("="*80)
print("7月平均负荷最大的节点")
print("="*80)
for i, (bus_id, load) in enumerate(sorted_loads[:15]):
    print(f"{i+1:2d}. Bus {bus_id:2s}: {load/24:6.0f} MW/h (总计: {load:.0f} MWh)")

print(f"\n总负荷: {sum(avg_loads.values())/24:.0f} MW")

# 计算新能源总量
renewable_by_hour = {}
for t in range(24):
    for bus_id, gen in day_data[t]['renewable'].items():
        if t not in renewable_by_hour:
            renewable_by_hour[t] = 0
        renewable_by_hour[t] += gen

avg_renewable = sum(renewable_by_hour.values()) / 24
total_renewable = sum(renewable_by_hour.values())

print(f"\n新能源:")
print(f"  平均: {avg_renewable:.0f} MW")
print(f"  总量: {total_renewable:.0f} MWh")
print(f"  占负荷比例: {total_renewable / sum(avg_loads.values()):.1%}")

print(f"\n新能源分布:")
for bus_id in renewable_nodes:
    total = sum(day_data[t]['renewable'].get(bus_id, 0) for t in range(24))
    print(f"  Bus {bus_id}: {total:.0f} MWh ({total/total_renewable:.1%})")

# 关键问题：从新能源节点到负荷中心的线路容量
print(f"\n{'='*80}")
print("线路分析：从新能源节点出发的线路")
print(f"{'='*80}\n")

lines = sys['transmission_lines']

# 找出与新能源节点相连的线路
for ren_bus in renewable_nodes:
    print(f"Bus {ren_bus}相连的线路:")
    connected_lines = []
    for line_id, line in lines.items():
        if str(line['from_bus']) == ren_bus or str(line['to_bus']) == ren_bus:
            connected_lines.append((line_id, line))
    
    if not connected_lines:
        print(f"  (无直接相连的线路)")
        continue
    
    total_capacity_out = 0
    for line_id, line in connected_lines:
        cap = line['capacity_mw']
        total_capacity_out += cap
        from_b = str(line['from_bus'])
        to_b = str(line['to_bus'])
        direction = f"{from_b}→{to_b}" if from_b == ren_bus else f"{to_b}→{from_b}"
        print(f"  {line_id:3s} {direction}: {cap:8.1f} MW")
    
    print(f"  → 总容量: {total_capacity_out:.0f} MW")
    
    # 与新能源容量比较
    ren_capacity = sum(day_data[0]['renewable'].get(ren_bus, 0) for _ in range(1))
    print(f"  → 新能源容量 (小时数据): {ren_capacity:.0f} MW")
    
    if total_capacity_out > 0:
        ratio = ren_capacity / total_capacity_out
        print(f"  → 新能源/线路容量比例: {ratio:.2f}")
        if ratio > 1:
            print(f"  → ⚠️  新能源容量超过线路容量！")
    
    print()

print("\n结论:")
print("="*80)
print("如果新能源节点周围的线路容量不足以疏散新能源，")
print("那么即使有足够的火电容量，由于网络拓扑的限制，")
print("火电也无法完全代替新能源完成负荷平衡。")
print("这就是为什么必然存在大量弃电 - 网络拓扑是真正的瓶颈！")
