import pandas as pd

df = pd.read_csv('data/step3_verify/verify_results_20251101_113546.csv')
d188 = df[df['day_index'] == 188]

print('Day 188结果:')
print(d188[['day_index', 'feasible', 'objective', 'operation_cost']].to_string())
print(f'\n成本: {d188["objective"].values[0]:.2f} 元')

print(f'\n全部天数成本统计:')
print(df['objective'].describe())

print(f'\n成本为0的天数: {(df["objective"] == 0).sum()}/365')
print(f'成本>0的天数: {(df["objective"] > 0).sum()}/365')

# 显示成本最高的几天
print('\n成本最高的10天:')
print(df.nlargest(10, 'objective')[['day_index', 'objective']].to_string())
