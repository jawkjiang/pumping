import pandas as pd
import matplotlib.pyplot as plt

# 读取数据
df_data = pd.read_csv('data/step1_preprocess/step1_timeseriesData_20251030_204710.csv')

# Day 188 (day_index=188, 对应数据行4488-4511)
day188 = df_data.iloc[4488:4512].copy()
day188['hour'] = range(24)

# 计算每时刻的可再生出力和净负荷
day188['renewable'] = day188['pv_mw'] + day188['wind_mw']
day188['net_load'] = day188['load_mw'] - day188['renewable']
day188['surplus'] = day188['renewable'] - day188['load_mw']

print("=" * 80)
print("Day 188 逐时分析")
print("=" * 80)

print("\n每小时数据 (前10小时):")
print(day188[['hour', 'load_mw', 'pv_mw', 'wind_mw', 'renewable', 'net_load']].head(10).to_string(index=False))

print("\n\n关键统计:")
print(f"负荷总量: {day188['load_mw'].sum():,.2f} MWh")
print(f"可再生总量: {day188['renewable'].sum():,.2f} MWh")
print(f"总量差: {day188['load_mw'].sum() - day188['renewable'].sum():,.2f} MWh")

print(f"\n逐时匹配分析:")
surplus_hours = day188[day188['surplus'] > 0]
deficit_hours = day188[day188['surplus'] < 0]

print(f"  盈余时段数: {len(surplus_hours)}/24 小时")
print(f"  盈余总量: {surplus_hours['surplus'].sum():,.2f} MWh")
if len(surplus_hours) > 0:
    print(f"  最大盈余: {surplus_hours['surplus'].max():,.2f} MW (第{surplus_hours.loc[surplus_hours['surplus'].idxmax(), 'hour']:.0f}时)")

print(f"\n  缺口时段数: {len(deficit_hours)}/24 小时")
print(f"  缺口总量: {abs(deficit_hours['surplus'].sum()):,.2f} MWh")
if len(deficit_hours) > 0:
    print(f"  最大缺口: {abs(deficit_hours['surplus'].min()):,.2f} MW (第{deficit_hours.loc[deficit_hours['surplus'].idxmin(), 'hour']:.0f}时)")

print(f"\n实际需要常规机组补充: {abs(deficit_hours['surplus'].sum()):,.2f} MWh")
print(f"实际需要弃电(如无储能): {surplus_hours['surplus'].sum():,.2f} MWh")

# 检查90%消纳约束
renewable_total = day188['renewable'].sum()
max_curtailment = renewable_total * 0.1
required_curtailment = surplus_hours['surplus'].sum()

print(f"\n90%消纳约束检查:")
print(f"  可再生总量: {renewable_total:,.2f} MWh")
print(f"  最大允许弃电(10%): {max_curtailment:,.2f} MWh")
print(f"  实际需要弃电(盈余): {required_curtailment:,.2f} MWh")
if required_curtailment <= max_curtailment:
    print(f"  ✓ 满足90%消纳约束 (弃电率 {required_curtailment/renewable_total*100:.2f}%)")
else:
    print(f"  ✗ 违反90%消纳约束 (弃电率 {required_curtailment/renewable_total*100:.2f}%)")

# 可视化
fig, axes = plt.subplots(2, 1, figsize=(12, 8))

# 子图1: 负荷与可再生出力
ax1 = axes[0]
ax1.plot(day188['hour'], day188['load_mw'], 'b-', linewidth=2, label='负荷')
ax1.plot(day188['hour'], day188['renewable'], 'g-', linewidth=2, label='可再生出力')
ax1.plot(day188['hour'], day188['pv_mw'], 'y--', linewidth=1, alpha=0.7, label='光伏')
ax1.plot(day188['hour'], day188['wind_mw'], 'c--', linewidth=1, alpha=0.7, label='风电')
ax1.fill_between(day188['hour'], 0, day188['load_mw'], alpha=0.2, color='blue')
ax1.set_xlabel('小时')
ax1.set_ylabel('功率 (MW)')
ax1.set_title('Day 188: 负荷与可再生出力时序')
ax1.legend()
ax1.grid(True, alpha=0.3)

# 子图2: 净负荷(需要常规机组补充)
ax2 = axes[1]
colors = ['red' if x > 0 else 'green' for x in day188['net_load']]
ax2.bar(day188['hour'], day188['net_load'], color=colors, alpha=0.6)
ax2.axhline(y=0, color='black', linestyle='-', linewidth=0.5)
ax2.set_xlabel('小时')
ax2.set_ylabel('净负荷 (MW)')
ax2.set_title('Day 188: 净负荷 (红色=需补充, 绿色=盈余)')
ax2.grid(True, alpha=0.3)

plt.tight_layout()
plt.savefig('day188_timeseries_analysis.png', dpi=150, bbox_inches='tight')
print(f"\n图表已保存至: day188_timeseries_analysis.png")
