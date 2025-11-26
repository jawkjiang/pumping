"""
测试能量平衡公式的对称性
验证充放电比例是否违反热力学定律
"""
import numpy as np

# 物理参数
eta_c = 0.75  # 充电效率
eta_d = 0.9   # 放电效率

# 观测数据（从verify_psh_dispatch.py）
observed_data = {
    'Day0': {'charge': 7875, 'discharge': 4753.1},
    'Day1': {'charge': 5375, 'discharge': 3065.6},
}

# 理论分析
print("=" * 60)
print("能量平衡公式分析")
print("=" * 60)

print(f"\n充电效率 η_c = {eta_c}")
print(f"放电效率 η_d = {eta_d}")
print(f"往返效率 = {eta_c * eta_d:.4f}")

print("\n物理定律：")
print("假设一个典型日（24小时）")
print("- 初始SOC = 0.5，最终SOC = 0.5")
print("- 因此：ΔE_stored = 0")
print("\n能量守恒：")
print("E_stored_change = η_c × P_charge - P_discharge / η_d = 0")
print("因此：P_discharge / P_charge = η_c / (1/η_d) = η_c × η_d")

expected_ratio = eta_c * eta_d
print(f"\n理论放电/充电比 = {eta_c} × {eta_d} = {expected_ratio:.4f}")
print(f"理论充电/放电比 = 1/{expected_ratio:.4f} = {1/expected_ratio:.4f}")

print("\n" + "=" * 60)
print("观测数据分析")
print("=" * 60)

for day, data in observed_data.items():
    charge = data['charge']
    discharge = data['discharge']
    ratio_actual = charge / discharge
    ratio_theoretical = 1 / expected_ratio
    
    print(f"\n{day}:")
    print(f"  充电总量: {charge:,.1f} MWh")
    print(f"  放电总量: {discharge:,.1f} MWh")
    print(f"  实际比值 (充电/放电): {ratio_actual:.4f}")
    print(f"  理论比值: {ratio_theoretical:.4f}")
    print(f"  差异: {ratio_actual - ratio_theoretical:.4f} ({(ratio_actual/ratio_theoretical - 1)*100:.1f}%)")
    
    # 计算能量不平衡
    energy_in_stored = charge * eta_c
    energy_out_released = discharge / eta_d
    energy_imbalance = energy_in_stored - energy_out_released
    
    print(f"\n  能量分析:")
    print(f"    充电存储的能量: {charge} × {eta_c} = {energy_in_stored:,.1f} MWh")
    print(f"    放电需要的能量: {discharge} / {eta_d} = {energy_out_released:,.1f} MWh")
    print(f"    能量差异 (应为0): {energy_imbalance:,.1f} MWh")
    print(f"    相对差异: {energy_imbalance / max(energy_in_stored, energy_out_released) * 100:.2f}%")

print("\n" + "=" * 60)
print("问题诊断")
print("=" * 60)

print("\n当前公式: SOC_change × E_cap = η_c × P_charge - P_discharge / η_d")
print("\n如果优化器看到:")
print("  - 充电1个单位 → 存储0.75个单位")
print("  - 放电0.675个单位（网侧） → 消耗0.75个单位储能（因为÷0.9）")
print("  - 这是对称的！")

print("\n但如果P_discharge的定义不同:")
print("  - P_discharge = 网侧输出功率")
print("  - 则从储能取出 = P_discharge / η_d")
print("  - 这需要 P_discharge / η_d = 0.675 （才能保证SOC变化=0）")
print("  - 但实际得到 P_discharge ≈ 4753 （远大于 0.675）")

print("\n可能的根本错误：")
print("1. 公式中η_d的应用可能反向了")
print("2. P_discharge的定义理解错误")
print("3. 能量平衡约束未被正确执行")

# 验证能量守恒违反
print("\n" + "=" * 60)
print("能量守恒验证")
print("=" * 60)

for day, data in observed_data.items():
    charge = data['charge']
    discharge = data['discharge']
    
    # 情况1：假设初始SOC=最终SOC=0.5
    energy_stored = charge * eta_c  # 能进储能的
    energy_released = discharge / eta_d  # 从储能出来的
    net_energy_change = energy_stored - energy_released
    
    print(f"\n{day} (假设初始SOC=最终SOC=0.5):")
    print(f"  净能量变化应为: 0")
    print(f"  实际净能量变化: {net_energy_change:,.1f} MWh")
    print(f"  ⚠️  VIOLATION: {'是的！能量守恒被破坏！' if abs(net_energy_change) > 1 else '满足（可能四舍五入）'}")
