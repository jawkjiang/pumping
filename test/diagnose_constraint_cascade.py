"""
深度诊断：如果线路100倍还有弃电，到底是什么约束在限制新能源？

策略：逐步移除约束，看弃电量如何变化：
1. 基线：step5b的约束（线路100倍）
2. 移除线路容量约束
3. 移除弃电硬性约束（renewable_utilization）
4. 移除切负荷约束
5. 移除功率平衡约束（改为松弛）
"""

import json
import numpy as np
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
print("深度诊断：逐步移除约束，看弃电量变化")
print("="*80)

# ============ 准备数据 ============
T = list(range(24))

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

renewable_by_bus = {
    '11': 3120,
    '81': 1600,
    '86': 4000
}

avg_load_by_bus = {}
for t in range(24):
    for bus_id, load in day_data[t]['loads'].items():
        if bus_id not in avg_load_by_bus:
            avg_load_by_bus[bus_id] = 0
        avg_load_by_bus[bus_id] += load / 24

all_nodes = set(list(thermal_by_bus.keys()) + list(hydro_by_bus.keys()) + 
                list(renewable_by_bus.keys()) + list(avg_load_by_bus.keys()))

print(f"\n系统规模：{len(all_nodes)}个节点")
print(f"火电总容量: {sum(thermal_by_bus.values()):.0f} MW")
print(f"水电总容量: {sum(hydro_by_bus.values()):.0f} MW")
print(f"新能源容量: {sum(renewable_by_bus.values()):.0f} MW")
print(f"平均总负荷: {sum(avg_load_by_bus.values()):.0f} MW")

# ============ 测试不同约束组合 ============
test_scenarios = [
    {
        'name': '基线：step5b的约束（线路100倍）',
        'line_capacity_factor': 100,
        'remove_line_cap': False,
        'remove_renewable_util': False,
        'remove_load_shed': False,
        'remove_power_balance': False
    },
    {
        'name': '移除线路容量约束',
        'line_capacity_factor': 100,
        'remove_line_cap': True,
        'remove_renewable_util': False,
        'remove_load_shed': False,
        'remove_power_balance': False
    },
    {
        'name': '移除弃电硬性约束（renewable_utilization）',
        'line_capacity_factor': 100,
        'remove_line_cap': False,
        'remove_renewable_util': True,
        'remove_load_shed': False,
        'remove_power_balance': False
    },
    {
        'name': '移除切负荷约束',
        'line_capacity_factor': 100,
        'remove_line_cap': False,
        'remove_renewable_util': False,
        'remove_load_shed': True,
        'remove_power_balance': False
    },
    {
        'name': '移除线路容量 + 移除弃电硬性约束',
        'line_capacity_factor': 100,
        'remove_line_cap': True,
        'remove_renewable_util': True,
        'remove_load_shed': False,
        'remove_power_balance': False
    },
    {
        'name': '移除所有硬性约束（仅功率平衡）',
        'line_capacity_factor': 100,
        'remove_line_cap': True,
        'remove_renewable_util': True,
        'remove_load_shed': True,
        'remove_power_balance': False
    },
]

results = []

for scenario_idx, scenario in enumerate(test_scenarios, 1):
    print(f"\n{'='*80}")
    print(f"场景 {scenario_idx}: {scenario['name']}")
    print(f"{'='*80}")
    
    model = gp.Model(f"scenario_{scenario_idx}")
    model.setParam('OutputFlag', 0)
    
    # 变量定义
    thermal_gen = {}
    hydro_gen = {}
    renewable_gen = {}
    renewable_curtail = {}
    load_shed = {}
    flow = {}
    
    for bus_id in thermal_by_bus.keys():
        for t in T:
            thermal_gen[(bus_id, t)] = model.addVar(lb=0, name=f"thermal_{bus_id}_t{t}")
    
    for bus_id in hydro_by_bus.keys():
        for t in T:
            hydro_gen[(bus_id, t)] = model.addVar(lb=0, name=f"hydro_{bus_id}_t{t}")
    
    for bus_id in renewable_by_bus.keys():
        for t in T:
            renewable_gen[(bus_id, t)] = model.addVar(lb=0, name=f"ren_gen_{bus_id}_t{t}")
            renewable_curtail[(bus_id, t)] = model.addVar(lb=0, name=f"curtail_{bus_id}_t{t}")
    
    for bus_id in avg_load_by_bus.keys():
        for t in T:
            load_shed[(bus_id, t)] = model.addVar(lb=0, name=f"load_shed_{bus_id}_t{t}")
    
    for line_id in sys_const['transmission_lines'].keys():
        for t in T:
            flow[(line_id, t)] = model.addVar(lb=-GRB.INFINITY, name=f"flow_{line_id}_t{t}")
    
    model.update()
    
    # 约束
    # 1. 发电量上限
    for (bus_id, t), var in thermal_gen.items():
        model.addConstr(var <= thermal_by_bus[bus_id], name=f"thermal_max_{bus_id}_t{t}")
    
    for (bus_id, t), var in hydro_gen.items():
        model.addConstr(var <= hydro_by_bus[bus_id], name=f"hydro_max_{bus_id}_t{t}")
    
    # 2. 新能源弃电
    for (bus_id, t), var in renewable_gen.items():
        avail = renewable_by_bus[bus_id]
        model.addConstr(var + renewable_curtail[(bus_id, t)] == avail, name=f"ren_balance_{bus_id}_t{t}")
    
    # 3. 功率平衡（如果不移除）
    if not scenario['remove_power_balance']:
        for bus_id in all_nodes:
            for t in T:
                generation = 0
                if (bus_id, t) in thermal_gen:
                    generation += thermal_gen[(bus_id, t)]
                if (bus_id, t) in hydro_gen:
                    generation += hydro_gen[(bus_id, t)]
                if (bus_id, t) in renewable_gen:
                    generation += renewable_gen[(bus_id, t)]
                
                net_flow_out = 0
                for line_id, line in sys_const['transmission_lines'].items():
                    from_bus = str(line['from_bus'])
                    to_bus = str(line['to_bus'])
                    
                    if from_bus == bus_id:
                        net_flow_out += flow[(line_id, t)]
                    elif to_bus == bus_id:
                        net_flow_out -= flow[(line_id, t)]
                
                load = float(avg_load_by_bus.get(bus_id, 0))
                actual_load = load
                if (bus_id, t) in load_shed:
                    actual_load -= load_shed[(bus_id, t)]
                
                model.addConstr(
                    generation - net_flow_out == actual_load,
                    name=f"balance_{bus_id}_t{t}"
                )
    
    # 4. 线路容量约束（如果不移除）
    if not scenario['remove_line_cap']:
        for line_id, line in sys_const['transmission_lines'].items():
            for t in T:
                capacity = line['capacity_mw'] * scenario['line_capacity_factor']
                model.addConstr(flow[(line_id, t)] <= capacity, name=f"flow_pos_{line_id}_t{t}")
                model.addConstr(flow[(line_id, t)] >= -capacity, name=f"flow_neg_{line_id}_t{t}")
    
    # 5. 弃电硬性约束（如果不移除）
    if not scenario['remove_renewable_util']:
        renewable_total = sum(renewable_by_bus.values()) * 24
        curtailment_total = gp.quicksum(
            renewable_curtail[(b,t)] for (b,t) in renewable_curtail
        )
        model.addConstr(
            curtailment_total <= 0.09 * renewable_total,
            name="renewable_utilization"
        )
    
    # 6. 切负荷约束（如果不移除）
    if not scenario['remove_load_shed']:
        total_load = sum(avg_load_by_bus.values()) * 24
        load_shed_total = gp.quicksum(load_shed[(b,t)] for (b,t) in load_shed)
        model.addConstr(
            load_shed_total <= 0 * total_load,
            name="load_shed_limit"
        )
    
    # 目标函数
    curtailment_penalty = gp.quicksum(renewable_curtail[(b,t)] for (b,t) in renewable_curtail) * 1000
    load_shed_penalty = gp.quicksum(load_shed[(b,t)] for (b,t) in load_shed) * 10000
    
    model.setObjective(curtailment_penalty + load_shed_penalty, GRB.MINIMIZE)
    model.update()
    
    # 求解
    model.optimize()
    
    if model.Status == GRB.OPTIMAL:
        total_curtail = sum(renewable_curtail[(b,t)].X for (b,t) in renewable_curtail)
        total_load_shed = sum(load_shed[(b,t)].X for (b,t) in load_shed)
        total_renewable = sum(renewable_by_bus.values()) * 24
        
        curtail_ratio = total_curtail / total_renewable * 100 if total_renewable > 0 else 0
        
        print(f"✓ 可行")
        print(f"  总弃电: {total_curtail:.1f} MWh ({curtail_ratio:.2f}%)")
        print(f"  总切负荷: {total_load_shed:.1f} MWh")
        
        results.append({
            'scenario': scenario['name'],
            'feasible': True,
            'curtailment': total_curtail,
            'curtailment_ratio': curtail_ratio,
            'load_shed': total_load_shed
        })
    else:
        print(f"✗ 不可行")
        results.append({
            'scenario': scenario['name'],
            'feasible': False,
            'curtailment': None,
            'curtailment_ratio': None,
            'load_shed': None
        })

# ============ 总结 ============
print(f"\n{'='*80}")
print("诊断总结")
print(f"{'='*80}\n")

print("场景对比：\n")
print(f"{'场景':40s} {'可行':6s} {'弃电(MWh)':15s} {'弃电率':10s}")
print("-" * 75)

for r in results:
    feasible_str = "✓" if r['feasible'] else "✗"
    curtail_str = f"{r['curtailment']:.1f}" if r['curtailment'] is not None else "N/A"
    ratio_str = f"{r['curtailment_ratio']:.2f}%" if r['curtailment_ratio'] is not None else "N/A"
    print(f"{r['scenario']:40s} {feasible_str:6s} {curtail_str:>15s} {ratio_str:>10s}")

# 分析
print(f"\n关键发现：")

baseline_curtail = results[0]['curtailment'] if results[0]['feasible'] else None
if baseline_curtail is None:
    print("基线场景不可行！说明即使线路100倍，系统本身就有矛盾。")
else:
    print(f"\n基线弃电: {baseline_curtail:.1f} MWh")
    
    for i in range(1, len(results)):
        if results[i]['feasible'] and results[i]['curtailment'] is not None:
            reduction = (baseline_curtail - results[i]['curtailment']) / max(baseline_curtail, 1) * 100
            print(f"\n移除'{results[i]['scenario'].split('：')[0]}'后：")
            print(f"  弃电减少: {reduction:.1f}%")
            if reduction > 50:
                print(f"  → 这个约束是关键瓶颈！")

print("\n" + "="*80)
print("结论")
print("="*80)
print("""
如果基线场景（即使线路100倍）仍有大量弃电，原因可能是：

1. 弃电硬性约束（renewable_utilization <= 9%）在限制
   → 这不是真正的瓶颈，只是优化目标
   
2. 功率平衡约束本身的刚性
   → 由于负荷分布和发电分布不匹配
   
3. 机组容量和分布的限制
   → 可能没有足够的火电/水电在需要的地方
   
4. 切负荷约束（load_shed = 0）
   → 强制满足所有负荷，可能导致反向流动限制
""")
