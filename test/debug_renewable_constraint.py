"""
调试Day 188的求解过程
检查变量值
"""

import json
import pandas as pd
import gurobipy as gp
from gurobipy import GRB
import sys
sys.path.append('.')

from psh_unit import PSHUnit, PSHUnitParameters
from power_components import (
    ThermalUnit, ThermalUnitParameters,
    HydroUnit, HydroUnitParameters,
    TransmissionLine, TransmissionLineParameters,
    PowerBus, PowerBusParameters
)

# 加载配置
with open('step1_systemConstants_20251030_204710.json', 'r', encoding='utf-8') as f:
    system_constants = json.load(f)

with open('network_topology.json', 'r', encoding='utf-8') as f:
    network_topology = json.load(f)

# 加载时序数据
timeseries_data = pd.read_csv('data/step1_preprocess/step1_timeseriesData_20251030_204710.csv')
day_data = timeseries_data[timeseries_data['day_index'] == 188].sort_values('hour').reset_index(drop=True)

print("构建Day 188的简化模型检查变量值...\n")

model = gp.Model("Debug_Day188")
model.Params.OutputFlag = 1

T = range(24)

# 定义变量
renewable_actual_b3 = model.addVars(T, lb=0.0, name="renewable_actual_B3")
renewable_actual_b6 = model.addVars(T, lb=0.0, name="renewable_actual_B6")
renewable_curtail_b3 = model.addVars(T, lb=0.0, name="renewable_curtail_B3")
renewable_curtail_b6 = model.addVars(T, lb=0.0, name="renewable_curtail_B6")

# 添加约束
for t in T:
    pv_total = day_data['pv_mw'].iloc[t]
    wind_total = day_data['wind_mw'].iloc[t]
    renewable_available_b3 = (pv_total + wind_total) * 0.5
    renewable_available_b6 = (pv_total + wind_total) * 0.5
    
    model.addConstr(
        renewable_actual_b3[t] + renewable_curtail_b3[t] == renewable_available_b3,
        name=f"balance_B3_t{t}"
    )
    model.addConstr(
        renewable_actual_b6[t] + renewable_curtail_b6[t] == renewable_available_b6,
        name=f"balance_B6_t{t}"
    )

# 目标函数：最小化弃电
curtailment_penalty = gp.quicksum(
    renewable_curtail_b3[t] + renewable_curtail_b6[t] for t in T
) * 20.0

model.setObjective(curtailment_penalty, GRB.MINIMIZE)

# 求解
model.optimize()

print(f"\n求解状态: {model.Status}")
print(f"目标函数值: {model.ObjVal:.2f} 元")

# 检查变量值
print(f"\n前5个时段的变量值:")
for t in range(5):
    pv = day_data['pv_mw'].iloc[t]
    wind = day_data['wind_mw'].iloc[t]
    avail = (pv + wind) * 0.5
    actual_b3 = renewable_actual_b3[t].X
    curtail_b3 = renewable_curtail_b3[t].X
    
    print(f"t={t}: available={avail:.2f}, actual={actual_b3:.2f}, curtail={curtail_b3:.2f}, sum={actual_b3+curtail_b3:.2f}")

print(f"\n总弃电量:")
total_curtail = sum(renewable_curtail_b3[t].X + renewable_curtail_b6[t].X for t in T)
print(f"{total_curtail:.2f} MWh")
print(f"弃电成本: {total_curtail * 20:.2f} 元")
