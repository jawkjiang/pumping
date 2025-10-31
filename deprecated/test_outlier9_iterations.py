"""
模拟 Benders 迭代过程测试
测试 outlier_9 在多次迭代中的行为
"""

from single_class import PSHOptimizer

print("=" * 70)
print("模拟 Benders 迭代过程")
print("=" * 70)
print()

# outlier_9 是第 187 天（索引 186）
day_index = 186

# 创建一个 optimizer（模拟 Benders 中复用 optimizer）
optimizer = PSHOptimizer(scenario_day_index=day_index)
optimizer.build_model()

print("### 迭代 0: 容量全为 0 ###")
for bus in optimizer.model.BUS:
    optimizer.model.Y_PSH[bus].unfix()
    optimizer.model.Capacity_PSH[bus].unfix()
    optimizer.model.Y_PSH[bus].fix(0)
    optimizer.model.Capacity_PSH[bus].fix(0)
    
print("求解中...")
success0 = optimizer.solve(verbose=False)
print(f"结果: {'[OK] 可行' if success0 else '[FAIL] 不可行'}\n")

print("### 迭代 1: B6=5000 ###")
capacities_1 = {'B1': 0, 'B2': 0, 'B3': 0, 'B4': 0, 'B5': 0, 'B6': 5000}
for bus in optimizer.model.BUS:
    cap = capacities_1[bus]
    y_psh = 1 if cap > 0 else 0
    optimizer.model.Y_PSH[bus].unfix()
    optimizer.model.Capacity_PSH[bus].unfix()
    optimizer.model.Y_PSH[bus].fix(y_psh)
    optimizer.model.Capacity_PSH[bus].fix(cap)
    
print("求解中...")
success1 = optimizer.solve(verbose=False)
print(f"结果: {'[OK] 可行' if success1 else '[FAIL] 不可行'}\n")

print("### 迭代 2: B6=5500 ###")
capacities_2 = {'B1': 0, 'B2': 0, 'B3': 0, 'B4': 0, 'B5': 0, 'B6': 5500}
for bus in optimizer.model.BUS:
    cap = capacities_2[bus]
    y_psh = 1 if cap > 0 else 0
    optimizer.model.Y_PSH[bus].unfix()
    optimizer.model.Capacity_PSH[bus].unfix()
    optimizer.model.Y_PSH[bus].fix(y_psh)
    optimizer.model.Capacity_PSH[bus].fix(cap)
    
print("求解中...")
success2 = optimizer.solve(verbose=False)
print(f"结果: {'[OK] 可行' if success2 else '[FAIL] 不可行'}\n")

print("### 迭代 4: B1=4000, B2=6000 (主问题切换到B1/B2) ###")
capacities_4 = {'B1': 4000, 'B2': 6000, 'B3': 0, 'B4': 0, 'B5': 0, 'B6': 0}
for bus in optimizer.model.BUS:
    cap = capacities_4[bus]
    y_psh = 1 if cap > 0 else 0
    optimizer.model.Y_PSH[bus].unfix()
    optimizer.model.Capacity_PSH[bus].unfix()
    optimizer.model.Y_PSH[bus].fix(y_psh)
    optimizer.model.Capacity_PSH[bus].fix(cap)
    
print("求解中...")
success4 = optimizer.solve(verbose=False)
print(f"结果: {'[OK] 可行' if success4 else '[FAIL] 不可行'}\n")

print("=" * 70)
print("总结:")
print(f"  迭代 0 (容量=0):        {'可行' if success0 else '不可行'}")
print(f"  迭代 1 (B6=5000):       {'可行' if success1 else '不可行'}")
print(f"  迭代 2 (B6=5500):       {'可行' if success2 else '不可行'}")
print(f"  迭代 4 (B1=4000,B2=6000): {'可行' if success4 else '不可行'}")
print("=" * 70)
