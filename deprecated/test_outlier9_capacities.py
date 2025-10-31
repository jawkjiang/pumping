"""
测试 outlier_9 在不同 PSH 容量下的可行性
"""

from single_class import PSHOptimizer

print("=" * 70)
print("测试 outlier_9 场景在不同 PSH 容量下的可行性")
print("=" * 70)
print()

# outlier_9 是第 187 天（索引 186）
day_index = 186

# 测试 1: 容量 = 0（Benders 初始状态）
print("### 测试 1: 容量 = 0 (Benders 初始状态) ###")
optimizer1 = PSHOptimizer(scenario_day_index=day_index)
optimizer1.build_model()

for bus in optimizer1.model.BUS:
    optimizer1.model.Y_PSH[bus].fix(0)
    optimizer1.model.Capacity_PSH[bus].fix(0)
    print(f"  {bus}: Y_PSH=0, Capacity=0")

print("求解中...")
success1 = optimizer1.solve(verbose=False)
print(f"结果: {'[OK] 可行' if success1 else '[FAIL] 不可行'}\n")

# 测试 2: Benders 最优容量
print("### 测试 2: Benders 最优容量 ###")
optimizer2 = PSHOptimizer(scenario_day_index=day_index)
optimizer2.build_model()

capacities = {'B1': 4000, 'B2': 13575}
for bus in optimizer2.model.BUS:
    cap = capacities.get(bus, 0)
    y_psh = 1 if cap > 0 else 0
    optimizer2.model.Y_PSH[bus].fix(y_psh)
    optimizer2.model.Capacity_PSH[bus].fix(cap)
    print(f"  {bus}: Y_PSH={y_psh}, Capacity={cap}")

print("求解中...")
success2 = optimizer2.solve(verbose=False)
print(f"结果: {'[OK] 可行' if success2 else '[FAIL] 不可行'}\n")

# 结论
print("=" * 70)
print("结论:")
print("=" * 70)
if success1 and success2:
    print("✓ 两种情况都可行")
    print("  问题不在子问题本身，而在 Benders 的其他地方")
elif success1 and not success2:
    print("✓ 容量=0 可行")
    print("✗ Benders容量 不可行")
    print("  问题：特定容量值导致约束冲突")
elif not success1 and success2:
    print("✗ 容量=0 不可行")
    print("✓ Benders容量 可行")
    print("  问题：初始状态有问题")
else:
    print("✗ 两种情况都不可行")
    print("  问题：场景数据本身有问题")
