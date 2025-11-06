"""分析极端日的特征"""
import json
import pandas as pd
from pathlib import Path

# 加载系统参数
sys_data = json.load(open('step1_systemConstants_20251030_204710.json', encoding='utf-8'))

# 计算总装机容量
thermal_cap = sum(u['pmax_mw'] for u in sys_data['thermal_units'])
hydro_cap = sum(u['pmax_mw'] for u in sys_data['hydro_units'])
total_conventional = thermal_cap + hydro_cap

print("=" * 70)
print("系统装机容量")
print("=" * 70)
print(f"火电总容量: {thermal_cap} MW")
print(f"水电总容量: {hydro_cap} MW")
print(f"常规电源合计: {total_conventional} MW")

# 加载4个极端日
cluster_dir = Path("data/step2_cluster/step2_cluster_20251101_161229")
summary = pd.read_csv(cluster_dir / "cluster_summary.csv")

print("\n" + "=" * 70)
print("极端日分析（前4个簇）")
print("=" * 70)

for i in range(4):
    day_file = cluster_dir / f"cluster_center_day_{i:02d}.csv"
    day_data = pd.read_csv(day_file)
    
    peak_load = day_data['load_mw'].max()
    min_load = day_data['load_mw'].min()
    total_load = day_data['load_mw'].sum()
    
    peak_pv = day_data['pv_mw'].max()
    peak_wind = day_data['wind_mw'].max()
    peak_renewable = (day_data['pv_mw'] + day_data['wind_mw']).max()
    total_renewable = (day_data['pv_mw'] + day_data['wind_mw']).sum()
    
    # 最大净负荷（负荷-可再生能源）
    net_load = day_data['load_mw'] - (day_data['pv_mw'] + day_data['wind_mw'])
    peak_net_load = net_load.max()
    
    print(f"\n典型日{i} - Day {summary.loc[i, 'center_day_index']}")
    print(f"  峰荷: {peak_load:.0f} MW")
    print(f"  最低负荷: {min_load:.0f} MW")
    print(f"  总负荷: {total_load:.0f} MWh")
    print(f"  可再生能源峰值: {peak_renewable:.0f} MW (PV:{peak_pv:.0f} + Wind:{peak_wind:.0f})")
    print(f"  可再生能源总量: {total_renewable:.0f} MWh")
    print(f"  峰值净负荷: {peak_net_load:.0f} MW")
    print(f"  需求缺口: {max(0, peak_net_load - total_conventional):.0f} MW")
    
    # 检查是否有可再生能源过剩导致的问题
    min_net_load = net_load.min()
    if min_net_load < 0:
        print(f"  [警告] 可再生能源过剩: {abs(min_net_load):.0f} MW")

print("\n" + "=" * 70)
print("可行性分析")
print("=" * 70)
print(f"常规电源装机: {total_conventional} MW")
print(f"Day 17 峰值净负荷需求: {day_data['load_mw'].max():.0f} MW")
print(f"=> 切负荷是允许的，应该可行")
