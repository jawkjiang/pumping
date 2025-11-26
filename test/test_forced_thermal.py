"""
简化诊断：为什么系统中存在大量弃电？

假设：如果火电必须完全补足负荷，系统会不可行。
目标：找出不可行的原因 - 是线路容量、是机组出力上限还是别的

方法：创建一个最小化的单日模型，只考虑一个典型日，
强制新能源不弃电（renewable = renewable_available），
看会违背什么约束。
"""

import json
import numpy as np
import gurobipy as gp
from gurobipy import GRB
from pathlib import Path
import warnings
warnings.filterwarnings('ignore')

# 加载数据
with open('data/step1_preprocess_hunan/typical_days/typical_day_month07.json', 'r', encoding='utf-8') as f:
    day_data = json.load(f)

with open('data/step1_preprocess_hunan/system_constants_hunan_20251121_124825.json', 'r', encoding='utf-8') as f:
    system_constants = json.load(f)

print("="*80)
print("诊断场景7（7月）：强制新能源全部发电（不弃电），看系统会怎样")
print("="*80)

# 检查7月的新能源总量
renewable_data = {}
for t in range(24):
    renewable_data[t] = day_data[t]['renewable']

print(f"\n7月新能源数据（前5小时）:")
for t in range(5):
    print(f"  Hour {t}: {renewable_data[t]}")

total_renewable = sum(sum(renewable_data[t].values()) for t in range(24))
print(f"\n7月新能源总量: {total_renewable:.1f} MWh")

# 检查负荷
load_data = {}
for t in range(24):
    load_data[t] = day_data[t]['loads']

total_load = sum(sum(load_data[t].values()) for t in range(24))
print(f"7月负荷总量: {total_load:.1f} MWh")

# 检查外受电
print(f"\nBus 11, 81, 86 可能有外受电（从system_constants查看）")
buses = system_constants.get('buses', {})
for bus_id in ['11', '81', '86']:
    if bus_id in buses:
        print(f"  Bus {bus_id}: {buses[bus_id]}")

# 创建简化模型
print(f"\n{'='*80}")
print("建立优化模型...")
print(f"{'='*80}\n")

model = gp.Model("diagnose_forced_renewable")
model.setParam('OutputFlag', 1)

T = list(range(24))
epsilon = 1e-4

# ============ 收集所有节点和元件信息 ============
thermal_units = {}  # bus_id -> max_capacity
hydro_units = {}
transmission_lines = []  # (from_bus, to_bus, capacity)
psh_units = {}

# 解析火电机组
for unit_id, unit in system_constants.get('thermal_units', {}).items():
    bus_id = str(unit['bus_id'])
    if bus_id not in thermal_units:
        thermal_units[bus_id] = 0
    thermal_units[bus_id] += unit['pmax_mw']

# 解析水电
for unit_id, unit in system_constants.get('hydro_units', {}).items():
    bus_id = str(unit['bus_id'])
    if bus_id not in hydro_units:
        hydro_units[bus_id] = 0
    hydro_units[bus_id] += unit['pmax_mw']

# 解析抽蓄
for unit_id, unit in system_constants.get('psh_units', {}).items():
    bus_id = str(unit['bus_id'])
    psh_units[bus_id] = {
        'discharge_max': unit.get('pmax_discharge_mw', 1000),
        'pump_max': unit.get('pmax_pump_mw', 1000),
        'energy_cap': unit.get('energy_capacity_mwh', 4800)
    }

# 解析线路
for line_id, line in system_constants.get('transmission_lines', {}).items():
    from_bus = str(line['from_bus'])
    to_bus = str(line['to_bus'])
    capacity = line['capacity_mw']
    transmission_lines.append({
        'from': from_bus,
        'to': to_bus,
        'capacity': capacity
    })

print(f"系统信息:")
print(f"  火电站点数: {len(thermal_units)}, 总容量: {sum(thermal_units.values()):.0f} MW")
print(f"  水电站点数: {len(hydro_units)}, 总容量: {sum(hydro_units.values()):.0f} MW")
print(f"  抽蓄站点数: {len(psh_units)}")
print(f"  线路数: {len(transmission_lines)}")

# ============ 变量定义 ============
# 发电
thermal_gen = {}  # (bus_id, t) -> var
hydro_gen = {}
psh_gen = {}  # (bus_id, t) -> var
psh_pump = {}
renewable_gen = {}  # (bus_id, t) -> var
renewable_available = {}  # (bus_id, t) -> constant

# 潮流
flow = {}  # (line_idx, t) -> var

# 负荷
load_shed = {}  # (bus_id, t) -> var

for bus_id in thermal_units.keys():
    for t in T:
        thermal_gen[(bus_id, t)] = model.addVar(lb=0, name=f"thermal_{bus_id}_t{t}")

for bus_id in hydro_units.keys():
    for t in T:
        hydro_gen[(bus_id, t)] = model.addVar(lb=0, name=f"hydro_{bus_id}_t{t}")

for bus_id in psh_units.keys():
    for t in T:
        psh_gen[(bus_id, t)] = model.addVar(lb=0, name=f"psh_gen_{bus_id}_t{t}")
        psh_pump[(bus_id, t)] = model.addVar(lb=0, name=f"psh_pump_{bus_id}_t{t}")

for bus_id in renewable_data[0].keys():
    for t in T:
        renewable_available[(bus_id, t)] = renewable_data[t][bus_id]
        renewable_gen[(bus_id, t)] = model.addVar(lb=0, name=f"renewable_gen_{bus_id}_t{t}")

for line_idx, line in enumerate(transmission_lines):
    for t in T:
        flow[(line_idx, t)] = model.addVar(lb=-GRB.INFINITY, name=f"flow_line{line_idx}_t{t}")

for bus_id in load_data[0].keys():
    for t in T:
        load_shed[(bus_id, t)] = model.addVar(lb=0, name=f"load_shed_{bus_id}_t{t}")

model.update()

# ============ 约束 ============
# 1. 发电量范围
for (bus_id, t), var in thermal_gen.items():
    model.addConstr(var <= thermal_units[bus_id], name=f"thermal_max_{bus_id}_t{t}")

for (bus_id, t), var in hydro_gen.items():
    model.addConstr(var <= hydro_units[bus_id], name=f"hydro_max_{bus_id}_t{t}")

for (bus_id, t), var in psh_gen.items():
    model.addConstr(var <= psh_units[bus_id]['discharge_max'], name=f"psh_discharge_max_{bus_id}_t{t}")

for (bus_id, t), var in psh_pump.items():
    model.addConstr(var <= psh_units[bus_id]['pump_max'], name=f"psh_pump_max_{bus_id}_t{t}")

# 2. 新能源 - 关键约束：强制所有新能源都发电（不弃电！）
for (bus_id, t), var in renewable_gen.items():
    avail = renewable_available[(bus_id, t)]
    model.addConstr(var == avail, name=f"renewable_force_full_{bus_id}_t{t}")

# 3. 线路容量
for line_idx, line in enumerate(transmission_lines):
    for t in T:
        capacity = line['capacity'] * 0.99  # 允许1%过载
        model.addConstr(flow[(line_idx, t)] <= capacity, name=f"flow_pos_{line_idx}_t{t}")
        model.addConstr(flow[(line_idx, t)] >= -capacity, name=f"flow_neg_{line_idx}_t{t}")

# 4. 功率平衡 - 这是关键！
# 对每个有负荷的节点：生成 + 流入 = 负荷 + 流出
all_nodes = set()
for t in T:
    all_nodes.update(load_data[t].keys())
    all_nodes.update(renewable_data[t].keys())

for bus_id in all_nodes:
    for t in T:
        # 生成
        generation = 0
        if (bus_id, t) in thermal_gen:
            generation += thermal_gen[(bus_id, t)]
        if (bus_id, t) in hydro_gen:
            generation += hydro_gen[(bus_id, t)]
        if (bus_id, t) in psh_gen:
            generation += psh_gen[(bus_id, t)] - psh_pump[(bus_id, t)]
        if (bus_id, t) in renewable_gen:
            generation += renewable_gen[(bus_id, t)]
        
        # 潮流净流出
        net_flow_out = 0
        for line_idx, line in enumerate(transmission_lines):
            if line['from'] == bus_id:
                net_flow_out += flow[(line_idx, t)]
            elif line['to'] == bus_id:
                net_flow_out -= flow[(line_idx, t)]
        
        # 负荷
        load = load_data[t].get(bus_id, 0)
        actual_load = load
        if (bus_id, t) in load_shed:
            actual_load -= load_shed[(bus_id, t)]
        
        # 功率平衡
        model.addConstr(
            generation - net_flow_out == actual_load,
            name=f"balance_{bus_id}_t{t}"
        )

model.update()

print(f"\n模型规模:")
print(f"  变量数: {model.numVars}")
print(f"  约束数: {model.numConstrs}\n")

# ============ 求解 ============
print("开始求解...")
model.optimize()

# ============ 分析结果 ============
print(f"\n{'='*80}")
print(f"求解状态: {['','optimal','suboptimal','infeasible','unbounded','inforunbd','notloaded'][model.Status]}")
print(f"{'='*80}\n")

if model.Status == GRB.OPTIMAL:
    print("✓ 模型可行！")
    print(f"  目标函数值: {model.ObjVal:.2e}")
    
    # 分析发电量
    total_thermal = sum(thermal_gen[(b,t)].X for (b,t) in thermal_gen)
    total_hydro = sum(hydro_gen[(b,t)].X for (b,t) in hydro_gen)
    total_renewable = sum(renewable_gen[(b,t)].X for (b,t) in renewable_gen)
    total_psh_gen = sum(psh_gen[(b,t)].X for (b,t) in psh_gen)
    total_psh_pump = sum(psh_pump[(b,t)].X for (b,t) in psh_pump)
    
    print(f"\n发电总量:")
    print(f"  火电: {total_thermal:.1f} MWh")
    print(f"  水电: {total_hydro:.1f} MWh")
    print(f"  新能源: {total_renewable:.1f} MWh")
    print(f"  抽蓄放电: {total_psh_gen:.1f} MWh")
    print(f"  抽蓄抽水: {total_psh_pump:.1f} MWh")
    
    total_shed = sum(load_shed[(b,t)].X for (b,t) in load_shed if load_shed[(b,t)].X > epsilon)
    print(f"\n切负荷总量: {total_shed:.1f} MWh")
    
elif model.Status == GRB.INFEASIBLE:
    print("✗ 模型不可行！这就是为什么必然存在弃电！")
    print("\n计算IIS（不可行约束集合）...\n")
    
    model.computeIIS()
    
    # 分析违背的约束
    iis_constrs = [c for c in model.getConstrs() if c.IISConstr]
    
    print(f"违背约束总数: {len(iis_constrs)}\n")
    
    # 分类统计
    violation_types = {}
    for constr in iis_constrs:
        name = constr.ConstrName
        if 'flow' in name:
            constr_type = 'LINE_CAPACITY'
        elif 'balance' in name:
            constr_type = 'POWER_BALANCE'
        elif 'thermal_max' in name:
            constr_type = 'THERMAL_MAX'
        elif 'hydro_max' in name:
            constr_type = 'HYDRO_MAX'
        elif 'psh' in name:
            constr_type = 'PSH_CONSTRAINT'
        else:
            constr_type = 'OTHER'
        
        if constr_type not in violation_types:
            violation_types[constr_type] = []
        violation_types[constr_type].append(name)
    
    print("违背约束分类统计:")
    for constr_type in sorted(violation_types.keys(), key=lambda x: -len(violation_types[x])):
        count = len(violation_types[constr_type])
        print(f"\n  {constr_type}: {count}个")
        if count <= 10:
            for name in sorted(set(violation_types[constr_type]))[:10]:
                print(f"    - {name}")
        else:
            for name in sorted(set(violation_types[constr_type]))[:5]:
                print(f"    - {name}")
            print(f"    ... 还有 {count-5} 个")

else:
    print(f"✗ 求解失败: {['','optimal','suboptimal','infeasible','unbounded','inforunbd','notloaded'][model.Status]}")
