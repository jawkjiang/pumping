"""
测试 outlier_9 在固定 PSH 容量下是否可行
"""

from single_class import PSHOptimizer

print("=" * 70)
print("测试 outlier_9 场景，固定 PSH 容量")
print("=" * 70)
print()

# outlier_9 是第 187 天（索引 186）
day_index = 186

# PSH 容量（测试容量=0的情况）
psh_capacity_zero = {'B1': 0, 'B2': 0}
psh_capacity_benders = {'B1': 4000, 'B2': 13575}

# 先测试容量=0
print(f"场景: outlier_9 (第 {day_index+1} 天)")
print(f"\n### 测试 1: 容量 = 0 ###")
for bus, cap in psh_capacity_zero.items():
    print(f"  {bus}: {cap} MWh")
print()

# 创建优化器
optimizer_zero = PSHOptimizer(scenario_day_index=day_index)
optimizer_zero.build_model()

# 固定容量为 0
for bus, cap in psh_capacity_zero.items():
    if bus in optimizer_zero.model.BUS:
        optimizer_zero.model.Y_PSH[bus].fix(0)
        optimizer_zero.model.Capacity_PSH[bus].fix(cap)

print("求解容量=0的情况...")
success_zero = optimizer_zero.solve(verbose=False)
if success_zero:
    print("[OK] 容量=0时可行\n")
else:
    print("[FAIL] 容量=0时不可行！\n")

# 再测试 Benders 容量
print(f"\n### 测试 2: Benders 容量 ###")
for bus, cap in psh_capacity_benders.items():
    print(f"  {bus}: {cap} MWh")
print()

# 创建新的优化器
optimizer_benders = PSHOptimizer(scenario_day_index=day_index)

# 构建模型
optimizer.build_model()

# 固定 PSH 容量
print("固定 PSH 容量和投资决策...")
for bus, cap in psh_capacity.items():
    if bus in optimizer.model.BUS:
        optimizer.model.Y_PSH[bus].fix(1)  # 固定投资决策为1（已投资）
        optimizer.model.Capacity_PSH[bus].fix(cap)
        print(f"  {bus}.Y_PSH = 1, Capacity_PSH = {cap}")
print()

print("开始求解...")
print()

# 求解
try:
    optimizer.solve(verbose=True)
    
    print("\n[OK] 求解成功!")
    print(f"总成本: ${optimizer.get_total_cost():,.0f}")
    
    # 输出 PSH 运行情况
    psh_results = optimizer.get_psh_results()
    for bus_data in psh_results:
        print(f"\n{bus_data['bus']} PSH 运行:")
        print(f"  容量: {bus_data['capacity_MWh']:.0f} MWh")
        print(f"  功率: {bus_data['power_MW']:.0f} MW")
        
        if 'hourly' in bus_data:
            hourly = bus_data['hourly']
            total_charge = sum(h['pump_MW'] for h in hourly)
            total_discharge = sum(h['generate_MW'] for h in hourly)
            print(f"  总充电: {total_charge:.0f} MWh")
            print(f"  总放电: {total_discharge:.0f} MWh")
            
            # 检查是否完全不工作
            if total_charge == 0 and total_discharge == 0:
                print(f"  [!] PSH 完全不工作")
        
except Exception as e:
    print(f"\n[ERROR] 求解出错: {e}")
    import traceback
    traceback.print_exc()
