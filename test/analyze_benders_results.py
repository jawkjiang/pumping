"""
查看Benders分解结果的详细信息
"""
import pandas as pd

df = pd.read_csv('data/step3_verify/verify_results_20251101_115640.csv')

print("="*80)
print("Benders分解结果统计")
print("="*80)

# 基本信息
print(f"\n可解天数: {df['feasible'].sum()}/365")
print(f"平均迭代次数: {df['iterations'].mean():.2f}")
print(f"最大迭代次数: {df['iterations'].max()}")

# 成本统计
print(f"\n成本统计:")
print(f"  平均总成本: {df['objective'].mean():,.2f} 元")
print(f"  平均投资成本: {df['investment_cost'].mean():,.2f} 元")
print(f"  平均运行成本: {df['operation_cost'].mean():,.2f} 元")

# 能量统计
print(f"\n能量统计:")
print(f"  平均负荷: {df['load_total_mwh'].mean():,.2f} MWh")
print(f"  平均火电: {df['thermal_total_mwh'].mean():,.2f} MWh")
print(f"  平均水电: {df['hydro_total_mwh'].mean():,.2f} MWh")
print(f"  平均可再生可用: {df['renewable_available_mwh'].mean():,.2f} MWh")
print(f"  平均可再生实际: {df['renewable_actual_mwh'].mean():,.2f} MWh")
print(f"  平均弃电: {df['renewable_curtail_mwh'].mean():,.2f} MWh")
print(f"  平均切负荷: {df['load_shed_mwh'].mean():,.2f} MWh")

# PSH统计
print(f"\n抽蓄统计:")
print(f"  平均PSH功率容量: {df['psh_power_capacity_mw'].mean():,.2f} MW")
print(f"  平均PSH储能容量: {df['psh_energy_capacity_mwh'].mean():,.2f} MWh")
print(f"  平均PSH充电: {df['psh_charge_mwh'].mean():,.2f} MWh")
print(f"  平均PSH放电: {df['psh_discharge_mwh'].mean():,.2f} MWh")

# 利用率
print(f"\n利用率:")
print(f"  平均可再生利用率: {df['renewable_utilization'].mean()*100:.2f}%")

# 成本分解
print(f"\n成本分解:")
print(f"  平均火电成本: {df['thermal_cost'].mean():,.2f} 元")
print(f"  平均弃电成本: {df['curtail_cost'].mean():,.2f} 元")
print(f"  平均切负荷成本: {df['shed_cost'].mean():,.2f} 元")

# 查看几个典型日
print(f"\n典型日详情:")
print("\nDay 17 (高负荷日):")
day17 = df[df['day_index'] == 17].iloc[0]
print(f"  总成本: {day17['objective']:,.2f} 元 (投资: {day17['investment_cost']:,.2f}, 运行: {day17['operation_cost']:,.2f})")
print(f"  火电: {day17['thermal_total_mwh']:,.2f} MWh, 切负荷: {day17['load_shed_mwh']:,.2f} MWh")
print(f"  PSH: 功率{day17['psh_power_capacity_mw']:.2f}MW, 储能{day17['psh_energy_capacity_mwh']:.2f}MWh")
print(f"  迭代次数: {day17['iterations']}")

print("\nDay 188 (高可再生日):")
day188 = df[df['day_index'] == 188].iloc[0]
print(f"  总成本: {day188['objective']:,.2f} 元 (投资: {day188['investment_cost']:,.2f}, 运行: {day188['operation_cost']:,.2f})")
print(f"  弃电: {day188['renewable_curtail_mwh']:,.2f} MWh, 利用率: {day188['renewable_utilization']*100:.2f}%")
print(f"  PSH: 功率{day188['psh_power_capacity_mw']:.2f}MW, 储能{day188['psh_energy_capacity_mwh']:.2f}MWh")
print(f"  迭代次数: {day188['iterations']}")

# 显示所有列名
print(f"\n所有输出列:")
for col in df.columns:
    print(f"  - {col}")
