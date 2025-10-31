#!/usr/bin/env python
# -*- coding: utf-8 -*-
"""分析 outlier_9 场景的不可解原因"""

# outlier_9 (2024-07-05) 的数据
load = [5638.97, 5300.09, 5156.54, 5073.50, 5000.19, 5315.18, 5675.89, 5910.57, 
        5823.85, 5782.31, 5485.97, 5583.12, 5450.25, 5270.87, 4970.58, 4693.62, 
        4803.19, 5012.90, 5240.14, 5727.83, 6082.19, 6251.74, 6329.35, 6171.15]

wind = [1476.14, 1391.87, 1408.43, 1354.65, 1470.40, 1732.74, 1800.46, 1382.85, 
        1618.30, 1608.13, 1163.80, 964.91, 786.52, 982.29, 1485.00, 1571.57, 
        1204.30, 1165.11, 1006.39, 908.51, 510.41, 326.28, 388.92, 304.97]

pv = [0, 0, 0, 0, 0, 0, 45.81, 352.46, 793.98, 1365.96, 1466.62, 1507.27, 
      1525.30, 1647.86, 1703.59, 1691.44, 1540.35, 1560.21, 1414.07, 1065.75, 
      591.24, 132.32, 0.02, 0]

# 系统参数
thermal_max = 7200  # 火电总装机 MW
hydro_daily_limit = 14400  # 水电日能量上限 MWh (H1: 8640 + H2: 5760)

print("=" * 80)
print("outlier_9 各时段净负荷分析 (2024-07-05)")
print("=" * 80)
print(f"{'时段':<8} {'负荷':>8} {'风电':>8} {'光伏':>8} {'净负荷':>8} {'状态':<10}")
print("-" * 80)

net_load = []
for i, (l, w, p) in enumerate(zip(load, wind, pv)):
    n = l - w - p
    net_load.append(n)
    status = '**超限**' if n > thermal_max else ''
    print(f"{i:02d}:00    {l:8.1f} {w:8.1f} {p:8.1f} {n:8.1f} {status:<10}")

print("=" * 80)
print("能量平衡分析:")
print("-" * 80)
total_load = sum(load)
total_renewable = sum(wind) + sum(pv)
total_net_load = sum(net_load)
thermal_daily_max = thermal_max * 24

print(f"日总负荷:        {total_load:10.1f} MWh")
print(f"日总风光:        {total_renewable:10.1f} MWh")
print(f"日净负荷:        {total_net_load:10.1f} MWh")
print(f"火电日能量上限:  {thermal_daily_max:10.1f} MWh")
print(f"水电日能量上限:  {hydro_daily_limit:10.1f} MWh")
print(f"可控日能量上限:  {thermal_daily_max + hydro_daily_limit:10.1f} MWh")
print()
print(f"净负荷 vs 火电:  {total_net_load - thermal_daily_max:+10.1f} MWh {'(超出)' if total_net_load > thermal_daily_max else '(充足)'}")
print(f"净负荷 vs 可控:  {total_net_load - (thermal_daily_max + hydro_daily_limit):+10.1f} MWh {'(超出)' if total_net_load > thermal_daily_max + hydro_daily_limit else '(充足)'}")
print()

print("=" * 80)
print("功率平衡分析:")
print("-" * 80)
max_net_load = max(net_load)
min_net_load = min(net_load)
max_hour = net_load.index(max_net_load)
min_hour = net_load.index(min_net_load)

print(f"最大净负荷:      {max_net_load:8.1f} MW (在 {max_hour:02d}:00)")
print(f"最小净负荷:      {min_net_load:8.1f} MW (在 {min_hour:02d}:00)")
print(f"火电装机容量:    {thermal_max:8.1f} MW")
print(f"峰值超出火电:    {max_net_load - thermal_max:+8.1f} MW {'(需要水电或储能)' if max_net_load > thermal_max else '(充足)'}")
print()

exceed_hours = [i for i, n in enumerate(net_load) if n > thermal_max]
if exceed_hours:
    print(f"超出火电容量的时段: {len(exceed_hours)} 个")
    for h in exceed_hours:
        print(f"  {h:02d}:00 -> 净负荷 {net_load[h]:.1f} MW (超出 {net_load[h] - thermal_max:.1f} MW)")
else:
    print("所有时段净负荷均未超出火电容量")

print()
print("=" * 80)
print("不可解原因推断:")
print("-" * 80)

if total_net_load > thermal_daily_max + hydro_daily_limit:
    print("❌ 能量不足: 即使火电和水电满发，日总能量仍不足以满足净负荷")
    shortage = total_net_load - (thermal_daily_max + hydro_daily_limit)
    print(f"   能量缺口: {shortage:.1f} MWh")
    print(f"   需要切负荷或储能支撑")
elif max_net_load > thermal_max:
    print("⚠️  功率不足: 某些时段净负荷超过火电容量")
    print(f"   峰值净负荷: {max_net_load:.1f} MW")
    print(f"   火电容量:   {thermal_max:.1f} MW")
    print(f"   峰值缺口:   {max_net_load - thermal_max:.1f} MW")
    print()
    print("   可能原因:")
    print("   1. 水电日能量限制 (14400 MWh) 无法在峰值时段全力支撑")
    print("   2. 储能容量为 0 (Benders 初始迭代)，无法削峰填谷")
    print("   3. 电网传输约束限制了某些节点的供电能力")
else:
    print("✓  能量和功率理论上均充足")
    print("   不可解可能由其他约束导致:")
    print("   1. 储能容量为 0 时，某些动态约束无法满足")
    print("   2. 终端水库平衡约束 (initial SOC = final SOC)")
    print("   3. 电网潮流约束 (特别是 L4 线路 1320 MW 限制)")
    print("   4. 水电机组的最小出力约束与日能量限制冲突")
