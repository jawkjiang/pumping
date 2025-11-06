"""
分析全年负荷分布，找出异常天数
"""
import pandas as pd
import numpy as np

# 读取数据
ts = pd.read_csv('data/step1_preprocess/step1_timeseriesData_20251030_204710.csv')

# 按天汇总
daily_stats = ts.groupby('day_index').agg({
    'load_mw': ['sum', 'mean', 'max'],
    'pv_mw': 'sum',
    'wind_mw': 'sum'
}).reset_index()

daily_stats.columns = ['day_index', 'load_total', 'load_avg', 'load_max', 'pv_total', 'wind_total']
daily_stats['renewable_total'] = daily_stats['pv_total'] + daily_stats['wind_total']
daily_stats['net_demand'] = daily_stats['load_total'] - daily_stats['renewable_total']

# 常规机组能力
thermal_capacity = 7200  # MW
hydro_daily = 14400  # MWh
conventional_energy = thermal_capacity * 24 + hydro_daily  # 187,200 MWh

daily_stats['energy_deficit'] = daily_stats['net_demand'] - conventional_energy

# 找出能量缺口的天数
deficit_days = daily_stats[daily_stats['energy_deficit'] > 0].sort_values('energy_deficit', ascending=False)

print("="*80)
print("能量不足的天数（即使火电满发24小时也不够）:")
print("="*80)
print(f"总共 {len(deficit_days)} 天需要切负荷")
print(f"\n前20天:")
print(deficit_days[['day_index', 'load_total', 'renewable_total', 'net_demand', 'energy_deficit']].head(20).to_string(index=False))

print(f"\n全年负荷统计:")
print(daily_stats['load_total'].describe())

print(f"\n负荷最高的10天:")
highest_load = daily_stats.nlargest(10, 'load_total')[['day_index', 'load_total', 'load_avg', 'load_max']]
print(highest_load.to_string(index=False))
