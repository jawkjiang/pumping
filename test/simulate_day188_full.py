"""
完整模拟Day 188求解，输出详细变量值
"""
import json
import pandas as pd
import gurobipy as gp
from gurobipy import GRB

# 加载数据
timeseries_data = pd.read_csv('data/step1_preprocess/step1_timeseriesData_20251030_204710.csv')
day_data = timeseries_data[timeseries_data['day_index'] == 188].sort_values('hour').reset_index(drop=True)

with open('step1_systemConstants_20251030_204710.json', 'r', encoding='utf-8') as f:
    system_constants = json.load(f)

print("Day 188完整模拟\n")

model = gp.Model("Day188_Full")
model.Params.OutputFlag = 0

T = range(24)

# 水电参数
hydro_data = system_constants['hydro_units']
H1_max = hydro_data['H1']['pmax_mw']
H1_daily = hydro_data['H1']['daily_limit_mwh']
H2_max = hydro_data['H2']['pmax_mw']
H2_daily = hydro_data['H2']['daily_limit_mwh']

print(f"水电配置: H1最大{H1_max}MW日限{H1_daily}MWh, H2最大{H2_max}MW日限{H2_daily}MWh\n")

# 变量
hydro_h1 = model.addVars(T, lb=0, ub=H1_max, name="hydro_H1")
hydro_h2 = model.addVars(T, lb=0, ub=H2_max, name="hydro_H2")
renewable_actual = model.addVars(T, lb=0.0, name="renewable_actual")
renewable_curtail = model.addVars(T, lb=0.0, name="renewable_curtail")
load_shed = model.addVars(T, lb=0.0, name="load_shed")  # 添加切负荷变量

# 水电日发电量约束
model.addConstr(gp.quicksum(hydro_h1[t] for t in T) <= H1_daily, name="H1_daily")
model.addConstr(gp.quicksum(hydro_h2[t] for t in T) <= H2_daily, name="H2_daily")

# 可再生平衡约束
for t in T:
    renewable_available = day_data['pv_mw'].iloc[t] + day_data['wind_mw'].iloc[t]
    model.addConstr(
        renewable_actual[t] + renewable_curtail[t] == renewable_available,
        name=f"renewable_balance_t{t}"
    )

# 功率平衡约束(简化:不考虑网络，只看总量)
for t in T:
    load = day_data['load_mw'].iloc[t]
    model.addConstr(
        hydro_h1[t] + hydro_h2[t] + renewable_actual[t] == load - load_shed[t],
        name=f"power_balance_t{t}"
    )

# 目标函数:最小化弃电成本+切负荷成本
curtailment_cost = gp.quicksum(renewable_curtail[t] for t in T) * 20.0
load_shed_cost = gp.quicksum(load_shed[t] for t in T) * 10000.0
model.setObjective(curtailment_cost + load_shed_cost, GRB.MINIMIZE)

# 求解
model.optimize()

if model.Status == GRB.OPTIMAL:
    print(f"求解成功！目标值: {model.ObjVal:.2f} 元\n")
    
    # 统计
    total_hydro = sum(hydro_h1[t].X + hydro_h2[t].X for t in T)
    total_renewable_actual = sum(renewable_actual[t].X for t in T)
    total_curtail = sum(renewable_curtail[t].X for t in T)
    total_load_shed = sum(load_shed[t].X for t in T)
    total_load = day_data['load_mw'].sum()
    
    print(f"总负荷: {total_load:.2f} MWh")
    print(f"总切负荷: {total_load_shed:.2f} MWh")
    print(f"总水电: {total_hydro:.2f} MWh (上限{H1_daily+H2_daily} MWh)")
    print(f"总可再生使用: {total_renewable_actual:.2f} MWh")
    print(f"总可再生弃电: {total_curtail:.2f} MWh")
    print(f"弃电成本: {total_curtail * 20:.2f} 元")
    print(f"切负荷成本: {total_load_shed * 10000:.2f} 元")
    print(f"总成本: {model.ObjVal:.2f} 元")
    
    # 显示部分时段
    print(f"\n前8个时段详情:")
    print(f"{'时段':>4} {'负荷':>8} {'可再生':>8} {'H1':>8} {'H2':>8} {'实际用':>8} {'弃电':>8} {'切负荷':>8}")
    for t in range(8):
        load = day_data['load_mw'].iloc[t]
        renew_avail = day_data['pv_mw'].iloc[t] + day_data['wind_mw'].iloc[t]
        h1 = hydro_h1[t].X
        h2 = hydro_h2[t].X
        actual = renewable_actual[t].X
        curtail = renewable_curtail[t].X
        shed = load_shed[t].X
        print(f"{t:4d} {load:8.2f} {renew_avail:8.2f} {h1:8.2f} {h2:8.2f} {actual:8.2f} {curtail:8.2f} {shed:8.2f}")
        
else:
    print(f"求解失败: {model.Status}")
