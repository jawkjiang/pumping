#!/usr/bin/env python
# -*- coding: utf-8 -*-
"""
分析 test_basic_feasibility 的详细结果
"""

import pandas as pd
import numpy as np
from pyomo.environ import *

def analyze_scenario(scenario_day=187):
    """
    重新求解并详细分析结果
    """
    
    # 1. 读取系统数据
    excel_file = 'PSP_Input.xlsx'
    
    df_gen = pd.read_excel(excel_file, sheet_name='GENDATA')
    gen_data = {
        'Pmax': df_gen['PMAX'].tolist(),
        'Pmin': df_gen['PMIN'].tolist(),
        'cost': df_gen['B'].tolist()
    }
    
    df_hyd = pd.read_excel(excel_file, sheet_name='HYDDATA')
    hyd_data = {
        'Pmax': df_hyd['PMAX'].tolist(),
        'Pmin': df_hyd['PMIN'].tolist(),
        'daily_limit': df_hyd['B'].tolist()
    }
    
    df_line = pd.read_excel(excel_file, sheet_name='LineData')
    line_data = {
        (f"B{int(row['From'])}", f"B{int(row['To'])}"): {
            'reactance': row['X'],
            'limit': row['LIMIT']
        } for _, row in df_line.iterrows()
    }
    
    gen_bus_map = {'G1': 'B1', 'G2': 'B2', 'G3': 'B6', 'G4': 'B6'}
    hyd_bus_map = {'H1': 'B3', 'H2': 'B4'}
    load_bus_map = {'B3': 0.5, 'B4': 0.5}
    pv_bus_map = {'PV1': 'B2'}
    wt_bus_map = {'WT1': 'B5'}
    
    # 2. 读取场景数据
    df_load = pd.read_csv('load.csv', sep=';')
    start_idx = (scenario_day - 1) * 24
    end_idx = start_idx + 24
    scenario_load = df_load.iloc[start_idx:end_idx, 1].values
    
    df_wind = pd.read_csv('wind.csv', sep=';')
    scenario_wind = df_wind.iloc[start_idx:end_idx, 1].values
    
    df_pv = pd.read_csv('pv.csv', sep=';')
    scenario_pv = df_pv.iloc[start_idx:end_idx, 1].values
    
    # 3. 构建模型（简化版，聚焦问题）
    m = ConcreteModel()
    
    m.G = RangeSet(1, len(gen_data['Pmax']))
    m.H = RangeSet(1, len(hyd_data['Pmax']))
    m.T = RangeSet(1, 24)
    m.BUS = Set(initialize=['B1', 'B2', 'B3', 'B4', 'B5', 'B6'])
    m.LINES = Set(initialize=list(line_data.keys()))
    
    m.P_gen = Var(m.G, m.T, bounds=(0, None))
    m.P_hyd = Var(m.H, m.T, bounds=(0, None))
    m.Wind_Curtail = Var(m.T, bounds=(0, None))
    m.PV_Curtail = Var(m.T, bounds=(0, None))
    m.Load_Shed = Var(m.BUS, m.T, bounds=(0, None))
    m.DELTA = Var(m.BUS, m.T, bounds=(-3.14159, 3.14159))
    m.Pij = Var(m.LINES, m.T, bounds=(None, None))
    
    # 约束
    def gen_capacity_rule(model, g, t):
        return (gen_data['Pmin'][g-1], model.P_gen[g, t], gen_data['Pmax'][g-1])
    m.Gen_Capacity = Constraint(m.G, m.T, rule=gen_capacity_rule)
    
    def hyd_capacity_rule(model, h, t):
        return (hyd_data['Pmin'][h-1], model.P_hyd[h, t], hyd_data['Pmax'][h-1])
    m.Hyd_Capacity = Constraint(m.H, m.T, rule=hyd_capacity_rule)
    
    def hyd_daily_limit_rule(model, h):
        return sum(model.P_hyd[h, t] for t in model.T) <= hyd_data['daily_limit'][h-1]
    m.Hyd_Daily_Limit = Constraint(m.H, rule=hyd_daily_limit_rule)
    
    def wind_curtail_rule(model, t):
        return model.Wind_Curtail[t] <= scenario_wind[t-1]
    m.Wind_Curtail_Limit = Constraint(m.T, rule=wind_curtail_rule)
    
    def pv_curtail_rule(model, t):
        return model.PV_Curtail[t] <= scenario_pv[t-1]
    m.PV_Curtail_Limit = Constraint(m.T, rule=pv_curtail_rule)
    
    def dc_flow_rule(model, from_bus, to_bus, t):
        line = (from_bus, to_bus)
        X = line_data[line]['reactance']
        return model.Pij[line, t] == (model.DELTA[from_bus, t] - model.DELTA[to_bus, t]) / X
    m.DC_Flow = Constraint(m.LINES, m.T, rule=dc_flow_rule)
    
    def line_limit_rule(model, from_bus, to_bus, t):
        line = (from_bus, to_bus)
        limit = line_data[line]['limit']
        return (-limit, model.Pij[line, t], limit)
    m.Line_Limit = Constraint(m.LINES, m.T, rule=line_limit_rule)
    
    def ref_bus_rule(model, t):
        return model.DELTA['B1', t] == 0
    m.Ref_Bus = Constraint(m.T, rule=ref_bus_rule)
    
    def nodal_power_balance_rule(model, b, t):
        # 注入功率
        injection = 0
        
        # 火电
        for i, (gen_id, bus) in enumerate(gen_bus_map.items(), 1):
            if bus == b:
                injection += model.P_gen[i, t]
        
        # 水电
        for i, (hyd_id, bus) in enumerate(hyd_bus_map.items(), 1):
            if bus == b:
                injection += model.P_hyd[i, t]
        
        # 新能源
        if pv_bus_map['PV1'] == b:
            injection += scenario_pv[t-1] - model.PV_Curtail[t]
        if wt_bus_map['WT1'] == b:
            injection += scenario_wind[t-1] - model.Wind_Curtail[t]
        
        # 负荷
        load = scenario_load[t-1] * load_bus_map.get(b, 0) - model.Load_Shed[b, t]
        
        # 净潮流流出 = 流出 - 流入
        net_flow_out = sum(model.Pij[line, t] for line in model.LINES if line[0] == b) - \
                       sum(model.Pij[line, t] for line in model.LINES if line[1] == b)
        
        return injection == load + net_flow_out
    m.Nodal_Balance = Constraint(m.BUS, m.T, rule=nodal_power_balance_rule)
    
    # 目标函数
    def objective_rule(model):
        load_shed_penalty = sum(model.Load_Shed[b, t] for b in model.BUS for t in model.T) * 10000
        gen_cost = sum(gen_data['cost'][g-1] * model.P_gen[g, t] for g in model.G for t in model.T)
        curtail_penalty = sum(model.Wind_Curtail[t] + model.PV_Curtail[t] for t in model.T) * 10
        return load_shed_penalty + gen_cost + curtail_penalty
    m.Objective = Objective(rule=objective_rule, sense=minimize)
    
    # 4. 求解
    print("求解模型...")
    solver = SolverFactory('gurobi')
    results = solver.solve(m, tee=False)
    
    if results.solver.termination_condition != TerminationCondition.optimal:
        print("❌ 模型无最优解")
        return
    
    print("\n" + "="*80)
    print("详细结果分析")
    print("="*80)
    
    # 5. 分析各机组的实际出力
    print("\n【火电机组出力统计】")
    for g in m.G:
        hourly_output = [value(m.P_gen[g, t]) for t in m.T]
        total = sum(hourly_output)
        avg = np.mean(hourly_output)
        max_val = max(hourly_output)
        capacity = gen_data['Pmax'][g-1]
        utilization = (total / (capacity * 24)) * 100
        
        print(f"\nG{g} (容量 {capacity} MW, 成本 {gen_data['cost'][g-1]} 元/MWh):")
        print(f"  日发电量: {total:.1f} MWh")
        print(f"  容量系数: {utilization:.1f}%")
        print(f"  平均出力: {avg:.1f} MW (峰值 {max_val:.1f} MW)")
        
        # 找出为什么没有满发
        if utilization < 50:
            print(f"  ⚠️  容量系数过低！检查该机组所在节点 {gen_bus_map[f'G{g}']} 是否受网络约束")
    
    print("\n\n【水电机组出力统计】")
    for h in m.H:
        hourly_output = [value(m.P_hyd[h, t]) for t in m.T]
        total = sum(hourly_output)
        limit = hyd_data['daily_limit'][h-1]
        usage_pct = (total / limit) * 100
        
        print(f"\nH{h} (容量 {hyd_data['Pmax'][h-1]} MW, 日限额 {limit} MWh):")
        print(f"  日发电量: {total:.1f} MWh ({usage_pct:.1f}%)")
    
    print("\n\n【切负荷统计】")
    total_shed = 0
    for t in m.T:
        hourly_shed = sum(value(m.Load_Shed[b, t]) for b in m.BUS)
        if hourly_shed > 0.01:
            total_shed += hourly_shed
            load_t = scenario_load[t-1]
            print(f"T{t:02d}: 切负荷 {hourly_shed:.1f} MW / 负荷 {load_t:.1f} MW ({hourly_shed/load_t*100:.1f}%)")
    
    print(f"\n日总切负荷: {total_shed:.1f} MWh")
    
    print("\n\n【关键线路潮流统计】")
    print("(检查是否有线路接近或达到限额)")
    for line in m.LINES:
        limit = line_data[line]['limit']
        max_flow = max(abs(value(m.Pij[line, t])) for t in m.T)
        max_utilization = (max_flow / limit) * 100
        
        if max_utilization > 80 or limit < 2000:  # 重点关注小容量线路
            avg_flow = np.mean([abs(value(m.Pij[line, t])) for t in m.T])
            print(f"\nL{line}: 限额 {limit} MW")
            print(f"  最大流量: {max_flow:.1f} MW ({max_utilization:.1f}%)")
            print(f"  平均流量: {avg_flow:.1f} MW")
            
            if max_utilization > 95:
                print(f"  ⚠️  该线路是瓶颈！")

if __name__ == "__main__":
    analyze_scenario(187)
