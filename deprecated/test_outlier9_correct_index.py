"""
用正确的索引测试 outlier_9
Benders 传入 day_index=187 (1-based)
实际读取数据：187*24 = 第 4488-4511 行 = day 187 (0-based) = day 188 (1-based)
"""

from single_class import PSHOptimizer

print("=" * 70)
print("测试 outlier_9: 用 Benders 实际使用的索引")
print("=" * 70)
print()

# Benders 传入的是 187 (1-based from CSV)
# 这会读取 187*24 = 4488 行开始的数据
day_index = 187

print(f"### 测试 1: 索引 {day_index} (Benders 使用的值), 容量=0 ###")
optimizer1 = PSHOptimizer(scenario_day_index=day_index)
optimizer1.build_model()

for bus in optimizer1.model.BUS:
    optimizer1.model.Y_PSH[bus].fix(0)
    optimizer1.model.Capacity_PSH[bus].fix(0)

print("求解中...")
success1 = optimizer1.solve(verbose=False)
print(f"结果: {'[OK] 可行' if success1 else '[FAIL] 不可行'}\n")

print(f"### 测试 2: 索引 {day_index}, B6=5500 ###")
optimizer2 = PSHOptimizer(scenario_day_index=day_index)
optimizer2.build_model()

capacities = {'B1': 0, 'B2': 0, 'B3': 0, 'B4': 0, 'B5': 0, 'B6': 5500}
for bus in optimizer2.model.BUS:
    cap = capacities[bus]
    y_psh = 1 if cap > 0 else 0
    optimizer2.model.Y_PSH[bus].fix(y_psh)
    optimizer2.model.Capacity_PSH[bus].fix(cap)

print("求解中...")
success2 = optimizer2.solve(verbose=False)
print(f"结果: {'[OK] 可行' if success2 else '[FAIL] 不可行'}\n")

print(f"### 测试 3: 索引 {day_index}, B1=4000, B2=6000 ###")
optimizer3 = PSHOptimizer(scenario_day_index=day_index)
optimizer3.build_model()

capacities = {'B1': 4000, 'B2': 6000, 'B3': 0, 'B4': 0, 'B5': 0, 'B6': 0}
for bus in optimizer3.model.BUS:
    cap = capacities[bus]
    y_psh = 1 if cap > 0 else 0
    optimizer3.model.Y_PSH[bus].fix(y_psh)
    optimizer3.model.Capacity_PSH[bus].fix(cap)

print("求解中...")
success3 = optimizer3.solve(verbose=False)
print(f"结果: {'[OK] 可行' if success3 else '[FAIL] 不可行'}\n")

print("=" * 70)
