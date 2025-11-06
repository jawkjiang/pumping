"""
检查火电参数配置
"""
import json

with open('step1_systemConstants_20251030_204710.json', 'r', encoding='utf-8') as f:
    data = json.load(f)

print("火电机组参数:")
print("="*70)
total_capacity = 0
for unit_id, params in data['thermal_units'].items():
    print(f"{unit_id}:")
    print(f"  Pmax: {params['pmax_mw']} MW")
    print(f"  爬坡上限: {params['ramp_up_mw']} MW/h")
    print(f"  爬坡下限: {params['ramp_down_mw']} MW/h")
    print()
    total_capacity += params['pmax_mw']

print(f"火电总容量: {total_capacity} MW")
print(f"火电24小时理论最大发电量: {total_capacity * 24} MWh")

# 检查Day 17数据
import pandas as pd
ts = pd.read_csv('data/step1_preprocess/step1_timeseriesData_20251030_204710.csv')
day17 = ts[ts['day_index'] == 17]

total_load = day17['load_mw'].sum()
total_renewable = (day17['pv_mw'] + day17['wind_mw']).sum()
hydro_daily_limit = 14400  # MWh

print(f"\nDay 17 能量平衡:")
print(f"  总负荷: {total_load:.2f} MWh")
print(f"  总可再生: {total_renewable:.2f} MWh")
print(f"  水电日限制: {hydro_daily_limit} MWh")
print(f"  净需求(负荷-可再生): {total_load - total_renewable:.2f} MWh")
print(f"  常规机组能力(火电+水电): {total_capacity * 24 + hydro_daily_limit} MWh")

deficit = (total_load - total_renewable) - (total_capacity * 24 + hydro_daily_limit)
print(f"\n  理论能量缺口: {deficit:.2f} MWh")

if deficit > 0:
    print(f"  ⚠️ 即使火电满发24小时也无法满足需求!")
else:
    print(f"  ✓ 能量平衡可行，但可能受爬坡/线路约束影响")
