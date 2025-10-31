"""
用 Gurobi IIS 诊断索引 187 不可行的原因
"""

from single_class import PSHOptimizer

print("=" * 70)
print("诊断索引 187 (day 188) 不可行原因")
print("=" * 70)
print()

# 使用索引 187 (Benders实际用的)
day_index = 187

optimizer = PSHOptimizer(scenario_day_index=day_index)
optimizer.build_model()

# 固定所有PSH容量为0
print("固定 PSH 容量 = 0")
for bus in optimizer.model.BUS:
    optimizer.model.Y_PSH[bus].fix(0)
    optimizer.model.Capacity_PSH[bus].fix(0)

print("\n求解中（带详细输出以查看 IIS）...\n")
success = optimizer.solve(verbose=True)  # 打开 verbose 查看 IIS 信息

print(f"\n{'='*70}")
print(f"结果: {'[OK] 可行' if success else '[FAIL] 不可行'}")
print("=" * 70)
