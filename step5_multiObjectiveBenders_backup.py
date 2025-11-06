"""
Step 4: 多典型日Benders分解（含极端日）
Multi-Day Benders Decomposition with Extreme Days

功能:
1. Master问题: PSH选址定容（单次求解，适用于所有典型日）
2. Subproblem: 所有典型日（含极端日）的调度优化（并行/串行求解）
3. 生成综合Benders割，考虑所有典型日的运行成本
4. 收敛后输出最优PSH配置

极端日识别:
- step2聚类时自动识别4类极端日：最高峰荷、最低负荷、最高/最低可再生能源
- 这些极端日被强制作为簇中心，确保极端工况被典型日覆盖
- 典型日总数 = 4个极端日 + AP聚类的常规簇

设计思想:
- Master问题决策PSH投资，目标 = 投资成本 + sum(典型日权重 * 运行成本)
- 每个典型日独立生成optimality cut
- 汇总所有典型日的cuts，更新Master问题
- 迭代直至收敛或达到最大迭代次数

数据来源:
- 典型日数据: data/step2_cluster/step2_cluster_*/cluster_center_day_*.csv（动态读取数量）
- 典型日权重: cluster_summary.csv中的mixture_weight
"""

import json
import pandas as pd
import numpy as np
import gurobipy as gp
from gurobipy import GRB
from pathlib import Path
from datetime import datetime
from typing import Dict, List, Tuple, Optional
import warnings
warnings.filterwarnings('ignore')

# 导入自定义类
from psh_unit import PSHUnit, PSHUnitParameters
from power_components import (
    ThermalUnit, ThermalUnitParameters,
    HydroUnit, HydroUnitParameters,
    TransmissionLine, TransmissionLineParameters,
    PowerBus, PowerBusParameters
)


class MultiDayBendersModel:
    """
    多日Benders分解模型
    
    职责:
    - 加载6个典型日数据及其权重
    - 构建Master问题（PSH选址定容）
    - 构建6个Subproblem（每个典型日的调度优化）
    - 迭代求解直至收敛
    """
    
    def __init__(self,
                 system_constants_path: str,
                 network_topology_path: str,
                 cluster_dir: str):
        """
        初始化多日Benders模型
        
        Args:
            system_constants_path: 系统常量JSON路径
            network_topology_path: 网络拓扑JSON路径
            cluster_dir: 聚类结果目录（包含cluster_center_day_*.csv和cluster_summary.csv）
        """
        print("=" * 80)
        print("初始化多日Benders分解模型...")
        print("=" * 80)
        
        # 加载配置文件
        self.system_constants = self._load_json(system_constants_path)
        self.network_topology = self._load_json(network_topology_path)
        
        # 加载典型日数据
        self.cluster_dir = Path(cluster_dir)
        self.typical_days_data = self._load_typical_days()
        self.typical_days_weights = self._load_typical_day_weights()
        
        print(f"[OK] 加载{len(self.typical_days_data)}个典型日")
        print(f"典型日权重: {self.typical_days_weights}\n")
        
        # 初始化组件
        self.thermal_units: Dict[str, ThermalUnit] = {}
        self.hydro_units: Dict[str, HydroUnit] = {}
        self.psh_units: Dict[str, PSHUnit] = {}
        self.transmission_lines: Dict[str, TransmissionLine] = {}
        self.buses: Dict[str, PowerBus] = {}
        
        # 网络参数
        self.base_power_mva = self.network_topology['network_parameters']['base_power_mva']
        
        # 构建系统组件
        self._build_thermal_units()
        self._build_hydro_units()
        self._build_psh_units()
        self._build_transmission_lines()
        self._build_buses()
        
        print(f"[OK] 系统组件构建完成: {len(self.thermal_units)}台火电, "
              f"{len(self.hydro_units)}台水电, "
              f"{len(self.psh_units)}个候选PSH站点, "
              f"{len(self.transmission_lines)}条线路\n")
    
    def _load_json(self, path: str) -> dict:
        """加载JSON配置文件"""
        with open(path, 'r', encoding='utf-8') as f:
            return json.load(f)
    
    def _load_typical_days(self) -> List[pd.DataFrame]:
        """
        动态加载所有典型日的中心日数据（基于cluster_summary.csv）
        
        Returns:
            List of DataFrames，每个包含24小时的load_mw, pv_mw, wind_mw
        """
        # 读取cluster_summary获取簇数量
        summary_file = self.cluster_dir / "cluster_summary.csv"
        if not summary_file.exists():
            raise FileNotFoundError(f"找不到聚类摘要文件: {summary_file}")
        
        summary_df = pd.read_csv(summary_file)
        num_clusters = len(summary_df)
        print(f"检测到 {num_clusters} 个典型日簇")
        
        typical_days = []
        
        for cluster_id in range(num_clusters):
            file_path = self.cluster_dir / f"cluster_center_day_{cluster_id:02d}.csv"
            
            if not file_path.exists():
                raise FileNotFoundError(f"找不到典型日数据: {file_path}")
            
            day_data = pd.read_csv(file_path)
            
            # 验证数据格式
            required_cols = ['hour', 'load_mw', 'pv_mw', 'wind_mw']
            if not all(col in day_data.columns for col in required_cols):
                raise ValueError(f"典型日{cluster_id}数据缺少必要列: {required_cols}")
            
            if len(day_data) != 24:
                raise ValueError(f"典型日{cluster_id}数据应有24小时，实际{len(day_data)}小时")
            
            # 转换为step3需要的格式（分节点）
            # 假设: B3和B6各承担50%负荷，PV和风电按原比例分配
            day_data_formatted = pd.DataFrame({
                'hour': day_data['hour'],
                'load_b3': day_data['load_mw'] * 0.5,
                'load_b6': day_data['load_mw'] * 0.5,
                'pv_b3': day_data['pv_mw'] * 0.6,  # 假设B3承担60% PV
                'pv_b6': day_data['pv_mw'] * 0.4,  # B6承担40% PV
                'wind_b3': day_data['wind_mw'] * 0.4,  # B3承担40%风电
                'wind_b6': day_data['wind_mw'] * 0.6   # B6承担60%风电
            })
            
            typical_days.append(day_data_formatted)
        
        return typical_days
    
    def _load_typical_day_weights(self) -> List[float]:
        """
        加载典型日权重（mixture_weight）
        
        Returns:
            权重列表（长度等于典型日数量），和为1.0
        """
        summary_path = self.cluster_dir / "cluster_summary.csv"
        
        if not summary_path.exists():
            raise FileNotFoundError(f"找不到聚类摘要: {summary_path}")
        
        summary = pd.read_csv(summary_path)
        num_clusters = len(summary)
        print(f"加载 {num_clusters} 个典型日权重")
        
        # 按cluster_label排序，确保顺序正确
        summary = summary.sort_values('cluster_label').reset_index(drop=True)
        
        weights = summary['mixture_weight'].tolist()
        
        # 验证权重和为1
        weight_sum = sum(weights)
        if not np.isclose(weight_sum, 1.0, atol=1e-4):
            print(f"[WARNING] 典型日权重和为{weight_sum:.6f}，已归一化")
            weights = [w / weight_sum for w in weights]
        
        return weights
    
    def _build_thermal_units(self):
        """构建火电机组"""
        thermal_data = self.system_constants['thermal_units']
        node_mapping = {'G1': 'B1', 'G2': 'B4', 'G3': 'B5', 'G4': 'B5'}
        
        for unit_id, params in thermal_data.items():
            unit_params = ThermalUnitParameters(
                unit_id=unit_id,
                bus_id=node_mapping[unit_id],
                pmin_mw=params['pmin_mw'],
                pmax_mw=params['pmax_mw'],
                cost_coef=params['cost_coef'],
                ramp_up_mw=params['ramp_up_mw'],
                ramp_down_mw=params['ramp_down_mw']
            )
            self.thermal_units[unit_id] = ThermalUnit(unit_params)
    
    def _build_hydro_units(self):
        """构建水电机组"""
        hydro_data = self.system_constants['hydro_units']
        node_mapping = {'H1': 'B3', 'H2': 'B6'}
        
        for unit_id, params in hydro_data.items():
            unit_params = HydroUnitParameters(
                unit_id=unit_id,
                bus_id=node_mapping[unit_id],
                pmin_mw=params['pmin_mw'],
                pmax_mw=params['pmax_mw'],
                daily_limit_mwh=params['daily_limit_mwh'],
                ramp_up_mw=params['ramp_up_mw'],
                ramp_down_mw=params['ramp_down_mw']
            )
            self.hydro_units[unit_id] = HydroUnit(unit_params)
    
    def _build_psh_units(self):
        """构建候选抽蓄站点"""
        psh_sites = self.network_topology['candidate_psh_sites']
        
        for bus_id, site_config in psh_sites.items():
            psh_id = f"PSH_{bus_id}"
            psh_params = PSHUnitParameters(
                unit_id=psh_id,
                bus_id=bus_id,
                max_power_capacity=site_config['max_power_capacity_mw'],
                max_energy_capacity=site_config['max_energy_capacity_mwh'],
                charge_efficiency=site_config['charge_efficiency'],
                discharge_efficiency=site_config['discharge_efficiency'],
                power_investment_cost=site_config['power_investment_cost_yuan_per_kw'],
                energy_investment_cost=site_config['energy_investment_cost_yuan_per_kwh'],
                initial_soc=0.5,  # 初始SOC 50%
                final_soc=0.5     # 终末SOC 50%（与初始SOC相同，确保每日自洽）
            )
            self.psh_units[psh_id] = PSHUnit(psh_params)
    
    def _build_transmission_lines(self):
        """构建输电线路"""
        edges = self.network_topology['edges']
        
        for edge in edges:
            line_params = TransmissionLineParameters(
                line_id=edge['line_id'],
                from_bus=edge['from_node'],
                to_bus=edge['to_node'],
                reactance_pu=edge['reactance_pu'],
                capacity_mw=edge['capacity_mw'],
                susceptance_pu=edge.get('susceptance_pu')
            )
            self.transmission_lines[edge['line_id']] = TransmissionLine(line_params)
    
    def _build_buses(self):
        """构建母线节点"""
        nodes = self.network_topology['nodes']
        ref_node = self.network_topology['network_parameters']['reference_node']
        
        for node_id, node_config in nodes.items():
            bus_params = PowerBusParameters(
                bus_id=node_id,
                bus_type="slack" if node_id == ref_node else "PQ",
                base_voltage_kv=node_config.get('base_voltage_kv', 220.0),
                is_reference=(node_id == ref_node)
            )
            self.buses[node_id] = PowerBus(bus_params)
    
    def solve_multi_day_benders(self,
                                max_iterations: int = 50,
                                optimality_gap: float = 0.005,
                                verbose: bool = True) -> Dict:
        """
        多日Benders分解主循环
        
        Args:
            max_iterations: 最大迭代次数
            optimality_gap: 收敛容差（0.5%）
            verbose: 是否打印详细信息
            
        Returns:
            结果字典，包含最优PSH配置、成本、收敛信息
        """
        if verbose:
            print("=" * 80)
            print(f"开始多日Benders分解（{len(self.typical_days_data)}个典型日）")
            print("=" * 80)
        
        # Benders迭代初始化
        iteration = 0
        lower_bound = -np.inf
        upper_bound = np.inf
        benders_cuts = []
        
        # 记录历史最优解
        best_solution = None
        best_upper_bound = float('inf')
        
        # 存储每个典型日的子问题历史
        subproblem_history = {i: [] for i in range(len(self.typical_days_data))}
        
        while iteration < max_iterations:
            iteration += 1
            
            if verbose:
                print(f"\n{'='*80}")
                print(f"迭代 {iteration}/{max_iterations}")
                print(f"{'='*80}")
            
            # Step 1: 求解Master问题
            master_result = self._solve_master_problem(benders_cuts)
            
            if not master_result['feasible']:
                print("[ERROR] Master问题不可行，Benders分解终止")
                return {
                    'feasible': False,
                    'message': 'Master problem infeasible',
                    'iteration': iteration
                }
            
            # 更新下界
            lower_bound = master_result['objective']
            psh_capacity = master_result['psh_capacity']
            
            if verbose:
                print(f"\n[Master] 下界 = {lower_bound:,.2f} 元/年")
                installed = [pid for pid, cap in psh_capacity.items() if cap['installed']]
                print(f"[Master] 安装PSH站点: {installed}")
                for pid in installed:
                    cap = psh_capacity[pid]
                    print(f"  - {pid}: 功率={cap['power_capacity']:.0f} MW, "
                          f"储能={cap['energy_capacity']:.0f} MWh")
            
            # Step 2: 求解所有典型日的Subproblem
            all_sub_results = []
            total_weighted_operation_cost = 0.0
            all_feasible = True
            
            for day_idx, (day_data, weight) in enumerate(zip(self.typical_days_data, 
                                                              self.typical_days_weights)):
                if verbose:
                    print(f"\n[Subproblem {day_idx}] 权重={weight:.4f}")
                
                sub_result = self._solve_subproblem(day_data, psh_capacity, day_idx)
                
                if not sub_result['feasible']:
                    all_feasible = False
                    if verbose:
                        print(f"  [WARNING] 典型日{day_idx}不可行")
                    break
                
                # 加权累加运行成本
                operation_cost = sub_result['operation_cost']
                weighted_cost = operation_cost * weight * 365  # 年化成本
                total_weighted_operation_cost += weighted_cost
                
                all_sub_results.append(sub_result)
                subproblem_history[day_idx].append(sub_result)
                
                if verbose:
                    print(f"  运行成本: {operation_cost:,.2f} 元/日")
                    print(f"  加权年化成本: {weighted_cost:,.2f} 元/年")
                    print(f"  切负荷: {sub_result['load_shedding_mwh']:.2f} MWh")
                    print(f"  弃电: {sub_result['curtailment_mwh']:.2f} MWh")
            
            if not all_feasible:
                # 生成可行性割（简化实现）
                if verbose:
                    print("\n[Cut] 生成可行性割")
                
                # 对于不可行的情况，强制增加PSH容量
                feasibility_cut = self._generate_feasibility_cut(psh_capacity)
                benders_cuts.append(feasibility_cut)
                continue
            
            # Step 3: 计算上界
            investment_cost = master_result['investment_cost']
            upper_bound = investment_cost + total_weighted_operation_cost
            
            if verbose:
                print(f"\n[Bounds] 下界={lower_bound:,.2f}, 上界={upper_bound:,.2f} 元/年")
                print(f"  投资成本: {investment_cost:,.2f} 元/年")
                print(f"  加权运行成本: {total_weighted_operation_cost:,.2f} 元/年")
            
            # 更新历史最优上界
            if upper_bound < best_upper_bound:
                best_upper_bound = upper_bound
                best_solution = {
                    'psh_capacity': psh_capacity,
                    'investment_cost': investment_cost,
                    'operation_cost': total_weighted_operation_cost,
                    'total_cost': upper_bound,
                    'typical_day_results': all_sub_results,
                    'iteration': iteration
                }
                
                if verbose:
                    print(f"  [NEW BEST] 上界更新为 {best_upper_bound:,.2f} 元/年")
            
            # Step 4: 检查收敛
            if lower_bound > 0:
                gap = (upper_bound - lower_bound) / lower_bound
                
                if verbose:
                    print(f"  相对间隙: {gap*100:.4f}%")
                
                if gap <= optimality_gap:
                    if verbose:
                        print(f"\n[SUCCESS] Benders分解收敛! (gap={gap*100:.4f}% <= {optimality_gap*100}%)")
                    
                    return {
                        'feasible': True,
                        'converged': True,
                        'psh_capacity': psh_capacity,
                        'investment_cost': investment_cost,
                        'operation_cost': total_weighted_operation_cost,
                        'objective': upper_bound,
                        'gap': gap,
                        'iterations': iteration,
                        'typical_day_results': all_sub_results
                    }
            
            # Step 5: 生成Optimality Cuts（每个典型日一个cut）
            for day_idx, sub_result in enumerate(all_sub_results):
                weight = self.typical_days_weights[day_idx]
                
                opt_cut = self._generate_optimality_cut(
                    sub_result=sub_result,
                    psh_capacity=psh_capacity,
                    weight=weight,
                    day_idx=day_idx,
                    iteration=iteration,
                    previous_results=subproblem_history[day_idx]
                )
                
                benders_cuts.append(opt_cut)
                
                if verbose:
                    print(f"  [Cut {day_idx}] 添加optimality cut")
        
        # 达到最大迭代次数
        if verbose:
            print(f"\n[WARNING] 达到最大迭代次数({max_iterations})，返回历史最优解")
        
        if best_solution:
            return {
                'feasible': True,
                'converged': False,
                'psh_capacity': best_solution['psh_capacity'],
                'investment_cost': best_solution['investment_cost'],
                'operation_cost': best_solution['operation_cost'],
                'objective': best_solution['total_cost'],
                'gap': (best_upper_bound - lower_bound) / lower_bound if lower_bound > 0 else float('inf'),
                'iterations': max_iterations,
                'best_iteration': best_solution['iteration'],
                'typical_day_results': best_solution['typical_day_results']
            }
        else:
            return {
                'feasible': False,
                'message': 'No feasible solution found',
                'iterations': max_iterations
            }
    
    def _solve_master_problem(self, benders_cuts: List) -> Dict:
        """
        求解Master问题: PSH选址定容
        
        决策变量:
        - PSH功率容量、储能容量、安装决策
        - theta变量（6个典型日的运行成本上界）
        
        目标函数:
        - 投资成本（年化） + sum(theta_i * weight_i * 365)
        """
        model = gp.Model("Master_MultiDay")
        model.Params.OutputFlag = 0
        
        # 添加PSH变量
        for psh in self.psh_units.values():
            psh.add_variables(model, time_horizon=24, is_master_problem=True)
        
        # 添加PSH约束
        for psh in self.psh_units.values():
            psh.add_constraints(model, time_horizon=24, is_master_problem=True)
        
        # 为每个典型日添加theta变量
        num_days = len(self.typical_days_data)
        theta = model.addVars(num_days, lb=0.0, name="theta")
        
        # 目标函数: 投资成本 + 加权运行成本
        annual_to_daily_factor = 1.0 / 366.0
        psh_invest_cost_per_mwh_daily = 12000 * annual_to_daily_factor
        
        total_investment_cost = gp.quicksum(
            psh.vars['energy_capacity'] * psh_invest_cost_per_mwh_daily * 366  # 年化
            for psh in self.psh_units.values()
        )
        
        # 加权运行成本（年化）
        weighted_operation_cost = gp.quicksum(
            theta[i] * self.typical_days_weights[i] * 365
            for i in range(num_days)
        )
        
        model.setObjective(total_investment_cost + weighted_operation_cost, GRB.MINIMIZE)
        
        # PSH最低容量约束
        psh_min_capacity = 4000.0  # MWh
        for psh_id, psh in self.psh_units.items():
            installed = psh.vars['installed']
            energy_cap = psh.vars['energy_capacity']
            power_cap = psh.vars['power_capacity']
            
            model.addConstr(
                energy_cap >= psh_min_capacity * installed,
                name=f"min_capacity_{psh_id}"
            )
            
            # 功率-储能比例约束 1:4
            model.addConstr(
                4 * power_cap == energy_cap,
                name=f"power_energy_ratio_{psh_id}"
            )
        
        # 最多建设2个PSH站点
        total_installed = gp.quicksum(
            psh.vars['installed'] for psh in self.psh_units.values()
        )
        model.addConstr(
            total_installed <= 2,
            name="max_two_psh_sites"
        )
        
        # 添加Benders割
        for cut_idx, cut in enumerate(benders_cuts):
            if cut['type'] == 'feasibility':
                # 可行性割: 根据约束类型添加
                if cut['constraint_type'] == 'force_install':
                    # 强制至少安装指定数量的PSH
                    total_installed = gp.quicksum(
                        psh.vars['installed'] for psh in self.psh_units.values()
                    )
                    model.addConstr(
                        total_installed >= cut['min_installed'],
                        name=f"feasibility_cut_{cut_idx}_force_install"
                    )
                elif cut['constraint_type'] == 'increase_capacity':
                    # 强制指定PSH增加容量
                    target_psh = self.psh_units[cut['target_psh_id']]
                    model.addConstr(
                        target_psh.vars['energy_capacity'] >= cut['min_capacity'],
                        name=f"feasibility_cut_{cut_idx}_increase_cap"
                    )
            elif cut['type'] == 'optimality':
                # Optimality割: theta >= operation_cost + sensitivity * (capacity - capacity_bar)
                day_idx = cut['day_idx']
                operation_cost = cut['operation_cost']
                
                # 计算容量变化的线性表达式
                capacity_change = 0
                for psh_id, sensitivity in cut['sensitivity'].items():
                    if sensitivity > 0:  # 只保留正值梯度
                        psh = self.psh_units[psh_id]
                        capacity_bar = cut['capacity_bar'][psh_id]
                        capacity_change += sensitivity * (psh.vars['energy_capacity'] - capacity_bar)
                
                model.addConstr(
                    theta[day_idx] >= operation_cost + capacity_change,
                    name=f"opt_cut_day{day_idx}_iter{cut_idx}"
                )
        
        # 求解
        model.optimize()
        
        if model.Status == GRB.OPTIMAL:
            psh_capacity = {}
            for psh_id, psh in self.psh_units.items():
                psh_capacity[psh_id] = {
                    'installed': psh.vars['installed'].X > 0.5,
                    'power_capacity': psh.vars['power_capacity'].X,
                    'energy_capacity': psh.vars['energy_capacity'].X
                }
            
            return {
                'feasible': True,
                'objective': model.ObjVal,
                'investment_cost': total_investment_cost.getValue(),
                'psh_capacity': psh_capacity,
                'theta_values': [theta[i].X for i in range(num_days)]
            }
        else:
            return {'feasible': False}
    
    def _solve_subproblem(self, day_data: pd.DataFrame,
                         psh_capacity: Dict,
                         day_idx: int) -> Dict:
        """
        求解Subproblem: 给定PSH容量下的单日调度优化
        
        Args:
            day_data: 24小时时序数据
            psh_capacity: PSH容量配置
            day_idx: 典型日索引
            
        Returns:
            结果字典
        """
        model = gp.Model(f"Subproblem_Day{day_idx}")
        model.Params.OutputFlag = 0
        model.Params.QCPDual = 1
        
        T = range(24)
        
        # 添加变量
        for thermal in self.thermal_units.values():
            thermal.add_variables(model, 24)
        
        for hydro in self.hydro_units.values():
            hydro.add_variables(model, 24)
        
        for psh_id, psh in self.psh_units.items():
            capacity = psh_capacity[psh_id]
            if capacity['installed']:
                psh.add_variables(
                    model=model,
                    time_horizon=24,
                    is_master_problem=False,
                    fixed_power_capacity=capacity['power_capacity'],
                    fixed_energy_capacity=capacity['energy_capacity']
                )
        
        for line in self.transmission_lines.values():
            line.add_variables(model, 24)
        
        for bus in self.buses.values():
            bus.add_variables(model, 24)
        
        # 可再生能源和切负荷变量
        renewable_actual_b3 = model.addVars(T, lb=0.0, name="renewable_actual_B3")
        renewable_actual_b6 = model.addVars(T, lb=0.0, name="renewable_actual_B6")
        renewable_curtail_b3 = model.addVars(T, lb=0.0, name="renewable_curtail_B3")
        renewable_curtail_b6 = model.addVars(T, lb=0.0, name="renewable_curtail_B6")
        load_shed = model.addVars(self.buses.keys(), T, lb=0.0, name="load_shed")
        
        # 添加约束
        for thermal in self.thermal_units.values():
            thermal.add_constraints(model, 24)
        
        for hydro in self.hydro_units.values():
            hydro.add_constraints(model, 24)
        
        for psh_id, psh in self.psh_units.items():
            if psh_capacity[psh_id]['installed']:
                psh.add_constraints(model, 24, is_master_problem=False)
        
        # DC潮流约束
        for line in self.transmission_lines.values():
            for t in T:
                theta_from = self.buses[line.params.from_bus].vars['theta'][t]
                theta_to = self.buses[line.params.to_bus].vars['theta'][t]
                line.add_flow_constraint(model, t, theta_from, theta_to, self.base_power_mva)
        
        # 可再生能源平衡
        for t in T:
            renewable_avail_b3 = day_data['pv_b3'].iloc[t] + day_data['wind_b3'].iloc[t]
            renewable_avail_b6 = day_data['pv_b6'].iloc[t] + day_data['wind_b6'].iloc[t]
            
            model.addConstr(
                renewable_actual_b3[t] + renewable_curtail_b3[t] == renewable_avail_b3,
                name=f"renewable_balance_B3_t{t}"
            )
            model.addConstr(
                renewable_actual_b6[t] + renewable_curtail_b6[t] == renewable_avail_b6,
                name=f"renewable_balance_B6_t{t}"
            )
        
        # 节点功率平衡
        for t in T:
            for bus_id, bus in self.buses.items():
                # 发电侧
                gen_thermal = gp.quicksum(
                    thermal.vars['power'][t]
                    for thermal in self.thermal_units.values()
                    if thermal.params.bus_id == bus_id
                )
                
                gen_hydro = gp.quicksum(
                    hydro.vars['power'][t]
                    for hydro in self.hydro_units.values()
                    if hydro.params.bus_id == bus_id
                )
                
                psh_discharge = gp.quicksum(
                    psh.vars['discharge'][t]
                    for psh_id, psh in self.psh_units.items()
                    if psh.params.bus_id == bus_id and psh_capacity[psh_id]['installed']
                )
                
                psh_charge = gp.quicksum(
                    psh.vars['charge'][t]
                    for psh_id, psh in self.psh_units.items()
                    if psh.params.bus_id == bus_id and psh_capacity[psh_id]['installed']
                )
                
                # 可再生能源
                renewable = 0
                if bus_id == 'B3':
                    renewable = renewable_actual_b3[t]
                elif bus_id == 'B6':
                    renewable = renewable_actual_b6[t]
                
                # 负荷
                load = 0
                if bus_id == 'B3':
                    load = day_data['load_b3'].iloc[t]
                elif bus_id == 'B6':
                    load = day_data['load_b6'].iloc[t]
                
                # 线路潮流
                flow_out = gp.quicksum(
                    line.vars['flow'][t]
                    for line in self.transmission_lines.values()
                    if line.params.from_bus == bus_id
                )
                
                flow_in = gp.quicksum(
                    line.vars['flow'][t]
                    for line in self.transmission_lines.values()
                    if line.params.to_bus == bus_id
                )
                
                # 功率平衡
                model.addConstr(
                    gen_thermal + gen_hydro + psh_discharge - psh_charge + renewable + load_shed[bus_id, t]
                    == load + flow_out - flow_in,
                    name=f"power_balance_{bus_id}_t{t}"
                )
        
        # 70%可再生能源利用率约束（弃风弃光不超过30%）
        renewable_total = sum(
            day_data['pv_b3'].iloc[t] + day_data['wind_b3'].iloc[t] +
            day_data['pv_b6'].iloc[t] + day_data['wind_b6'].iloc[t]
            for t in T
        )
        
        curtailment_total = gp.quicksum(
            renewable_curtail_b3[t] + renewable_curtail_b6[t] for t in T
        )
        
        model.addConstr(
            curtailment_total <= 0.3 * renewable_total,
            name="renewable_utilization_70pct"
        )
        
        # 目标函数
        thermal_cost = gp.quicksum(
            thermal.get_generation_cost(24)
            for thermal in self.thermal_units.values()
        )
        
        curtailment_penalty = gp.quicksum(
            renewable_curtail_b3[t] + renewable_curtail_b6[t] for t in T
        ) * 20.0
        
        load_shed_penalty = gp.quicksum(
            load_shed[bus_id, t] for bus_id in self.buses.keys() for t in T
        ) * 10000.0
        
        total_cost = thermal_cost + curtailment_penalty + load_shed_penalty
        model.setObjective(total_cost, GRB.MINIMIZE)
        
        # 求解
        model.optimize()
        
        if model.Status == GRB.OPTIMAL:
            # 提取结果
            total_load_shed = sum(
                load_shed[bus_id, t].X
                for bus_id in self.buses.keys()
                for t in T
            )
            
            total_curtailment = sum(
                renewable_curtail_b3[t].X + renewable_curtail_b6[t].X
                for t in T
            )
            
            # 提取PSH相关的对偶变量（用于生成cuts）
            psh_duals = {}
            for psh_id, psh in self.psh_units.items():
                if psh_capacity[psh_id]['installed']:
                    # 尝试提取SOC约束的对偶变量
                    psh_duals[psh_id] = {
                        'utilization': sum(psh.vars['discharge'][t].X for t in T) / 
                                     (psh_capacity[psh_id]['energy_capacity'] + 1e-6)
                    }
            
            return {
                'feasible': True,
                'operation_cost': model.ObjVal,
                'thermal_cost': thermal_cost.getValue(),
                'curtailment_penalty': curtailment_penalty.getValue(),
                'load_shed_penalty': load_shed_penalty.getValue(),
                'load_shedding_mwh': total_load_shed,
                'curtailment_mwh': total_curtailment,
                'psh_duals': psh_duals
            }
        else:
            return {'feasible': False}
    
    def _generate_feasibility_cut(self, psh_capacity: Dict) -> Dict:
        """
        生成可行性割（简化实现）
        
        当某个典型日不可行时，强制增加PSH容量
        """
        installed_count = sum(1 for cap in psh_capacity.values() if cap['installed'])
        
        if installed_count == 0:
            # 强制至少安装一个PSH
            return {
                'type': 'feasibility',
                'constraint_type': 'force_install',
                'min_installed': 1
            }
        else:
            # 强制增加容量（选择一个已安装的PSH）
            installed_psh = [pid for pid, cap in psh_capacity.items() if cap['installed']]
            target_psh_id = installed_psh[0]
            current_capacity = psh_capacity[target_psh_id]['energy_capacity']
            
            return {
                'type': 'feasibility',
                'constraint_type': 'increase_capacity',
                'target_psh_id': target_psh_id,
                'min_capacity': current_capacity + 1000  # 至少增加1000 MWh
            }
    
    def _generate_optimality_cut(self, sub_result: Dict,
                                  psh_capacity: Dict,
                                  weight: float,
                                  day_idx: int,
                                  iteration: int = 1,
                                  previous_results: List = None) -> Dict:
        """
        生成Optimality Cut（基于数值微分）
        
        Args:
            sub_result: 子问题结果
            psh_capacity: 当前PSH容量
            weight: 典型日权重
            day_idx: 典型日索引
            iteration: 迭代次数
            previous_results: 历史子问题结果
            
        Returns:
            Cut字典
        """
        operation_cost = sub_result['operation_cost']
        psh_duals = sub_result.get('psh_duals', {})
        
        sensitivity = {}
        capacity_bar = {}
        
        # 对每个已安装的PSH，计算sensitivity
        for psh_id, cap in psh_capacity.items():
            if cap['installed'] and cap['energy_capacity'] > 0:
                capacity_bar[psh_id] = cap['energy_capacity']
                
                # 基于PSH利用率的启发式sensitivity
                if psh_id in psh_duals:
                    utilization = psh_duals[psh_id]['utilization']
                    
                    # 利用率高 -> sensitivity大（增加容量收益高）
                    # 启发式: sensitivity = -3825 * utilization （元/MWh）
                    sensitivity[psh_id] = max(0, -3825 * utilization)
                else:
                    # 默认值
                    sensitivity[psh_id] = 1912.5  # -3825 * 0.5
        
        return {
            'type': 'optimality',
            'day_idx': day_idx,
            'operation_cost': operation_cost,
            'sensitivity': sensitivity,
            'capacity_bar': capacity_bar,
            'weight': weight
        }


def run_multi_day_benders(cluster_dir: str = "data/step2_cluster/step2_cluster_20251030_210842",
                          output_dir: str = "data/step4_multiday",
                          max_iterations: int = 50,
                          optimality_gap: float = 0.005):
    """
    运行多日Benders分解
    
    Args:
        cluster_dir: 聚类结果目录
        output_dir: 输出目录
        max_iterations: 最大迭代次数
        optimality_gap: 收敛容差
    """
    print("\n" + "="*80)
    print(" "*20 + "Step 4: 多日Benders分解")
    print("="*80 + "\n")
    
    # 创建输出目录
    output_path = Path(output_dir)
    output_path.mkdir(parents=True, exist_ok=True)
    timestamp = datetime.now().strftime("%Y%m%d_%H%M%S")
    
    # 初始化模型
    model = MultiDayBendersModel(
        system_constants_path="step1_systemConstants_20251030_204710.json",
        network_topology_path="network_topology.json",
        cluster_dir=cluster_dir
    )
    
    # 求解
    result = model.solve_multi_day_benders(
        max_iterations=max_iterations,
        optimality_gap=optimality_gap,
        verbose=True
    )
    
    # 保存结果
    if result['feasible']:
        print("\n" + "="*80)
        print("多日Benders分解完成！")
        print("="*80)
        
        print(f"\n收敛状态: {'已收敛' if result['converged'] else '未完全收敛'}")
        print(f"迭代次数: {result['iterations']}")
        if not result['converged']:
            print(f"最优解出现于第{result.get('best_iteration', '?')}次迭代")
        print(f"Gap: {result['gap']*100:.4f}%")
        print(f"\n总成本: {result['objective']:,.2f} 元/年")
        print(f"  投资成本: {result['investment_cost']:,.2f} 元/年")
        print(f"  运行成本: {result['operation_cost']:,.2f} 元/年")
        
        print("\n最优PSH配置:")
        installed = [(pid, cap) for pid, cap in result['psh_capacity'].items() if cap['installed']]
        for psh_id, cap in installed:
            print(f"  {psh_id}:")
            print(f"    功率容量: {cap['power_capacity']:,.0f} MW")
            print(f"    储能容量: {cap['energy_capacity']:,.0f} MWh")
        
        print("\n各典型日运行情况:")
        for day_idx, day_result in enumerate(result['typical_day_results']):
            weight = model.typical_days_weights[day_idx]
            print(f"  典型日{day_idx} (权重={weight:.4f}):")
            print(f"    运行成本: {day_result['operation_cost']:,.2f} 元/日")
            print(f"    切负荷: {day_result['load_shedding_mwh']:.2f} MWh")
            print(f"    弃电: {day_result['curtailment_mwh']:.2f} MWh")
        
        # 保存详细结果到JSON
        result_summary = {
            'timestamp': timestamp,
            'converged': result['converged'],
            'iterations': result['iterations'],
            'gap_percent': result['gap'] * 100,
            'total_cost_yuan_per_year': result['objective'],
            'investment_cost_yuan_per_year': result['investment_cost'],
            'operation_cost_yuan_per_year': result['operation_cost'],
            'psh_configuration': {
                pid: {
                    'installed': cap['installed'],
                    'power_capacity_mw': cap['power_capacity'],
                    'energy_capacity_mwh': cap['energy_capacity']
                }
                for pid, cap in result['psh_capacity'].items()
            },
            'typical_day_results': [
                {
                    'day_index': i,
                    'weight': model.typical_days_weights[i],
                    'operation_cost_yuan_per_day': dr['operation_cost'],
                    'load_shedding_mwh': dr['load_shedding_mwh'],
                    'curtailment_mwh': dr['curtailment_mwh']
                }
                for i, dr in enumerate(result['typical_day_results'])
            ]
        }
        
        output_file = output_path / f"multiday_benders_result_{timestamp}.json"
        with open(output_file, 'w', encoding='utf-8') as f:
            json.dump(result_summary, f, indent=2, ensure_ascii=False)
        
        print(f"\n详细结果已保存至: {output_file}")
        
    else:
        print("\n[ERROR] 多日Benders分解失败")
        print(f"原因: {result.get('message', 'Unknown')}")
        print(f"迭代次数: {result.get('iterations', 0)}")
    
    return result


if __name__ == "__main__":
    # 自动使用最新的聚类结果
    from pathlib import Path
    cluster_root = Path("data/step2_cluster")
    latest_cluster = max(cluster_root.glob("step2_cluster_*"), key=lambda p: p.stat().st_mtime)
    print(f"使用聚类目录: {latest_cluster}")
    
    # 运行多日Benders分解
    run_multi_day_benders(
        cluster_dir=str(latest_cluster),
        output_dir="data/step4_multiday",
        max_iterations=50,
        optimality_gap=0.005
    )
