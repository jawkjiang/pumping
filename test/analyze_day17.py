"""
分析Day 17为什么需要切负荷
检查火电容量是否足够
"""
import pandas as pd
import json
from step3_baseModelVerify import PowerSystemModel

# 创建模型
system_model = PowerSystemModel(
    system_constants_path="step1_systemConstants_20251030_204710.json",
    network_topology_path="network_topology.json",
    timeseries_data_path="data/step1_preprocess/step1_timeseriesData_20251030_204710.csv"
)

# 求解Day 17
day = 17
result = system_model.solve_single_day_simple(day, verbose=True)

if result['feasible'] and 'details' in result:
    df = result['details']
    df.to_csv('day17_detailed_solution.csv', index=False)
    
    # 检查火电容量
    print(f"\n{'='*70}")
    print("火电容量检查:")
    print(f"{'='*70}")
    
    # 加载火电参数
    with open('step1_systemConstants_20251030_204710.json', 'r', encoding='utf-8') as f:
        system_data = json.load(f)
    
    total_thermal_capacity = 0
    for unit_id, params in system_data['thermal_units'].items():
        print(f"{unit_id}: {params['pmax_mw']} MW")
        total_thermal_capacity += params['pmax_mw']
    
    print(f"\n火电总容量: {total_thermal_capacity} MW")
    
    # 检查最大需求
    max_load_hour = df['load'].idxmax()
    max_load = df.loc[max_load_hour, 'load']
    renewable_at_max = df.loc[max_load_hour, 'renewable_available_b3'] + df.loc[max_load_hour, 'renewable_available_b6']
    hydro_h1_max = 1800  # MW
    hydro_h2_max = 1200  # MW
    
    print(f"\n最大负荷时段(t={max_load_hour}小时):")
    print(f"  负荷: {max_load:.2f} MW")
    print(f"  可再生可用: {renewable_at_max:.2f} MW")
    print(f"  水电容量: H1={hydro_h1_max} MW + H2={hydro_h2_max} MW = {hydro_h1_max + hydro_h2_max} MW")
    print(f"  火电容量: {total_thermal_capacity} MW")
    print(f"  总供电能力: {renewable_at_max + hydro_h1_max + hydro_h2_max + total_thermal_capacity:.2f} MW")
    
    net_demand = max_load - renewable_at_max
    print(f"\n  净需求(负荷-可再生): {net_demand:.2f} MW")
    print(f"  常规机组能力(水电+火电): {hydro_h1_max + hydro_h2_max + total_thermal_capacity} MW")
    
    if net_demand > hydro_h1_max + hydro_h2_max + total_thermal_capacity:
        print(f"\n  ⚠️ 容量不足! 缺口: {net_demand - (hydro_h1_max + hydro_h2_max + total_thermal_capacity):.2f} MW")
    else:
        print(f"\n  ✓ 容量充足，剩余: {(hydro_h1_max + hydro_h2_max + total_thermal_capacity) - net_demand:.2f} MW")
    
    # 检查是否有切负荷
    total_load_shed = df['load_shed'].sum()
    if total_load_shed > 0.1:
        print(f"\n{'='*70}")
        print(f"⚠️ 检测到切负荷: {total_load_shed:.2f} MWh")
        print(f"{'='*70}")
        
        shed_hours = df[df['load_shed'] > 0.1]
        print(f"\n切负荷时段: {len(shed_hours)} 小时")
        print(f"{'时段':>4} {'负荷':>8} {'可再生':>8} {'H1':>8} {'H2':>8} {'火电':>8} {'切负荷':>8}")
        for idx, row in shed_hours.iterrows():
            print(f"{row['timestep']:4.0f} {row['load']:8.2f} "
                  f"{row['renewable_available_b3']+row['renewable_available_b6']:8.2f} "
                  f"{row['hydro_h1']:8.2f} {row['hydro_h2']:8.2f} "
                  f"{row['thermal']:8.2f} {row['load_shed']:8.2f}")
