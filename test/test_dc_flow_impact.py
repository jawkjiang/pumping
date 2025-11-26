"""
完整诊断：包含DC潮流约束

这才是真实的瓶颈：DC潮流约束  P = B * (theta_from - theta_to)

DC潮流约束意味着：
- 即使线路容量是 100 倍，潮流仍然受节点相角差限制
- 相角差通常限制在 ±π 弧度（±180度）
- 这才导致了新能源无法全部外送

策略：
1. 包含完整的DC潮流约束
2. 逐步松弛相角差的限制，看弃电如何变化
3. 这样就能确认DC潮流是瓶颈
"""

import json
import gurobipy as gp
from gurobipy import GRB
import math
import warnings
warnings.filterwarnings('ignore')

# ============ 加载数据 ============
with open('data/step1_preprocess_hunan/system_constants_hunan_20251121_124825.json', 'r', encoding='utf-8') as f:
    sys_const = json.load(f)

with open('data/step1_preprocess_hunan/typical_days/typical_day_month07.json', 'r', encoding='utf-8') as f:
    month_data = json.load(f)

print("="*80)
print("完整诊断：DC潮流约束的影响")
print("="*80)

T = list(range(24))
base_power_mva = 100.0  # step5b默认基准

# ============ 准备数据 ============
# 按节点组织
thermal_by_bus = {}
for unit_id, unit in sys_const['thermal_units'].items():
    bus_id = f"B{unit['bus_id']}"
    if bus_id not in thermal_by_bus:
        thermal_by_bus[bus_id] = 0
    thermal_by_bus[bus_id] += unit['pmax_mw']

hydro_by_bus = {}
for unit_id, unit in sys_const['hydro_units'].items():
    bus_id = f"B{unit['bus_id']}"
    if bus_id not in hydro_by_bus:
        hydro_by_bus[bus_id] = 0
    hydro_by_bus[bus_id] += unit['pmax_mw']

renewable_buses = set(f"B{b}" for b in month_data[0]['renewable'].keys())

load_buses = set()
for t in range(24):
    load_buses.update({f"B{b}" for b in month_data[t]['loads'].keys()})

all_buses = set(list(thermal_by_bus.keys()) + list(hydro_by_bus.keys()) + 
                list(renewable_buses) + list(load_buses))

# 线路信息：包括susceptance
lines_info = []
for line_id, line_data in sys_const['transmission_lines'].items():
    from_bus = f"B{line_data['from_bus']}"
    to_bus = f"B{line_data['to_bus']}"
    susceptance_pu = line_data.get('reactance_pu', 0.0001)  # 使用reactance作为inverse of reactance
    capacity_mw = line_data.get('capacity_mw', 1000)
    
    B_mw = susceptance_pu * base_power_mva  # 单位: MW/rad
    
    lines_info.append({
        'id': line_id,
        'from_bus': from_bus,
        'to_bus': to_bus,
        'B_mw': B_mw,
        'capacity': capacity_mw,
        'reactance_pu': susceptance_pu
    })

print(f"\n系统规模：")
print(f"  节点: {len(all_buses)}")
print(f"  火电: {sum(thermal_by_bus.values()):.0f} MW")
print(f"  水电: {sum(hydro_by_bus.values()):.0f} MW")
print(f"  线路: {len(lines_info)}")

# DC潮流参数分析
print(f"\nDC潮流参数分析：")
B_mw_values = [l['B_mw'] for l in lines_info]
print(f"  B系数(MW/rad): 最小={min(B_mw_values):.1f}, 最大={max(B_mw_values):.1f}, 平均={sum(B_mw_values)/len(B_mw_values):.1f}")

# ============ 测试场景 ============
scenarios = [
    {
        'name': '基线：DC潮流+线路100倍容量+弃电20%硬约束',
        'include_dc_flow': True,
        'angle_limit_rad': math.pi,  # ±180度
        'line_cap_factor': 100,
        'renewable_hard_constraint': 0.20,
    },
    {
        'name': '移除DC潮流约束（无线路物理限制）',
        'include_dc_flow': False,
        'angle_limit_rad': None,
        'line_cap_factor': 100,
        'renewable_hard_constraint': 0.20,
    },
    {
        'name': '放松相角差限制：±π/2',
        'include_dc_flow': True,
        'angle_limit_rad': math.pi / 2,
        'line_cap_factor': 100,
        'renewable_hard_constraint': 0.20,
    },
    {
        'name': '放松相角差限制：±π/4',
        'include_dc_flow': True,
        'angle_limit_rad': math.pi / 4,
        'line_cap_factor': 100,
        'renewable_hard_constraint': 0.20,
    },
]

results = []

for scenario_idx, scenario in enumerate(scenarios, 1):
    print(f"\n{'='*80}")
    print(f"场景 {scenario_idx}: {scenario['name']}")
    print(f"{'='*80}")
    
    model = gp.Model(f"scenario_{scenario_idx}")
    model.setParam('OutputFlag', 0)
    
    # ============ 变量 ============
    thermal_gen = {}
    for bus in thermal_by_bus.keys():
        for t in T:
            thermal_gen[(bus, t)] = model.addVar(
                lb=0, ub=thermal_by_bus[bus],
                name=f"thermal_{bus}_{t}"
            )
    
    hydro_gen = {}
    for bus in hydro_by_bus.keys():
        for t in T:
            hydro_gen[(bus, t)] = model.addVar(
                lb=0, ub=hydro_by_bus[bus],
                name=f"hydro_{bus}_{t}"
            )
    
    renewable_gen = {}
    renewable_curtail = {}
    for bus in renewable_buses:
        bus_num = bus[1:]
        for t in T:
            renewable_actual = month_data[t]['renewable'].get(bus_num, 0.0)
            renewable_gen[(bus, t)] = model.addVar(
                lb=0, ub=renewable_actual,
                name=f"ren_{bus}_{t}"
            )
            renewable_curtail[(bus, t)] = model.addVar(
                lb=0, ub=renewable_actual,
                name=f"curtail_{bus}_{t}"
            )
    
    # 获取线路涉及的所有节点
    line_buses = set()
    for line in lines_info:
        line_buses.add(line['from_bus'])
        line_buses.add(line['to_bus'])
    
    # 节点相角变量（只为线路两端节点创建）
    theta = {}
    for bus in line_buses:
        for t in T:
            if scenario['include_dc_flow']:
                theta[(bus, t)] = model.addVar(
                    lb=-scenario['angle_limit_rad'] if scenario['angle_limit_rad'] else -math.pi,
                    ub=scenario['angle_limit_rad'] if scenario['angle_limit_rad'] else math.pi,
                    name=f"theta_{bus}_{t}"
                )
            else:
                theta[(bus, t)] = model.addVar(
                    lb=-math.pi, ub=math.pi,
                    name=f"theta_{bus}_{t}"
                )
    
    # 潮流
    flow = {}
    for line in lines_info:
        for t in T:
            capacity = line['capacity'] * scenario['line_cap_factor']
            flow[(line['id'], t)] = model.addVar(
                lb=-capacity, ub=capacity,
                name=f"flow_{line['id']}_{t}"
            )
    
    # 切负荷
    load_shed = {}
    for bus in all_buses:
        for t in T:
            load_shed[(bus, t)] = model.addVar(lb=0, name=f"ls_{bus}_{t}")
    
    model.update()
    
    # ============ 约束 ============
    
    # 新能源平衡
    for bus in renewable_buses:
        bus_num = bus[1:]
        for t in T:
            renewable_actual = month_data[t]['renewable'].get(bus_num, 0.0)
            model.addConstr(
                renewable_gen[(bus, t)] + renewable_curtail[(bus, t)] == renewable_actual
            )
    
    # DC潮流约束
    if scenario['include_dc_flow']:
        for line in lines_info:
            from_bus = line['from_bus']
            to_bus = line['to_bus']
            B_mw = line['B_mw']
            line_id = line['id']
            
            for t in T:
                # P = B * (theta_from - theta_to)
                model.addConstr(
                    flow[(line_id, t)] == B_mw * (theta[(from_bus, t)] - theta[(to_bus, t)]),
                    name=f"dc_flow_{line_id}_{t}"
                )
    
    # 功率平衡约束
    for bus in all_buses:
        bus_num = int(bus[1:])
        for t in T:
            # 发电
            gen_expr = gp.LinExpr()
            if bus in thermal_gen:
                gen_expr += thermal_gen[(bus, t)]
            if bus in hydro_gen:
                gen_expr += hydro_gen[(bus, t)]
            if bus in renewable_gen:
                gen_expr += renewable_gen[(bus, t)]
            
            # 负荷
            load_mw = month_data[t]['loads'].get(str(bus_num), 0.0)
            
            # 潮流净流出
            flow_out = gp.LinExpr()
            for line in lines_info:
                if line['from_bus'] == bus:
                    flow_out += flow[(line['id'], t)]
                elif line['to_bus'] == bus:
                    flow_out -= flow[(line['id'], t)]
            
            # 功率平衡：发电 = 负荷 - 切负荷 + 潮流流出
            model.addConstr(
                gen_expr == load_mw - load_shed[(bus, t)] + flow_out,
                name=f"power_balance_{bus}_{t}"
            )
    
    # 弃电硬约束
    if scenario['renewable_hard_constraint'] < 1.0:
        renewable_total = sum(
            month_data[t]['renewable'].get(bus[1:], 0.0)
            for t in T for bus in renewable_buses
        )
        curtailment_total = gp.quicksum(
            renewable_curtail[(bus, t)]
            for bus in renewable_buses for t in T
        )
        model.addConstr(
            curtailment_total <= scenario['renewable_hard_constraint'] * renewable_total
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
        print(f"  弃电: {curtail_val:8.0f} MWh")
        print(f"  切负荷: {load_shed_val:8.0f} MWh")
        results.append({
            'scenario': scenario['name'],
            'curtailment': curtail_val,
            'load_shed': load_shed_val
        })
    elif model.Status == GRB.INFEASIBLE:
        print(f"✗ INFEASIBLE")
        results.append({
            'scenario': scenario['name'],
            'curtailment': None,
            'load_shed': None
        })
    else:
        print(f"? Status: {model.Status}")
        results.append({
            'scenario': scenario['name'],
            'curtailment': None,
            'load_shed': None
        })

# ============ 总结 ============
print(f"\n{'='*80}")
print("总结")
print(f"{'='*80}")
for result in results:
    if result['curtailment'] is not None:
        print(f"{result['scenario']:50s}")
        print(f"  弃电: {result['curtailment']:8.0f} MWh, 切负荷: {result['load_shed']:8.0f} MWh")
    else:
        print(f"{result['scenario']:50s}: INFEASIBLE")
