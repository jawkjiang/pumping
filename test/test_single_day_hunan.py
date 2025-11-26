"""
湖南电网单日优化测试脚本
用于验证电网模型的可行性，不进行Benders分解

测试内容：
1. 加载1月份典型日数据
2. 固定PSH容量（不优化选址定容）
3. 求解24小时调度问题
4. 检查约束可行性
"""

import numpy as np
import pandas as pd
import gurobipy as gp
from gurobipy import GRB
from pathlib import Path
import json

from power_components import (
    ThermalUnit, ThermalUnitParameters,
    HydroUnit, HydroUnitParameters,
    TransmissionLine, TransmissionLineParameters,
    PowerBus, PowerBusParameters
)
from psh_unit import PSHUnit, PSHUnitParameters


def load_system_data():
    """加载系统数据"""
    print("=" * 80)
    print("加载系统数据...")
    print("=" * 80)
    
    # 查找最新的系统常量文件
    preprocess_dir = Path("data/step1_preprocess_hunan")
    const_files = list(preprocess_dir.glob("system_constants_hunan_*.json"))
    if not const_files:
        raise FileNotFoundError("未找到系统常量文件")
    const_file = max(const_files, key=lambda p: p.stat().st_mtime)
    
    with open(const_file, 'r', encoding='utf-8') as f:
        constants = json.load(f)
    
    # 加载1月份典型日数据
    typical_day_file = preprocess_dir / "typical_days" / "typical_day_month01.json"
    with open(typical_day_file, 'r', encoding='utf-8') as f:
        day_data = json.load(f)
    
    print(f"✓ 系统常量: {const_file.name}")
    print(f"✓ 典型日数据: 1月份, {len(day_data)} 小时")
    print(f"✓ 火电机组: {len(constants['thermal_units'])} 台")
    print(f"✓ 水电机组: {len(constants['hydro_units'])} 台")
    print(f"✓ 已建抽蓄: {len(constants.get('existing_psh', {}))} 座")
    print(f"✓ 输电线路: {len(constants['transmission_lines'])} 条")
    print(f"✓ 节点数量: {len(constants['buses'])} 个\n")
    
    return constants, day_data


def build_components(constants):
    """构建系统组件"""
    print("构建系统组件...")
    
    thermal_units = {}
    hydro_units = {}
    existing_psh = {}
    transmission_lines = {}
    buses = {}
    
    # 火电机组
    for unit_id, params in constants['thermal_units'].items():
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
    
    # 水电机组
    for unit_id, params in constants['hydro_units'].items():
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
    
    # 已建抽蓄 - 容量为装机功率的6倍（满负荷运转6小时）
    for unit_id, params in constants.get('existing_psh', {}).items():
        bus_id = f"B{params['bus_id']}"
        power_mw = params['power_capacity_mw']
        # 容量为装机功率的6倍
        energy_mwh = power_mw * 6.0
        
        existing_psh[unit_id] = PSHUnit(
            PSHUnitParameters(
                unit_id=unit_id,
                bus_id=bus_id,
                min_power_capacity=power_mw,
                max_power_capacity=power_mw,
                min_energy_capacity=energy_mwh,
                max_energy_capacity=energy_mwh,
                charge_efficiency=params['efficiency'],
                discharge_efficiency=params['efficiency']
            )
        )
    
    # 输电线路
    for line_id, params in constants['transmission_lines'].items():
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
    
    # 节点
    reference_bus = 1
    for bus_num in constants['buses'].keys():
        bus_id = f"B{bus_num}"
        is_ref = (int(bus_num) == reference_bus)
        
        buses[bus_id] = PowerBus(
            PowerBusParameters(
                bus_id=bus_id,
                bus_type="slack" if is_ref else "PQ",
                base_voltage_kv=525.0,
                is_reference=is_ref
            )
        )
    
    print(f"✓ 组件构建完成")
    print(f"⚠️  已建抽蓄已禁用（用于测试）\n")
    
    return thermal_units, hydro_units, existing_psh, transmission_lines, buses


def solve_single_day(thermal_units, hydro_units, existing_psh, 
                     transmission_lines, buses, day_data):
    """求解单日调度优化"""
    print("=" * 80)
    print("求解单日调度优化问题...")
    print("=" * 80)
    
    model = gp.Model("SingleDay_Hunan_Test")
    model.Params.OutputFlag = 1
    model.Params.QCPDual = 1
    
    T = range(24)
    base_power_mva = 1000.0  # 湖南电网基准功率 1000 MVA
    
    # 惩罚系数
    PENALTY_CURTAILMENT = 50.0
    PENALTY_LOAD_SHED = 5000.0
    
    print("\n添加变量...")
    
    # 添加火电变量
    for thermal in thermal_units.values():
        thermal.add_variables(model, 24)
    
    # 添加水电变量
    for hydro in hydro_units.values():
        hydro.add_variables(model, 24)
    
    # 添加已建抽蓄变量
    for psh in existing_psh.values():
        psh.add_variables(
            model, 24, 
            is_master_problem=False,
            fixed_power_capacity=psh.params.max_power_capacity,
            fixed_energy_capacity=psh.params.max_energy_capacity
        )
    
    # 添加线路变量
    for line in transmission_lines.values():
        line.add_variables(model, 24)
    
    # 添加节点变量
    for bus in buses.values():
        bus.add_variables(model, 24)
    
    # 新能源变量
    renewable_buses = set()
    for hour_data in day_data:
        renewable_buses.update(hour_data['renewable'].keys())
    
    renewable_actual = {}
    renewable_curtail = {}
    for bus_num in renewable_buses:
        bus_id = f"B{bus_num}"
        renewable_actual[bus_id] = model.addVars(T, lb=0.0, name=f"renewable_actual_{bus_id}")
        renewable_curtail[bus_id] = model.addVars(T, lb=0.0, name=f"renewable_curtail_{bus_id}")
    
    # 切负荷变量
    load_shed = model.addVars(buses.keys(), T, lb=0.0, name="load_shed")
    
    print("✓ 变量添加完成")
    print("\n添加约束...")
    
    # 机组约束
    for thermal in thermal_units.values():
        thermal.add_constraints(model, 24)
    
    for hydro in hydro_units.values():
        hydro.add_constraints(model, 24)
    
    # 已建抽蓄约束
    for psh in existing_psh.values():
        psh.add_constraints(model, 24, is_master_problem=False)
    
    # DC潮流约束
    for line in transmission_lines.values():
        for t in T:
            theta_from = buses[line.params.from_bus].get_theta(t)
            theta_to = buses[line.params.to_bus].get_theta(t)
            line.add_flow_constraint(model, t, theta_from, theta_to, base_power_mva)
    
    # 新能源平衡
        for t in T:
            for bus_num in renewable_buses:
                bus_id = f"B{bus_num}"
                # JSON键是字符串
                renewable_gen = day_data[t]['renewable'].get(str(bus_num), 0.0)
                model.addConstr(
                    renewable_actual[bus_id][t] + renewable_curtail[bus_id][t] == renewable_gen,
                    name=f"renewable_balance_{bus_id}_t{t}"
                )
    
    # 节点功率平衡
    print("添加节点功率平衡约束...")
    balance_count = 0
    for t in T:
        hour_data = day_data[t]
        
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
            
            # 已建PSH
            for psh in existing_psh.values():
                if psh.params.bus_id == bus_id:
                    generation += psh.get_net_injection(t)
            
            # 新能源
            if bus_id in renewable_actual:
                generation += renewable_actual[bus_id][t]
            
            # 负荷侧
            # 注意：JSON中的键是字符串，需要转换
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
            balance_count += 1
            
            # 调试：打印前几个节点的负荷信息
            if t == 0 and bus_num <= 5:
                print(f"  [DEBUG] Bus {bus_num}: load={load_mw:.2f} MW")
    
    print(f"✓ 节点功率平衡约束添加完成 (共 {balance_count} 个约束，应为 {24 * len(buses)})")
    
    # 全局约束
    print("添加全局约束...")
    
    # 1. 可再生能源利用率 ≥ 50%
    renewable_total = sum(
        day_data[t]['renewable'].get(bus_num, 0.0)
        for t in T for bus_num in renewable_buses
    )
    
    if renewable_total > 0:
        curtailment_total = gp.quicksum(
            renewable_curtail[bus_id][t]
            for bus_id in renewable_curtail.keys() for t in T
        )
        
        model.addConstr(
            curtailment_total <= 1 * renewable_total,
            name="renewable_utilization_50pct"
        )
    
    # 2. 切负荷 ≤ 30%
    total_load = sum(
        day_data[t]['loads'].get(bus_num, 0.0)
        for t in T for bus_num in day_data[t]['loads'].keys()
    )
    
    load_shed_total = gp.quicksum(
        load_shed[bus_id, t] for bus_id in buses.keys() for t in T
    )
    
    model.addConstr(
        load_shed_total <= 0.3 * total_load,
        name="load_shed_limit_30pct"
    )
    
    # 3. 线路容量：110%（允许过载）
    for line in transmission_lines.values():
        for t in T:
            flow = line.get_flow(t)
            capacity = line.params.capacity_mw * 1.1
            model.addConstr(flow <= capacity, name=f"line_cap_pos_{line.params.line_id}_t{t}")
            model.addConstr(flow >= -capacity, name=f"line_cap_neg_{line.params.line_id}_t{t}")
    
    print("✓ 全局约束添加完成")
    
    # 目标函数
    print("\n构建目标函数...")
    
    thermal_cost = gp.quicksum(
        thermal.get_generation_cost(24) for thermal in thermal_units.values()
    )
    
    curtailment_penalty = gp.quicksum(
        renewable_curtail[bus_id][t]
        for bus_id in renewable_curtail.keys() for t in T
    ) * PENALTY_CURTAILMENT
    
    load_shed_penalty = load_shed_total * PENALTY_LOAD_SHED
    
    total_cost = thermal_cost + curtailment_penalty + load_shed_penalty
    model.setObjective(total_cost, GRB.MINIMIZE)
    
    print("✓ 目标函数构建完成")
    
    # 求解
    print("\n" + "=" * 80)
    print("开始求解...")
    print("=" * 80 + "\n")
    
    model.optimize()
    
    # 结果分析
    print("\n" + "=" * 80)
    print("求解结果")
    print("=" * 80)
    
    if model.Status == GRB.OPTIMAL:
        print("✓ 模型可行且最优！")
        print(f"\n总成本: {model.ObjVal:,.2f} 元/日")
        print(f"  火电成本: {thermal_cost.getValue():,.2f} 元")
        print(f"  弃电惩罚: {curtailment_penalty.getValue():,.2f} 元")
        print(f"  切负荷惩罚: {load_shed_penalty.getValue():,.2f} 元")
        
        # 统计信息
        print(f"\n系统运行统计:")
        
        # 火电出力
        thermal_output = sum(
            thermal.vars['power'][t].X 
            for thermal in thermal_units.values() for t in T
        )
        print(f"  火电总发电: {thermal_output:,.2f} MWh")
        
        # 水电出力
        hydro_output = sum(
            hydro.vars['power'][t].X 
            for hydro in hydro_units.values() for t in T
        )
        print(f"  水电总发电: {hydro_output:,.2f} MWh")
        
        # 新能源
        renewable_used = sum(
            renewable_actual[bus_id][t].X
            for bus_id in renewable_actual.keys() for t in T
        )
        renewable_curtailed = sum(
            renewable_curtail[bus_id][t].X
            for bus_id in renewable_curtail.keys() for t in T
        )
        print(f"  新能源利用: {renewable_used:,.2f} MWh")
        print(f"  新能源弃电: {renewable_curtailed:,.2f} MWh ({renewable_curtailed/renewable_total*100:.1f}%)")
        
        # 切负荷
        total_shed = sum(
            load_shed[bus_id, t].X 
            for bus_id in buses.keys() for t in T
        )
        print(f"  总负荷: {total_load:,.2f} MWh")
        print(f"  切负荷: {total_shed:,.2f} MWh ({total_shed/total_load*100:.1f}% if total_load > 0 else 0.0)")
        
        # 线路负载
        max_loading = 0.0
        max_loaded_line = None
        for line in transmission_lines.values():
            for t in T:
                loading = abs(line.vars['flow'][t].X) / line.params.capacity_mw
                if loading > max_loading:
                    max_loading = loading
                    max_loaded_line = line.params.line_id
        print(f"  最大线路负载率: {max_loading*100:.1f}% (线路 {max_loaded_line})")
        
        return True, model
        
    elif model.Status == GRB.INFEASIBLE:
        print("✗ 模型不可行！")
        print("\n计算IIS...")
        model.computeIIS()
        
        infeas_constrs = [(c.ConstrName, c) for c in model.getConstrs() if c.IISConstr]
        print(f"不可行约束数量: {len(infeas_constrs)}")
        
        print("\n不可行约束列表（前20个）:")
        for name, c in infeas_constrs[:20]:
            print(f"  - {name}")
        
        return False, model
    
    else:
        print(f"✗ 求解状态异常: {model.Status}")
        return False, model


def main():
    """主函数"""
    print("\n" + "🔬 " * 20)
    print("湖南电网单日优化测试")
    print("🔬 " * 20 + "\n")
    
    # 加载数据
    constants, day_data = load_system_data()
    
    # 构建组件
    thermal_units, hydro_units, existing_psh, transmission_lines, buses = \
        build_components(constants)
    
    # 求解单日优化
    feasible, model = solve_single_day(
        thermal_units, hydro_units, existing_psh,
        transmission_lines, buses, day_data
    )
    
    if feasible:
        print("\n" + "✅ " * 20)
        print("电网模型验证通过！可以进行Benders分解优化")
        print("✅ " * 20 + "\n")
    else:
        print("\n" + "❌ " * 20)
        print("电网模型存在问题，需要检查数据或约束设置")
        print("❌ " * 20 + "\n")


if __name__ == "__main__":
    main()
