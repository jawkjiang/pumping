import pandas as pd

df = pd.read_excel('PSP_Input.xlsx', sheet_name='LineData')
print("B1相关线路:")
print(df[(df['From']==1) | (df['To']==1)])

print("\n计算 1/X (电纳):")
print(f"L1 (B1-B4): 1/{df.loc[0, 'X']:.6f} = {1/df.loc[0, 'X']:.3f}")
print(f"L2 (B1-B2): 1/{df.loc[1, 'X']:.6f} = {1/df.loc[1, 'X']:.3f}")

print("\n对比IIS中的系数:")
print("  x352 + 17.647 * x691 = 0  (推测是 L1: B1-B4)")
print("  x351 + 11.628 * x739 = 0  (推测是 L2: B1-B2)")
