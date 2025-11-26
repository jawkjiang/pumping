"""
关键问题：如果允许线路无限容量（移除容量约束），
系统是否仍然必然产生大量弃电？

这将告诉我们：
- 如果答案是"不会弃电了" → 纯粹是网络容量问题
- 如果答案是"仍然弃电" → 还有其他深层原因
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
print("关键诊断：线路容量是唯一的瓶颈吗？")
print("="*80)

# ============ 模型配置 ============
T = list(range(24))
model = gp.Model("test_unlimited_capacity")
model.setParam('OutputFlag', 1)

# ============ 数据准备 ============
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

# 计算平均负荷
avg_load_by_bus = {}
for t in range(24):
    for bus_id, load in day_data[t]['loads'].items():
        if bus_id not in avg_load_by_bus:
            avg_load_by_bus[bus_id] = 0
        avg_load_by_bus[bus_id] += load / 24

print(f"\n系统规模：")
print(f"  火电总容量: {sum(thermal_by_bus.values()):.0f} MW")
print(f"  水电总容量: {sum(hydro_by_bus.values()):.0f} MW")
print(f"  新能源容量: {sum(renewable_by_bus.values()):.0f} MW")
print(f"  平均总负荷: {sum(avg_load_by_bus.values()):.0f} MW")

# ============ 变量定义 ============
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

# ============ 约束 ============
# 1. 发电量上限
for (bus_id, t), var in thermal_gen.items():
    model.addConstr(var <= thermal_by_bus[bus_id], name=f"thermal_max_{bus_id}_t{t}")

for (bus_id, t), var in hydro_gen.items():
    model.addConstr(var <= hydro_by_bus[bus_id], name=f"hydro_max_{bus_id}_t{t}")

# 2. 新能源弃电约束
for (bus_id, t), var in renewable_gen.items():
    avail = renewable_by_bus[bus_id]
    model.addConstr(var + renewable_curtail[(bus_id, t)] == avail, name=f"ren_balance_{bus_id}_t{t}")

# 3. 功率平衡 - 关键约束
# gen - flow_out = load
all_nodes = set(list(thermal_by_bus.keys()) + list(hydro_by_bus.keys()) + 
                list(renewable_by_bus.keys()) + list(avg_load_by_bus.keys()))

for bus_id in all_nodes:
    for t in T:
        # 生成
        generation = 0
        if (bus_id, t) in thermal_gen:
            generation += thermal_gen[(bus_id, t)]
        if (bus_id, t) in hydro_gen:
            generation += hydro_gen[(bus_id, t)]
        if (bus_id, t) in renewable_gen:
            generation += renewable_gen[(bus_id, t)]
        
        # 潮流净流出
        net_flow_out = 0
        for line_id, line in sys_const['transmission_lines'].items():
            from_bus = str(line['from_bus'])
            to_bus = str(line['to_bus'])
            
            if from_bus == bus_id:
                net_flow_out += flow[(line_id, t)]
            elif to_bus == bus_id:
                net_flow_out -= flow[(line_id, t)]
        
        # 负荷
        load = float(avg_load_by_bus.get(bus_id, 0))
        actual_load = load
        if (bus_id, t) in load_shed:
            actual_load -= load_shed[(bus_id, t)]
        
        # 功率平衡
        model.addConstr(
            generation - net_flow_out == actual_load,
            name=f"balance_{bus_id}_t{t}"
        )

# 4. 【关键】NO线路容量约束！允许无限容量
# (我们完全跳过线路容量约束)

# 5. 目标函数：最小化弃电 + 切负荷
curtailment_penalty = gp.quicksum(renewable_curtail[(b,t)] for (b,t) in renewable_curtail)
load_shed_penalty = gp.quicksum(load_shed[(b,t)] for (b,t) in load_shed) * 10

model.setObjective(curtailment_penalty + load_shed_penalty, GRB.MINIMIZE)

model.update()

print(f"\n模型配置（无线路容量约束）：")
print(f"  变量数: {model.numVars}")
print(f"  约束数: {model.numConstrs}")
print(f"\n求解中...\n")

# ============ 求解 ============
model.optimize()

# ============ 分析结果 ============
print(f"\n{'='*80}")
print(f"求解状态: {['', 'OPTIMAL', 'SUBOPTIMAL', 'INFEASIBLE', 'UNBOUNDED', 'INF_OR_UNBD'][model.Status]}")
print(f"{'='*80}\n")

if model.Status == GRB.OPTIMAL:
    total_curtail = sum(renewable_curtail[(b,t)].X for (b,t) in renewable_curtail)
    total_load_shed = sum(load_shed[(b,t)].X for (b,t) in load_shed)
    
    print(f"结果：")
    print(f"  总弃电: {total_curtail:.1f} MWh")
    print(f"  总切负荷: {total_load_shed:.1f} MWh")
    print(f"  新能源总量: {sum(renewable_by_bus.values()) * 24:.1f} MWh")
    
    if total_curtail < 1:
        print("\n[ANSWER] If unlimited line capacity is allowed, curtailment is nearly ZERO!")
        print("  -> Network capacity is indeed the SOLE bottleneck")
    else:
        print(f"\n[ANSWER] Even with unlimited capacity, {total_curtail:.1f} MWh is still curtailed!")
        print("  -> There are other deeper reasons...")
        print("  -> Might be fundamental contradictions in power balance constraints")

elif model.Status == GRB.INFEASIBLE:
    print(f"[ANSWER] Model is INFEASIBLE!")
    print(f"  This means even WITHOUT line capacity constraints,")
    print(f"  the system is infeasible due to machine capacity + power balance alone!")
    print(f"  -> This points to a more fundamental issue...")
    
    # 计算IIS
    model.computeIIS()
    iis_constrs = [c for c in model.getConstrs() if c.IISConstr]
    print(f"\nInfeasible constraint sample (first 10):")
    for i, c in enumerate(iis_constrs[:10]):
        print(f"  {i+1}. {c.ConstrName}")

else:
    print(f"求解失败或未完成")

print(f"\n{'='*80}")
print(f"结论")
print(f"{'='*80}")
print(f"""
如果上面的结果是"弃电为零"：
  → 那线路容量100%是瓶颈，没有其他问题
  
如果上面的结果是"仍有弃电/不可行"：
  → 说明问题比线路容量更根本
  → 可能是系统本身的设计或约束组合问题
""")
