"""
分析索引 187 这一天的数据
"""
import pandas as pd
import numpy as np

load = pd.read_csv('load.csv', sep=';')
pv = pd.read_csv('pv.csv', sep=';')
wind = pd.read_csv('wind.csv', sep=';')

day = 187
start = day * 24
end = (day + 1) * 24

print(f"Day {day+1} (index {day})")
print(f"Load max: {load.iloc[start:end,1].max():.1f} MW")
print(f"PV max:   {pv.iloc[start:end,1].max():.1f} MW")
print(f"Wind max: {wind.iloc[start:end,1].max():.1f} MW")

net_load = load.iloc[start:end,1].values - pv.iloc[start:end,1].values - wind.iloc[start:end,1].values
print(f"Net load max: {net_load.max():.1f} MW")
print(f"Net load min: {net_load.min():.1f} MW")
print(f"System capacity: 10200 MW (7200 thermal + 3000 hydro)")

if net_load.max() > 10200:
    print(f"\n⚠️ 警告: 净负荷超过系统容量 {net_load.max()-10200:.1f} MW!")

print("\nHourly net load:")
for i in range(24):
    marker = " ⚠️ EXCEEDS CAPACITY" if net_load[i] > 10200 else ""
    print(f"  T{i+1:2d}: {net_load[i]:7.1f} MW{marker}")
