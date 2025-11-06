"""
检查Master约束是否正确
"""
import gurobipy as gp
from gurobipy import GRB
from step3_baseModelVerify import PowerSystemModel

system_model = PowerSystemModel(
    system_constants_path="step1_systemConstants_20251030_204710.json",
    network_topology_path="network_topology.json",
    timeseries_data_path="data/step1_preprocess/step1_timeseriesData_20251030_204710.csv"
)

# 手动构建Master模型
model = gp.Model("TestMaster")
model.Params.OutputFlag = 1  # 打印详细信息

# 添加PSH变量
for psh in system_model.psh_units.values():
    psh.add_variables(model, time_horizon=24, is_master_problem=True)

# 辅助变量
theta = model.addVar(lb=0.0, name="theta")

# 目标函数
annual_to_daily_factor = 1.0 / 366.0
psh_invest_cost_per_mwh_daily = 12000 * annual_to_daily_factor
total_daily_investment_cost = gp.quicksum(
    psh.vars['energy_capacity'] * psh_invest_cost_per_mwh_daily
    for psh in system_model.psh_units.values()
)
model.setObjective(total_daily_investment_cost + theta, GRB.MINIMIZE)

# 添加最低容量约束
psh_min_capacity = 4000.0
for psh_id, psh in system_model.psh_units.items():
    installed = psh.vars['installed']
    energy_cap = psh.vars['energy_capacity']
    model.addConstr(energy_cap >= psh_min_capacity * installed, name=f"min_capacity_{psh_id}")

# 添加Benders割
operation_cost = 275884028.64
sensitivity = 5000.0
total_psh_energy = gp.quicksum(
    psh.vars['energy_capacity'] for psh in system_model.psh_units.values()
)
expr = operation_cost - sensitivity * total_psh_energy
model.addConstr(theta >= expr, name="opt_cut")

# 更新模型
model.update()

print("="*80)
print("求解前检查变量边界：")
print("="*80)
for psh_id, psh in system_model.psh_units.items():
    e_cap = psh.vars['energy_capacity']
    print(f"{psh_id} energy_capacity: lb={e_cap.LB}, ub={e_cap.UB}")

# 求解
model.optimize()

print("\n" + "="*80)
print("求解后检查解")
print("="*80)
for psh_id, psh in system_model.psh_units.items():
    installed = psh.vars['installed'].X
    e_cap = psh.vars['energy_capacity'].X
    print(f"{psh_id}: installed={installed:.1f}, energy={e_cap:.0f}")

print(f"\nTheta: {theta.X:.0f}")
print(f"目标值: {model.ObjVal:.0f}")

# 检查约束
print("\n检查割约束:")
lhs = theta.X
rhs = operation_cost - sensitivity * sum(psh.vars['energy_capacity'].X for psh in system_model.psh_units.values())
print(f"  theta >= {operation_cost:.0f} - 5000 * {sum(psh.vars['energy_capacity'].X for psh in system_model.psh_units.values()):.0f}")
print(f"  {lhs:.0f} >= {rhs:.0f}")
print(f"  满足? {lhs >= rhs - 0.01}")
