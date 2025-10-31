#!/usr/bin/env python
# -*- coding: utf-8 -*-
"""
诊断为什么 G1 和 G4 无法发电
强制它们发电，看看会违反什么约束
"""

import pandas as pd
import numpy as np
from pyomo.environ import *

scenario_day = 187

# 读取数据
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

df_load = pd.read_csv('load.csv', sep=';')
start_idx = (scenario_day - 1) * 24
end_idx = start_idx + 24
scenario_load = df_load.iloc[start_idx:end_idx, 1].values

df_wind = pd.read_csv('wind.csv', sep=';')
scenario_wind = df_wind.iloc[start_idx:end_idx, 1].values

df_pv = pd.read_csv('pv.csv', sep=';')
scenario_pv = df_pv.iloc[start_idx:end_idx, 1].values

# 构建模型
m = ConcreteModel()

m.T = RangeSet(1, 24)
m.G = RangeSet(1, len(gen_data['Pmax']))
m.H = RangeSet(1, len(hyd_data['Pmax']))
m.BUS = Set(initialize=[f'B{i+1}' for i in range(6)])
m.LINES = Set(initialize=line_data.keys(), dimen=2)

m.P_gen = Var(m.G, m.T, domain=NonNegativeReals, bounds=lambda m, g, t: (gen_data['Pmin'][g-1], gen_data['Pmax'][g-1]))
m.P_hyd = Var(m.H, m.T, domain=NonNegativeReals, bounds=lambda m, h, t: (0, hyd_data['Pmax'][h-1]))
m.Load_Shed = Var(m.BUS, m.T, domain=NonNegativeReals)
m.Wind_Curtail = Var(m.T, domain=NonNegativeReals, bounds=lambda m, t: (0, scenario_wind[t-1]))
m.PV_Curtail = Var(m.T, domain=NonNegativeReals, bounds=lambda m, t: (0, scenario_pv[t-1]))
m.DELTA = Var(m.BUS, m.T, domain=Reals, bounds=(-np.pi, np.pi))
m.Pij = Var(m.LINES, m.T, domain=Reals)

for t in m.T:
    m.DELTA['B1', t].fix(0)

# **关键修改：强制 G1 必须发电（至少1000 MW）**
print("=" * 80)
print("诊断测试：强制 G1 (B1节点) 在峰值时段发电至少 1000 MW")
print("=" * 80)
for t in [21, 22, 23]:  # 峰值时段
    m.P_gen[1, t].setlb(1000)

def nodal_power_balance_rule(model, b, t):
    gen_in = sum(model.P_gen[g, t] for g in model.G if gen_bus_map[f'G{g}'] == b)
    hyd_in = sum(model.P_hyd[h, t] for h in model.H if hyd_bus_map[f'H{h}'] == b)
    pv_in = (scenario_pv[t-1] - model.PV_Curtail[t]) if pv_bus_map['PV1'] == b else 0
    wt_in = (scenario_wind[t-1] - model.Wind_Curtail[t]) if wt_bus_map['WT1'] == b else 0
    load_out = scenario_load[t-1] * load_bus_map.get(b, 0)
    flow_out = sum(model.Pij[b, j, t] for j in model.BUS if (b, j) in model.LINES)
    flow_in = sum(model.Pij[j, b, t] for j in model.BUS if (j, b) in model.LINES)
    return gen_in + hyd_in + pv_in + wt_in + model.Load_Shed[b, t] + flow_in - flow_out == load_out
m.NodalPowerBalance = Constraint(m.BUS, m.T, rule=nodal_power_balance_rule)

def dc_flow_rule(model, b, j, t):
    if (b,j) in model.LINES:
        reactance = line_data[(b,j)]['reactance']
        return model.Pij[b, j, t] == (1 / reactance) * (model.DELTA[b, t] - model.DELTA[j, t])
    return Constraint.Skip
m.DCFlow = Constraint(m.BUS, m.BUS, m.T, rule=dc_flow_rule)

def line_limit_rule(model, b, j, t):
    if (b,j) in model.LINES:
        limit = line_data[(b,j)]['limit']
        return model.Pij[b, j, t] <= limit
    return Constraint.Skip
m.LineLimitUpper = Constraint(m.BUS, m.BUS, m.T, rule=line_limit_rule)

def line_limit_lower_rule(model, b, j, t):
    if (b,j) in model.LINES:
        limit = line_data[(b,j)]['limit']
        return model.Pij[b, j, t] >= -limit
    return Constraint.Skip
m.LineLimitLower = Constraint(m.BUS, m.BUS, m.T, rule=line_limit_lower_rule)

def hydro_daily_limit_rule(model, h):
    return sum(model.P_hyd[h, t] for t in model.T) <= hyd_data['daily_limit'][h-1]
m.HydDailyLimit = Constraint(m.H, rule=hydro_daily_limit_rule)

def objective_rule(model):
    load_shed_penalty = sum(model.Load_Shed[b, t] for b in model.BUS for t in model.T) * 10000
    gen_cost = sum(gen_data['cost'][g-1] * model.P_gen[g, t] for g in model.G for t in model.T)
    curtail_penalty = sum(model.Wind_Curtail[t] + model.PV_Curtail[t] for t in model.T) * 10
    return load_shed_penalty + gen_cost + curtail_penalty
m.Objective = Objective(rule=objective_rule, sense=minimize)

# 求解
print("\n求解模型...")
solver = SolverFactory('gurobi')
solver.options['ResultFile'] = 'diagnose_g1.ilp'  # 如果不可行，生成IIS文件
results = solver.solve(m, tee=True)

print("\n" + "=" * 80)
print("诊断结果")
print("=" * 80)

if results.solver.termination_condition == TerminationCondition.optimal:
    print("✓ 模型有最优解 - 强制 G1 发电后依然可行！")
    print("\n这说明 G1 不发电不是因为约束冲突，而是因为目标函数选择！")
    
    # 检查 G1 相关的线路流量
    print("\nB1 节点相关线路流量 (T21-T23):")
    for t in [21, 22, 23]:
        print(f"\n  T{t:02d}:")
        print(f"    G1 出力: {value(m.P_gen[1, t]):.1f} MW")
        print(f"    L(B1-B4) 流量: {value(m.Pij['B1', 'B4', t]):.1f} MW / 6000 MW")
        print(f"    L(B1-B2) 流量: {value(m.Pij['B1', 'B2', t]):.1f} MW / 6000 MW")
        print(f"    B1 电压相角: {value(m.DELTA['B1', t]):.4f} rad (固定为0)")
        print(f"    B4 电压相角: {value(m.DELTA['B4', t]):.4f} rad")
        print(f"    B2 电压相角: {value(m.DELTA['B2', t]):.4f} rad")
    
elif results.solver.termination_condition == TerminationCondition.infeasible:
    print("❌ 模型不可行 - 强制 G1 发电会导致不可行！")
    print("\n这说明存在某些约束阻止 G1 发电。")
    print("Gurobi 已生成 IIS 文件，请检查 infeasible.ilp")
else:
    print(f"⚠️  求解器状态: {results.solver.termination_condition}")
