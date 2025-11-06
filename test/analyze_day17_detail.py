"""
分析Day 17详细调度：为什么还有19,747 MWh切负荷？
检查火电、水电是否满开，PSH时移效果如何
"""
from step3_baseModelVerify import PowerSystemModel
import pandas as pd
import numpy as np

system_model = PowerSystemModel(
    system_constants_path="step1_systemConstants_20251030_204710.json",
    network_topology_path="network_topology.json",
    timeseries_data_path="data/step1_preprocess/step1_timeseriesData_20251030_204710.csv"
)

day_data = system_model.get_day_data(17)

# 设置PSH容量为B2+B5（最优解）
psh_capacity = {
    'PSH_B1': {'installed': False, 'power_capacity': 0.0, 'energy_capacity': 0.0},
    'PSH_B2': {'installed': True, 'power_capacity': 3000.0, 'energy_capacity': 12000.0},
    'PSH_B3': {'installed': False, 'power_capacity': 0.0, 'energy_capacity': 0.0},
    'PSH_B4': {'installed': False, 'power_capacity': 0.0, 'energy_capacity': 0.0},
    'PSH_B5': {'installed': True, 'power_capacity': 3000.0, 'energy_capacity': 12000.0},
    'PSH_B6': {'installed': False, 'power_capacity': 0.0, 'energy_capacity': 0.0}
}

sub_result = system_model._solve_subproblem(day_data, psh_capacity)

if sub_result['status'] != 'optimal':
    print(f"子问题求解失败: {sub_result['status']}")
    exit(1)

print("\n" + "="*100)
print(" "*35 + "Day 17 详细调度分析")
print("="*100)

# 获取机组容量
thermal_total_capacity = sum(t.params.max_power for t in system_model.thermal_units.values())
hydro_total_capacity = sum(h.params.max_power for h in system_model.hydro_units.values())

# 1. 火电出力分析
print("\n【火电机组出力】")
print(f"{'时段':<6}", end='')
for thermal_id in sorted(system_model.thermal_units.keys()):
    print(f"{thermal_id:<12}", end='')
print(f"{'合计':<12}{'容量':<12}{'利用率':<10}")

thermal_total_by_hour = []
for t in range(24):
    print(f"{t:<6d}", end='')
    hour_total = 0
    for thermal_id in sorted(system_model.thermal_units.keys()):
        thermal = system_model.thermal_units[thermal_id]
        power = thermal.vars['power'][t].X
        hour_total += power
        print(f"{power:<12.1f}", end='')
    thermal_total_by_hour.append(hour_total)
    utilization = hour_total / thermal_total_capacity * 100
    print(f"{hour_total:<12.1f}{thermal_total_capacity:<12.1f}{utilization:<10.1f}%")

print(f"\n火电总装机: {thermal_total_capacity:.1f} MW")
print(f"火电日发电量: {sum(thermal_total_by_hour):.1f} MWh")
print(f"火电平均利用率: {np.mean(thermal_total_by_hour) / thermal_total_capacity * 100:.1f}%")
print(f"火电满发时段数: {sum(1 for p in thermal_total_by_hour if p > thermal_total_capacity * 0.99)}/24")

# 2. 水电出力分析
print("\n【水电机组出力】")
print(f"{'时段':<6}", end='')
for hydro_id in sorted(system_model.hydro_units.keys()):
    print(f"{hydro_id:<12}", end='')
print(f"{'合计':<12}{'容量':<12}{'利用率':<10}")

hydro_total_by_hour = []
for t in range(24):
    print(f"{t:<6d}", end='')
    hour_total = 0
    for hydro_id in sorted(system_model.hydro_units.keys()):
        hydro = system_model.hydro_units[hydro_id]
        power = hydro.vars['power'][t].X
        hour_total += power
        print(f"{power:<12.1f}", end='')
    hydro_total_by_hour.append(hour_total)
    utilization = hour_total / hydro_total_capacity * 100 if hydro_total_capacity > 0 else 0
    print(f"{hour_total:<12.1f}{hydro_total_capacity:<12.1f}{utilization:<10.1f}%")

print(f"\n水电总装机: {hydro_total_capacity:.1f} MW")
print(f"水电日发电量: {sum(hydro_total_by_hour):.1f} MWh (固定约束)")

# 3. PSH充放电分析
print("\n【PSH充放电】")
print(f"{'时段':<6}{'B2_充':<10}{'B2_放':<10}{'B5_充':<10}{'B5_放':<10}{'净注入':<12}{'SOC_B2':<10}{'SOC_B5':<10}")

psh_charge_total = 0
psh_discharge_total = 0
for t in range(24):
    print(f"{t:<6d}", end='')
    net = 0
    soc_b2 = 0
    soc_b5 = 0
    
    for psh_id in ['PSH_B2', 'PSH_B5']:
        psh = system_model.psh_units[psh_id]
        charge = psh.vars['charge'][t].X
        discharge = psh.vars['discharge'][t].X
        soc = psh.vars['soc'][t].X
        
        psh_charge_total += charge
        psh_discharge_total += discharge
        net += (discharge - charge)
        
        if psh_id == 'PSH_B2':
            soc_b2 = soc
        else:
            soc_b5 = soc
        
        print(f"{charge:<10.1f}{discharge:<10.1f}", end='')
    
    print(f"{net:<12.1f}{soc_b2:<10.3f}{soc_b5:<10.3f}")

print(f"\nPSH总充电: {psh_charge_total:.1f} MWh")
print(f"PSH总放电: {psh_discharge_total:.1f} MWh")
print(f"PSH净贡献: {psh_discharge_total - psh_charge_total:.1f} MWh")
print(f"PSH往返效率: {psh_discharge_total / (psh_charge_total + 0.1):.3f}")

# 4. 负荷与切负荷分析
print("\n【负荷与切负荷】")
print(f"{'时段':<6}{'负荷':<10}{'火电':<10}{'水电':<10}{'可再生':<10}{'PSH净':<10}{'切负荷':<10}{'供需比':<10}")

load_by_hour = []
renewable_by_hour = []
for t in range(24):
    row = day_data.iloc[t]
    load = row['load_mw']
    renewable = row['pv_mw'] + row['wind_mw']
    
    # PSH净注入
    psh_net = 0
    for psh_id in ['PSH_B2', 'PSH_B5']:
        psh = system_model.psh_units[psh_id]
        psh_net += (psh.vars['discharge'][t].X - psh.vars['charge'][t].X)
    
    generation = thermal_total_by_hour[t] + hydro_total_by_hour[t] + renewable + psh_net
    load_shed = load - generation
    supply_ratio = generation / load * 100 if load > 0 else 100
    
    load_by_hour.append(load)
    renewable_by_hour.append(renewable)
    
    print(f"{t:<6d}{load:<10.1f}{thermal_total_by_hour[t]:<10.1f}{hydro_total_by_hour[t]:<10.1f}"
          f"{renewable:<10.1f}{psh_net:<10.1f}{load_shed:<10.1f}{supply_ratio:<10.1f}%")

print("\n" + "="*100)
print("【统计汇总】")
print("="*100)
print(f"日总负荷: {sum(load_by_hour):.1f} MWh")
print(f"火电: {sum(thermal_total_by_hour):.1f} MWh ({sum(thermal_total_by_hour)/sum(load_by_hour)*100:.1f}%)")
print(f"水电: {sum(hydro_total_by_hour):.1f} MWh ({sum(hydro_total_by_hour)/sum(load_by_hour)*100:.1f}%)")
print(f"可再生: {sum(renewable_by_hour):.1f} MWh ({sum(renewable_by_hour)/sum(load_by_hour)*100:.1f}%)")
print(f"PSH净贡献: {psh_discharge_total - psh_charge_total:.1f} MWh ({(psh_discharge_total-psh_charge_total)/sum(load_by_hour)*100:.1f}%)")
print(f"切负荷: {sub_result['load_shed_mwh']:.1f} MWh ({sub_result['load_shed_mwh']/sum(load_by_hour)*100:.1f}%)")

print("\n" + "="*100)
print("【关键发现】")
print("="*100)

# 检查火电是否大部分时间满发
full_load_hours = sum(1 for p in thermal_total_by_hour if p > thermal_total_capacity * 0.99)
print(f"火电满发时段: {full_load_hours}/24 ({full_load_hours/24*100:.0f}%)")

if full_load_hours >= 20:
    print("✗ 火电几乎全天满发，系统装机容量不足！")
elif full_load_hours >= 12:
    print("⚠ 火电半数以上时段满发，系统容量偏紧")
else:
    print("✓ 火电有调节空间，切负荷可能由其他原因引起")

# 检查水电日电量约束
hydro_energy = sum(hydro_total_by_hour)
print(f"\n水电日电量: {hydro_energy:.1f} MWh (固定约束，无法灵活调度)")

# PSH效果分析
psh_efficiency = psh_discharge_total / (psh_charge_total + 0.1)
print(f"\nPSH实际往返效率: {psh_efficiency:.3f}")
print(f"PSH理论效率: {0.85 * 0.90:.3f}")
if psh_efficiency < 0.65:
    print("⚠ PSH效率偏低，可能部分能量被浪费")

print("\n【结论】")
if full_load_hours >= 20:
    print("主要原因: 系统总装机容量不足，火电几乎全天满发")
    print("  → 即使增加PSH也无法解决问题（没有富余电力可时移）")
    print("  → 需要增加火电/可再生装机容量")
else:
    print("可能原因:")
    print("  1. 水电日总电量约束（14,400 MWh）限制了灵活调度")
    print("  2. 电网传输约束导致火电无法送至负荷中心")
    print("  3. PSH容量(24,000 MWh)不足以完全平移所有峰谷差")
    print("  4. 可再生出力与负荷时序不匹配")

print(f"\n火电总容量: {thermal_total_capacity:.1f} MW")
print(f"火电平均出力: {np.mean(thermal_total_by_hour):.1f} MW")
print(f"火电平均利用率: {np.mean(thermal_total_by_hour) / thermal_total_capacity * 100:.1f}%")

# 2. 水电出力分析
print("\n【水电出力】(MW)")
print(f"{'时段':<6}", end='')
hydro_total_by_hour = []
for hydro_id in system_model.hydro_units.keys():
    print(f"{hydro_id:<12}", end='')
print(f"{'合计':<12}{'容量':<12}{'利用率':<10}")

hydro_total_capacity = sum(h.params.max_power for h in system_model.hydro_units.values())
for t in T:
    print(f"{t:<6d}", end='')
    hour_total = 0
    for hydro in system_model.hydro_units.values():
        power = hydro.vars['power'][t].X
        hour_total += power
        print(f"{power:<12.1f}", end='')
    hydro_total_by_hour.append(hour_total)
    utilization = hour_total / hydro_total_capacity * 100 if hydro_total_capacity > 0 else 0
    print(f"{hour_total:<12.1f}{hydro_total_capacity:<12.1f}{utilization:<10.1f}%")

print(f"\n水电总容量: {hydro_total_capacity:.1f} MW")
print(f"水电日总电量: {sum(hydro_total_by_hour):.1f} MWh")

# 3. PSH充放电分析
print("\n【PSH充放电】(MW)")
print(f"{'时段':<6}", end='')
for psh_id in ['PSH_B2', 'PSH_B5']:
    print(f"{psh_id}_充电 {psh_id}_放电 ", end='')
print(f"{'净注入':<12}{'SOC_B2':<12}{'SOC_B5':<12}")

psh_charge_by_hour = []
psh_discharge_by_hour = []
for t in T:
    print(f"{t:<6d}", end='')
    net_injection = 0
    soc_b2 = 0
    soc_b5 = 0
    
    for psh_id in ['PSH_B2', 'PSH_B5']:
        psh = system_model.psh_units[psh_id]
        charge = psh.vars['charge'][t].X
        discharge = psh.vars['discharge'][t].X
        soc = psh.vars['soc'][t].X
        
        net_injection += (discharge - charge)
        if psh_id == 'PSH_B2':
            soc_b2 = soc
        else:
            soc_b5 = soc
        
        print(f"{charge:<10.1f}{discharge:<10.1f} ", end='')
    
    psh_charge_by_hour.append(charge)
    psh_discharge_by_hour.append(discharge)
    print(f"{net_injection:<12.1f}{soc_b2:<12.3f}{soc_b5:<12.3f}")

# 4. 负荷与平衡分析
print("\n【功率平衡】(MW)")
print(f"{'时段':<6}{'负荷':<12}{'火电':<12}{'水电':<12}{'可再生':<12}{'PSH净':<12}{'切负荷':<12}{'缺口':<12}")

load_by_hour = []
renewable_by_hour = []
load_shed_by_hour = []
shortage_by_hour = []

for t in T:
    row = day_data.iloc[t]
    load = row['load_mw']
    renewable = row['pv_mw'] + row['wind_mw']
    
    # 提取切负荷
    load_shed_t = sum(
        model.getVarByName(f"load_shed[{bus_id},{t}]").X 
        for bus_id in system_model.buses.keys()
    )
    
    # PSH净注入
    psh_net = 0
    for psh_id in ['PSH_B2', 'PSH_B5']:
        psh = system_model.psh_units[psh_id]
        psh_net += (psh.vars['discharge'][t].X - psh.vars['charge'][t].X)
    
    # 计算能量缺口
    generation = thermal_total_by_hour[t] + hydro_total_by_hour[t] + renewable + psh_net
    shortage = load - generation - load_shed_t
    
    load_by_hour.append(load)
    renewable_by_hour.append(renewable)
    load_shed_by_hour.append(load_shed_t)
    shortage_by_hour.append(shortage)
    
    print(f"{t:<6d}{load:<12.1f}{thermal_total_by_hour[t]:<12.1f}{hydro_total_by_hour[t]:<12.1f}"
          f"{renewable:<12.1f}{psh_net:<12.1f}{load_shed_t:<12.1f}{shortage:<12.1f}")

print("\n" + "="*100)
print("【统计汇总】")
print("="*100)
print(f"总负荷: {sum(load_by_hour):.1f} MWh")
print(f"火电发电: {sum(thermal_total_by_hour):.1f} MWh ({sum(thermal_total_by_hour)/sum(load_by_hour)*100:.1f}%)")
print(f"水电发电: {sum(hydro_total_by_hour):.1f} MWh ({sum(hydro_total_by_hour)/sum(load_by_hour)*100:.1f}%)")
print(f"可再生发电: {sum(renewable_by_hour):.1f} MWh ({sum(renewable_by_hour)/sum(load_by_hour)*100:.1f}%)")
print(f"PSH充电: {sum(psh_charge_by_hour):.1f} MWh")
print(f"PSH放电: {sum(psh_discharge_by_hour):.1f} MWh")
print(f"PSH净贡献: {sum(psh_discharge_by_hour) - sum(psh_charge_by_hour):.1f} MWh")
print(f"切负荷: {sum(load_shed_by_hour):.1f} MWh ({sum(load_shed_by_hour)/sum(load_by_hour)*100:.1f}%)")
print(f"能量平衡误差: {sum(shortage_by_hour):.3f} MWh")

# 5. 关键时段分析
print("\n" + "="*100)
print("【关键问题诊断】")
print("="*100)

# 找出切负荷最严重的时段
max_shed_hour = np.argmax(load_shed_by_hour)
print(f"\n切负荷最严重时段: t={max_shed_hour}, 切负荷={load_shed_by_hour[max_shed_hour]:.1f} MW")
print(f"  该时段负荷: {load_by_hour[max_shed_hour]:.1f} MW")
print(f"  火电出力: {thermal_total_by_hour[max_shed_hour]:.1f} MW (容量{thermal_total_capacity:.1f} MW, 利用率{thermal_total_by_hour[max_shed_hour]/thermal_total_capacity*100:.1f}%)")
print(f"  水电出力: {hydro_total_by_hour[max_shed_hour]:.1f} MW (容量{hydro_total_capacity:.1f} MW)")
print(f"  可再生: {renewable_by_hour[max_shed_hour]:.1f} MW")

# 检查是否有时段火电未满发
undersupply_hours = [t for t in T if thermal_total_by_hour[t] < thermal_total_capacity * 0.95]
print(f"\n火电未满发时段数: {len(undersupply_hours)}/24")
if undersupply_hours:
    print(f"  未满发时段: {undersupply_hours[:10]}{'...' if len(undersupply_hours) > 10 else ''}")
    
# 检查PSH是否能做更多时移
psh_discharge_hours = [t for t in T if psh_discharge_by_hour[t] > 100]
psh_charge_hours = [t for t in T if psh_charge_by_hour[t] > 100]
print(f"\nPSH放电时段: {len(psh_discharge_hours)}/24")
print(f"PSH充电时段: {len(psh_charge_hours)}/24")

print("\n" + "="*100)
print("【结论】")
print("="*100)
print("如果火电大部分时段满发，说明系统总体供电能力不足；")
print("如果火电有时段未满发，但有切负荷，说明：")
print("  1. 电网传输约束导致无法调度火电到缺电节点")
print("  2. PSH容量不足以完全实现时移")
print("  3. 水电日总电量约束限制了灵活调度")
