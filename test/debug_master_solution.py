"""
调试Benders：检查Master返回的PSH容量
"""
from step3_baseModelVerify import PowerSystemModel

system_model = PowerSystemModel(
    system_constants_path="step1_systemConstants_20251030_204710.json",
    network_topology_path="network_topology.json",
    timeseries_data_path="data/step1_preprocess/step1_timeseriesData_20251030_204710.csv"
)

day_data = system_model.get_day_data(17)

# 模拟Benders第2次迭代：添加一个割后
benders_cuts = [{
    'type': 'optimality',
    'operation_cost': 275884028.64,
    'sensitivity': 5000.0  # 每MWh PSH节省5000元
}]

print("\n" + "="*80)
print("检查Master问题返回的PSH配置")
print("="*80)

master_result = system_model._solve_master_problem(benders_cuts)

print(f"\nMaster状态: {master_result['status']}")
print(f"Master目标值: {master_result['objective']:,.0f} 元")
print(f"投资成本: {master_result['investment_cost']:,.0f} 元")
print(f"Theta: {master_result['theta']:,.0f} 元")

print("\nPSH配置:")
for psh_id, config in master_result['psh_capacity'].items():
    if config['installed']:
        print(f"  {psh_id}: 安装 - 功率{config['power_capacity']:.0f}MW, 储能{config['energy_capacity']:.0f}MWh")
    else:
        print(f"  {psh_id}: 未安装")

# 用这个配置运行子问题
print("\n" + "="*80)
print("用Master返回的配置运行子问题")
print("="*80)

sub_result = system_model._solve_subproblem(day_data, master_result['psh_capacity'])
print(f"\n子问题状态: {sub_result['status']}")
print(f"运行成本: {sub_result['operation_cost']:,.0f} 元")
print(f"切负荷: {sub_result.get('load_shed_mwh', 0):.2f} MWh")
print(f"PSH充电: {sub_result.get('psh_charge_mwh', 0):.2f} MWh")
print(f"PSH放电: {sub_result.get('psh_discharge_mwh', 0):.2f} MWh")
