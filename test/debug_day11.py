import pandas as pd

# 读取验证结果
df_result = pd.read_csv('data/step3_verify/verify_results_20251101_105854.csv')

print("结果文件的列:")
print(df_result.columns.tolist())

# 读取时序数据
df_data = pd.read_csv('data/step1_preprocess/step1_timeseriesData_20251030_204710.csv')

# Day 188 (day_index=188, 对应数据行4488-4511)
day188_result = df_result[df_result['day_index'] == 188].iloc[0]
day188_data = df_data.iloc[4488:4512]

print("\n" + "=" * 60)
print("Day 188 验证结果:")
print("=" * 60)
print(f"可解性: {day188_result['feasible']}")
print(f"目标函数: {day188_result['objective']:,.2f} 元")
print(f"运行成本: {day188_result['operation_cost']:,.2f} 元")

print("\n" + "=" * 60)
print("Day 188 能量统计:")
print("=" * 60)
load_sum = day188_data['load_mw'].sum()
pv_sum = day188_data['pv_mw'].sum()
wind_sum = day188_data['wind_mw'].sum()
renewable_sum = pv_sum + wind_sum

print(f"负荷总量: {load_sum:.2f} MWh")
print(f"光伏总量: {pv_sum:.2f} MWh")
print(f"风电总量: {wind_sum:.2f} MWh")
print(f"可再生总量: {renewable_sum:.2f} MWh")
print(f"净负荷(Load-Renewable): {load_sum - renewable_sum:.2f} MWh")

print(f"\n90%消纳约束:")
print(f"  最大允许弃电: {0.1 * renewable_sum:.2f} MWh")
print(f"  可再生过剩: {renewable_sum - load_sum:.2f} MWh")
if renewable_sum > load_sum:
    print(f"  → 如果全部负荷由可再生满足，弃电需要: {renewable_sum - load_sum:.2f} MWh")
    if (renewable_sum - load_sum) > 0.1 * renewable_sum:
        print(f"  ⚠️ 超过90%约束限制!")
    else:
        print(f"  ✓ 在90%约束范围内")

print("\n" + "=" * 60)
print("系统容量:")
print("=" * 60)
print(f"火电总容量: 7200 MW × 24h = {7200*24} MWh")
print(f"水电日限制: 14400 MWh")
print(f"常规电源合计: {7200*24 + 14400} MWh")

