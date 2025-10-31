"""
分析 Day 188 为什么不可行
详细检查负荷、发电和约束条件
"""

import pandas as pd
import numpy as np

print("=" * 80)
print("Day 188 不可行性分析")
print("=" * 80)
print()

# 读取数据
df_load = pd.read_csv('load.csv', delimiter=';')
df_pv = pd.read_csv('pv.csv', delimiter=';')
df_wind = pd.read_csv('wind.csv', delimiter=';')

# 读取水电数据
excel_file = 'PSP_Input.xlsx'
df_hyd = pd.read_excel(excel_file, sheet_name='HYDDATA', index_col=0)
df_hyd.index = df_hyd.index.str.strip()

# Day 188 数据（索引187）
day_index = 187
start_hour = day_index * 24
end_hour = start_hour + 24

print(f"Day 188 (数组索引 {day_index}, 数据行 {start_hour}-{end_hour-1})")
print()

# 提取24小时数据
hours = range(24)
load = np.array([df_load.loc[start_hour + t, 'Elia Grid Load'] for t in hours])
pv = np.array([df_pv.loc[start_hour + t, 'Measured & Upscaled'] for t in hours])
wind = np.array([df_wind.loc[start_hour + t, 'Measured & Upscaled'] for t in hours])

# 计算净负荷
net_load = load - pv - wind

print("=" * 80)
print("1. 基本数据统计")
print("=" * 80)
print(f"负荷 (MW):   最大={load.max():8.1f},  最小={load.min():8.1f},  日总量={load.sum():10.1f} MWh")
print(f"光伏 (MW):   最大={pv.max():8.1f},  最小={pv.min():8.1f},  日总量={pv.sum():10.1f} MWh")
print(f"风电 (MW):   最大={wind.max():8.1f},  最小={wind.min():8.1f},  日总量={wind.sum():10.1f} MWh")
print(f"净负荷 (MW): 最大={net_load.max():8.1f},  最小={net_load.min():8.1f}")
print()

# 统计可再生能源过剩情况
surplus_hours = np.sum(net_load < 0)
surplus_energy = np.sum(net_load[net_load < 0]) * -1

print(f"可再生能源过剩时段: {surplus_hours}/24 小时")
print(f"累计过剩能量: {surplus_energy:.1f} MWh")
print()

print("=" * 80)
print("2. 逐时段详细分析")
print("=" * 80)
print(f"{'时段':>4} {'负荷(MW)':>10} {'光伏(MW)':>10} {'风电(MW)':>10} {'净负荷(MW)':>12} {'状态'}")
print("-" * 80)

for t in hours:
    status = "过剩" if net_load[t] < 0 else "需求"
    print(f"T{t+1:2d}  {load[t]:10.1f} {pv[t]:10.1f} {wind[t]:10.1f} {net_load[t]:12.1f}   {status}")

print()

print("=" * 80)
print("3. 系统容量分析")
print("=" * 80)

# 系统容量
thermal_capacity = 7200  # MW
hydro_capacity = 3000    # MW (假设)
total_conventional = thermal_capacity + hydro_capacity

print(f"火电总容量: {thermal_capacity} MW")
print(f"水电总容量: {hydro_capacity} MW")
print(f"常规机组合计: {total_conventional} MW")
print()

# 检查峰荷时段
max_netload_hour = np.argmax(net_load)
max_netload = net_load[max_netload_hour]

print(f"最大净负荷时段: T{max_netload_hour+1}, 净负荷={max_netload:.1f} MW")
if max_netload > thermal_capacity:
    print(f"  → 火电不足，需要水电: {max_netload - thermal_capacity:.1f} MW")
else:
    print(f"  → 火电足够，水电可停机")
print()

print("=" * 80)
print("4. 水电约束检查")
print("=" * 80)

for h in df_hyd.index:
    pmin = df_hyd.loc[h, 'PMIN']
    pmax = df_hyd.loc[h, 'PMAX']
    daily_limit = df_hyd.loc[h, 'B']  # MWh
    
    print(f"\n{h}:")
    print(f"  Pmin = {pmin} MW")
    print(f"  Pmax = {pmax} MW")
    print(f"  日发电量上限 = {daily_limit} MWh")
    print(f"  如果24小时满发 = {pmax * 24} MWh")
    print(f"  如果24小时以Pmin运行 = {pmin * 24} MWh")
    
    if pmin * 24 > daily_limit:
        print(f"  ⚠️  警告: 24h*Pmin ({pmin * 24} MWh) > 日限制 ({daily_limit} MWh)")

print()

print("=" * 80)
print("5. 能量平衡可行性分析")
print("=" * 80)

# 计算如果允许全部弃风弃光，常规机组需要供应多少
total_load_energy = load.sum()
max_conventional_energy = thermal_capacity * 24 + 14400  # 火电24h + 水电日限

print(f"日总负荷需求: {total_load_energy:.1f} MWh")
print(f"常规机组最大供应能力: {max_conventional_energy:.1f} MWh")
print(f"  - 火电 (假设24h满发): {thermal_capacity * 24:.1f} MWh")
print(f"  - 水电 (日发电量上限): 14400.0 MWh")
print()

if total_load_energy > max_conventional_energy:
    print("❌ 能量不足: 即使常规机组满发也无法满足负荷")
else:
    print("✓ 能量充足: 常规机组理论上能满足负荷")
    
print()

print("=" * 80)
print("6. 关键问题诊断")
print("=" * 80)

# 场景1: 如果水电必须在所有时段都发电(Pmin>0强制)
print("\n场景A: 假设水电Pmin=0，可以完全停机")
print("-" * 50)

# 找出净负荷为正的时段（需要发电）
positive_netload_hours = net_load > 0
positive_netload_sum = net_load[positive_netload_hours].sum()
num_positive_hours = np.sum(positive_netload_hours)

print(f"需要常规机组发电的时段: {num_positive_hours}/24 小时")
print(f"这些时段的净负荷总和: {positive_netload_sum:.1f} MWh")

# 如果火电尽量承担
hydro_needed_energy = max(0, positive_netload_sum - thermal_capacity * num_positive_hours)
print(f"如果火电在需求时段满发 ({thermal_capacity} MW): {thermal_capacity * num_positive_hours:.1f} MWh")
print(f"水电需要补充: {hydro_needed_energy:.1f} MWh")

if hydro_needed_energy > 14400:
    print(f"❌ 水电日限制 (14400 MWh) 不足，缺口: {hydro_needed_energy - 14400:.1f} MWh")
else:
    print(f"✓ 水电日限制足够")

print()
print("\n场景B: 假设水电必须24小时运行")
print("-" * 50)
print("如果模型中隐含约束要求水电每个时段都必须发电(如最小技术出力)，")
print("那么即使Pmin=0，也可能因为其他约束导致水电无法停机。")
print()
print("需要检查的约束:")
print("  1. 水电爬坡约束 (RU/RD) - 可能限制停机/启动")
print("  2. 水库水位约束 - 初始/终止水位要求")  
print("  3. 功率平衡约束 - 是否强制所有机组参与")
print("  4. 水电日发电量约束 - 可能是下限而非上限？")

print()
print("\n场景C: 检查水电日发电量约束的实际含义")
print("-" * 50)

# 读取约束定义
print("从single_class.py中的约束定义:")
print("  Hyd_Daily_Generation_Limit: daily_generation <= Hyd_Daily_Limit")
print("  这是上限约束，不强制水电必须发电")
print()
print("但如果存在其他隐含约束(如水库终态约束、径流约束等)，")
print("可能导致水电即使Pmin=0也无法完全停机。")

print()
print("=" * 80)
print("7. 结论与建议")
print("=" * 80)
print()
print("Day 188 不可行的可能原因:")
print("  1. 水电日发电量上限(14400 MWh)与峰荷需求冲突")
print("  2. 可再生能源过剩时段，如果水电无法停机，会消耗日发电量额度")
print("  3. 峰荷时段又需要水电参与，导致日发电量超限")
print()
print("建议:")
print("  1. 检查模型中是否有隐含的'水电必须运行'约束")
print("  2. 考虑放宽水电日发电量限制")
print("  3. 或者将其改为'日可用水量'约束(更合理)")
print("  4. 允许水电在过剩时段完全停机")
print()
print("=" * 80)
