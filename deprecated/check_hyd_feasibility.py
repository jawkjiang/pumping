import pandas as pd

# 从Excel读取水电数据
excel_file = 'PSP_Input.xlsx'
df_hyd = pd.read_excel(excel_file, sheet_name='HYDDATA', index_col=0)
df_hyd.index = df_hyd.index.str.strip()

print("水电站数据检查：")
print("=" * 60)
for h in df_hyd.index:
    pmin = df_hyd.loc[h, 'PMIN']  # MW
    daily_limit = df_hyd.loc[h, 'B']  # MWh
    
    # 计算如果24小时都以Pmin运行的发电量
    min_daily_generation = pmin * 24  # MWh
    
    feasible = min_daily_generation <= daily_limit
    
    print(f"\n{h}:")
    print(f"  Pmin = {pmin} MW")
    print(f"  日发电量上限 = {daily_limit} MWh")
    print(f"  24小时最小发电量 (24*Pmin) = {min_daily_generation} MWh")
    print(f"  可行性: {'✓ 可行' if feasible else '✗ 不可行 - Pmin过高!'}")
    if not feasible:
        print(f"  超出量: {min_daily_generation - daily_limit} MWh ({(min_daily_generation/daily_limit-1)*100:.1f}%)")
