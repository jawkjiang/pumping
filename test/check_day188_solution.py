"""
检查Day 188的实际求解结果
验证为什么成本为0
"""

import json
import pandas as pd
import gurobipy as gp
from gurobipy import GRB

# 加载配置
with open('step1_systemConstants_20251030_204710.json', 'r', encoding='utf-8') as f:
    system_constants = json.load(f)

with open('network_topology.json', 'r', encoding='utf-8') as f:
    network_topology = json.load(f)

# 加载时序数据
timeseries_data = pd.read_csv('data/step1_preprocess/step1_timeseriesData_20251030_204710.csv')
day_data = timeseries_data[timeseries_data['day_index'] == 188].sort_values('hour').reset_index(drop=True)

print("Day 188 数据摘要:")
print(f"负荷总量: {day_data['load_mw'].sum():.2f} MWh")
print(f"光伏总量: {day_data['pv_mw'].sum():.2f} MWh")
print(f"风电总量: {day_data['wind_mw'].sum():.2f} MWh")
print(f"可再生总量: {(day_data['pv_mw'] + day_data['wind_mw']).sum():.2f} MWh")
print(f"净差值: {(day_data['pv_mw'] + day_data['wind_mw'] - day_data['load_mw']).sum():.2f} MWh")

print("\n逐时差值分析:")
for t in range(24):
    load = day_data['load_mw'].iloc[t]
    renewable = day_data['pv_mw'].iloc[t] + day_data['wind_mw'].iloc[t]
    diff = renewable - load
    status = "盈余" if diff > 0 else "缺口"
    print(f"t={t:2d}: 负荷={load:7.2f} MW, 可再生={renewable:7.2f} MW, 差值={diff:7.2f} MW ({status})")

print("\n" + "="*80)
print("关键问题: 水电机组的日发电量约束")
print("="*80)

# 检查水电配置
hydro_units = system_constants['hydro_units']
print("\n水电机组配置:")
for unit_id, params in hydro_units.items():
    print(f"{unit_id}:")
    print(f"  最大出力: {params['pmax_mw']} MW")
    print(f"  日发电量上限: {params['daily_limit_mwh']} MWh")
    print(f"  如果满发24小时: {params['pmax_mw'] * 24} MWh")

total_hydro_daily = sum(params['daily_limit_mwh'] for params in hydro_units.values())
print(f"\n水电日发电量总上限: {total_hydro_daily} MWh")

# 计算需求
load_total = day_data['load_mw'].sum()
renewable_total = (day_data['pv_mw'] + day_data['wind_mw']).sum()
net_demand = load_total - renewable_total

print(f"\n负荷总量: {load_total:.2f} MWh")
print(f"可再生总量: {renewable_total:.2f} MWh")
print(f"净需求(总量): {net_demand:.2f} MWh")

if abs(net_demand) < total_hydro_daily:
    print(f"\n⚠️ 发现问题!")
    print(f"净需求({net_demand:.2f} MWh) < 水电日发电量上限({total_hydro_daily} MWh)")
    print(f"说明从总量上看，水电可以满足需求，不需要火电！")
    print(f"但是这忽略了时序约束！")
else:
    print(f"\n需求({net_demand:.2f} MWh) > 水电上限({total_hydro_daily} MWh)")
    print(f"必须启动火电")

print("\n" + "="*80)
print("诊断: 为什么成本为0?")
print("="*80)
print("""
1. 当前模型使用了总量约束（90%消纳率），但已注释
2. 功率平衡约束是按时序的: renewable_injection = renewable - curtailment
3. 但是在目标函数中:
   - 火电有成本系数
   - 水电成本系数为0（参考deprecated/single_class.py）
   - 弃电惩罚: 20元/MWh
   - 切负荷惩罚: 10,000元/MWh

4. Day 188净需求只有502 MWh，水电日上限12,000 MWh完全够用
5. 因此优化器选择:
   - 盈余时段: 弃光弃风（付20元/MWh惩罚）
   - 缺口时段: 用水电补充（0成本）
   - 结果: 成本 = 弃电量 * 20

关键问题: 需要验证Day 188的实际弃电量和成本构成！
""")
