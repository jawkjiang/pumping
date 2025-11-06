"""
Step 3: 基础模型可解性验证
Base Model Feasibility Verification

功能:
1. 遍历365天,对每天运行Benders分解
2. Master问题: 抽蓄选址定容
3. Subproblem: 给定容量下的调度优化
4. 记录每天的可解性结果

设计思想:
- 使用面向对象架构,便于后续修改约束/目标函数
- Benders分解: 主问题决策投资,子问题验证可行性
- 输出详细日志,方便分析无解原因
"""

import json
import pandas as pd
import numpy as np
from pathlib import Path
from datetime import datetime
from typing import Dict, List, Tuple, Optional
import gurobipy as gp
from gurobipy import GRB

# 导入自定义类
from psh_unit import PSHUnit, PSHUnitParameters
from power_components import (
    ThermalUnit, ThermalUnitParameters,
    HydroUnit, HydroUnitParameters,
    TransmissionLine, TransmissionLineParameters,
    PowerBus, PowerBusParameters
)


class PowerSystemModel:
    """
    电力系统模型基类
    
    职责:
    - 加载系统配置(发电机组、线路、拓扑)
    - 构建优化模型(Master/Subproblem)
    - 执行Benders分解
    """
    
    def __init__(self, 
                 system_constants_path: str,
                 network_topology_path: str,
                 timeseries_data_path: str):
        """
        初始化电力系统模型
        
        Args:
            system_constants_path: 系统常量JSON路径
            network_topology_path: 网络拓扑JSON路径
            timeseries_data_path: 时序数据CSV路径
        """
        print("=" * 60)
        print("初始化电力系统模型...")
        print("=" * 60)
        
        # 加载配置文件
        self.system_constants = self._load_json(system_constants_path)
        self.network_topology = self._load_json(network_topology_path)
        self.timeseries_data = pd.read_csv(timeseries_data_path)
        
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
        
        print(f"[OK] 加载完成: {len(self.thermal_units)}台火电, "
              f"{len(self.hydro_units)}台水电, "
              f"{len(self.psh_units)}个候选PSH站点, "
              f"{len(self.transmission_lines)}条线路\n")
        
    def _load_json(self, path: str) -> dict:
        """加载JSON配置文件"""
        with open(path, 'r', encoding='utf-8') as f:
            return json.load(f)
    
    def _build_thermal_units(self):
        """构建火电机组"""
        thermal_data = self.system_constants['thermal_units']
        
        # 从拓扑中获取机组所在节点
        node_mapping = {
            'G1': 'B1', 'G2': 'B4', 
            'G3': 'B5', 'G4': 'B5'
        }
        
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
            psh_params = PSHUnitParameters(
                unit_id=f"PSH_{bus_id}",
                bus_id=bus_id,
                max_power_capacity=site_config['max_power_capacity_mw'],
                max_energy_capacity=site_config['max_energy_capacity_mwh'],
                charge_efficiency=site_config['charge_efficiency'],
                discharge_efficiency=site_config['discharge_efficiency'],
                power_investment_cost=site_config['power_investment_cost_yuan_per_kw'],
                energy_investment_cost=site_config['energy_investment_cost_yuan_per_kwh']
            )
            self.psh_units[f"PSH_{bus_id}"] = PSHUnit(psh_params)
            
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
                bus_type=node_config['node_type'],
                base_voltage_kv=node_config['base_voltage_kv'],
                is_reference=(node_id == ref_node)
            )
            self.buses[node_id] = PowerBus(bus_params)
            
    def get_day_data(self, day_index: int) -> pd.DataFrame:
        """
        获取指定天的24小时数据
        
        Args:
            day_index: 天索引(0-364)
            
        Returns:
            包含load_b3, load_b6, pv_b3, pv_b6, wind_b3, wind_b6的DataFrame
        """
        day_data = self.timeseries_data[
            self.timeseries_data['day_index'] == day_index
        ].copy()
        
        if len(day_data) != 24:
            raise ValueError(f"Day {day_index} 数据不完整: {len(day_data)} 小时")
        
        return day_data.sort_values('hour').reset_index(drop=True)
    
    def solve_single_day_simple(self, day_index: int, verbose: bool = False) -> Dict:
        """
        单日单层优化(暂不使用Benders,测试DC潮流)
        
        Args:
            day_index: 天索引
            verbose: 是否打印详细信息
            
        Returns:
            结果字典
        """
        if verbose:
            print(f"\n{'='*60}")
            print(f"Day {day_index} 单层优化求解")
            print(f"{'='*60}")
        
        # 加载当天数据
        day_data = self.get_day_data(day_index)
        
        # 构建单层模型
        model = gp.Model(f"SingleDay_{day_index}")
        model.Params.OutputFlag = 0
        
        T = range(24)
        
        # 1. 添加所有变量
        # 火电
        for thermal in self.thermal_units.values():
            thermal.add_variables(model, 24)
            
        # 水电
        for hydro in self.hydro_units.values():
            hydro.add_variables(model, 24)
            
        # PSH (无投资决策,假设不安装)
        # 可以后续改为包含投资决策
            
        # 输电线路
        for line in self.transmission_lines.values():
            line.add_variables(model, 24)
            
        # 母线相角
        for bus in self.buses.values():
            bus.add_variables(model, 24)
            
        # 可再生能源变量(完全按照源代码定义)
        # 实际出力和弃电
        renewable_actual_b3 = model.addVars(T, lb=0.0, name="renewable_actual_B3")
        renewable_actual_b6 = model.addVars(T, lb=0.0, name="renewable_actual_B6")
        renewable_curtail_b3 = model.addVars(T, lb=0.0, name="renewable_curtail_B3")
        renewable_curtail_b6 = model.addVars(T, lb=0.0, name="renewable_curtail_B6")
        
        # 切负荷变量(每个节点每个时段)
        load_shed = model.addVars(self.buses.keys(), T, lb=0.0, name="load_shed")
        
        # 2. 添加约束
        # 机组约束
        for thermal in self.thermal_units.values():
            thermal.add_constraints(model, 24)
        for hydro in self.hydro_units.values():
            hydro.add_constraints(model, 24)
        
        # 3. DC潮流约束
        for line in self.transmission_lines.values():
            for t in T:
                theta_from = self.buses[line.params.from_bus].get_theta(t)
                theta_to = self.buses[line.params.to_bus].get_theta(t)
                line.add_flow_constraint(model, t, theta_from, theta_to, self.base_power_mva)
        
        # 4. 可再生能源平衡约束(按源代码: actual + curtail = available)
        for t in T:
            row = day_data.iloc[t]
            pv_total = row['pv_mw']
            wind_total = row['wind_mw']
            renewable_available_b3 = (pv_total + wind_total) * 0.5
            renewable_available_b6 = (pv_total + wind_total) * 0.5
            
            model.addConstr(
                renewable_actual_b3[t] + renewable_curtail_b3[t] == renewable_available_b3,
                name=f"renewable_balance_B3_t{t}"
            )
            model.addConstr(
                renewable_actual_b6[t] + renewable_curtail_b6[t] == renewable_available_b6,
                name=f"renewable_balance_B6_t{t}"
            )
        
        # 5. 节点功率平衡约束
        for t in T:
            row = day_data.iloc[t]
            
            load_total = row['load_mw']
            pv_total = row['pv_mw']
            wind_total = row['wind_mw']
            
            load_by_bus = {
                'B1': 0.0,
                'B2': 0.0,
                'B3': load_total * 0.5,
                'B4': 0.0,
                'B5': 0.0,
                'B6': load_total * 0.5
            }
            
            renewable_by_bus = {
                'B1': 0.0,
                'B2': 0.0,
                'B3': (pv_total + wind_total) * 0.5,
                'B4': 0.0,
                'B5': 0.0,
                'B6': (pv_total + wind_total) * 0.5
            }
            
            for bus_id, bus in self.buses.items():
                # [修正] 不跳过参考节点! 所有节点都必须满足功率平衡
                # 虽然DC潮流中参考节点θ=0, 但它仍然必须满足功率守恒
                # (由于Kirchhoff定律，6个方程中有1个自动满足，但我们需要全部添加)
                    
                generation = 0.0
                
                for thermal_id, thermal in self.thermal_units.items():
                    if thermal.params.bus_id == bus_id:
                        generation += thermal.get_power(t)
                
                for hydro_id, hydro in self.hydro_units.items():
                    if hydro.params.bus_id == bus_id:
                        generation += hydro.get_power(t)
                
                net_flow = 0.0
                for line_id, line in self.transmission_lines.items():
                    if line.params.from_bus == bus_id:
                        net_flow += line.get_flow(t)
                    elif line.params.to_bus == bus_id:
                        net_flow -= line.get_flow(t)
                
                renewable = renewable_by_bus[bus_id]
                if bus_id == 'B3':
                    renewable_actual = renewable_actual_b3[t]
                elif bus_id == 'B6':
                    renewable_actual = renewable_actual_b6[t]
                else:
                    renewable_actual = 0.0
                
                load = load_by_bus[bus_id]
                
                # 功率平衡: 发电 + 可再生实际出力 = 负荷 - 切负荷 + 净流出
                model.addConstr(
                    generation + renewable_actual == load - load_shed[bus_id, t] + net_flow,
                    name=f"power_balance_{bus_id}_t{t}"
                )
        
        # 5. 90%可再生利用率约束 (已注释 - 需要修改为时序约束)
        # renewable_total = sum(
        #     day_data['pv_mw'].iloc[t] + day_data['wind_mw'].iloc[t] 
        #     for t in T
        # )
        # 
        # curtailment_total = gp.quicksum(
        #     curtailment_b3[t] + curtailment_b6[t] for t in T
        # )
        # 
        # model.addConstr(
        #     curtailment_total <= 0.1 * renewable_total,
        #     name="renewable_utilization_90pct"
        # )
        
        # 6. 目标函数: 运行成本 + 惩罚成本(对齐原始模型)
        # 火电运行成本
        thermal_cost = gp.quicksum(
            thermal.get_generation_cost(24) 
            for thermal in self.thermal_units.values()
        )
        
        # 弃电惩罚成本(简化: 统一使用20元/MWh)
        curtailment_penalty = gp.quicksum(
            renewable_curtail_b3[t] + renewable_curtail_b6[t] for t in T
        ) * 20.0
        
        # 切负荷惩罚成本(10,000元/MWh)
        load_shed_penalty = gp.quicksum(
            load_shed[bus_id, t] for bus_id in self.buses.keys() for t in T
        ) * 10000.0
        
        total_cost = thermal_cost + curtailment_penalty + load_shed_penalty
        model.setObjective(total_cost, GRB.MINIMIZE)
        
        # 7. 求解
        model.optimize()
        
        if model.Status == GRB.OPTIMAL:
            result_dict = {
                'day_index': day_index,
                'feasible': True,
                'objective': model.ObjVal,
                'operation_cost': model.ObjVal,
                'method': 'single_layer'
            }
            
            # 如果verbose模式，提取详细变量值
            if verbose or day_index == 188:
                # 计算各时段的变量值
                details = []
                for t in T:
                    row_data = {
                        'timestep': t,
                        'load': day_data['load_mw'].iloc[t],
                        'renewable_available_b3': day_data['pv_mw'].iloc[t],
                        'renewable_available_b6': day_data['wind_mw'].iloc[t],
                        'renewable_actual_b3': renewable_actual_b3[t].X,
                        'renewable_actual_b6': renewable_actual_b6[t].X,
                        'renewable_curtail_b3': renewable_curtail_b3[t].X,
                        'renewable_curtail_b6': renewable_curtail_b6[t].X,
                        'hydro_h1': self.hydro_units['H1'].get_power(t).X,
                        'hydro_h2': self.hydro_units['H2'].get_power(t).X,
                        'thermal': sum(unit.get_power(t).X for unit in self.thermal_units.values()),
                        'load_shed': sum(load_shed[bus_id, t].X for bus_id in self.buses.keys())
                    }
                    details.append(row_data)
                
                result_dict['details'] = pd.DataFrame(details)
                
                # 输出详细统计
                df = result_dict['details']
                print(f"\n{'='*70}")
                print(f"Day {day_index} 详细求解结果")
                print(f"{'='*70}")
                print(f"总负荷: {df['load'].sum():.2f} MWh")
                print(f"总火电: {df['thermal'].sum():.2f} MWh")
                print(f"总水电: {(df['hydro_h1'] + df['hydro_h2']).sum():.2f} MWh")
                print(f"总可再生可用: {(df['renewable_available_b3'] + df['renewable_available_b6']).sum():.2f} MWh")
                print(f"总可再生实际: {(df['renewable_actual_b3'] + df['renewable_actual_b6']).sum():.2f} MWh")
                print(f"总弃电: {(df['renewable_curtail_b3'] + df['renewable_curtail_b6']).sum():.2f} MWh")
                print(f"总切负荷: {df['load_shed'].sum():.2f} MWh")
                
                thermal_cost = df['thermal'].sum() * 40.0
                curtail_cost = (df['renewable_curtail_b3'] + df['renewable_curtail_b6']).sum() * 20.0
                shed_cost = df['load_shed'].sum() * 10000.0
                print(f"\n成本分解:")
                print(f"  火电成本: {thermal_cost:.2f} 元")
                print(f"  弃电成本: {curtail_cost:.2f} 元")
                print(f"  切负荷成本: {shed_cost:.2f} 元")
                print(f"  总成本: {thermal_cost + curtail_cost + shed_cost:.2f} 元")
            
            return result_dict
        elif model.Status == GRB.INFEASIBLE:
            model.computeIIS()
            iis_constrs = [c.ConstrName for c in model.getConstrs() if c.IISConstr]
            return {
                'day_index': day_index,
                'feasible': False,
                'reason': 'infeasible',
                'iis_constrs': iis_constrs[:10]  # 只保留前10个
            }
        else:
            return {
                'day_index': day_index,
                'feasible': False,
                'reason': f'status_{model.Status}'
            }
    
    def solve_single_day_benders(self, day_index: int, 
                                 max_iterations: int = 20,
                                 optimality_gap: float = 1e-4,
                                 verbose: bool = True) -> Dict:
        """
        单日Benders分解求解
        
        Args:
            day_index: 天索引
            max_iterations: 最大迭代次数
            optimality_gap: 最优性间隙
            verbose: 是否打印详细信息
            
        Returns:
            结果字典,包含可行性、成本、PSH配置等
        """
        if verbose:
            print(f"\n{'='*60}")
            print(f"Day {day_index} Benders分解求解 (day_index={day_index})")
            print(f"{'='*60}")
        
        # 加载当天数据
        day_data = self.get_day_data(day_index)
        
        # Benders迭代
        iteration = 0
        lower_bound = -np.inf
        upper_bound = np.inf
        master_solution = None
        
        # 存储Benders割
        benders_cuts = []
        
        # 存储历史子问题结果（用于改进割生成）
        subproblem_history = []
        
        # 记录最优解
        best_solution = None
        best_upper_bound = float('inf')
        
        while iteration < max_iterations:
            iteration += 1
            if verbose:
                print(f"\n--- 迭代 {iteration} ---")
            
            # 1. 求解Master问题
            master_result = self._solve_master_problem(benders_cuts)
            
            if master_result['status'] != 'optimal':
                if verbose:
                    print(f"[X] Master问题无解: {master_result['status']}")
                return {
                    'day_index': day_index,
                    'feasible': False,
                    'reason': f"Master问题无解: {master_result['status']}",
                    'iterations': iteration
                }
            
            lower_bound = master_result['objective']
            master_solution = master_result['psh_capacity']
            if verbose:
                print(f"  Master下界: {lower_bound:,.0f} 元")
                # 打印PSH配置
                installed_pshs = [psh_id for psh_id, cap in master_solution.items() if cap['installed']]
                if installed_pshs:
                    for psh_id in installed_pshs:
                        cap = master_solution[psh_id]
                        print(f"    {psh_id}: {cap['energy_capacity']:.0f} MWh")
                else:
                    print(f"    无PSH安装")
            
            # 2. 求解Subproblem
            sub_result = self._solve_subproblem(day_data, master_solution)
            
            if sub_result['status'] == 'optimal':
                # 子问题可行
                # 上界 = 日均投资成本 + 运行成本
                upper_bound = (master_result['daily_investment_cost'] + 
                              sub_result['operation_cost'])
                if verbose:
                    print(f"  Subproblem上界: {upper_bound:,.0f} 元/天")
                    print(f"    (其中日均投资: {master_result['daily_investment_cost']:,.0f} 元, "
                          f"运行: {sub_result['operation_cost']:,.0f} 元)")
                
                # [新增] 记录最优上界解
                if upper_bound < best_upper_bound:
                    best_upper_bound = upper_bound
                    best_solution = {
                        'psh_capacity': master_solution,
                        'upper_bound': upper_bound,
                        'master_result': master_result,
                        'sub_result': sub_result
                    }
                
                # 检查收敛
                gap = (upper_bound - lower_bound) / (abs(upper_bound) + 1e-6)
                if verbose:
                    print(f"  间隙: {gap:.6f}")
                
                if gap < optimality_gap:
                    if verbose:
                        print(f"\n[OK] 收敛! 最优解: {upper_bound:,.0f} 元/天")
                    return {
                        'day_index': day_index,
                        'feasible': True,
                        'objective': upper_bound,  # 日均总成本(包含摊销投资)
                        'investment_cost': master_result['investment_cost'],  # 总投资成本(未摊销)
                        'daily_investment_cost': master_result['daily_investment_cost'],  # 日均投资成本
                        'operation_cost': sub_result['operation_cost'],
                        'psh_capacity': master_solution,
                        'iterations': iteration,
                        'lower_bound': lower_bound,
                        'upper_bound': upper_bound,
                        # 详细统计（从子问题）
                        'load_total_mwh': sub_result.get('load_total_mwh', 0),
                        'thermal_total_mwh': sub_result.get('thermal_total_mwh', 0),
                        'hydro_total_mwh': sub_result.get('hydro_total_mwh', 0),
                        'renewable_available_mwh': sub_result.get('renewable_available_mwh', 0),
                        'renewable_actual_mwh': sub_result.get('renewable_actual_mwh', 0),
                        'renewable_curtail_mwh': sub_result.get('renewable_curtail_mwh', 0),
                        'load_shed_mwh': sub_result.get('load_shed_mwh', 0),
                        'psh_charge_mwh': sub_result.get('psh_charge_mwh', 0),
                        'psh_discharge_mwh': sub_result.get('psh_discharge_mwh', 0),
                        'psh_power_capacity_mw': sub_result.get('psh_power_capacity_mw', 0),
                        'psh_energy_capacity_mwh': sub_result.get('psh_energy_capacity_mwh', 0),
                        'thermal_cost': sub_result.get('thermal_cost', 0),
                        'curtail_cost': sub_result.get('curtail_cost', 0),
                        'shed_cost': sub_result.get('shed_cost', 0),
                        'renewable_utilization': sub_result.get('renewable_utilization', 0)
                    }
                else:
                    # 添加最优性割（传递历史信息）
                    cut = self._generate_optimality_cut(
                        sub_result, master_solution, 
                        iteration=iteration,
                        previous_results=subproblem_history
                    )
                    benders_cuts.append(cut)
                    
                    # 保存子问题结果到历史
                    subproblem_history.append(sub_result)
                    
                    if verbose:
                        print(f"  添加最优性割 (sensitivity={cut.get('sensitivity', 0):.0f}元/MWh, "
                              f"method={cut.get('method', 'unknown')})")
                    
            elif sub_result['status'] == 'infeasible':
                # 子问题不可行 - 添加可行性割
                if verbose:
                    print(f"  [X] Subproblem不可行")
                
                cut = self._generate_feasibility_cut(sub_result, master_solution)
                benders_cuts.append(cut)
                if verbose:
                    print(f"  添加可行性割")
                
            else:
                if verbose:
                    print(f"[X] Subproblem求解失败: {sub_result['status']}")
                return {
                    'day_index': day_index,
                    'feasible': False,
                    'reason': f"Subproblem失败: {sub_result['status']}",
                    'iterations': iteration
                }
        
        # 达到最大迭代次数
        if verbose:
            print(f"\n[!] 达到最大迭代次数 {max_iterations}")
            print(f"    gap={((upper_bound - lower_bound) / (abs(upper_bound) + 1e-6)):.4f}")
            print(f"    返回历史最优解: {best_upper_bound:,.0f} 元/天")
        
        # 返回历史最优上界作为近似解（更可靠）
        if best_solution:
            master_result = best_solution['master_result']
            sub_result = best_solution['sub_result']
            return {
                'day_index': day_index,
                'feasible': True,
                'objective': best_upper_bound,
                'investment_cost': master_result.get('investment_cost', 0),
                'daily_investment_cost': master_result.get('daily_investment_cost', 0),
                'operation_cost': sub_result.get('operation_cost', 0),
                'psh_capacity': best_solution['psh_capacity'],
                'iterations': max_iterations,
                'lower_bound': lower_bound,
                'upper_bound': best_upper_bound,
                'converged': False,  # 标记未收敛
                # 详细统计
                'load_total_mwh': sub_result.get('load_total_mwh', 0),
                'thermal_total_mwh': sub_result.get('thermal_total_mwh', 0),
                'hydro_total_mwh': sub_result.get('hydro_total_mwh', 0),
                'renewable_available_mwh': sub_result.get('renewable_available_mwh', 0),
                'renewable_actual_mwh': sub_result.get('renewable_actual_mwh', 0),
                'renewable_curtail_mwh': sub_result.get('renewable_curtail_mwh', 0),
                'load_shed_mwh': sub_result.get('load_shed_mwh', 0),
                'psh_charge_mwh': sub_result.get('psh_charge_mwh', 0),
                'psh_discharge_mwh': sub_result.get('psh_discharge_mwh', 0),
                'psh_power_capacity_mw': sub_result.get('psh_power_capacity_mw', 0),
                'psh_energy_capacity_mwh': sub_result.get('psh_energy_capacity_mwh', 0),
                'thermal_cost': sub_result.get('thermal_cost', 0),
                'curtail_cost': sub_result.get('curtail_cost', 0),
                'shed_cost': sub_result.get('shed_cost', 0),
                'renewable_utilization': sub_result.get('renewable_utilization', 0)
            }
        else:
            # 无有效解
            return {
                'day_index': day_index,
                'feasible': False,
                'reason': '达到最大迭代次数但无有效解',
                'iterations': max_iterations
            }
    
    def _solve_master_problem(self, benders_cuts: List) -> Dict:
        """
        求解Master问题: PSH选址定容
        
        决策变量:
        - PSH功率容量、储能容量
        - 辅助变量theta (运行成本上界)
        
        目标函数:
        - 投资成本 + theta
        """
        model = gp.Model("Master_PSH_Sizing")
        model.Params.OutputFlag = 0
        
        # 添加PSH变量
        for psh in self.psh_units.values():
            psh.add_variables(model, time_horizon=24, is_master_problem=True)
        
        # 添加PSH约束（包含installed与capacity的关联）
        for psh in self.psh_units.values():
            psh.add_constraints(model, time_horizon=24, is_master_problem=True)
        
        # 辅助变量: 运行成本上界
        theta = model.addVar(lb=0.0, name="theta_operation_cost")
        
        # 目标函数: 投资成本 + 运行成本上界
        # [修正] 按源代码参数: 12000元/MWh * 1/366 = 32.79元/MWh/日
        # 不使用psh.get_investment_cost()，直接用源代码的单位成本
        annual_to_daily_factor = 1.0 / 366.0  # 年化到日
        psh_invest_cost_per_mwh_daily = 12000 * annual_to_daily_factor  # 32.79元/MWh/日
        
        total_daily_investment_cost = gp.quicksum(
            psh.vars['energy_capacity'] * psh_invest_cost_per_mwh_daily
            for psh in self.psh_units.values()
        )
        
        model.setObjective(total_daily_investment_cost + theta, GRB.MINIMIZE)
        
        # [修正] 添加最低容量约束: PSH_Min_Capacity = 4000 MWh (源代码参数)
        psh_min_capacity = 4000.0  # MWh
        for psh_id, psh in self.psh_units.items():
            installed = psh.vars['installed']
            energy_cap = psh.vars['energy_capacity']
            # 如果建设(installed=1)，则容量必须≥4000 MWh
            model.addConstr(
                energy_cap >= psh_min_capacity * installed,
                name=f"min_capacity_{psh_id}"
            )
            
            # [新增] 功率容量和储能容量比例约束
            # 根据源代码参数: 3000MW对应12000MWh, 即P:E = 1:4
            # 确保installed时power_capacity也>0
            power_cap = psh.vars['power_capacity']
            model.addConstr(
                4 * power_cap == energy_cap,
                name=f"power_energy_ratio_{psh_id}"
            )
        
        # [新增] 最多建设2个PSH站点的约束
        total_installed = gp.quicksum(
            psh.vars['installed'] for psh in self.psh_units.values()
        )
        model.addConstr(
            total_installed <= 2,
            name="max_two_psh_sites"
        )
        
        # 添加Benders割
        for cut in benders_cuts:
            if cut['type'] == 'feasibility':
                # 可行性割
                if 'min_installed' in cut:
                    # 强制至少安装N个PSH
                    expr = gp.quicksum(
                        psh.vars['installed'] for psh in self.psh_units.values()
                    )
                    model.addConstr(expr >= cut['min_installed'], name=f"feas_cut_installed")
                elif 'min_total_energy' in cut:
                    # 强制总容量至少达到某值
                    expr = gp.quicksum(
                        psh.vars['energy_capacity'] for psh in self.psh_units.values()
                    )
                    model.addConstr(expr >= cut['min_total_energy'], name=f"feas_cut_energy")
            else:  # optimality
                # 最优性割: theta >= operation_cost - sensitivity * total_psh_energy
                operation_cost = cut['operation_cost']
                sensitivity = cut['sensitivity']
                
                if sensitivity > 0:
                    # 有潜在节省：theta + sensitivity * PSH >= operation_cost
                    total_psh_energy = gp.quicksum(
                        psh.vars['energy_capacity'] for psh in self.psh_units.values()
                    )
                    expr = operation_cost - sensitivity * total_psh_energy
                    model.addConstr(theta >= expr, name=f"opt_cut")
                else:
                    # 无节省：theta >= operation_cost
                    model.addConstr(theta >= operation_cost, name=f"opt_cut_const")
        
        # 求解
        model.optimize()
        
        if model.Status == GRB.OPTIMAL:
            # 提取PSH容量解
            psh_capacity = {}
            for psh_id, psh in self.psh_units.items():
                psh_capacity[psh_id] = {
                    'installed': psh.vars['installed'].X > 0.5,
                    'power_capacity': psh.vars['power_capacity'].X,
                    'energy_capacity': psh.vars['energy_capacity'].X
                }
            
            return {
                'status': 'optimal',
                'objective': model.ObjVal,
                'investment_cost': total_daily_investment_cost.getValue(),  # 总投资成本
                'daily_investment_cost': total_daily_investment_cost.getValue(),  # 日投资成本(同上)
                'theta': theta.X,
                'psh_capacity': psh_capacity
            }
        elif model.Status == GRB.INFEASIBLE:
            return {'status': 'infeasible'}
        else:
            return {'status': f'status_{model.Status}'}
    
    def _solve_subproblem(self, day_data: pd.DataFrame, 
                         psh_capacity: Dict) -> Dict:
        """
        求解Subproblem: 给定PSH容量下的调度优化
        
        决策变量:
        - 火电/水电出力
        - PSH充放电
        - 可再生弃电
        - 节点相角(DC潮流)
        
        约束:
        - 功率平衡
        - 传输容量
        - 90%可再生利用率
        """
        model = gp.Model("Subproblem_Dispatch")
        model.Params.OutputFlag = 0
        model.Params.QCPDual = 1  # 启用对偶变量（如果有二次约束）
        
        T = range(24)
        
        # 1. 添加变量
        # 火电
        for thermal in self.thermal_units.values():
            thermal.add_variables(model, 24)
            
        # 水电
        for hydro in self.hydro_units.values():
            hydro.add_variables(model, 24)
            
        # PSH (运行变量,容量固定)
        for psh_id, psh in self.psh_units.items():
            cap = psh_capacity[psh_id]
            psh.add_variables(
                model, 24, 
                is_master_problem=False,
                fixed_power_capacity=cap['power_capacity'],
                fixed_energy_capacity=cap['energy_capacity']
            )
            
            # 如果未安装,强制充放电为0
            if not cap['installed']:
                for t in T:
                    model.addConstr(psh.vars['charge'][t] == 0)
                    model.addConstr(psh.vars['discharge'][t] == 0)
            
        # 输电线路
        for line in self.transmission_lines.values():
            line.add_variables(model, 24)
            
        # 母线相角
        for bus in self.buses.values():
            bus.add_variables(model, 24)
            
        # 可再生能源变量(完全按照源代码定义)
        # 实际出力和弃电
        renewable_actual_b3 = model.addVars(T, lb=0.0, name="renewable_actual_B3")
        renewable_actual_b6 = model.addVars(T, lb=0.0, name="renewable_actual_B6")
        renewable_curtail_b3 = model.addVars(T, lb=0.0, name="renewable_curtail_B3")
        renewable_curtail_b6 = model.addVars(T, lb=0.0, name="renewable_curtail_B6")
        
        # 切负荷变量(每个节点每个时段)
        load_shed = model.addVars(self.buses.keys(), T, lb=0.0, name="load_shed")
        
        # 2. 添加约束
        # 机组约束
        for thermal in self.thermal_units.values():
            thermal.add_constraints(model, 24)
        for hydro in self.hydro_units.values():
            hydro.add_constraints(model, 24)
        for psh in self.psh_units.values():
            psh.add_constraints(model, 24, is_master_problem=False)
            
        # 3. DC潮流约束
        for line in self.transmission_lines.values():
            for t in T:
                theta_from = self.buses[line.params.from_bus].get_theta(t)
                theta_to = self.buses[line.params.to_bus].get_theta(t)
                line.add_flow_constraint(model, t, theta_from, theta_to, self.base_power_mva)
        
        # 4. 可再生能源平衡约束(按源代码: actual + curtail = available)
        for t in T:
            row = day_data.iloc[t]
            pv_total = row['pv_mw']
            wind_total = row['wind_mw']
            renewable_available_b3 = (pv_total + wind_total) * 0.5
            renewable_available_b6 = (pv_total + wind_total) * 0.5
            
            model.addConstr(
                renewable_actual_b3[t] + renewable_curtail_b3[t] == renewable_available_b3,
                name=f"renewable_balance_B3_t{t}"
            )
            model.addConstr(
                renewable_actual_b6[t] + renewable_curtail_b6[t] == renewable_available_b6,
                name=f"renewable_balance_B6_t{t}"
            )
        
        # 5. 节点功率平衡约束
        for t in T:
            row = day_data.iloc[t]
            
            # 提取总负荷和总可再生(简化版:假设均分到B3和B6)
            load_total = row['load_mw']
            pv_total = row['pv_mw']
            wind_total = row['wind_mw']
            
            # 简化假设: B3和B6各承担50%负荷和可再生
            load_by_bus = {
                'B1': 0.0,
                'B2': 0.0,
                'B3': load_total * 0.5,
                'B4': 0.0,
                'B5': 0.0,
                'B6': load_total * 0.5
            }
            
            renewable_by_bus = {
                'B1': 0.0,
                'B2': 0.0,
                'B3': (pv_total + wind_total) * 0.5,
                'B4': 0.0,
                'B5': 0.0,
                'B6': (pv_total + wind_total) * 0.5
            }
            
            # 对每个节点建立功率平衡
            for bus_id, bus in self.buses.items():
                # [修正] 不跳过参考节点! 所有节点都必须满足功率平衡
                # 虽然DC潮流中参考节点θ=0, 但它仍然必须满足功率守恒
                # (由于Kirchhoff定律，6个方程中有1个自动满足，但我们需要全部添加)
                    
                # 汇总该节点的发电
                generation = 0.0
                
                # 火电
                for thermal_id, thermal in self.thermal_units.items():
                    if thermal.params.bus_id == bus_id:
                        generation += thermal.get_power(t)
                
                # 水电
                for hydro_id, hydro in self.hydro_units.items():
                    if hydro.params.bus_id == bus_id:
                        generation += hydro.get_power(t)
                
                # PSH净注入(放电-充电)
                for psh_id, psh in self.psh_units.items():
                    if psh.params.bus_id == bus_id:
                        generation += psh.get_net_injection(t)
                
                # 计算净流出功率(流出-流入)
                net_flow = 0.0
                for line_id, line in self.transmission_lines.items():
                    if line.params.from_bus == bus_id:
                        # 从该节点流出
                        net_flow += line.get_flow(t)
                    elif line.params.to_bus == bus_id:
                        # 流入该节点
                        net_flow -= line.get_flow(t)
                
                # 可再生出力
                renewable = renewable_by_bus[bus_id]
                if bus_id == 'B3':
                    renewable_actual = renewable_actual_b3[t]
                elif bus_id == 'B6':
                    renewable_actual = renewable_actual_b6[t]
                else:
                    renewable_actual = 0.0
                
                # 负荷
                load = load_by_bus[bus_id]
                
                # 功率平衡: 发电 + 可再生实际出力 = 负荷 - 切负荷 + 净流出
                model.addConstr(
                    generation + renewable_actual == load - load_shed[bus_id, t] + net_flow,
                    name=f"power_balance_{bus_id}_t{t}"
                )
        
        # 4. 90%可再生利用率约束 (已注释 - 需要修改为时序约束)
        # renewable_total = sum(
        #     day_data['pv_mw'].iloc[t] + day_data['wind_mw'].iloc[t] 
        #     for t in T
        # )
        # 
        # curtailment_total = gp.quicksum(
        #     curtailment_b3[t] + curtailment_b6[t] for t in T
        # )
        # 
        # model.addConstr(
        #     curtailment_total <= 0.1 * renewable_total,
        #     name="renewable_utilization_90pct"
        # )
        
        # 5. 目标函数: 运行成本 + 惩罚成本(对齐原始模型)
        # 火电运行成本
        thermal_cost = gp.quicksum(
            thermal.get_generation_cost(24) 
            for thermal in self.thermal_units.values()
        )
        
        # 弃电惩罚成本(简化: 统一使用20元/MWh)
        curtailment_penalty = gp.quicksum(
            renewable_curtail_b3[t] + renewable_curtail_b6[t] for t in T
        ) * 20.0
        
        # 切负荷惩罚成本(10,000元/MWh)
        load_shed_penalty = gp.quicksum(
            load_shed[bus_id, t] for bus_id in self.buses.keys() for t in T
        ) * 10000.0
        
        total_cost = thermal_cost + curtailment_penalty + load_shed_penalty
        model.setObjective(total_cost, GRB.MINIMIZE)
        
        # 6. 求解
        model.optimize()
        
        if model.Status == GRB.OPTIMAL:
            # 提取详细结果
            thermal_total = sum(
                sum(thermal.get_power(t).X for t in T)
                for thermal in self.thermal_units.values()
            )
            hydro_total = sum(
                sum(hydro.get_power(t).X for t in T)
                for hydro in self.hydro_units.values()
            )
            renewable_actual_total = sum(
                renewable_actual_b3[t].X + renewable_actual_b6[t].X for t in T
            )
            renewable_available_total = sum(
                (day_data['pv_mw'].iloc[t] + day_data['wind_mw'].iloc[t]) for t in T
            )
            renewable_curtail_total = sum(
                renewable_curtail_b3[t].X + renewable_curtail_b6[t].X for t in T
            )
            load_shed_total = sum(
                load_shed[bus_id, t].X for bus_id in self.buses.keys() for t in T
            )
            load_total = sum(day_data['load_mw'].iloc[t] for t in T)
            
            # PSH相关统计
            psh_charge_total = 0.0
            psh_discharge_total = 0.0
            psh_installed_capacity = 0.0
            psh_installed_energy = 0.0
            
            for psh_id, psh in self.psh_units.items():
                cap = psh_capacity[psh_id]
                if cap['installed']:
                    psh_installed_capacity += cap['power_capacity']
                    psh_installed_energy += cap['energy_capacity']
                    psh_charge_total += sum(psh.vars['charge'][t].X for t in T)
                    psh_discharge_total += sum(psh.vars['discharge'][t].X for t in T)
            
            # 计算成本分解
            thermal_cost = thermal_total * 40.0  # 假设统一成本系数
            curtail_cost = renewable_curtail_total * 20.0
            shed_cost = load_shed_total * 10000.0
            
            # [新增] 尝试提取对偶变量（用于构建精确Benders割）
            # 注意：只有线性规划才有对偶，如果有整数变量则无法获取
            dual_info = {}
            try:
                # 尝试获取松弛问题的对偶（对于MIP）
                # 对于纯LP，直接获取对偶
                # 这里我们记录PSH容量约束的影子价格
                # 由于子问题中PSH容量是参数，我们需要用敏感性分析
                
                # 简化方案：记录当前PSH容量和目标值，用于数值微分
                dual_info['current_capacity'] = {
                    psh_id: cap['energy_capacity'] 
                    for psh_id, cap in psh_capacity.items()
                }
                dual_info['current_objective'] = model.ObjVal
                
            except Exception as e:
                dual_info = {'error': str(e)}
            
            return {
                'status': 'optimal',
                'operation_cost': model.ObjVal,
                # 能量统计
                'load_total_mwh': load_total,
                'thermal_total_mwh': thermal_total,
                'hydro_total_mwh': hydro_total,
                'renewable_available_mwh': renewable_available_total,
                'renewable_actual_mwh': renewable_actual_total,
                'renewable_curtail_mwh': renewable_curtail_total,
                'load_shed_mwh': load_shed_total,
                'psh_charge_mwh': psh_charge_total,
                'psh_discharge_mwh': psh_discharge_total,
                # PSH容量
                'psh_power_capacity_mw': psh_installed_capacity,
                'psh_energy_capacity_mwh': psh_installed_energy,
                # 成本分解
                'thermal_cost': thermal_cost,
                'curtail_cost': curtail_cost,
                'shed_cost': shed_cost,
                # 利用率
                'renewable_utilization': renewable_actual_total / renewable_available_total if renewable_available_total > 0 else 0.0,
                # 对偶信息
                'dual_info': dual_info,
                # 保存PSH容量（用于生成割）
                'psh_capacity': psh_capacity
            }
        elif model.Status == GRB.INFEASIBLE:
            # 计算IIS
            model.computeIIS()
            return {
                'status': 'infeasible',
                'iis_constrs': [c.ConstrName for c in model.getConstrs() if c.IISConstr]
            }
        else:
            return {'status': f'status_{model.Status}'}
    
    def _generate_feasibility_cut(self, sub_result: Dict, 
                                   psh_capacity: Dict) -> Dict:
        """
        生成可行性割
        
        当子问题不可行时，需要添加割约束强制Master增加PSH容量
        简化实现：对于不可行的情况，强制至少安装一个PSH站点
        
        Returns:
            包含'type'和'expr'的字典，用于Master问题添加约束
        """
        # 简化策略：如果当前没有安装PSH，强制安装
        installed_count = sum(1 for cap in psh_capacity.values() if cap['installed'])
        
        if installed_count == 0:
            # 强制至少安装一个PSH: sum(installed) >= 1
            # 返回格式：需要在_solve_master_problem中重新构建表达式
            return {
                'type': 'feasibility',
                'expr': None,  # 需要在Master问题中访问变量
                'min_installed': 1
            }
        else:
            # 如果已经安装但仍不可行，增加容量
            min_total_capacity = sum(cap['energy_capacity'] for cap in psh_capacity.values()) + 1000.0
            return {
                'type': 'feasibility',
                'expr': None,
                'min_total_energy': min_total_capacity
            }
    
    def _generate_optimality_cut(self, sub_result: Dict,
                                  psh_capacity: Dict,
                                  iteration: int = 1,
                                  previous_results: List = None) -> Dict:
        """
        生成最优性割（改进版）
        
        策略：
        1. 如果有历史信息，用数值微分估算敏感度
        2. 否则使用基于切负荷/弃电的启发式估算
        3. 添加常数割确保下界单调上升
        
        Args:
            sub_result: 子问题求解结果
            psh_capacity: 当前PSH容量配置
            iteration: 当前迭代次数
            previous_results: 历史子问题结果列表
        
        Returns:
            包含'type'和割参数的字典
        """
        operation_cost = sub_result['operation_cost']
        load_shed = sub_result.get('load_shed_mwh', 0)
        curtailment = sub_result.get('renewable_curtail_mwh', 0)
        
        # 计算当前总PSH容量
        current_total_capacity = sum(
            cap['energy_capacity'] for cap in psh_capacity.values()
        )
        
        # 策略1：如果有历史数据，尝试数值微分（多点）
        if previous_results and len(previous_results) >= 1:
            # 收集所有与当前不同的历史点
            valid_diffs = []
            
            for prev in previous_results:
                prev_capacity = sum(
                    cap['energy_capacity'] for cap in prev['psh_capacity'].values()
                )
                prev_cost = prev['operation_cost']
                
                capacity_diff = current_total_capacity - prev_capacity
                cost_diff = operation_cost - prev_cost
                
                # 只有容量有显著变化才计算
                if abs(capacity_diff) > 100:
                    marginal_benefit = -cost_diff / capacity_diff
                    # 只保留合理的正值（PSH应降低成本）
                    if marginal_benefit > 0:
                        valid_diffs.append(marginal_benefit)
            
            # 如果有多个有效样本，取平均值（更稳健）
            if valid_diffs:
                avg_sensitivity = sum(valid_diffs) / len(valid_diffs)
                # 限制范围
                avg_sensitivity = min(avg_sensitivity, 8000)
                
                return {
                    'type': 'optimality',
                    'operation_cost': operation_cost,
                    'sensitivity': avg_sensitivity,
                    'method': f'numerical_diff_avg_{len(valid_diffs)}'
                }
        
        # 策略2：基于系统状态的启发式估算
        potential_savings_per_mwh = 0.0
        
        if load_shed > 0:
            # 有切负荷：PSH高价值
            # 保守估计：每MWh PSH可减少0.3 MWh切负荷
            # （考虑充放电效率和时间耦合）
            efficiency = 0.85 * 0.90  # 往返效率
            utilization_rate = 0.5  # 提高利用率估计（24h中有效使用的比例）
            potential_savings_per_mwh = 10000 * efficiency * utilization_rate  # 3825元/MWh
            
        elif curtailment > 1000.0:
            # 有大量弃电：PSH中等价值
            potential_savings_per_mwh = 50.0
        
        # 策略3：即使无明显收益，也添加常数割（确保下界上升）
        if potential_savings_per_mwh < 1.0:
            # 添加常数割：theta >= current_operation_cost
            return {
                'type': 'optimality',
                'operation_cost': operation_cost,
                'sensitivity': 0.0,
                'method': 'constant'
            }
        
        return {
            'type': 'optimality',
            'operation_cost': operation_cost,
            'sensitivity': potential_savings_per_mwh,
            'method': 'heuristic'
        }


def verify_all_days_with_benders(output_dir: str = "data/step3_verify", 
                                  use_benders: bool = True,
                                  max_iterations: int = 50,  # 增加到50次
                                  optimality_gap: float = 0.005):  # 放宽到0.5%
    """
    主函数: 验证365天可解性（支持Benders分解）
    
    Args:
        output_dir: 输出目录
        use_benders: 是否使用Benders分解（False则用单层优化）
        max_iterations: Benders最大迭代次数
        optimality_gap: Benders收敛间隙（默认0.5%）
    """
    print("\n" + "="*80)
    print(" "*20 + "Step 3: 基础模型可解性验证")
    if use_benders:
        print(" "*15 + "(使用Benders分解 - 单天单子问题)")
    else:
        print(" "*20 + "(使用单层优化)")
    print("="*80 + "\n")
    
    # 创建输出目录
    output_path = Path(output_dir)
    output_path.mkdir(parents=True, exist_ok=True)
    timestamp = datetime.now().strftime("%Y%m%d_%H%M%S")
    
    # 初始化模型
    system_model = PowerSystemModel(
        system_constants_path="step1_systemConstants_20251030_204710.json",
        network_topology_path="network_topology.json",
        timeseries_data_path="data/step1_preprocess/step1_timeseriesData_20251030_204710.csv"
    )
    
    # 遍历所有天
    results = []
    
    # 遍历所有365天 (day_index从1到365)
    all_days = range(1, 366)  # day_index 1-365
    
    print(f"开始验证365天可解性...\n")
    
    for day_idx in all_days:
        # 每10天显示一次进度
        if day_idx % 10 == 1:
            print(f"正在验证 Day {day_idx}-{min(day_idx+9, 365)}...")
        
        if use_benders:
            # 使用Benders分解（单天单子问题）
            result = system_model.solve_single_day_benders(
                day_idx, 
                max_iterations=max_iterations,
                optimality_gap=optimality_gap,
                verbose=False
            )
        else:
            # 使用单层优化
            result = system_model.solve_single_day_simple(day_idx, verbose=False)
        
        results.append(result)
        
        # 如果无解,打印详细信息
        if not result['feasible']:
            print(f"\n[X] Day {day_idx} 无解: {result.get('reason', '未知')}")
            if 'iis_constrs' in result:
                print(f"    IIS约束(前5个): {result['iis_constrs'][:5]}")
    
    # 保存结果
    results_df = pd.DataFrame(results)
    output_file = output_path / f"verify_results_{timestamp}.csv"
    results_df.to_csv(output_file, index=False, encoding='utf-8-sig')
    
    print(f"\n{'='*80}")
    print(f"验证完成! 结果已保存至: {output_file}")
    print(f"{'='*80}\n")
    
    # 统计
    feasible_count = sum(1 for r in results if r['feasible'])
    print(f"可解天数: {feasible_count}/{len(results)}")
    print(f"不可解天数: {len(results) - feasible_count}/{len(results)}")
    
    if use_benders and feasible_count > 0:
        # Benders特有统计
        convergent_results = [r for r in results if r['feasible']]
        avg_iterations = np.mean([r.get('iterations', 0) for r in convergent_results])
        print(f"平均迭代次数: {avg_iterations:.1f}")
    
    print()
    
    return results_df


def verify_all_days(output_dir: str = "data/step3_verify"):
    """
    主函数: 验证365天可解性（默认使用Benders分解）
    """
    return verify_all_days_with_benders(
        output_dir=output_dir,
        use_benders=True,  # 改为True使用Benders分解
        max_iterations=50,  # 增加到50次
        optimality_gap=0.005  # 0.5%收敛条件
    )


if __name__ == "__main__":
    # 运行验证
    verify_all_days()
