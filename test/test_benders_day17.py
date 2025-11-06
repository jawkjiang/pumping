"""
测试Day 17的Benders分解 - 诊断为何不建PSH
"""
from step3_baseModelVerify import PowerSystemModel

# 初始化模型
system_model = PowerSystemModel(
    system_constants_path="step1_systemConstants_20251030_204710.json",
    network_topology_path="network_topology.json",
    timeseries_data_path="data/step1_preprocess/step1_timeseriesData_20251030_204710.csv"
)

# Day 17: 已知有大量切负荷的日子
print("\n" + "="*80)
print("测试 Day 17 - Benders分解")
print("="*80)

result = system_model.solve_single_day_benders(
    day_index=17, 
    max_iterations=30,
    optimality_gap=0.002,  # 0.2%收敛条件
    verbose=True
)

print("\n" + "="*80)
print("最终结果:")
print("="*80)
for key, value in result.items():
    if key != 'psh_capacity':
        print(f"{key}: {value}")

if 'psh_capacity' in result:
    print("\nPSH配置:")
    for psh_id, config in result['psh_capacity'].items():
        if config['installed']:
            print(f"  {psh_id}: 安装 - 功率{config['power_capacity']:.0f}MW, 储能{config['energy_capacity']:.0f}MWh")
        else:
            print(f"  {psh_id}: 未安装")
