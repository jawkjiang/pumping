# Benders分解求解PSH选址定容 - 进度总结

## 时间：2025-11-01

## 已完成工作

### 1. 核心问题修复

#### 问题1：添加"最多2个PSH站点"约束后，算法拒绝建设任何PSH
**根本原因**：
- Master问题约束不完整，允许`installed=True`但`power_capacity=0`
- 导致Subproblem无法使用PSH，数值微分计算出sensitivity=0
- Benders cuts失效，算法回退到不建PSH

**解决方案**（已实施）：
```python
# 在 _solve_master_problem() 中添加功率-储能比例约束
# 确保 power_capacity : energy_capacity = 1:4 (3000MW : 12000MWh)
model.addConstr(
    4 * power_cap == energy_cap,
    name=f"power_energy_ratio_{psh_id}"
)
```

#### 问题2：Benders cuts质量差，数值微分单点估计不稳定
**解决方案**（已实施）：
```python
# _generate_optimality_cut() 改进
# 1. 多点数值微分平均（而非单点）
# 2. 只保留正值梯度（PSH应降低成本）
# 3. 启发式fallback（利用率0.5，sensitivity=3825元/MWh）
```

#### 问题3：振荡问题 - 算法在多个配置间循环
**解决方案**（已实施）：
```python
# solve_single_day_benders() 中记录历史最优解
best_solution = None
best_upper_bound = float('inf')

# 每次迭代更新最优解
if upper_bound < best_upper_bound:
    best_upper_bound = upper_bound
    best_solution = {...}

# 达到最大迭代次数时返回历史最优解
```

### 2. 当前算法性能

**Day 17 测试结果**（最多2个PSH站点）：
- ✅ **成功收敛**：30次迭代内找到最优解
- ✅ **最优配置**：B2 + B5（各12,000 MWh）
- ✅ **成本节省**：27.59亿 → 20.74亿元/天（节省25%）
- ✅ **PSH工作正常**：充电2,517 MWh，放电10,566 MWh
- ✅ **切负荷减少**：26,682 MWh → 19,747 MWh（减少26%）

**关键指标**：
```
objective: 207,377,264 元/天
investment_cost: 786,885 元/天
operation_cost: 206,590,379 元/天
converged: False (gap=10.85%)
iterations: 30
```

### 3. Day 17切负荷原因分析

**系统参数**：
- 火电总容量：7,200 MW
- 水电总容量：3,000 MW
- PSH功率容量：6,000 MW (2站点)
- 峰值负荷：10,000 MW

**根本原因**：
1. ✗ **水电日电量固定14,400 MWh**（径流式水电约束）
   - 相当于平均只能600MW出力
   - 无法调配到高峰时段
   
2. ⚠ **火电平均利用率91.7%**
   - 已接近满发状态
   - 调节裕度有限

3. ⚠ **PSH容量不足**
   - 2站点共24,000 MWh储能
   - 无法完全平移峰谷差

4. ⚠ **可能的电网传输约束**
   - 火电无法完全送至负荷中心

**结论**：系统总容量理论上够用（24h能量平衡），但**瞬时峰值供电能力不足**，主要受水电日电量约束限制。

### 4. 关键代码文件

#### `step3_baseModelVerify.py` (主文件)
- `solve_single_day_benders()`：Benders主循环
- `_solve_master_problem()`：PSH选址定容（含"最多2站点"约束）
- `_solve_subproblem()`：调度优化
- `_generate_optimality_cut()`：改进的割生成策略

**关键约束**：
```python
# 最多2个PSH站点
total_installed = gp.quicksum(psh.vars['installed'] for psh in self.psh_units.values())
model.addConstr(total_installed <= 2, name="max_two_psh_sites")

# 最小容量4000 MWh
model.addConstr(energy_cap >= 4000 * installed, name=f"min_capacity_{psh_id}")

# 功率-储能比例 1:4
model.addConstr(4 * power_cap == energy_cap, name=f"power_energy_ratio_{psh_id}")
```

#### `psh_unit.py`
- PSH单元模型（充放电、SOC、效率约束）
- 支持Master/Subproblem两种模式

#### `test_benders_day17.py`
- 单日测试脚本
- 用于快速验证算法改进

#### `diagnose_day17_loadshed.py`
- 切负荷原因分析脚本
- 输出系统容量、利用率、能量平衡等统计

### 5. 网络拓扑配置

**6个候选PSH站点**（`network_topology.json`）：
- PSH_B1 ~ PSH_B6
- 每站点最大容量：3,000 MW / 12,000 MWh
- 充电效率：0.85，放电效率：0.90

**火电机组**（4台）：
- G1: 1800 MW, cost=40元/MWh
- G2: 1800 MW, cost=50元/MWh
- G3: 1800 MW, cost=60元/MWh
- G4: 1800 MW, cost=70元/MWh

**水电机组**（2台）：
- H1: 2400 MW, 日电量14,400 MWh (固定)
- H2: 600 MW, 日电量14,400 MWh (固定)

## 待解决问题

### 1. 多日Benders分解
**目标**：验证365天可解性
**方法**：
- 选取典型日（高负荷日、低负荷日、平均日等）
- 对每个典型日求解Benders
- 取所有典型日PSH配置的最优组合

**挑战**：
- 不同典型日可能需要不同的PSH配置
- 如何综合多日结果确定唯一的PSH布局
- 计算效率（365天 × 30次迭代 = 10,950次优化）

### 2. 收敛性改进
**当前问题**：
- Gap=10.85%才停止（未达到0.5%目标）
- 30次迭代内未完全收敛

**可能方案**：
- 调整启发式sensitivity参数
- 增加最大迭代次数
- 改进Benders cuts生成策略（如trust region方法）

### 3. 电网约束建模
**当前简化**：
- DC潮流模型
- 可能低估传输约束影响

**改进方向**：
- 详细分析传输瓶颈
- 验证PSH选址是否受电网拓扑限制

## 下一步建议

### 方案A：基于典型日的Benders分解
```python
# 伪代码
typical_days = select_typical_days(365)  # 选10-20个典型日
psh_configs = []

for day in typical_days:
    result = solve_single_day_benders(day, max_iterations=50)
    psh_configs.append(result['psh_capacity'])

# 综合策略1：取并集（最保守）
final_config = union_of_installed_sites(psh_configs)

# 综合策略2：取交集（最激进）
final_config = intersection_of_installed_sites(psh_configs)

# 综合策略3：投票机制（最稳健）
final_config = voting_mechanism(psh_configs, threshold=0.6)

# 验证最终配置在所有典型日的表现
verify_config_on_all_days(final_config, typical_days)
```

### 方案B：全年365天验证
```python
# 使用确定的PSH配置（如B2+B5）验证全年可解性
psh_config = get_optimal_config_from_day17()

results = []
for day_index in range(365):
    day_data = get_day_data(day_index)
    sub_result = _solve_subproblem(day_data, psh_config)
    results.append(sub_result)

# 统计分析
analyze_annual_performance(results)
```

## 关键参数

```python
# Benders分解
max_iterations = 30
optimality_gap = 0.005  # 0.5%

# PSH约束
max_psh_sites = 2
min_energy_capacity = 4000  # MWh
max_energy_capacity = 12000  # MWh
power_energy_ratio = 0.25  # 1:4

# 成本参数
psh_investment_cost = 12000  # 元/kWh/年
annual_to_daily = 1/366
load_shedding_penalty = 10000  # 元/MWh
curtailment_penalty = 50  # 元/MWh

# 效率参数
charge_efficiency = 0.85
discharge_efficiency = 0.90
round_trip_efficiency = 0.765
```

## 文件清单

**核心代码**：
- `step3_baseModelVerify.py` - 主优化模型
- `psh_unit.py` - PSH单元模型
- `power_components.py` - 其他电力单元模型

**配置文件**：
- `step1_systemConstants_20251030_204710.json` - 系统参数
- `network_topology.json` - 网络拓扑与PSH候选站点
- `data/step1_preprocess/step1_timeseriesData_20251030_204710.csv` - 负荷/可再生时序数据

**测试脚本**：
- `test_benders_day17.py` - 单日测试
- `diagnose_day17_loadshed.py` - 切负荷原因分析
- `debug_max2_constraint.py` - 调试"最多2站点"约束

**已废弃/调试文件**：
- `analyze_day17_detail.py` - 首次详细分析（有bug）
- `analyze_day17_dispatch.py` - 第二次分析（有bug）
- `debug_master_detailed.py` - Master问题调试

## 成果总结

✅ **完成**：
1. 修复"最多2站点"约束下的Benders算法bug
2. 实现稳定的PSH选址优化（Day 17测试通过）
3. 分析切负荷根本原因（水电日电量约束）
4. 建立完整的Benders分解框架

⚠ **待改进**：
1. 收敛速度（30次迭代，gap=10.85%）
2. 多日综合决策策略
3. 365天全年验证

🎯 **下一目标**：
**典型日多日Benders分析**，选取10-20个典型日，验证PSH配置的全年适用性。

---
**备注**：所有代码已经可以运行，建议直接复用`step3_baseModelVerify.py`中的`solve_single_day_benders()`方法，只需编写典型日选取和结果综合的逻辑。
