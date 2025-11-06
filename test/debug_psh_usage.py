"""
调试：为什么PSH建了却不用？
"""
from step3_baseModelVerify import PowerSystemModel
import pandas as pd

# 初始化模型
system_model = PowerSystemModel(
    system_constants_path="step1_systemConstants_20251030_204710.json",
    network_topology_path="network_topology.json",
    timeseries_data_path="data/step1_preprocess/step1_timeseriesData_20251030_204710.csv"
)

# 加载Day 17数据
day_data = system_model.get_day_data(17)

# 手动设置PSH容量：8000 MWh在B2节点
psh_capacity_manual = {
    'PSH_B1': {'installed': False, 'power_capacity': 0.0, 'energy_capacity': 0.0},
    'PSH_B2': {'installed': True, 'power_capacity': 2000.0, 'energy_capacity': 8000.0},
    'PSH_B3': {'installed': False, 'power_capacity': 0.0, 'energy_capacity': 0.0},
    'PSH_B4': {'installed': False, 'power_capacity': 0.0, 'energy_capacity': 0.0},
    'PSH_B5': {'installed': False, 'power_capacity': 0.0, 'energy_capacity': 0.0},
    'PSH_B6': {'installed': False, 'power_capacity': 0.0, 'energy_capacity': 0.0}
}

print("\n" + "="*80)
print("测试：给定PSH容量(8000 MWh @ B2)，运行子问题")
print("="*80)

# 运行子问题
sub_result = system_model._solve_subproblem(day_data, psh_capacity_manual)

print(f"\n子问题状态: {sub_result['status']}")
print(f"运行成本: {sub_result['operation_cost']:,.0f} 元")
print(f"切负荷: {sub_result.get('load_shed_mwh', 0):.2f} MWh")
print(f"PSH充电: {sub_result.get('psh_charge_mwh', 0):.2f} MWh")
print(f"PSH放电: {sub_result.get('psh_discharge_mwh', 0):.2f} MWh")

print("\n对比：无PSH的情况")
psh_capacity_zero = {psh_id: {'installed': False, 'power_capacity': 0.0, 'energy_capacity': 0.0} 
                     for psh_id in psh_capacity_manual.keys()}
sub_result_no_psh = system_model._solve_subproblem(day_data, psh_capacity_zero)
print(f"运行成本(无PSH): {sub_result_no_psh['operation_cost']:,.0f} 元")
print(f"切负荷(无PSH): {sub_result_no_psh.get('load_shed_mwh', 0):.2f} MWh")
