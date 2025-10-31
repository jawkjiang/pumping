"""
多场景抽水蓄能投资优化主程序
基于聚类结果进行多典型日场景的抽水蓄能投资决策和运行调度优化
"""

from pyomo.environ import *
import pandas as pd
import numpy as np
import matplotlib.pyplot as plt
from matplotlib.dates import DateFormatter
import os
from single_class import PSHOptimizer
import warnings
import logging
warnings.filterwarnings('ignore')

# 屏蔽Pyomo和Gurobi的输出
logging.getLogger('pyomo').setLevel(logging.ERROR)
logging.getLogger('pyomo.core').setLevel(logging.ERROR)

# 设置matplotlib中文字体配置（参考curve.py但保留main_invest.py的字体大小）
config = {
    "font.family": "SimHei",  # 设置默认字体为黑体
    "axes.unicode_minus": False,  # 解决负号显示问题
    "xtick.direction": "in",  # 刻度线朝内
    "ytick.direction": "in",  # 刻度线朝内
    "axes.ymargin": 0.1,      # 設置y軸的預設邊界為10%
}
plt.rcParams.update(config)


class MultiScenarioInvestment:
    """多场景抽水蓄能投资优化器"""
    
    def __init__(self):
        """初始化多场景优化器"""
        self.scenarios = {}  # 存储场景信息
        self.scenario_weights = {}  # 场景权重
        self.scenario_optimizers = {}  # 各场景的优化器
        self.master_model = None  # 主投资决策模型
        self.solved = False
        
    def load_scenario_data(self):
        """加载聚类分析结果的场景数据"""
        print("正在加载场景数据...")
        
        # 读取聚类结果
        original_clusters_file = 'out/outliers/original_clusters_after_outlier_removal.csv'
        outlier_clusters_file = 'out/outliers/outlier_cluster_stats.csv'
        
        # 读取正常聚类结果
        df_original = pd.read_csv(original_clusters_file)
        for _, row in df_original.iterrows():
            cluster_id = f"normal_{int(row['cluster_label'])}"
            self.scenarios[cluster_id] = {
                'type': 'normal',
                'day_index': int(row['center_sample_day_index']),
                'weight': float(row['mixture_weight_after_outlier_removal'])
            }
            self.scenario_weights[cluster_id] = float(row['mixture_weight_after_outlier_removal'])
            
        # 读取异常值聚类结果  
        df_outlier = pd.read_csv(outlier_clusters_file)
        for _, row in df_outlier.iterrows():
            cluster_id = f"outlier_{int(row['outlier_cluster_label'])}"
            self.scenarios[cluster_id] = {
                'type': 'outlier',
                'day_index': int(row['center_sample_day_index']),
                'weight': float(row['mixture_weight'])
            }
            self.scenario_weights[cluster_id] = float(row['mixture_weight'])
            
        print(f"已加载 {len(self.scenarios)} 个场景:")
        total_weight = sum(self.scenario_weights.values())
        for scenario_id, data in self.scenarios.items():
            print(f"  {scenario_id}: 第{data['day_index']}天, 权重={data['weight']:.4f}")
        print(f"总权重: {total_weight:.4f}")
        
    def _check_scenario_feasibility(self, optimizer):
        """检查场景是否有足够的装机容量满足负荷需求"""
        m = optimizer.model
        
        # 计算总装机容量（不含抽蓄）
        total_thermal_capacity = sum(m.Pmax[i] for i in m.I)  # 火电
        total_hydro_capacity = 0  # 水电实际可持续发电为600 MW（可根据实际数据调整）
        
        # 计算最大负荷和平均负荷
        max_load = max(m.LoadT[t] * sum(m.LoadMW[ld].value for ld in m.LD) for t in m.T)
        avg_load = sum(m.LoadT[t] * sum(m.LoadMW[ld].value for ld in m.LD) for t in m.T) / 24
        
        # 计算平均风光出力
        avg_pv = sum(m.PVT[t] * sum(m.PVMW[pv].value for pv in m.PV) for t in m.T) / 24
        avg_wt = sum(m.WTT[t] * sum(m.WTMW[wt].value for wt in m.WT) for t in m.T) / 24
        
        total_controllable = total_thermal_capacity + total_hydro_capacity
        total_renewable_avg = avg_pv + avg_wt

        # 判断条件：可控装机 + 平均风光 应该 >= 平均负荷 × 1.0（留0%余量）
        feasibility_threshold = 1.0
        is_feasible = (total_controllable + total_renewable_avg) >= (avg_load * feasibility_threshold)
        
        return is_feasible, {
            'controllable_capacity': total_controllable,
            'renewable_avg': total_renewable_avg,
            'max_load': max_load,
            'avg_load': avg_load,
            'margin': (total_controllable + total_renewable_avg) - avg_load
        }
    
    def build_scenario_models(self):
        """为每个场景构建优化模型（带可行性过滤）"""
        print("\n正在构建各场景优化模型...")
        
        filtered_scenarios = []
        
        for scenario_id, data in self.scenarios.items():
            print(f"构建场景 {scenario_id} (第{data['day_index']}天)...")
            
            # 创建单场景优化器
            optimizer = PSHOptimizer(scenario_day_index=data['day_index'])
            optimizer.build_model()
            
            # 检查场景可行性
            is_feasible, stats = self._check_scenario_feasibility(optimizer)
            
                        # 输出各个场景的基本信息
            print(f"  场景 {scenario_id} 信息：")
            print(f"     可控装机: {stats['controllable_capacity']:.0f} MW")
            print(f"     平均风光: {stats['renewable_avg']:.0f} MW")
            print(f"     平均负荷: {stats['avg_load']:.0f} MW")
            print(f"     容量缺口: {-stats['margin']:.0f} MW")
            
            if not is_feasible:
                print(f"  ⚠️ 场景 {scenario_id} 装机容量不足，已过滤")
                print(f"     可控装机: {stats['controllable_capacity']:.0f} MW")
                print(f"     平均风光: {stats['renewable_avg']:.0f} MW")
                print(f"     平均负荷: {stats['avg_load']:.0f} MW")
                print(f"     容量缺口: {-stats['margin']:.0f} MW")
                filtered_scenarios.append(scenario_id)
                continue
            
            self.scenario_optimizers[scenario_id] = optimizer
        
        # 从场景列表和权重中移除过滤的场景
        for scenario_id in filtered_scenarios:
            removed_weight = self.scenario_weights[scenario_id]
            del self.scenarios[scenario_id]
            del self.scenario_weights[scenario_id]
            print(f"  已移除场景 {scenario_id} (权重: {removed_weight:.4f})")
        
        # 重新归一化权重
        if self.scenario_weights:
            total_weight = sum(self.scenario_weights.values())
            for scenario_id in self.scenario_weights:
                self.scenario_weights[scenario_id] /= total_weight
            print(f"\n权重已重新归一化，新总权重: {sum(self.scenario_weights.values()):.4f}")
            
        print(f"已构建 {len(self.scenario_optimizers)} 个有效场景模型")
        
    def build_master_model(self):
        """构建主投资决策模型"""
        print("\n正在构建主投资决策模型...")
        
        self.master_model = ConcreteModel()
        m = self.master_model
        
        # 从第一个场景模型获取基本集合和参数
        first_optimizer = list(self.scenario_optimizers.values())[0]
        first_model = first_optimizer.model
        
        # 复制集合
        m.BUS = Set(initialize=first_model.BUS)
        m.SCENARIOS = Set(initialize=list(self.scenarios.keys()))
        
        # 复制抽水蓄能相关参数
        m.PSH_Max_Capacity = Param(initialize=first_model.PSH_Max_Capacity.value)
        m.PSH_Min_Capacity = Param(initialize=first_model.PSH_Min_Capacity.value)
        # 投资成本：从日化成本转换为年化成本
        daily_invest_cost = first_model.PSH_InvestCost_per_MWh.value
        annual_invest_cost = daily_invest_cost / (1/366)  # 恢复年化成本
        m.PSH_InvestCost_per_MWh = Param(initialize=annual_invest_cost)
        
        # 场景权重参数
        m.ScenarioWeight = Param(m.SCENARIOS, initialize=self.scenario_weights)
        
        # 主投资决策变量（所有场景共享）
        m.Y_PSH_Master = Var(m.BUS, domain=Binary, doc='Master PSH investment decision')
        m.Capacity_PSH_Master = Var(m.BUS, domain=NonNegativeReals, doc='Master PSH capacity decision')
        
        # 场景运行成本变量
        m.ScenarioRunCost = Var(m.SCENARIOS, domain=NonNegativeReals, doc='Running cost for each scenario')
        
        # 投资约束
        def master_capacity_investment_rule(model, bus):
            return model.Capacity_PSH_Master[bus] <= model.PSH_Max_Capacity * model.Y_PSH_Master[bus]
        m.Master_PSH_Capacity_Investment = Constraint(m.BUS, rule=master_capacity_investment_rule)
        
        def master_min_capacity_rule(model, bus):
            return model.Capacity_PSH_Master[bus] >= model.PSH_Min_Capacity * model.Y_PSH_Master[bus]
        m.Master_PSH_Min_Capacity = Constraint(m.BUS, rule=master_min_capacity_rule)
        
        # 抽水蓄能投资节点数量限制约束
        def master_max_psh_sites_rule(model):
            return sum(model.Y_PSH_Master[bus] for bus in model.BUS) <= 2
        m.Master_Max_PSH_Sites = Constraint(rule=master_max_psh_sites_rule, 
                                          doc='At most 2 buses can have PSH investment')
        
        # 主目标函数 - Benders分解形式
        def master_objective_rule(model):
            # 投资成本（年化）
            investment_cost = sum(model.PSH_InvestCost_per_MWh * model.Capacity_PSH_Master[bus] for bus in model.BUS)
            
            # 运行成本变量（通过Benders切割约束）
            operating_cost = 366 * sum(model.ScenarioWeight[s] * model.ScenarioRunCost[s] for s in model.SCENARIOS)
            
            return investment_cost + operating_cost
            
        m.MasterObjective = Objective(rule=master_objective_rule, sense=minimize)
        
        # Benders切割约束集合（动态添加）
        m.BendersCuts = ConstraintList()
        
        # 启用对偶变量获取 - 对应Chapter7_2.ipynb中的mp.dual = Suffix(direction=Suffix.IMPORT)
        m.dual = Suffix(direction=Suffix.IMPORT)
        
        print("主投资决策模型构建完成")
        
    def _extract_dual_values(self, optimizer):
        """从子问题提取对偶变量 - 严格按照Chapter7_2.ipynb模式"""
        m = optimizer.model
        
        # 确保启用对偶变量 - 对应Chapter7_2.ipynb中的sp.dual = Suffix(direction=Suffix.IMPORT)
        if not hasattr(m, 'dual'):
            m.dual = Suffix(direction=Suffix.IMPORT)
            
        # 重新求解以获取对偶变量
        solver = SolverFactory('gurobi')
        solver.options['QCPDual'] = 1  # 启用二次规划对偶
        solver.options['LogToConsole'] = 0  # 关闭Gurobi控制台输出
        solver.options['OutputFlag'] = 0  # 关闭所有输出
        results = solver.solve(m, tee=False)  # 关闭输出
        
        if results.solver.termination_condition != TerminationCondition.optimal:
            return None
            
        # 提取对偶变量 - 对应Chapter7_2.ipynb中的L[i][t][k] = sp.dual[sp.u_link[i, t]]
        dual_values = {}
        
        for bus in m.BUS:
            # 从抽蓄容量约束获取对偶变量
            if hasattr(m, 'PSH_Capacity_Investment') and bus in m.PSH_Capacity_Investment:
                constraint = m.PSH_Capacity_Investment[bus]
                if constraint in m.dual:
                    dual_values[bus] = m.dual[constraint]
                    print(f"  对偶变量 L[{bus}]: {dual_values[bus]:.6f}")
                    
        return dual_values

    def solve_iteratively(self, max_iterations=20, tolerance=1e-6):
        """严格按照Chapter7_2.ipynb的迭代求解过程"""
        print("\n开始Benders分解迭代求解...")
        
        # 初始化 - 对应Chapter7_2.ipynb中的LB = np.zeros(2), UB = np.zeros(2)
        LB = np.zeros(max_iterations)  # 下界历史
        UB = np.zeros(max_iterations)  # 上界历史
        
        # 存储对偶信息和容量决策 - 对应Chapter7_2.ipynb中的L和u_opt字典
        L_dual = {scenario_id: {bus: {} for bus in self.master_model.BUS} for scenario_id in self.scenarios.keys()}
        u_opt_capacity = {scenario_id: {bus: {} for bus in self.master_model.BUS} for scenario_id in self.scenarios.keys()}
        
        # 初始化投资决策 - 对应Chapter7_2.ipynb中的初始固定值
        current_investment = {bus: 0 for bus in self.master_model.BUS}
        current_capacity = {bus: 0 for bus in self.master_model.BUS}

        # # 新的设定范例 (提供一个初始猜测，在节点1和2投资10000 MWh)
        # # 节点名称是字符串类型，例如 'B1', 'B2'
        # buses_to_invest = ['B1', 'B2']  # 正确的修改：使用字符串来指定节点
        # capacity_to_invest = 10000.0  # 假设初始投资容量为10000 MWh

        # current_investment = {bus: 1 if bus in buses_to_invest else 0 for bus in self.master_model.BUS}
        # current_capacity = {bus: capacity_to_invest if bus in buses_to_invest else 0 for bus in self.master_model.BUS}
               
        # 存储每次迭代的场景求解结果（用于最终结果显示）
        self.final_scenario_costs = {}
        
        print(f"最大迭代次数: {max_iterations}, 收敛容差: {tolerance}")
        
        for k in range(max_iterations):
            print(f"\n=== Benders迭代 {k} ===")
            
            if k == 0:
                # 第一次迭代 - 对应Chapter7_2.ipynb中的k==0分支
                print("第一次迭代 - 求解主问题获取下界")
                
                # 求解主问题获取LB - 对应Chapter7_2.ipynb中的solver_mp.solve(mp)
                solver_mp = SolverFactory('gurobi')
                solver_mp.options['QCPDual'] = 1
                solver_mp.options['LogToConsole'] = 0  # 关闭Gurobi控制台输出
                solver_mp.options['OutputFlag'] = 0  # 关闭所有输出
                result_mp = solver_mp.solve(self.master_model, tee=False)  # 关闭输出
                
                if result_mp.solver.termination_condition != TerminationCondition.optimal:
                    print("主问题求解失败")
                    return False
                    
                LB[k] = value(self.master_model.MasterObjective)
                print(f'LB[{k}] = {LB[k]:.3f}')
                
                # 固定投资决策为初始值 - 对应Chapter7_2.ipynb中的u_opt[i][t][k] = 1
                for scenario_id in self.scenarios.keys():
                    for bus in self.master_model.BUS:
                        u_opt_capacity[scenario_id][bus][k] = current_capacity[bus]
                        
            else:
                # 后续迭代 - 对应Chapter7_2.ipynb中的else分支
                prev_k = k - 1
                print(f"迭代 {k} - 基于前一次迭代结果添加Benders切割")
                
                # 添加Benders切割 - 对应Chapter7_2.ipynb中的mp.benders_cut.add
                scenario_costs_prev = {s: UB_scenario[s] for s in self.scenarios.keys()}
                dual_values_prev = {s: {bus: L_dual[s][bus][prev_k] for bus in self.master_model.BUS 
                                       if bus in L_dual[s] and prev_k in L_dual[s][bus]} 
                                   for s in self.scenarios.keys()}
                capacity_prev = {bus: u_opt_capacity[list(self.scenarios.keys())[0]][bus][prev_k] 
                               for bus in self.master_model.BUS}
                
                self._add_benders_cuts(k, scenario_costs_prev, dual_values_prev, current_investment, capacity_prev)
                
                # 重新求解主问题
                solver_mp = SolverFactory('gurobi')
                solver_mp.options['QCPDual'] = 1
                solver_mp.options['LogToConsole'] = 0  # 关闭Gurobi控制台输出
                solver_mp.options['OutputFlag'] = 0  # 关闭所有输出
                result_mp = solver_mp.solve(self.master_model, tee=False)  # 关闭输出
                
                if result_mp.solver.termination_condition != TerminationCondition.optimal:
                    print("主问题求解失败")
                    print(f"终止条件: {result_mp.solver.termination_condition}")
                    
                    # 如果主问题不可行，可能是切割过于严格
                    if result_mp.solver.termination_condition == TerminationCondition.infeasible:
                        print("主问题不可行 - 可能是Benders切割过于严格")
                        print("建议：")
                        print("1. 检查投资约束是否过于严格")
                        print("2. 增加最大投资站点数量")
                        print("3. 调整可行性切割的增长率")
                        
                        # 可以选择放宽某些约束或终止算法
                        self._diagnose_infeasibility()
                    
                    return False
                    
                LB[k] = value(self.master_model.MasterObjective)
                print(f'LB[{k}] = {LB[k]:.3f}')
                
                # 更新投资决策 - 对应Chapter7_2.ipynb中的u_opt[i][t][k] = value(mp.U[i,t])
                for bus in self.master_model.BUS:
                    current_investment[bus] = value(self.master_model.Y_PSH_Master[bus])
                    current_capacity[bus] = value(self.master_model.Capacity_PSH_Master[bus])
                    for scenario_id in self.scenarios.keys():
                        u_opt_capacity[scenario_id][bus][k] = current_capacity[bus]
                        print(f'u_opt[{scenario_id}][{bus}][{k}] = {current_capacity[bus]:.3f}')
            
            # 固定投资决策，求解子问题获取UB - 对应Chapter7_2.ipynb中的子问题求解
            print(f"求解子问题获取上界UB[{k}]")
            total_weighted_cost = 0
            UB_scenario = {}
            failed_scenarios = []
            
            for scenario_id, optimizer in self.scenario_optimizers.items():
                # 固定投资决策 - 对应Chapter7_2.ipynb中的sp.u_link约束
                self._fix_investment_decisions(optimizer, current_investment, current_capacity)
                
                # 提取对偶变量前先求解（关闭输出）
                success = optimizer.solve(verbose=False)
                if not success:
                    failed_scenarios.append(scenario_id)
                    UB_scenario[scenario_id] = 1e8
                    print(f"场景 {scenario_id} 求解失败: infeasible")
                    print(f"  当前迭代 k={k}")
                    print(f"  固定容量:")
                    for bus in self.master_model.BUS:
                        print(f"    {bus}: {current_capacity[bus]:.1f} MWh")
                    print(f"  固定投资:")
                    for bus in self.master_model.BUS:
                        print(f"    {bus}: Y_PSH={current_investment[bus]}")
                    
                    # 尝试诊断：解除固定后能否求解？
                    print(f"  诊断：解除固定后重新求解...")
                    m = optimizer.model
                    for bus in m.BUS:
                        m.Y_PSH[bus].unfix()
                        m.Capacity_PSH[bus].unfix()
                    success_unfixed = optimizer.solve(verbose=False)
                    print(f"  解除固定后结果: {'可行' if success_unfixed else '仍不可行'}")
                    
                    # 恢复固定状态
                    for bus in m.BUS:
                        m.Y_PSH[bus].fix(current_investment[bus])
                        m.Capacity_PSH[bus].fix(current_capacity[bus])
                    
                    continue
                    
                scenario_cost = self._get_operating_cost(optimizer)
                UB_scenario[scenario_id] = scenario_cost
                print(f"场景 {scenario_id} 求解成功: ${scenario_cost:,.2f}")
                
                # 提取对偶变量 - 对应Chapter7_2.ipynb中的L[i][t][k] = sp.dual[sp.u_link[i, t]]
                dual_values = self._extract_dual_values(optimizer)
                if dual_values:
                    for bus in self.master_model.BUS:
                        if bus in dual_values:
                            L_dual[scenario_id][bus][k] = dual_values[bus]
                            print(f'L[{scenario_id}][{bus}][{k}] = {dual_values[bus]:.6f}')
                        else:
                            L_dual[scenario_id][bus][k] = 0.0
                
                weight = self.scenario_weights[scenario_id]
                total_weighted_cost += weight * scenario_cost
                
            # 保存最终场景成本（用于结果显示）
            self.final_scenario_costs = UB_scenario.copy()
                
            # 计算总上界（包含投资成本）
            investment_cost = sum(value(self.master_model.PSH_InvestCost_per_MWh) * current_capacity[bus] 
                                for bus in self.master_model.BUS)
            UB[k] = 366 * total_weighted_cost + investment_cost
            print(f'UB[{k}] = {UB[k]:.3f}')
            
            # 收敛性检查 - 对应Chapter7_2.ipynb中的Error计算
            print('')
            print('*' * 40)
            if LB[k] != 0:
                Error = abs((UB[k] - LB[k]) / LB[k])
                print(f"相对误差: {Error:.6f}")
                if Error <= tolerance and len(failed_scenarios) == 0:
                    print(f"算法在迭代 {k} 收敛!")
                    self.solved = True
                    break
            else:
                Error = abs(UB[k] - LB[k])
                print(f"绝对误差: {Error:.3f}")
                if Error <= 1000 and len(failed_scenarios) == 0:  # 1000元绝对误差
                    print(f"算法在迭代 {k} 收敛!")
                    self.solved = True
                    break
            print('*' * 40)
            print('')
            
        # 输出收敛历史 - 对应Chapter7_2.ipynb的最终输出
        print("\n收敛历史:")
        for i in range(k + 1):
            print(f'迭代 {i}: UB = {UB[i]:.3f}, LB = {LB[i]:.3f}')

        # 将历史数据保存到类的成员变量中
        self.lb_history = LB[:k+1]
        self.ub_history = UB[:k+1]
        self.final_iteration = k
        
        self.solved = True
        return True
        
    def _fix_investment_decisions(self, optimizer, investment, capacity):
        """固定单场景优化器的投资决策"""
        m = optimizer.model
        
        for bus in m.BUS:
            # 先解除之前的固定，再用新值固定
            m.Y_PSH[bus].unfix()
            m.Capacity_PSH[bus].unfix()
            m.Y_PSH[bus].fix(investment[bus])
            m.Capacity_PSH[bus].fix(capacity[bus])
            
    def _get_operating_cost(self, optimizer):
        """获取场景的纯运行成本（不包括投资成本）"""
        m = optimizer.model
        
        # 直接使用single_class计算的总成本（已去除投资成本）
        total_operating_cost = value(m.cost)
        return total_operating_cost
        
    def _add_benders_cuts(self, iteration, scenario_costs, dual_values, current_investment, current_capacity):
        """添加精确的Benders切割约束 - 改进不可行性处理"""
        m = self.master_model
        
        print(f"\n--- Benders Cut 诊断 (迭代 {iteration}) ---")
        print(f"当前投资容量:")
        for bus in m.BUS:
            print(f"  {bus}: {current_capacity[bus]:8.1f} MWh")
        print()
        
        # 检查不可行场景
        infeasible_scenarios = [s for s in scenario_costs if scenario_costs[s] >= 1e7]
        
        # 改进的可行性切割逻辑
        if infeasible_scenarios:
            print(f"检测到 {len(infeasible_scenarios)} 个不可行场景: {infeasible_scenarios}")
            
            # 计算当前总容量
            current_total_capacity = sum(current_capacity[bus] for bus in m.BUS)
            
            # 更智能的容量需求计算
            if iteration <= 3:
                # 早期迭代：保守增加
                min_capacity_needed = max(current_total_capacity * 1.1, 5000)
            elif iteration <= 10:
                # 中期迭代：适度增加
                min_capacity_needed = max(current_total_capacity * 1.05, 10000)
            else:
                # 后期迭代：更谨慎，避免过度约束
                min_capacity_needed = max(current_total_capacity * 1.02, 15000)
                
            # 检查是否会导致不可行
            max_possible_capacity = m.PSH_Max_Capacity.value * 2  # 最多2个站点
            if min_capacity_needed <= max_possible_capacity:
                cut_expr = sum(m.Capacity_PSH_Master[bus] for bus in m.BUS) >= min_capacity_needed
                m.BendersCuts.add(cut_expr)
                print(f"为失败场景添加可行性切割：总抽蓄容量 >= {min_capacity_needed:.0f} MWh")
            else:
                print(f"警告：需求容量 {min_capacity_needed:.0f} 超过最大可能容量 {max_possible_capacity:.0f}，跳过此切割")
        
        # 为可行场景添加精确的优化切割 - 完全按照Chapter7_2.ipynb格式
        feasible_scenarios = [s for s in scenario_costs if scenario_costs[s] < 1e7]
        
        for scenario_id in feasible_scenarios:
            UB_k = scenario_costs[scenario_id]  # 对应Chapter7_2中的UB[prev_k]
            scenario_duals = dual_values[scenario_id]  # 对应Chapter7_2中的L[i][t][prev_k]
            scenario_current_capacity = current_capacity  # 对应Chapter7_2中的u_opt[i][t][prev_k]
            
            # 诊断输出对偶值
            print(f"\n场景 {scenario_id} 的Benders cut信息:")
            print(f"  UB_k (场景成本): {UB_k:,.1f}")
            print(f"  对偶值:")
            for bus in m.BUS:
                dual_val = scenario_duals.get(bus, 0)
                print(f"    {bus}: {dual_val:+12.4f}")
            
            # 构建精确的Benders切割：UB[prev_k] + sum(L[i][t][prev_k]*(U[i,t] - u_opt[i][t][prev_k])) <= alpha
            dual_expr = sum(scenario_duals[bus] * (m.Capacity_PSH_Master[bus] - scenario_current_capacity[bus]) 
                           for bus in m.BUS if bus in scenario_duals)
            
            # 标准Benders优化切割
            cut_expr = m.ScenarioRunCost[scenario_id] >= UB_k + dual_expr
            
            m.BendersCuts.add(cut_expr)
            print(f"  Cut: ScenarioRunCost[{scenario_id}] >= {UB_k:.1f} + dual_expr")
            
        print(f"\n迭代 {iteration}: 添加了 {len(infeasible_scenarios)} 个可行性切割，{len(feasible_scenarios)} 个优化切割")
        
    def _diagnose_infeasibility(self):
        """诊断主问题不可行的原因"""
        print("\n=== 主问题不可行性诊断 ===")
        m = self.master_model
        
        # 检查基本约束
        max_capacity_per_site = m.PSH_Max_Capacity.value
        max_sites = 2  # 从代码中的约束得出
        max_total_capacity = max_capacity_per_site * max_sites
        
        print(f"系统限制：")
        print(f"  单站最大容量: {max_capacity_per_site:,.0f} MWh")
        print(f"  最大投资站点数: {max_sites}")
        print(f"  理论最大总容量: {max_total_capacity:,.0f} MWh")
        
        # 分析已添加的切割约束
        print(f"\n已添加的Benders切割数量: {len(m.BendersCuts)}")
        
        # 检查是否有冲突的容量需求
        print("\n建议解决方案:")
        print("1. 增加最大投资站点数量约束（当前为2个）")
        print("2. 增加单站最大容量限制")
        print("3. 调整可行性切割的严格程度")
        print("4. 使用启发式方法初始化投资决策")
        
    def print_results(self):
        """打印优化结果"""
        if not self.solved:
            print("模型尚未求解完成")
            return
            
        m = self.master_model
        
        print("\n" + "="*60)
        print("多场景抽水蓄能投资优化结果")
        print("="*60)
        
        # 总成本
        total_cost = value(m.MasterObjective)
        print(f"总年化成本: ${total_cost:,.2f}")
        
        # 计算投资成本（用于显示分解）
        if hasattr(m, 'PSH_InvestCost_per_MWh'):
            investment_cost = sum(value(m.PSH_InvestCost_per_MWh) * value(m.Capacity_PSH_Master[bus]) for bus in m.BUS)
            print(f"其中抽水蓄能年化投资成本: ${investment_cost:,.2f}")
            operating_cost = total_cost - investment_cost
            print(f"其中年化运行成本: ${operating_cost:,.2f}")
        else:
            print("(总成本已包含投资和运行成本)")
            
        print(f"注：成本基于聚类场景加权计算")
        
        # 投资决策
        print("\n抽水蓄能投资决策:")
        has_investment = False
        for bus in m.BUS:
            if value(m.Y_PSH_Master[bus]) > 0.5:
                capacity = value(m.Capacity_PSH_Master[bus])
                power = capacity * 0.125  # PSH_Power_Ratio
                print(f"  {bus}: 容量 {capacity:.1f} MWh, 功率 {power:.1f} MW")
                has_investment = True
                
        if not has_investment:
            print("  未投资抽水蓄能电站")
            
        # 各场景运行成本
        print(f"\n各场景运行成本:")
        for scenario_id in m.SCENARIOS:
            # 使用实际的子问题求解结果而不是主问题变量
            if hasattr(self, 'final_scenario_costs') and scenario_id in self.final_scenario_costs:
                actual_cost = self.final_scenario_costs[scenario_id]
                if actual_cost >= 1e7:  # 失败场景
                    cost_display = "求解失败"
                else:
                    cost_display = f"${actual_cost:,.2f}"
            else:
                cost_display = f"${value(m.ScenarioRunCost[scenario_id]):,.2f}"
            
            weight = value(m.ScenarioWeight[scenario_id])
            day_index = self.scenarios[scenario_id]['day_index']
            print(f"  {scenario_id} (第{day_index}天): {cost_display} (权重: {weight:.4f})")
        
        # 计算并打印弃风弃光率和切负荷率
        self._print_energy_statistics()
            
        print("="*60)

    def _print_energy_statistics(self):
        """计算并打印弃风弃光率和切负荷率"""
        if not self.solved:
            return
        
        print(f"\n能源统计分析:")
        
        # 初始化统计变量
        total_pv_available = 0      # 总光伏可用量
        total_pv_curtailed = 0      # 总弃光量
        total_wt_available = 0      # 总风电可用量
        total_wt_curtailed = 0      # 总弃风量
        total_load_demand = 0       # 总负荷需求
        total_load_shed = 0         # 总切负荷量
        total_days = 0              # 总天数
        
        # 遍历所有场景进行统计
        for scenario_id, optimizer in self.scenario_optimizers.items():
            if scenario_id not in self.scenarios:
                continue
                
            # 获取该场景代表的天数（通过权重计算）
            weight = self.scenario_weights[scenario_id]
            scenario_days = weight * 366  # 该场景代表的年内天数
            m = optimizer.model
            
            # 检查该场景是否成功求解
            if not optimizer.solved:
                continue
            
            # 计算该场景的能源统计（MWh）
            scenario_pv_available = 0
            scenario_pv_curtailed = 0
            scenario_wt_available = 0
            scenario_wt_curtailed = 0
            scenario_load_demand = 0
            scenario_load_shed = 0
            
            for t in m.T:
                # 光伏统计
                for pv in m.PV:
                    pv_available = m.PVT[t] * m.PVMW[pv].value  # MW
                    pv_curtailed = value(m.P_PV_curtail[pv, t]) * m.Sbase.value  # MW
                    scenario_pv_available += pv_available
                    scenario_pv_curtailed += pv_curtailed
                
                # 风电统计
                for wt in m.WT:
                    wt_available = m.WTT[t] * m.WTMW[wt].value  # MW
                    wt_curtailed = value(m.P_WT_curtail[wt, t]) * m.Sbase.value  # MW
                    scenario_wt_available += wt_available
                    scenario_wt_curtailed += wt_curtailed
                
                # 负荷需求
                for ld in m.LD:
                    load_demand = m.LoadT[t] * m.LoadMW[ld].value  # MW
                    scenario_load_demand += load_demand
                
                # 切负荷（如果存在Load_Shed变量）
                if hasattr(m, 'Load_Shed'):
                    for bus in m.BUS:
                        shed = value(m.Load_Shed[bus, t]) * m.Sbase.value  # MW
                        scenario_load_shed += shed
            
            # 按天数加权累加到总统计（转换为MWh）
            total_pv_available += scenario_days * scenario_pv_available
            total_pv_curtailed += scenario_days * scenario_pv_curtailed
            total_wt_available += scenario_days * scenario_wt_available
            total_wt_curtailed += scenario_days * scenario_wt_curtailed
            total_load_demand += scenario_days * scenario_load_demand
            total_load_shed += scenario_days * scenario_load_shed
            total_days += scenario_days
        
        # 计算总可再生能源统计
        total_renewable_available = total_pv_available + total_wt_available
        total_renewable_curtailed = total_pv_curtailed + total_wt_curtailed
        
        # 计算各种比率
        if total_pv_available > 0:
            pv_curtailment_rate = (total_pv_curtailed / total_pv_available) * 100
        else:
            pv_curtailment_rate = 0
            
        if total_wt_available > 0:
            wt_curtailment_rate = (total_wt_curtailed / total_wt_available) * 100
        else:
            wt_curtailment_rate = 0
            
        if total_renewable_available > 0:
            total_curtailment_rate = (total_renewable_curtailed / total_renewable_available) * 100
            renewable_utilization_rate = 100 - total_curtailment_rate
        else:
            total_curtailment_rate = 0
            renewable_utilization_rate = 0
        
        if total_load_demand > 0:
            load_shed_rate = (total_load_shed / total_load_demand) * 100
            load_served_rate = 100 - load_shed_rate
        else:
            load_shed_rate = 0
            load_served_rate = 0
        
        # 打印统计结果
        print(f"  可再生能源统计 (基于{total_days:.0f}天):")
        print(f"    光伏总可用量: {total_pv_available:,.1f} MWh")
        print(f"    光伏总弃电量: {total_pv_curtailed:,.1f} MWh")
        print(f"    弃光率: {pv_curtailment_rate:.2f}%")
        
        print(f"    风电总可用量: {total_wt_available:,.1f} MWh")
        print(f"    风电总弃电量: {total_wt_curtailed:,.1f} MWh")
        print(f"    弃风率: {wt_curtailment_rate:.2f}%")
        
        print(f"    可再生能源总可用量: {total_renewable_available:,.1f} MWh")
        print(f"    可再生能源总弃电量: {total_renewable_curtailed:,.1f} MWh")
        print(f"    总弃电率: {total_curtailment_rate:.2f}%")
        print(f"    新能源消纳率: {renewable_utilization_rate:.2f}%")
        
        print(f"\n  负荷统计 (基于{total_days:.0f}天):")
        print(f"    总负荷需求: {total_load_demand:,.1f} MWh")
        print(f"    总切负荷量: {total_load_shed:,.1f} MWh")
        print(f"    切负荷率: {load_shed_rate:.2f}%")
        print(f"    负荷满足率: {load_served_rate:.2f}%")
        
        # 系统运行质量评价
        print(f"\n  系统运行质量评价:")
        if total_curtailment_rate <= 5.0:
            curtailment_quality = "优秀"
        elif total_curtailment_rate <= 10.0:
            curtailment_quality = "良好"
        elif total_curtailment_rate <= 15.0:
            curtailment_quality = "一般"
        else:
            curtailment_quality = "较差"
        
        if load_shed_rate <= 1.0:
            reliability_quality = "优秀"
        elif load_shed_rate <= 3.0:
            reliability_quality = "良好"
        elif load_shed_rate <= 5.0:
            reliability_quality = "一般"
        else:
            reliability_quality = "较差"
        
        print(f"    新能源消纳水平: {curtailment_quality} (总弃电率{total_curtailment_rate:.1f}%)")
        print(f"    系统可靠性水平: {reliability_quality} (切负荷率{load_shed_rate:.1f}%)")
        print(f"    弃光水平: {pv_curtailment_rate:.1f}%, 弃风水平: {wt_curtailment_rate:.1f}%")

    def visualize_scenario_results(self):
        """为每个场景生成可视化结果图表"""
        if not self.solved:
            print("模型尚未求解完成，无法生成可视化结果")
            return
            
        print("\n开始生成各场景可视化结果...")
        
        # 创建输出目录
        output_dir = 'out/benders_result'
        os.makedirs(output_dir, exist_ok=True)
        
        # 设置matplotlib参数
        plt.rcParams['font.size'] = 10
        plt.rcParams['figure.dpi'] = 150
        
        for scenario_id, optimizer in self.scenario_optimizers.items():
            scenario_data = self.scenarios[scenario_id]
            day_index = scenario_data['day_index']
            weight = scenario_data['weight']
            
            # 创建场景专用文件夹
            scenario_folder = os.path.join(output_dir, f'{scenario_id}_day{day_index}')
            os.makedirs(scenario_folder, exist_ok=True)
            
            print(f"正在生成 {scenario_id} (第{day_index}天) 的可视化结果...")
            
            try:
                # 确保该场景已经求解（关闭输出）
                if not hasattr(optimizer.model, 'dual') or not optimizer.solved:
                    success = optimizer.solve(verbose=False)
                    if not success:
                        print(f"  警告：场景 {scenario_id} 求解失败，跳过可视化")
                        continue
                
                self._generate_scenario_plots(optimizer, scenario_id, day_index, weight, scenario_folder)
                print(f"  [OK] 完成 {scenario_id} 可视化")
                
            except Exception as e:
                print(f"  [ERROR] 生成 {scenario_id} 可视化时出错: {str(e)}")
                continue
        
        print(f"\n所有场景可视化结果已保存到: {output_dir}")
        
    def _generate_scenario_plots(self, optimizer, scenario_id, day_index, weight, output_folder):
        """为单个场景生成所有图表"""
        m = optimizer.model
        
        # 1. 提取模型结果数据
        results_data = self._extract_scenario_results(optimizer)
        
        # 2. 生成电力平衡图和弃电量图
        self._plot_power_balance_and_curtailment(results_data, scenario_id, day_index, weight, output_folder)
        
        # 3. 生成抽水蓄能水库储能水平曲线
        self._plot_psh_reservoir_levels(results_data, scenario_id, day_index, weight, output_folder)
        
        # 4. 生成切负荷曲线
        self._plot_load_shedding(results_data, scenario_id, day_index, weight, output_folder)
    
    def _extract_scenario_results(self, optimizer):
        """从场景模型中提取结果数据"""
        m = optimizer.model
        results = {}
        
        # 时间标签
        time_labels = [t for t in m.T]
        results['time_labels'] = time_labels
        
        # 负荷数据
        results['load_values'] = [m.LoadT[t] for t in m.T]
        
        # 火电发电数据
        thermal_gen = []
        for t in m.T:
            thermal_sum = sum(m.Sbase * value(m.P[i, t]) for i in m.I)
            thermal_gen.append(thermal_sum)
        results['thermal_gen_values'] = thermal_gen
        
        # 水电发电数据
        hydro_gen = []
        for t in m.T:
            hydro_sum = sum(m.Sbase * value(m.P_hyd[h, t]) for h in m.H)
            hydro_gen.append(hydro_sum)
        results['hydro_gen_values'] = hydro_gen
        
        # 光伏发电数据（实际出力）
        pv_gen = []
        pv_curtail = []
        for t in m.T:
            pv_actual = sum(m.Sbase * value(m.P_PV_actual[pv, t]) for pv in m.PV)
            pv_curtailed = sum(m.Sbase * value(m.P_PV_curtail[pv, t]) for pv in m.PV)
            pv_gen.append(pv_actual)
            pv_curtail.append(pv_curtailed)
        results['pv_gen_values'] = pv_gen
        results['pv_curtail_values'] = pv_curtail
        
        # 风电发电数据（实际出力）
        wt_gen = []
        wt_curtail = []
        for t in m.T:
            wt_actual = sum(m.Sbase * value(m.P_WT_actual[wt, t]) for wt in m.WT)
            wt_curtailed = sum(m.Sbase * value(m.P_WT_curtail[wt, t]) for wt in m.WT)
            wt_gen.append(wt_actual)
            wt_curtail.append(wt_curtailed)
        results['wt_gen_values'] = wt_gen
        results['wt_curtail_values'] = wt_curtail
        
        # 抽水蓄能数据
        psh_gen = []
        psh_pump = []
        psh_levels = {bus: [] for bus in m.BUS}
        
        for t in m.T:
            psh_gen_sum = sum(m.Sbase * value(m.P_Generate[bus, t]) for bus in m.BUS)
            psh_pump_sum = sum(m.Sbase * value(m.P_Pump[bus, t]) for bus in m.BUS)
            psh_gen.append(psh_gen_sum)
            psh_pump.append(psh_pump_sum)
            
            # 每个母线的储能水平
            for bus in m.BUS:
                level = m.Sbase * value(m.Reservoir_Level[bus, t])
                psh_levels[bus].append(level)
        
        results['psh_gen_values'] = psh_gen
        results['psh_pump_values'] = psh_pump
        results['psh_levels'] = psh_levels
        
        # 切负荷数据（如果存在）
        load_shed = []
        if hasattr(m, 'P_LoadShed'):
            for t in m.T:
                shed_sum = sum(m.Sbase * value(m.P_LoadShed[bus, t]) for bus in m.BUS)
                load_shed.append(shed_sum)
        else:
            load_shed = [0] * len(time_labels)
        results['load_shed_values'] = load_shed
        
        # 获取投资决策
        investment_decisions = {}
        for bus in m.BUS:
            if value(m.Y_PSH[bus]) > 0.5:
                capacity = value(m.Capacity_PSH[bus])
                power = capacity * m.PSH_Power_Ratio.value
                investment_decisions[bus] = {'capacity': capacity, 'power': power}
        results['psh_investments'] = investment_decisions
        
        return results
    
    def _plot_power_balance_and_curtailment(self, results, scenario_id, day_index, weight, output_folder):
        """绘制电力平衡图和弃电量图（拆分为两个独立的图）"""
        time_labels = results['time_labels']
        
        # 创建时间轴（参考curve.py）
        date_index = pd.date_range("2023-01-01", periods=24, freq="1h")
        
        # 设置柱状图宽度（转换为数值，避免Timedelta错误）
        bar_width = 0.6 / 24  # 0.6小时相对于24小时的比例
        
        # 图1：电力平衡图
        fig1, ax1 = plt.subplots(figsize=(16, 8))
        
        ax1.bar(date_index, results['thermal_gen_values'], width=bar_width, 
                label='火电出力', color='gray')
        ax1.bar(date_index, results['hydro_gen_values'], width=bar_width, 
                bottom=results['thermal_gen_values'], label='水电出力', color='blue')
        
        bottom1 = np.array(results['thermal_gen_values']) + np.array(results['hydro_gen_values'])
        ax1.bar(date_index, results['pv_gen_values'], width=bar_width, 
                bottom=bottom1, label='光伏实际出力', color='orange')
        
        bottom2 = bottom1 + np.array(results['pv_gen_values'])
        ax1.bar(date_index, results['wt_gen_values'], width=bar_width, 
                bottom=bottom2, label='风电实际出力', color='lightblue')
        
        bottom3 = bottom2 + np.array(results['wt_gen_values'])
        ax1.bar(date_index, results['psh_gen_values'], width=bar_width, 
                bottom=bottom3, label='抽蓄发电', color='purple')
        
        # 绘制抽水功率（作为负向）
        ax1.bar(date_index, [-p for p in results['psh_pump_values']], 
                width=bar_width, label='抽蓄抽水', color='red')
        
        # 绘制负荷曲线
        ax1.plot(date_index, results['load_values'], color='black', marker='o', 
                linestyle='-', label='负荷', linewidth=2)
        
        # 设置时间格式（参考curve.py）
        ax1.xaxis.set_major_formatter(DateFormatter("%H:%M"))
        ax1.set_xlim(date_index[0], date_index[23])  # 0:00到23:00
        ax1.set_xticks(date_index[::3])  # 每3小时一个刻度点
        
        
        # 设置图表属性
        ax1.set_ylabel('功率 (MW)', fontsize=14)
        ax1.set_xlabel('时间', fontsize=14)
        ax1.set_title(f'{scenario_id} (第{day_index}天, 权重{weight:.3f}) - 电力平衡图', fontsize=16)
        ax1.legend(fontsize=12, loc='upper left')
        ax1.grid(True, axis='y', linestyle='--', alpha=0.7)
        
        plt.tight_layout()
        save_path1 = os.path.join(output_folder, 'power_balance.png')
        plt.savefig(save_path1, dpi=150, bbox_inches='tight')
        plt.close()
        
        # 图2：弃电量图
        fig2, ax2 = plt.subplots(figsize=(16, 8))
        
        ax2.bar(date_index, results['pv_curtail_values'], width=bar_width, 
                label='弃光量', color='orange')
        ax2.bar(date_index, results['wt_curtail_values'], width=bar_width, 
                bottom=results['pv_curtail_values'], label='弃风量', color='skyblue')
        
        # 设置时间格式（参考curve.py）
        ax2.xaxis.set_major_formatter(DateFormatter("%H:%M"))
        ax2.set_xlim(date_index[0], date_index[23])  # 0:00到23:00
        ax2.set_xticks(date_index[::3])  # 每3小时一个刻度点
        
        
        # 设置图表属性
        ax2.set_ylabel('弃电量 (MWh)', fontsize=14)
        ax2.set_xlabel('时间', fontsize=14)
        ax2.set_title('可再生能源弃电量', fontsize=16)
        ax2.legend(fontsize=12)
        ax2.grid(True, axis='y', linestyle='--', alpha=0.7)
        
        plt.tight_layout()
        save_path2 = os.path.join(output_folder, 'curtailment.png')
        plt.savefig(save_path2, dpi=150, bbox_inches='tight')
        plt.close()
    
    def _plot_psh_reservoir_levels(self, results, scenario_id, day_index, weight, output_folder):
        """绘制抽水蓄能水库储能水平曲线"""
        # 检查是否有抽蓄投资
        if not results['psh_investments']:
            print(f"    场景 {scenario_id} 未投资抽水蓄能，跳过储能水平图")
            return
        
        time_labels = results['time_labels']
        
        # 创建时间轴（参考curve.py）
        date_index = pd.date_range("2023-01-01", periods=24, freq="1h")
        
        fig, ax = plt.subplots(figsize=(16, 8))
        
        # 为每个有投资的母线绘制储能水平
        for bus, investment in results['psh_investments'].items():
            reservoir_levels = results['psh_levels'][bus]
            capacity = investment['capacity']
            ax.plot(date_index, reservoir_levels, marker='o', linestyle='-', 
                   label=f'抽蓄安装节点：{bus} (最大有效容量{capacity:.0f}MWh)', linewidth=2)
        
        # 设置时间格式（参考curve.py）
        ax.xaxis.set_major_formatter(DateFormatter("%H:%M"))
        ax.set_xlim(date_index[0], date_index[23])  # 0:00到23:00
        ax.set_xticks(date_index[::3])  # 每3小时一个刻度点
        
        # 设置图表属性
        ax.set_ylabel('上水库储能量 (MWh)', fontsize=14)
        ax.set_xlabel('时间', fontsize=14)
        ax.set_title(f'{scenario_id} (第{day_index}天) - 抽蓄水库水位变化', fontsize=16)
        ax.legend(fontsize=12)
        ax.grid(True, linestyle='--', alpha=0.7)
        
        plt.tight_layout()
        save_path = os.path.join(output_folder, 'psh_reservoir_levels.png')
        plt.savefig(save_path, dpi=150, bbox_inches='tight')
        plt.close()
    
    def _plot_load_shedding(self, results, scenario_id, day_index, weight, output_folder):
        """绘制切负荷曲线"""
        time_labels = results['time_labels']
        
        # 创建时间轴（参考curve.py）
        date_index = pd.date_range("2023-01-01", periods=24, freq="1h")
        
        # 设置柱状图宽度（转换为数值，避免Timedelta错误）
        bar_width = 0.6 / 24  # 0.6小时相对于24小时的比例
        
        fig, ax = plt.subplots(figsize=(16, 6))
        
        # 绘制切负荷
        ax.bar(date_index, results['load_shed_values'], width=bar_width, label='切负荷', color='red', alpha=0.7)
        
        # 设置时间格式（参考curve.py）
        ax.xaxis.set_major_formatter(DateFormatter("%H:%M"))
        ax.set_xlim(date_index[0], date_index[23])  # 0:00到23:00
        ax.set_xticks(date_index[::3])  # 每3小时一个刻度点
        
        
        # 设置图表属性
        ax.set_ylabel('切负荷电量 (MWh)', fontsize=14)
        ax.set_xlabel('时间', fontsize=14)
        ax.set_title(f'{scenario_id} (第{day_index}天) - 切负荷', fontsize=16)
        ax.legend(fontsize=12)
        ax.grid(True, axis='y', linestyle='--', alpha=0.7)
        
        # 添加统计信息
        total_shed = sum(results['load_shed_values'])
        if total_shed > 0:
            ax.text(0.02, 0.98, f'总切负荷量: {total_shed:.1f} MWh', 
                   transform=ax.transAxes, fontsize=12, 
                   verticalalignment='top', bbox=dict(boxstyle='round', facecolor='wheat', alpha=0.8))
        else:
            ax.text(0.02, 0.98, '无切负荷', 
                   transform=ax.transAxes, fontsize=12, 
                   verticalalignment='top', bbox=dict(boxstyle='round', facecolor='lightgreen', alpha=0.8))
        
        plt.tight_layout()
        save_path = os.path.join(output_folder, 'load_shedding.png')
        plt.savefig(save_path, dpi=150, bbox_inches='tight')
        plt.close()

    def _plot_benders_convergence(self):
        """绘制并保存Benders分解的收敛曲线"""
        print("\n正在生成并保存Benders分解收敛曲线图...")

        # 创建输出目录
        output_dir = 'out/benders_result'
        os.makedirs(output_dir, exist_ok=True)

        # 准备绘图数据 (从self中获取)
        iterations = range(self.final_iteration + 1)
        lb_history = self.lb_history
        ub_history = self.ub_history

        # 创建图表
        fig, ax = plt.subplots(figsize=(12, 8))
        
        # 绘制曲线
        ax.plot(iterations, lb_history, 'bo-', label='下界 (Lower Bound)', linewidth=2, markersize=8)
        ax.plot(iterations, ub_history, 'rs--', label='上界 (Upper Bound)', linewidth=2, markersize=8)

        # 设置图表属性
        ax.set_title('Benders 分解收敛曲线', fontsize=18)
        ax.set_xlabel('迭代次数', fontsize=14)
        ax.set_ylabel('总年化成本 ($)', fontsize=14)
        ax.legend(fontsize=12)
        ax.grid(True, linestyle='--', alpha=0.7)
        ax.tick_params(axis='both', which='major', labelsize=12)
        
        # 确保x轴刻度为整数
        ax.xaxis.set_major_locator(plt.MaxNLocator(integer=True))

        # 标注最终的收敛点
        if self.solved:
            final_iter = self.final_iteration
            final_cost = ub_history[final_iter]
            ax.scatter(final_iter, final_cost, s=150, c='green', zorder=5, 
                       label=f'收敛点: ${final_cost:,.2f}')
            ax.legend(fontsize=12) # 重新调用以显示收敛点标签

        plt.tight_layout()
        
        # 保存图表
        save_path = os.path.join(output_dir, 'benders_convergence_curve.png')
        plt.savefig(save_path, dpi=150, bbox_inches='tight')
        plt.close() # 关闭图表，避免在终端显示
        
        print(f"收敛曲线图已保存至: {save_path}")

def main():
    """主函数"""
    print("多场景抽水蓄能投资优化")
    print("="*50)
    
    # 创建多场景优化器
    optimizer = MultiScenarioInvestment()
    
    # 加载场景数据
    optimizer.load_scenario_data()
    
    # 构建场景模型
    optimizer.build_scenario_models()
    
    # 构建主投资决策模型
    optimizer.build_master_model()
    
    # 迭代求解
    success = optimizer.solve_iteratively()
    
    if success:
        # 打印结果
        optimizer.print_results()
        
        # 生成可视化结果
        optimizer.visualize_scenario_results()

        # 调用收敛曲线可视化
        optimizer._plot_benders_convergence()
    else:
        print("优化求解失败")


if __name__ == "__main__":
    main()
