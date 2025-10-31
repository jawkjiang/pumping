"""
测试 outlier_9 用 B1=4000, B2=6000 是否可行
"""

from single_class import PSHOptimizer

print("=" * 70)
print("测试 outlier_9 场景: B1=4000 MWh, B2=6000 MWh")
print("=" * 70)
print()

# outlier_9 是第 187 天（索引 186）
day_index = 186

optimizer = PSHOptimizer(scenario_day_index=day_index)
optimizer.build_model()

# 固定投资决策：B1=4000, B2=6000
capacities = {'B1': 4000, 'B2': 6000, 'B3': 0, 'B4': 0, 'B5': 0, 'B6': 0}
for bus in optimizer.model.BUS:
    cap = capacities[bus]
    y_psh = 1 if cap > 0 else 0
    optimizer.model.Y_PSH[bus].fix(y_psh)
    optimizer.model.Capacity_PSH[bus].fix(cap)
    print(f"  {bus}: Y_PSH={y_psh}, Capacity={cap}")

print("\n求解中...")
success = optimizer.solve(verbose=False)

print(f"\n结果: {'[OK] 可行' if success else '[FAIL] 不可行'}")
print("=" * 70)
