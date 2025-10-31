"""
诊断抽蓄约束冲突问题
测试：如果放松终端水位约束，outlier_9 是否可行
"""

import pandas as pd

# 读取数据（使用分号分隔符）
load_data = pd.read_csv('load.csv', sep=';')
pv_data = pd.read_csv('pv.csv', sep=';')
wind_data = pd.read_csv('wind.csv', sep=';')

# outlier_9 是第 187 天（Python 索引从 0 开始，所以是 186）
# 但数据是小时级的，一天24小时，所以是行 186*24 到 186*24+23
day_index = 186
start_hour = day_index * 24
end_hour = start_hour + 24

# 检查数据格式
print(f"Load data shape: {load_data.shape}")
print(f"Load data columns: {load_data.columns.tolist()}")
print()

# 读取当天24小时数据（第二列是实际值，单位 MW）
scenario_load = load_data.iloc[start_hour:end_hour, 1].values
scenario_pv_mw = pv_data.iloc[start_hour:end_hour, 1].values  # MW
scenario_wind_mw = wind_data.iloc[start_hour:end_hour, 1].values  # MW

print(f"测试场景: outlier_9 (第{day_index+1}天，小时{start_hour}-{end_hour-1})")
print(f"读取到 {len(scenario_load)} 个数据点")
print(f"负荷范围: {scenario_load.min():.1f} - {scenario_load.max():.1f} MW")
print(f"PV 范围: {scenario_pv_mw.min():.1f} - {scenario_pv_mw.max():.1f} MW")
print(f"Wind 范围: {scenario_wind_mw.min():.1f} - {scenario_wind_mw.max():.1f} MW")
print()

# 基准功率
Sbase = 1000  # MVA

# 系统参数
gen_capacity = 7200  # MW 火电
hydro_capacity = 3000  # MW 水电
# PV 和 Wind 数据已经是 MW，不需要乘以容量

# PSH 参数（来自 Benders 最优解）
B1_capacity = 4000  # MWh
B2_capacity = 13575  # MWh
total_psh_capacity = B1_capacity + B2_capacity
psh_power_ratio = 0.125  # 功率比
eta_pump = 0.85
eta_turb = 0.92

print(f"PSH 配置:")
print(f"  B1 容量: {B1_capacity} MWh")
print(f"  B2 容量: {B2_capacity} MWh")
print(f"  总容量: {total_psh_capacity} MWh")
print(f"  最大功率: {total_psh_capacity * psh_power_ratio:.1f} MW")
print()

# 计算每个时段的净负荷 (负荷 - 可再生)
net_load = []
for t in range(24):
    load = scenario_load[t]
    pv = scenario_pv_mw[t]
    wind = scenario_wind_mw[t]
    renewable = pv + wind
    net = load - renewable
    net_load.append(net)
    
print("净负荷分析 (负荷 - 新能源):")
print(f"  最小: {min(net_load):.1f} MW (时段 {net_load.index(min(net_load))+1})")
print(f"  最大: {max(net_load):.1f} MW (时段 {net_load.index(max(net_load))+1})")
print(f"  平均: {sum(net_load)/24:.1f} MW")
print()

# 检查是否需要切负荷（没有 PSH）
available_capacity = gen_capacity + hydro_capacity
peak_net_load = max(net_load)
valley_net_load = min(net_load)

print(f"没有抽蓄时:")
print(f"  可用容量: {available_capacity} MW")
print(f"  峰期净负荷: {peak_net_load:.1f} MW")
print(f"  谷期净负荷: {valley_net_load:.1f} MW")
if peak_net_load > available_capacity:
    print(f"  ❌ 峰期缺电: {peak_net_load - available_capacity:.1f} MW")
else:
    print(f"  ✓ 峰期无缺电")
print()

# 抽蓄能量平衡分析
# 如果从50%开始，终端必须回到50%
# 总充电能量 * eta_pump = 总放电能量 / eta_turb

print("抽蓄能量约束分析:")
print(f"  初始水位: 50% = {total_psh_capacity * 0.5:.1f} MWh")
print(f"  终端水位要求: 50% = {total_psh_capacity * 0.5:.1f} MWh")
print()

# 场景1：先放后充（从50%开始）
print("方案1: 先放后充")
max_discharge_from_50 = total_psh_capacity * 0.5  # MWh
max_charge_to_50 = total_psh_capacity * 0.5  # MWh
charge_energy_needed = max_charge_to_50 / eta_pump
print(f"  最多放电: {max_discharge_from_50:.1f} MWh (50% → 0%)")
print(f"  需要充电: {max_charge_to_50:.1f} MWh (0% → 50%)")
print(f"  充电耗电: {charge_energy_needed:.1f} MWh")
print(f"  净贡献: {max_discharge_from_50 - charge_energy_needed:.1f} MWh (负数=吃电)")
print()

# 场景2：先充后放（从50%开始）
print("方案2: 先充后放")
max_charge_from_50 = total_psh_capacity * 0.5  # MWh
charge_energy_for_full = max_charge_from_50 / eta_pump
max_discharge_from_100 = total_psh_capacity * 0.5 * eta_turb  # 考虑透平效率
print(f"  最多充电: {max_charge_from_50:.1f} MWh (50% → 100%)")
print(f"  充电耗电: {charge_energy_for_full:.1f} MWh")
print(f"  可以放电: {max_discharge_from_100:.1f} MWh (100% → 50%)")
print(f"  净贡献: {max_discharge_from_100 - charge_energy_for_full:.1f} MWh (负数=吃电)")
print()

# 计算理想的抽蓄运行
# 找出净负荷低于平均的时段（充电机会）和高于平均的时段（放电机会）
avg_net_load = sum(net_load) / 24
charging_opportunity = sum([max(0, avg_net_load - nl) for nl in net_load])
discharging_opportunity = sum([max(0, nl - avg_net_load) for nl in net_load])

print("理想抽蓄运行分析:")
print(f"  平均净负荷: {avg_net_load:.1f} MW")
print(f"  低谷时段可充电量: {charging_opportunity:.1f} MWh")
print(f"  高峰时段需放电量: {discharging_opportunity:.1f} MWh")
print()

# 检查"一天一充放"约束的影响
# 如果只能充电一次、放电一次，连续时段数会受限
print("一天一充放约束影响:")
print("  约束: 每天只能启动充电一次、启动放电一次")
print("  意味着: 充电必须连续进行，放电也必须连续进行")
print("  问题: 如果负荷波动大，可能需要多次充放电才能平衡")
print()

# 关键问题
print("=" * 60)
print("关键问题诊断:")
print("=" * 60)
print()
print("1. 终端水位约束 (Reservoir_Level['T24'] == 50%):")
print("   限制了总充放电能量必须平衡")
print()
print("2. 一天一充放约束 (Start_Pump ≤ 1, Start_Generate ≤ 1):")
print("   限制了充放电的时间灵活性")
print()
print("3. 这两个约束组合可能导致:")
print("   - 无法充分利用PSH容量")
print("   - 无法在最需要的时候放电")
print("   - 对于波动大的场景，约束过于严格")
print()

print("建议解决方案:")
print("1. 放松终端水位约束: 允许 45% ≤ 终端水位 ≤ 55%")
print("2. 放松一天一充放: 允许 Start_Pump ≤ 2, Start_Generate ≤ 2")
print("3. 或者增加PSH投资容量（但Benders已经收敛，说明容量不是问题）")
