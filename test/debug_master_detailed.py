"""
调试Master问题
"""
from step3_baseModelVerify import PowerSystemModel

system_model = PowerSystemModel(
    system_constants_path="step1_systemConstants_20251030_204710.json",
    network_topology_path="network_topology.json",
    timeseries_data_path="data/step1_preprocess/step1_timeseriesData_20251030_204710.csv"
)

# 第1次割：sensitivity=5000
benders_cuts = [{
    'type': 'optimality',
    'operation_cost': 275884028.64,
    'sensitivity': 5000.0
}]

print("="*80)
print("测试Master问题（加入第1个割后）")
print("="*80)

master_result = system_model._solve_master_problem(benders_cuts)

print(f"\nMaster状态: {master_result['status']}")
print(f"Master目标值: {master_result['objective']:,.0f} 元")
print(f"投资成本: {master_result['investment_cost']:,.0f} 元")
print(f"Theta: {master_result['theta']:,.0f} 元")

print("\nPSH配置:")
total_energy = 0
for psh_id, config in master_result['psh_capacity'].items():
    print(f"  {psh_id}: installed={config['installed']}, energy={config['energy_capacity']:.0f} MWh")
    total_energy += config['energy_capacity']

print(f"\n总PSH储能: {total_energy:.0f} MWh")

# 验证约束：theta >= operation_cost - sensitivity * total_psh_energy
# theta >= 275884028.64 - 5000 * total_energy
rhs = 275884028.64 - 5000 * total_energy
print(f"\n割约束验证:")
print(f"  theta = {master_result['theta']:,.2f}")
print(f"  RHS (operation_cost - 5000*PSH) = {rhs:,.2f}")
print(f"  约束满足? {master_result['theta'] >= rhs - 1}")

# 计算目标函数
annual_to_daily_factor = 1.0 / 366.0
psh_invest_cost_per_mwh_daily = 12000 * annual_to_daily_factor
expected_obj = psh_invest_cost_per_mwh_daily * total_energy + master_result['theta']
print(f"\n目标函数验证:")
print(f"  投资成本 (32.79元/MWh * {total_energy:.0f}MWh) = {psh_invest_cost_per_mwh_daily * total_energy:,.2f}")
print(f"  Theta = {master_result['theta']:,.2f}")
print(f"  总和 = {expected_obj:,.2f}")
print(f"  实际目标值 = {master_result['objective']:,.2f}")
