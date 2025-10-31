import pandas as pd

df = pd.read_excel('PSP_Input.xlsx', sheet_name='GENDATA')
print('火电机组成本系数:')
print(df[['PMAX', 'PMIN', 'B']])
print(f'\n平均成本: {df["B"].mean():.2f} 元/MWh')
print(f'成本范围: {df["B"].min():.2f} - {df["B"].max():.2f} 元/MWh')
