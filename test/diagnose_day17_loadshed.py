"""
简化分析：Day 17为什么还有切负荷？
"""
from step3_baseModelVerify import PowerSystemModel

system_model = PowerSystemModel(
    system_constants_path="step1_systemConstants_20251030_204710.json",
    network_topology_path="network_topology.json",
    timeseries_data_path="data/step1_preprocess/step1_timeseriesData_20251030_204710.csv"
)

day_data = system_model.get_day_data(17)

# PSH配置：B2+B5（最优解）
psh_capacity = {
    'PSH_B1': {'installed': False, 'power_capacity': 0.0, 'energy_capacity': 0.0},
    'PSH_B2': {'installed': True, 'power_capacity': 3000.0, 'energy_capacity': 12000.0},
    'PSH_B3': {'installed': False, 'power_capacity': 0.0, 'energy_capacity': 0.0},
    'PSH_B4': {'installed': False, 'power_capacity': 0.0, 'energy_capacity': 0.0},
    'PSH_B5': {'installed': True, 'power_capacity': 3000.0, 'energy_capacity': 12000.0},
    'PSH_B6': {'installed': False, 'power_capacity': 0.0, 'energy_capacity': 0.0}
}

sub_result = system_model._solve_subproblem(day_data, psh_capacity)

print("\n" + "="*80)
print(" "*25 + "Day 17 调度分析")
print("="*80)

# 系统容量
thermal_capacity = sum(t.params.pmax_mw for t in system_model.thermal_units.values())
hydro_capacity = sum(h.params.pmax_mw for h in system_model.hydro_units.values())
psh_power_capacity = 6000.0  # B2+B5各3000MW

print("\n【系统装机容量】")
print(f"火电总容量: {thermal_capacity:.0f} MW")
print(f"水电总容量: {hydro_capacity:.0f} MW")
print(f"PSH功率容量: {psh_power_capacity:.0f} MW")
print(f"系统总供电能力: {thermal_capacity + hydro_capacity + psh_power_capacity:.0f} MW")

# 日负荷情况
total_load = sub_result['load_total_mwh']
peak_load = day_data['load_mw'].max()
avg_load = day_data['load_mw'].mean()

print("\n【Day 17 负荷情况】")
print(f"日总负荷: {total_load:.0f} MWh")
print(f"峰值负荷: {peak_load:.0f} MW")
print(f"平均负荷: {avg_load:.0f} MW")
print(f"负荷率: {avg_load / peak_load * 100:.1f}%")

# 发电情况
thermal_gen = sub_result['thermal_total_mwh']
hydro_gen = sub_result['hydro_total_mwh']
renewable_gen = sub_result['renewable_actual_mwh']
psh_charge = sub_result['psh_charge_mwh']
psh_discharge = sub_result['psh_discharge_mwh']
load_shed = sub_result['load_shed_mwh']

print("\n【发电统计】")
print(f"火电: {thermal_gen:.0f} MWh ({thermal_gen/total_load*100:.1f}%)")
print(f"水电: {hydro_gen:.0f} MWh ({hydro_gen/total_load*100:.1f}%)")
print(f"可再生: {renewable_gen:.0f} MWh ({renewable_gen/total_load*100:.1f}%)")
print(f"PSH充电: {psh_charge:.0f} MWh")
print(f"PSH放电: {psh_discharge:.0f} MWh")
print(f"PSH净贡献: {psh_discharge - psh_charge:.0f} MWh ({(psh_discharge-psh_charge)/total_load*100:.1f}%)")
print(f"切负荷: {load_shed:.0f} MWh ({load_shed/total_load*100:.1f}%)")

# 火电利用率分析
thermal_avg_utilization = thermal_gen / (thermal_capacity * 24) * 100
print("\n【火电利用率】")
print(f"火电平均利用率: {thermal_avg_utilization:.1f}%")

if thermal_avg_utilization > 95:
    print("✗ 火电几乎满发！系统装机容量不足")
    print(f"  峰值负荷({peak_load:.0f}MW) > 系统供电能力({thermal_capacity + hydro_capacity:.0f}MW)")
elif thermal_avg_utilization > 80:
    print("⚠ 火电高负荷运行，容量偏紧")
else:
    print("✓ 火电有调节裕度")

# 水电约束
print("\n【水电约束】")
print(f"水电日电量: {hydro_gen:.0f} MWh (固定约束)")
print(f"水电平均出力: {hydro_gen/24:.0f} MW")
print(f"水电最大容量: {hydro_capacity:.0f} MW")
print("⚠ 水电日总电量固定，无法灵活调配到高峰时段")

# 可再生情况
renewable_available = sub_result['renewable_available_mwh']
renewable_curtail = sub_result['renewable_curtail_mwh']
print("\n【可再生能源】")
print(f"可用: {renewable_available:.0f} MWh")
print(f"实际: {renewable_gen:.0f} MWh")
print(f"弃电: {renewable_curtail:.0f} MWh")
print(f"利用率: {sub_result['renewable_utilization']*100:.1f}%")

# 成本分析
print("\n【成本分析】")
print(f"火电成本: {sub_result['thermal_cost']/1e6:.2f} 百万元")
print(f"弃电成本: {sub_result['curtail_cost']/1e6:.2f} 百万元")
print(f"切负荷成本: {sub_result['shed_cost']/1e6:.2f} 百万元")
print(f"总运行成本: {sub_result['operation_cost']/1e6:.2f} 百万元")

print("\n" + "="*80)
print("【关键结论】")
print("="*80)

# 计算理论最大供电能力
max_supply_24h = (thermal_capacity + hydro_capacity) * 24 + psh_discharge - psh_charge + renewable_gen

print(f"\n理论最大供电能力（24h）:")
print(f"  火电24h满发: {thermal_capacity * 24:.0f} MWh")
print(f"  水电固定: {hydro_gen:.0f} MWh")
print(f"  可再生: {renewable_gen:.0f} MWh")
print(f"  PSH净贡献: {psh_discharge - psh_charge:.0f} MWh")
print(f"  合计: {max_supply_24h:.0f} MWh")
print(f"  实际负荷: {total_load:.0f} MWh")
print(f"  缺口: {total_load - max_supply_24h:.0f} MWh")

if total_load > max_supply_24h:
    print("\n✗ 系统总装机容量不足！")
    print(f"  即使火电24小时满发，加上水电、可再生和PSH，")
    print(f"  仍然无法满足全部负荷需求。")
    print(f"  需要增加 {(total_load - max_supply_24h) / 24:.0f} MW 装机容量")
else:
    print("\n✓ 系统总容量理论上足够")
    print("  但存在以下问题:")
    print("  1. 水电日电量固定（14,400 MWh），无法调配到高峰时段")
    print("  2. 可再生出力时序与负荷不匹配")
    print("  3. PSH容量(24,000 MWh)不足以完全平移峰谷差")
    print("  4. 电网传输约束限制了火电向负荷中心送电")
    
    # 计算理想情况
    if peak_load > thermal_capacity + hydro_capacity + psh_power_capacity:
        print(f"\n  峰值时段({peak_load:.0f}MW)超过系统瞬时供电能力:")
        print(f"    火电: {thermal_capacity:.0f} MW")
        print(f"    水电: {hydro_capacity:.0f} MW")
        print(f"    PSH: {psh_power_capacity:.0f} MW")
        print(f"    合计: {thermal_capacity + hydro_capacity + psh_power_capacity:.0f} MW")
        print(f"  ✗ 峰值时段必然切负荷！")
