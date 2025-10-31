import sys
sys.path.append('.')
from single_class import PSHOptimizer
import pandas as pd

# 使用outlier_9的配置
day_index = 187  # 会读取day 188数据

# 读取CSV获取PSH投资
df = pd.read_csv('out/outliers/outlier_cluster_stats.csv')
row = df[df['center_sample_day_index'] == 187].iloc[0]

print(f"场景outlier_9配置：")
print(f"  center_sample_day_index = {day_index}")
print(f"  B1 = {row['B1_capacity_final']:.0f} MWh")
print(f"  B2 = {row['B2_capacity_final']:.0f} MWh")
print(f"  B6 = {row['B6_capacity_final']:.0f} MWh")
print("=" * 60)

# 读取day 188的负荷和可再生能源数据
df_load = pd.read_csv('load.csv', delimiter=';')
df_pv = pd.read_csv('pv.csv', delimiter=';')
df_wind = pd.read_csv('wind.csv', delimiter=';')

start_hour = day_index * 24  # 187 * 24 = 4488
end_hour = start_hour + 24   # 4512

print(f"\nDay 188 (实际读取的数据，索引{day_index}):")
print(f"  数据行: {start_hour} - {end_hour-1}")
print("\n各时段净负荷分析（负值 = 可再生能源过剩）：")

# 计算净负荷
for t in range(24):
    hour = start_hour + t
    load = df_load.loc[hour, 'L1'] + df_load.loc[hour, 'L2']
    pv = df_pv.loc[hour, 'PV1']
    wind = df_wind.loc[hour, 'W1'] + df_wind.loc[hour, 'W2']
    net_load = load - pv - wind
    
    if net_load < 0:
        print(f"  T{t:2d} (hour {hour}): 净负荷 = {net_load:8.1f} MW  ← 过剩")
    elif t in [0, 8, 12, 18, 23]:  # 显示一些关键时段
        print(f"  T{t:2d} (hour {hour}): 净负荷 = {net_load:8.1f} MW")

# 现在计算如果要满足峰值负荷，水电需要发多少电
print("\n" + "=" * 60)
print("关键问题分析：")

# 假设火电满发 7200 MW
thermal_max = 7200
hydro_max = 3000

# 找出需要水电参与的最大负荷时段
max_positive_netload_hour = None
max_positive_netload = -999999

for t in range(24):
    hour = start_hour + t
    load = df_load.loc[hour, 'L1'] + df_load.loc[hour, 'L2']
    pv = df_pv.loc[hour, 'PV1']
    wind = df_wind.loc[hour, 'W1'] + df_wind.loc[hour, 'W2']
    net_load = load - pv - wind
    
    if net_load > max_positive_netload:
        max_positive_netload = net_load
        max_positive_netload_hour = t

print(f"\n1. 最大净负荷时段：")
print(f"   T{max_positive_netload_hour}: {max_positive_netload:.1f} MW")
print(f"   火电可供应: {thermal_max} MW")
if max_positive_netload > thermal_max:
    hydro_needed = max_positive_netload - thermal_max
    print(f"   水电必须发: {hydro_needed:.1f} MW")
else:
    print(f"   火电足够，水电可以停机")

# 计算有多少小时可再生能源过剩
surplus_hours = 0
total_surplus = 0
for t in range(24):
    hour = start_hour + t
    load = df_load.loc[hour, 'L1'] + df_load.loc[hour, 'L2']
    pv = df_pv.loc[hour, 'PV1']
    wind = df_wind.loc[hour, 'W1'] + df_wind.loc[hour, 'W2']
    net_load = load - pv - wind
    
    if net_load < 0:
        surplus_hours += 1
        total_surplus += abs(net_load)

print(f"\n2. 可再生能源过剩情况：")
print(f"   过剩时段数: {surplus_hours}/24 小时")
print(f"   累计过剩量: {total_surplus:.1f} MWh")
print(f"   平均过剩: {total_surplus/surplus_hours if surplus_hours > 0 else 0:.1f} MW")

print(f"\n3. 水电日发电量约束：")
print(f"   H1 日发电上限: 8640 MWh (= 360 MW * 24h)")
print(f"   H2 日发电上限: 5760 MWh (= 240 MW * 24h)")
print(f"   合计: 14400 MWh")

print(f"\n4. 结论：")
print(f"   即使水电在过剩时段完全停机(0 MW)，")
print(f"   在峰荷时段如果必须发电，很可能导致日发电量超限。")
print(f"   这就是不可行的根本原因！")
