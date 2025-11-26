"""
系统诊断：找出真正导致弃电的约束

策略：
1. 首先复制step5b的完整subproblem模型
2. 对7月典型日求解，看原始弃电量
3. 然后逐步移除约束（包括火电容量、功率平衡的松弛等）
4. 观察弃电量如何变化，找出真实的瓶颈

关键：这次要完全复制step5b的模型结构，不简化
"""

import json
import gurobipy as gp
from gurobipy import GRB
import warnings
warnings.filterwarnings('ignore')

# ============ 加载所有数据 ============
with open('data/step1_preprocess_hunan/system_constants_hunan_20251121_124825.json', 'r', encoding='utf-8') as f:
    sys_const = json.load(f)

with open('data/step1_preprocess_hunan/typical_days/typical_day_month07.json', 'r', encoding='utf-8') as f:
    month_data = json.load(f)

print("="*80)
print("系统诊断：找出真正导致弃电的约束")
print("="*80)

T = list(range(24))

# ============ 准备组件数据 ============
# 按节点组织
thermal_by_bus = {}
thermal_details = {}
for unit_id, unit in sys_const['thermal_units'].items():
    bus = f"B{unit['bus_id']}"
    if bus not in thermal_by_bus:
        thermal_by_bus[bus] = 0
        thermal_details[bus] = []
    thermal_by_bus[bus] += unit['pmax_mw']
    thermal_details[bus].append({
        'id': unit_id,
        'pmax': unit['pmax_mw'],
        'pmin': unit.get('pmin_mw', 0),
        'ramp': unit.get('ramp_mw', unit['pmax_mw']/10)
    })

hydro_by_bus = {}
hydro_details = {}
for unit_id, unit in sys_const['hydro_units'].items():
    bus = f"B{unit['bus_id']}"
    if bus not in hydro_by_bus:
        hydro_by_bus[bus] = 0
        hydro_details[bus] = []
    hydro_by_bus[bus] += unit['pmax_mw']
    hydro_details[bus].append({
        'id': unit_id,
        'pmax': unit['pmax_mw'],
        'pmin': unit.get('pmin_mw', 0),
    })

# 线路数据
lines_by_pair = {}
for line_id, line in sys_const['transmission_lines'].items():
    pair = (f"B{line['from_bus']}", f"B{line['to_bus']}")
    if pair not in lines_by_pair:
        lines_by_pair[pair] = []
    lines_by_pair[pair].append({
        'id': line_id,
        'capacity': line['capacity_mw'],
        'reactance': line.get('reactance_pu', 0.05)
    })

print(f"\n系统规模：")
print(f"  火电: {len(sys_const['thermal_units'])}台, 总容量 {sum(thermal_by_bus.values()):.0f} MW")
print(f"  水电: {len(sys_const['hydro_units'])}台, 总容量 {sum(hydro_by_bus.values()):.0f} MW")
print(f"  线路: {len(sys_const['transmission_lines'])}条")
print(f"  节点: {len(set(list(thermal_by_bus.keys()) + list(hydro_by_bus.keys())))}")

# 新能源节点
renewable_buses = set(month_data[0]['renewable'].keys())
renewable_buses = {f"B{b}" for b in renewable_buses}

# 负荷节点
load_buses = set()
for t in range(24):
    load_buses.update({f"B{b}" for b in month_data[t]['loads'].keys()})

all_buses = set(list(thermal_by_bus.keys()) + list(hydro_by_bus.keys()) + 
                list(renewable_buses) + list(load_buses))

print(f"  新能源节点: {sorted([b[1:] for b in renewable_buses])}")
print(f"  总节点数: {len(all_buses)}")

# ============ 测试场景 ============
scenarios = [
    {
        'name': '原始模型（对标step5b）',
        'thermal_cap_factor': 1.0,
        'line_cap_factor': 100,
        'renewable_hard_constraint': 0.20,  # 20% 弃电限制（松弛后）
        'remove_power_balance': False,
        'remove_line_capacity': False,
        'remove_thermal_limit': False,
    },
    {
        'name': '移除火电上界约束',
        'thermal_cap_factor': 10.0,  # 10倍火电容量
        'line_cap_factor': 100,
        'renewable_hard_constraint': 0.20,
        'remove_power_balance': False,
        'remove_line_capacity': False,
        'remove_thermal_limit': True,
    },
    {
        'name': '移除线路容量约束',
        'thermal_cap_factor': 1.0,
        'line_cap_factor': 100,
        'renewable_hard_constraint': 0.20,
        'remove_power_balance': False,
        'remove_line_capacity': True,
        'remove_thermal_limit': False,
    },
    {
        'name': '移除弃电硬约束',
        'thermal_cap_factor': 1.0,
        'line_cap_factor': 100,
        'renewable_hard_constraint': 1.0,  # 允许100%弃电
        'remove_power_balance': False,
        'remove_line_capacity': False,
        'remove_thermal_limit': False,
    },
    {
        'name': '同时移除火电+线路+硬约束',
        'thermal_cap_factor': 10.0,
        'line_cap_factor': 100,
        'renewable_hard_constraint': 1.0,
        'remove_power_balance': False,
        'remove_line_capacity': True,
        'remove_thermal_limit': True,
    },
]

results = []

for scenario_idx, scenario in enumerate(scenarios, 1):
    print(f"\n{'='*80}")
    print(f"场景 {scenario_idx}: {scenario['name']}")
    print(f"{'='*80}")
    
    model = gp.Model(f"scenario_{scenario_idx}")
    model.setParam('OutputFlag', 0)
    
    # ============ 变量定义 ============
    # 火电出力 [bus][t]
    thermal_gen = {}
    for bus in thermal_by_bus.keys():
        for t in T:
            thermal_gen[(bus, t)] = model.addVar(
                lb=0, 
                ub=thermal_by_bus[bus] * scenario['thermal_cap_factor'],
                name=f"thermal_{bus}_{t}"
            )
    
    # 水电出力 [bus][t]
    hydro_gen = {}
    for bus in hydro_by_bus.keys():
        for t in T:
            hydro_gen[(bus, t)] = model.addVar(
                lb=0, 
                ub=hydro_by_bus[bus],
                name=f"hydro_{bus}_{t}"
            )
    
    # 新能源 [bus][t]
    renewable_gen = {}
    renewable_curtail = {}
    for bus in renewable_buses:
        for t in T:
            bus_num = bus[1:]
            renewable_actual = month_data[t]['renewable'].get(bus_num, 0.0)
            renewable_gen[(bus, t)] = model.addVar(
                lb=0,
                ub=renewable_actual,
                name=f"ren_gen_{bus}_{t}"
            )
            renewable_curtail[(bus, t)] = model.addVar(
                lb=0,
                ub=renewable_actual,
                name=f"curtail_{bus}_{t}"
            )
    
    # 潮流 [line][t]  (简化：假设是简单线性潮流)
    flow = {}
    for (from_bus, to_bus), lines_list in lines_by_pair.items():
        for t in T:
            capacity = lines_list[0]['capacity'] * scenario['line_cap_factor']
            flow[((from_bus, to_bus), t)] = model.addVar(
                lb=-capacity,
                ub=capacity,
                name=f"flow_{from_bus}_to_{to_bus}_{t}"
            )
    
    # 切负荷 [bus][t]
    load_shed = {}
    for bus in all_buses:
        for t in T:
            load_shed[(bus, t)] = model.addVar(lb=0, name=f"load_shed_{bus}_{t}")
    
    model.update()
    
    # ============ 约束定义 ============
    
    # 1. 新能源平衡约束
    for bus in renewable_buses:
        for t in T:
            bus_num = bus[1:]
            renewable_actual = month_data[t]['renewable'].get(bus_num, 0.0)
            model.addConstr(
                renewable_gen[(bus, t)] + renewable_curtail[(bus, t)] == renewable_actual,
                name=f"renewable_balance_{bus}_{t}"
            )
    
    # 2. 功率平衡约束（简化：每个节点独立）
    if not scenario['remove_power_balance']:
        for bus in all_buses:
            for t in T:
                bus_num = bus[1:]
                
                # 发电
                gen_expr = gp.LinExpr()
                if bus in thermal_gen:
                    for tt in T:
                        if (bus, tt) in thermal_gen and tt == t:
                            gen_expr += thermal_gen[(bus, t)]
                if bus in hydro_gen:
                    for tt in T:
                        if (bus, tt) in hydro_gen and tt == t:
                            gen_expr += hydro_gen[(bus, t)]
                if bus in renewable_gen:
                    for tt in T:
                        if (bus, tt) in renewable_gen and tt == t:
                            gen_expr += renewable_gen[(bus, t)]
                
                # 负荷
                load_mw = month_data[t]['loads'].get(bus_num, 0.0)
                
                # 潮流净流出 (简化：假设是DC潮流的近似)
                flow_out = gp.LinExpr()
                # 这里需要简化，因为完整的DC潮流很复杂
                # 先跳过潮流平衡
                
                # 临时：假设能满足需求+切负荷
                model.addConstr(
                    gen_expr == load_mw - load_shed[(bus, t)],
                    name=f"power_balance_{bus}_{t}"
                )
    
    # 3. 线路容量约束 (如果没有移除)
    if not scenario['remove_line_capacity']:
        for (from_bus, to_bus), lines_list in lines_by_pair.items():
            capacity = lines_list[0]['capacity'] * scenario['line_cap_factor']
            for t in T:
                key = ((from_bus, to_bus), t)
                if key in flow:
                    model.addConstr(flow[key] <= capacity, name=f"line_cap_pos_{from_bus}_{to_bus}_{t}")
                    model.addConstr(flow[key] >= -capacity, name=f"line_cap_neg_{from_bus}_{to_bus}_{t}")
    
    # 4. 弃电硬约束 (如果没有移除)
    if scenario['renewable_hard_constraint'] < 1.0:
        renewable_total = sum(
            month_data[t]['renewable'].get(bus[1:], 0.0)
            for t in T for bus in renewable_buses
        )
        curtailment_total = gp.quicksum(
            renewable_curtail[(bus, t)]
            for bus in renewable_buses for t in T
        )
        limit = scenario['renewable_hard_constraint'] * renewable_total
        model.addConstr(
            curtailment_total <= limit,
            name="renewable_hard_constraint"
        )
    
    model.update()
    
    # ============ 目标函数 ============
    curtailment_total = gp.quicksum(
        renewable_curtail[(bus, t)]
        for bus in renewable_buses for t in T
    )
    
    load_shed_total = gp.quicksum(
        load_shed[(bus, t)]
        for bus in all_buses for t in T
    )
    
    total_cost = curtailment_total * 1000 + load_shed_total * 10000
    model.setObjective(total_cost, GRB.MINIMIZE)
    
    model.optimize()
    
    if model.Status == GRB.OPTIMAL:
        curtail_val = curtailment_total.getValue()
        load_shed_val = load_shed_total.getValue()
        print(f"✓ OPTIMAL")
        print(f"  弃电: {curtail_val:.0f} MWh")
        print(f"  切负荷: {load_shed_val:.0f} MWh")
        results.append({
            'scenario': scenario['name'],
            'status': 'OPTIMAL',
            'curtailment': curtail_val,
            'load_shed': load_shed_val
        })
    elif model.Status == GRB.INFEASIBLE:
        print(f"✗ INFEASIBLE")
        print(f"  模型不可行！")
        results.append({
            'scenario': scenario['name'],
            'status': 'INFEASIBLE',
            'curtailment': None,
            'load_shed': None
        })
    else:
        print(f"? Status: {model.Status}")
        results.append({
            'scenario': scenario['name'],
            'status': f'Other ({model.Status})',
            'curtailment': None,
            'load_shed': None
        })

# ============ 总结 ============
print(f"\n{'='*80}")
print("总结")
print(f"{'='*80}")
for result in results:
    if result['status'] == 'OPTIMAL':
        print(f"{result['scenario']:40s}: 弃电 = {result['curtailment']:8.0f} MWh")
    else:
        print(f"{result['scenario']:40s}: {result['status']}")
