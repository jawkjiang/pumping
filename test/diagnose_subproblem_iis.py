"""
使用IIS诊断subproblem不可行的原因
"""
import numpy as np
import json
import gurobipy as gp
from gurobipy import GRB
from pathlib import Path
from psh_unit import PSHUnit, PSHUnitParameters
from power_components import (
    ThermalUnit, ThermalUnitParameters,
    HydroUnit, HydroUnitParameters,
    TransmissionLine, TransmissionLineParameters,
    PowerBus, PowerBusParameters
)

# 加载系统配置
preprocess_dir = Path("data/step1_preprocess_hunan")
const_files = list(preprocess_dir.glob("system_constants_hunan_*.json"))
system_constants_path = max(const_files, key=lambda p: p.stat().st_mtime)

with open(system_constants_path, 'r', encoding='utf-8') as f:
    system_constants = json.load(f)

# 加载典型日数据
typical_days_dir = Path("data/step1_preprocess_hunan/typical_days")
month_data = []
for month in range(1, 13):
    file_path = typical_days_dir / f"typical_day_month{month:02d}.json"
    with open(file_path, 'r', encoding='utf-8') as f:
        day_data = json.load(f)
    month_data.append(day_data)

print("=" * 80)
print("构建subproblem模型（无PSH），检查是否可行")
print("=" * 80)

# 创建模型
model = gp.Model("Subproblem_Test")
model.Params.OutputFlag = 1

T = range(24)
month_idx = 0
hour_data_list = month_data[month_idx]

# 创建基本组件
thermal_units = {}
hydro_units = {}
transmission_lines = {}
buses = {}

# 构建火电机组
thermal_data = system_constants['thermal_units']
for unit_id, params in thermal_data.items():
    bus_id = f"B{params['bus_id']}"
    thermal_units[unit_id] = ThermalUnit(
        ThermalUnitParameters(
            unit_id=unit_id,
            bus_id=bus_id,
            pmin_mw=params['pmin_mw'],
            pmax_mw=params['pmax_mw'],
            cost_coef=params['cost_coef'],
            ramp_up_mw=params['ramp_up_mw'],
            ramp_down_mw=params['ramp_down_mw']
        )
    )

# 构建水电机组
hydro_data = system_constants['hydro_units']
for unit_id, params in hydro_data.items():
    bus_id = f"B{params['bus_id']}"
    hydro_units[unit_id] = HydroUnit(
        HydroUnitParameters(
            unit_id=unit_id,
            bus_id=bus_id,
            pmin_mw=params['pmin_mw'],
            pmax_mw=params['pmax_mw'],
            daily_limit_mwh=params['daily_limit_mwh'],
            ramp_up_mw=params['ramp_up_mw'],
            ramp_down_mw=params['ramp_down_mw'],
            generation_cost=params['generation_cost']
        )
    )

# 构建输电线路
lines_data = system_constants['transmission_lines']
for line_id, params in lines_data.items():
    from_bus = f"B{params['from_bus']}"
    to_bus = f"B{params['to_bus']}"
    transmission_lines[line_id] = TransmissionLine(
        TransmissionLineParameters(
            line_id=line_id,
            from_bus=from_bus,
            to_bus=to_bus,
            reactance_pu=params['reactance_pu'],
            capacity_mw=params['capacity_mw']
        )
    )

# 构建母线
buses_data = system_constants['buses']
for bus_num, bus_info in buses_data.items():
    bus_id = f"B{bus_num}"
    is_ref = (int(bus_num) == 1)
    buses[bus_id] = PowerBus(
        PowerBusParameters(
            bus_id=bus_id,
            bus_type="slack" if is_ref else "PQ",
            base_voltage_kv=525.0,
            is_reference=is_ref
        )
    )

print(f"[OK] 创建了{len(thermal_units)}台火电、{len(hydro_units)}台水电、"
      f"{len(transmission_lines)}条线路、{len(buses)}个节点")

# 添加变量
print("\n[添加变量...]")
for thermal in thermal_units.values():
    thermal.add_variables(model, time_horizon=24)

for hydro in hydro_units.values():
    hydro.add_variables(model, time_horizon=24)

for line in transmission_lines.values():
    line.add_variables(model, time_horizon=24)

for bus in buses.values():
    bus.add_variables(model, time_horizon=24)

# 新能源变量
renewable_buses = set()
for hour_data in hour_data_list:
    renewable_buses.update(hour_data['renewable'].keys())

renewable_actual = {}
renewable_curtail = {}
for bus_num in renewable_buses:
    bus_id = f"B{bus_num}"
    renewable_actual[bus_id] = model.addVars(T, lb=0.0, name=f"renewable_actual_{bus_id}")
    renewable_curtail[bus_id] = model.addVars(T, lb=0.0, name=f"renewable_curtail_{bus_id}")

# 切负荷变量
load_shed = model.addVars(buses.keys(), T, lb=0.0, name="load_shed")

print(f"[OK] 创建了renewable变量（{len(renewable_buses)}个节点）")

# 添加约束
print("\n[添加约束...]")
for thermal in thermal_units.values():
    thermal.add_constraints(model, 24)

for hydro in hydro_units.values():
    hydro.add_constraints(model, 24)

# DC潮流约束
for line in transmission_lines.values():
    for t in T:
        theta_from = buses[line.params.from_bus].get_theta(t)
        theta_to = buses[line.params.to_bus].get_theta(t)
        line.add_flow_constraint(model, t, theta_from, theta_to, 1000.0)

# 新能源平衡约束
renewable_balance_count = 0
for t in T:
    for bus_num in renewable_buses:
        bus_id = f"B{bus_num}"
        renewable_gen = hour_data_list[t]['renewable'].get(str(bus_num), 0.0)
        model.addConstr(
            renewable_actual[bus_id][t] + renewable_curtail[bus_id][t] == renewable_gen,
            name=f"renewable_balance_{bus_id}_t{t}"
        )
        renewable_balance_count += 1

# 节点功率平衡约束
power_balance_count = 0
for t in T:
    hour_data = hour_data_list[t]
    
    for bus_id, bus in buses.items():
        bus_num = int(bus_id[1:])
        
        # 发电侧
        generation = gp.LinExpr()
        
        # 火电
        for thermal in thermal_units.values():
            if thermal.params.bus_id == bus_id:
                generation += thermal.get_power(t)
        
        # 水电
        for hydro in hydro_units.values():
            if hydro.params.bus_id == bus_id:
                generation += hydro.get_power(t)
        
        # 新能源
        if bus_id in renewable_actual:
            generation += renewable_actual[bus_id][t]
        
        # 负荷侧
        load_mw = hour_data['loads'].get(str(bus_num), 0.0)
        actual_load = load_mw - load_shed[bus_id, t]
        
        # 潮流净流出
        net_flow = gp.LinExpr()
        for line in transmission_lines.values():
            if line.params.from_bus == bus_id:
                net_flow += line.get_flow(t)
            elif line.params.to_bus == bus_id:
                net_flow -= line.get_flow(t)
        
        # 功率平衡
        model.addConstr(
            generation == actual_load + net_flow,
            name=f"power_balance_{bus_id}_t{t}"
        )
        power_balance_count += 1

print(f"[OK] 添加了{renewable_balance_count}个新能源平衡约束，{power_balance_count}个功率平衡约束")

# 目标函数
print("\n[设置目标函数...]")
thermal_cost = gp.quicksum(
    thermal.get_generation_cost(24) for thermal in thermal_units.values()
)

curtailment_penalty = gp.quicksum(
    renewable_curtail[bus_id][t]
    for bus_id in renewable_actual.keys() for t in T
) * 1000.0  # PENALTY_CURTAILMENT

load_shed_penalty = gp.quicksum(
    load_shed[bus_id, t] for bus_id in buses.keys() for t in T
) * 10000.0  # PENALTY_LOAD_SHED

total_cost = thermal_cost + curtailment_penalty + load_shed_penalty
print(f"目标函数成分:")
print(f"  - 火电成本")
print(f"  - 弃电惩罚: 1000元/MWh")
print(f"  - 切负荷惩罚: 10000元/MWh")

model.setObjective(total_cost, GRB.MINIMIZE)

# 同步模型
model.update()

# 求解
print("\n[求解...]")
model.optimize()

if model.Status == GRB.OPTIMAL:
    print("\n[SUCCESS] 模型可行！")
    print(f"最小成本: {model.ObjVal:,.2f} 元/天")
    
    # 计算负荷覆盖率
    total_load = sum(
        hour_data_list[t]['loads'].get(str(bus_num), 0.0)
        for t in T for bus_num in hour_data_list[t]['loads'].keys()
    )
    total_load_shed_val = sum(load_shed[bus_id, t].X for bus_id in buses.keys() for t in T)
    print(f"总负荷: {total_load:,.2f} MWh/天")
    print(f"切负荷: {total_load_shed_val:,.2f} MWh/天")
    print(f"供电可靠性: {(total_load - total_load_shed_val) / total_load * 100:.2f}%")
    
elif model.Status == GRB.INFEASIBLE:
    print("\n[INFEASIBLE] 模型不可行！")
    print("\n计算IIS（不可行子系统）...")
    model.computeIIS()
    
    # 输出不可行约束
    infeas_constrs = [c for c in model.getConstrs() if c.IISConstr]
    print(f"\n找到{len(infeas_constrs)}个不可行约束：")
    
    # 按类型分类
    power_balance_infeas = [c for c in infeas_constrs if 'power_balance' in c.ConstrName]
    renewable_balance_infeas = [c for c in infeas_constrs if 'renewable_balance' in c.ConstrName]
    thermal_infeas = [c for c in infeas_constrs if 'thermal' in c.ConstrName or 'pmax' in c.ConstrName]
    hydro_infeas = [c for c in infeas_constrs if 'hydro' in c.ConstrName or 'daily_limit' in c.ConstrName]
    line_infeas = [c for c in infeas_constrs if 'line_cap' in c.ConstrName]
    
    print(f"  功率平衡: {len(power_balance_infeas)}个")
    print(f"  新能源平衡: {len(renewable_balance_infeas)}个")
    print(f"  火电约束: {len(thermal_infeas)}个")
    print(f"  水电约束: {len(hydro_infeas)}个")
    print(f"  线路约束: {len(line_infeas)}个")
    
    # 输出前10个不可行约束的详细信息
    print("\n前10个不可行约束:")
    for c in infeas_constrs[:10]:
        print(f"  {c.ConstrName}")
