"""
调试：为什么"最多2个PSH"约束下PSH不起作用
"""
from step3_baseModelVerify import PowerSystemModel

system_model = PowerSystemModel(
    system_constants_path="step1_systemConstants_20251030_204710.json",
    network_topology_path="network_topology.json",
    timeseries_data_path="data/step1_preprocess/step1_timeseriesData_20251030_204710.csv"
)

day_data = system_model.get_day_data(17)

# 测试1：无PSH
print("\n" + "="*80)
print("测试1：无PSH")
print("="*80)
psh_capacity_none = {
    psh_id: {'installed': False, 'power_capacity': 0.0, 'energy_capacity': 0.0}
    for psh_id in system_model.psh_units.keys()
}
sub_result_none = system_model._solve_subproblem(day_data, psh_capacity_none)
print(f"运行成本: {sub_result_none['operation_cost']:,.0f} 元")
print(f"切负荷: {sub_result_none.get('load_shed_mwh', 0):.2f} MWh")

# 测试2：2个PSH (B1和B4各4000 MWh - 最小容量)
print("\n" + "="*80)
print("测试2：2个PSH @ B1和B4 (各4000 MWh)")
print("="*80)
psh_capacity_2_min = {
    'PSH_B1': {'installed': True, 'power_capacity': 1000.0, 'energy_capacity': 4000.0},
    'PSH_B2': {'installed': False, 'power_capacity': 0.0, 'energy_capacity': 0.0},
    'PSH_B3': {'installed': False, 'power_capacity': 0.0, 'energy_capacity': 0.0},
    'PSH_B4': {'installed': True, 'power_capacity': 1000.0, 'energy_capacity': 4000.0},
    'PSH_B5': {'installed': False, 'power_capacity': 0.0, 'energy_capacity': 0.0},
    'PSH_B6': {'installed': False, 'power_capacity': 0.0, 'energy_capacity': 0.0}
}
sub_result_2min = system_model._solve_subproblem(day_data, psh_capacity_2_min)
print(f"运行成本: {sub_result_2min['operation_cost']:,.0f} 元")
print(f"切负荷: {sub_result_2min.get('load_shed_mwh', 0):.2f} MWh")
print(f"PSH充电: {sub_result_2min.get('psh_charge_mwh', 0):.2f} MWh")
print(f"PSH放电: {sub_result_2min.get('psh_discharge_mwh', 0):.2f} MWh")

# 测试3：2个PSH (B1和B4各12000 MWh - 最大容量)
print("\n" + "="*80)
print("测试3：2个PSH @ B1和B4 (各12000 MWh)")
print("="*80)
psh_capacity_2_max = {
    'PSH_B1': {'installed': True, 'power_capacity': 3000.0, 'energy_capacity': 12000.0},
    'PSH_B2': {'installed': False, 'power_capacity': 0.0, 'energy_capacity': 0.0},
    'PSH_B3': {'installed': False, 'power_capacity': 0.0, 'energy_capacity': 0.0},
    'PSH_B4': {'installed': True, 'power_capacity': 3000.0, 'energy_capacity': 12000.0},
    'PSH_B5': {'installed': False, 'power_capacity': 0.0, 'energy_capacity': 0.0},
    'PSH_B6': {'installed': False, 'power_capacity': 0.0, 'energy_capacity': 0.0}
}
sub_result_2max = system_model._solve_subproblem(day_data, psh_capacity_2_max)
print(f"运行成本: {sub_result_2max['operation_cost']:,.0f} 元")
print(f"切负荷: {sub_result_2max.get('load_shed_mwh', 0):.2f} MWh")
print(f"PSH充电: {sub_result_2max.get('psh_charge_mwh', 0):.2f} MWh")
print(f"PSH放电: {sub_result_2max.get('psh_discharge_mwh', 0):.2f} MWh")

# 测试4：2个不同位置 (B2和B5)
print("\n" + "="*80)
print("测试4：2个PSH @ B2和B5 (各12000 MWh)")
print("="*80)
psh_capacity_b2b5 = {
    'PSH_B1': {'installed': False, 'power_capacity': 0.0, 'energy_capacity': 0.0},
    'PSH_B2': {'installed': True, 'power_capacity': 3000.0, 'energy_capacity': 12000.0},
    'PSH_B3': {'installed': False, 'power_capacity': 0.0, 'energy_capacity': 0.0},
    'PSH_B4': {'installed': False, 'power_capacity': 0.0, 'energy_capacity': 0.0},
    'PSH_B5': {'installed': True, 'power_capacity': 3000.0, 'energy_capacity': 12000.0},
    'PSH_B6': {'installed': False, 'power_capacity': 0.0, 'energy_capacity': 0.0}
}
sub_result_b2b5 = system_model._solve_subproblem(day_data, psh_capacity_b2b5)
print(f"运行成本: {sub_result_b2b5['operation_cost']:,.0f} 元")
print(f"切负荷: {sub_result_b2b5.get('load_shed_mwh', 0):.2f} MWh")
print(f"PSH充电: {sub_result_b2b5.get('psh_charge_mwh', 0):.2f} MWh")
print(f"PSH放电: {sub_result_b2b5.get('psh_discharge_mwh', 0):.2f} MWh")

print("\n" + "="*80)
print("结论分析")
print("="*80)
print(f"无PSH vs 2个PSH(B1+B4,max): 节省 {sub_result_none['operation_cost'] - sub_result_2max['operation_cost']:,.0f} 元")
print(f"无PSH vs 2个PSH(B2+B5,max): 节省 {sub_result_none['operation_cost'] - sub_result_b2b5['operation_cost']:,.0f} 元")
