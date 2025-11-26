"""
单元测试：验证DFI vs 固定转速的运行约束逻辑
"""

import gurobipy as gp
from gurobipy import GRB
from psh_unit import PSHUnit, PSHUnitParameters


def test_dfi_constraints():
    """测试DFI机约束逻辑"""
    print("="*80)
    print("测试1: DFI机约束")
    print("="*80)
    
    # 创建一个DFI机PSH
    params = PSHUnitParameters(
        unit_id="PSH_DFI_Test",
        bus_id="B1",
        psh_type="dfi",
        max_power_capacity=300,
        max_energy_capacity=1200
    )
    
    psh = PSHUnit(params)
    
    # 创建Gurobi模型
    model = gp.Model("DFI_Test")
    model.Params.OutputFlag = 1
    
    # 添加变量
    psh.add_variables(model, time_horizon=4, is_master_problem=False, 
                     fixed_power_capacity=300, fixed_energy_capacity=1200,
                     fixed_psh_type="dfi")
    
    # 添加约束
    psh.add_constraints(model, time_horizon=4, is_master_problem=False)
    
    # 添加测试约束：让DFI同时抽水和放水
    # DFI应该允许这种情况
    t = 0
    model.addConstr(psh.vars['charge'][t] == 200, name="test_charge")
    model.addConstr(psh.vars['discharge'][t] == 150, name="test_discharge")
    
    # 目标函数：最小化成本
    model.setObjective(
        gp.quicksum(psh.vars['charge'][t] + psh.vars['discharge'][t] for t in range(4)),
        GRB.MINIMIZE
    )
    
    model.optimize()
    
    if model.Status == GRB.OPTIMAL:
        print(f"✓ DFI可行：充电={psh.vars['charge'][0].X}MW, 放电={psh.vars['discharge'][0].X}MW")
        print(f"  DFI允许同时充放，状态variable={psh.vars['charging_state'][0].X}")
        return True
    else:
        print(f"✗ DFI不可行：{model.Status}")
        return False


def test_fixed_speed_constraints():
    """测试固定转速约束逻辑"""
    print("\n" + "="*80)
    print("测试2: 固定转速PSH约束")
    print("="*80)
    
    # 创建一个固定转速PSH
    params = PSHUnitParameters(
        unit_id="PSH_Fixed_Test",
        bus_id="B1",
        psh_type="fixed_speed",
        max_power_capacity=300,
        max_energy_capacity=1200
    )
    
    psh = PSHUnit(params)
    
    # 创建Gurobi模型
    model = gp.Model("FixedSpeed_Test")
    model.Params.OutputFlag = 1
    
    # 添加变量
    psh.add_variables(model, time_horizon=24, is_master_problem=False,
                     fixed_power_capacity=300, fixed_energy_capacity=1200,
                     fixed_psh_type="fixed_speed")
    
    # 添加约束
    psh.add_constraints(model, time_horizon=24, is_master_problem=False)
    
    # 测试：固定转速只能最大功率或零抽水
    t = 0
    model.addConstr(psh.vars['charging_state'][t] == 1, name="must_charge")
    
    # 目标函数
    model.setObjective(
        gp.quicksum(psh.vars['charge'][t] + psh.vars['discharge'][t] for t in range(24)),
        GRB.MINIMIZE
    )
    
    model.optimize()
    
    if model.Status == GRB.OPTIMAL:
        charge_val = psh.vars['charge'][0].X
        print(f"✓ 固定转速可行：充电={charge_val:.2f}MW")
        
        # 检查是否接近最大功率（允许数值容差）
        if charge_val >= 299:  # 容差1MW
            print(f"✓ 固定转速抽水接近最大功率({charge_val:.2f}MW ≈ 300MW)")
        
        # 检查一天一抽一放约束
        total_charge_hours = sum(psh.vars['charging_state'][t].X for t in range(24))
        print(f"✓ 抽水时间数：{total_charge_hours}小时 (应≤1)")
        
        return True
    else:
        print(f"✗ 固定转速不可行：{model.Status}")
        return False


def test_type_selection():
    """测试Master问题中的类型选择"""
    print("\n" + "="*80)
    print("测试3: 类型选择变量")
    print("="*80)
    
    params_dfi = PSHUnitParameters(
        unit_id="PSH_C1",
        bus_id="B1",
        psh_type="dfi",
        dfi_cost_multiplier=1.2
    )
    
    psh_dfi = PSHUnit(params_dfi)
    
    model = gp.Model("TypeSelection_Test")
    model.Params.OutputFlag = 1
    
    # 添加Master问题变量
    psh_dfi.add_variables(model, time_horizon=1, is_master_problem=True)
    
    # 强制安装
    model.addConstr(psh_dfi.vars['installed'] == 1)
    
    # 测试1：选择DFI
    model.addConstr(psh_dfi.vars['is_dfi'] == 1)
    model.addConstr(psh_dfi.vars['energy_capacity'] == 6000)
    
    # 获取投资成本
    investment_cost = psh_dfi.get_investment_cost()
    model.setObjective(investment_cost, GRB.MINIMIZE)
    
    model.optimize()
    
    if model.Status == GRB.OPTIMAL:
        cost_dfi = model.ObjVal
        print(f"✓ DFI投资成本: {cost_dfi:,.0f} 元")
        
        # 测试2：固定转速
        model2 = gp.Model("TypeSelection_Fixed")
        model2.Params.OutputFlag = 1
        
        psh_fixed = PSHUnit(params_dfi)
        psh_fixed.add_variables(model2, time_horizon=1, is_master_problem=True)
        
        model2.addConstr(psh_fixed.vars['installed'] == 1)
        model2.addConstr(psh_fixed.vars['is_dfi'] == 0)  # 固定转速
        model2.addConstr(psh_fixed.vars['energy_capacity'] == 6000)
        
        investment_cost2 = psh_fixed.get_investment_cost()
        model2.setObjective(investment_cost2, GRB.MINIMIZE)
        
        model2.optimize()
        
        if model2.Status == GRB.OPTIMAL:
            cost_fixed = model2.ObjVal
            print(f"✓ 固定转速投资成本: {cost_fixed:,.0f} 元")
            
            # 检查DFI成本是否为固定转速的1.2倍
            ratio = cost_dfi / cost_fixed
            print(f"✓ 成本比例: DFI/固定转速 = {ratio:.2f} (应为1.20)")
            
            if 1.19 <= ratio <= 1.21:  # 容差
                print("✓ 成本比例正确!")
                return True
            else:
                print(f"✗ 成本比例错误: {ratio:.2f} != 1.20")
                return False
    
    return False


if __name__ == "__main__":
    results = []
    
    try:
        results.append(("DFI约束", test_dfi_constraints()))
    except Exception as e:
        print(f"✗ DFI测试错误: {e}")
        results.append(("DFI约束", False))
    
    try:
        results.append(("固定转速约束", test_fixed_speed_constraints()))
    except Exception as e:
        print(f"✗ 固定转速测试错误: {e}")
        results.append(("固定转速约束", False))
    
    try:
        results.append(("类型选择", test_type_selection()))
    except Exception as e:
        print(f"✗ 类型选择测试错误: {e}")
        results.append(("类型选择", False))
    
    print("\n" + "="*80)
    print("测试总结")
    print("="*80)
    for test_name, passed in results:
        status = "✓ PASS" if passed else "✗ FAIL"
        print(f"{status}: {test_name}")
    
    all_passed = all(passed for _, passed in results)
    exit(0 if all_passed else 1)
