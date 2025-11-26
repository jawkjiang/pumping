"""
检查Gurobi model中是否真的包含final_soc约束
"""

import sys
sys.path.insert(0, '/Users/Jawk/PycharmProjects/pumping')

from psh_unit import PSHUnit, PSHUnitParameters
import gurobipy as gp
from gurobipy import GRB

# 创建测试PSH
params = PSHUnitParameters(
    unit_id='TEST_PSH',
    bus_id='B1',
    psh_type='fixed_speed',
    min_power_capacity=0.0,
    max_power_capacity=1000.0,
    min_energy_capacity=0.0,
    max_energy_capacity=6000.0,
    initial_soc=0.5,
    final_soc=0.5,
    soc_min=0.1,
    soc_max=0.9
)

psh = PSHUnit(params)

# 创建Gurobi model
model = gp.Model("Test_PSH_Constraints")
model.Params.OutputFlag = 0

T = range(24)

# 添加PSH变量和约束
try:
    print("添加变量...")
    psh.add_variables(model, time_horizon=24, is_master_problem=False,
                     fixed_power_capacity=1000, fixed_energy_capacity=6000)
    model.update()
    print(f"变量添加成功，当前model中有 {model.NumVars} 个变量")
except Exception as e:
    print(f"ERROR添加变量: {e}")
    import traceback
    traceback.print_exc()

try:
    print("添加约束...")
    psh.add_constraints(model, time_horizon=24, is_master_problem=False)
    model.update()
    print(f"约束添加成功，当前model中有 {model.NumConstrs} 个约束")
except Exception as e:
    print(f"ERROR添加约束: {e}")
    import traceback
    traceback.print_exc()

print("\n" + "="*80)
print("检查Model中的SOC相关约束")
print("="*80 + "\n")

# 遍历所有约束
soc_constraints = {}
for constr in model.getConstrs():
    name = constr.ConstrName
    if 'soc' in name.lower():
        print(f"约束: {name}")
        print(f"  表达式: {model.getRow(constr)}")
        soc_constraints[name] = constr

print(f"\n总共找到 {len(soc_constraints)} 个SOC相关约束\n")

# 特别检查final_soc约束
final_soc_constrs = [name for name in soc_constraints.keys() if 'final' in name.lower()]
if final_soc_constrs:
    print(f"✓ 找到final_soc约束: {final_soc_constrs}")
else:
    print(f"✗ 未找到final_soc约束!")

# 查看模型统计信息
print(f"\n模型统计:")
print(f"  变量数: {model.NumVars}")
print(f"  约束数: {model.NumConstrs}")
print(f"  SOC约束数: {len(soc_constraints)}")
