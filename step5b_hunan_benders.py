"""
Step 5: 湖南电网多维度协同优化的Benders分解
Hunan Grid Multi-Dimensional Coordinated Optimization via Benders Decomposition

适配湖南电网实际系统:
- 91节点网络
- 12个月典型日场景（权重均为1/12）
- 从CSV读取每个节点的负荷曲线
- 外受电数据（Bus 11, 81, 86）
- 已建抽蓄电站（Bus 19: 2400MW, 4800MWh）
- 候选抽蓄站点最多2个，容量3000-12000MWh
"""

import numpy as np
import pandas as pd
import gurobipy as gp
from gurobipy import GRB
from pathlib import Path
from datetime import datetime
from typing import Dict, List, Tuple, Optional
import json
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


class HunanGridBendersModel:
    """
    湖南电网多维度协同优化的Benders分解模型
    """
    
    # 惩罚系数（元/MWh）- 调试阶段适当降低
    BASE_PENALTY_CURTAILMENT = 10000.0       # 弃电惩罚（降低以观察系统）
    BASE_PENALTY_LOAD_SHED = 10000.0       # 切负荷惩罚（降低以观察系统）
    
    def __init__(self,
                 system_constants_path: str,
                 typical_days_dir: str,
                 curtailment_penalty_factor: float = 1.0,
                 load_shed_penalty_factor: float = 1.0):
        """
        初始化湖南电网Benders模型
        
        Args:
            system_constants_path: 系统常量JSON路径
            typical_days_dir: 典型日数据目录
            curtailment_penalty_factor: 弃电惩罚缩放系数
            load_shed_penalty_factor: 切负荷惩罚缩放系数
        """
        print("=" * 80)
        print("初始化湖南电网多维度协同优化Benders分解模型...")
        print("=" * 80)
        
        # 设置惩罚系数
        self.PENALTY_CURTAILMENT = self.BASE_PENALTY_CURTAILMENT * curtailment_penalty_factor
        self.PENALTY_LOAD_SHED = self.BASE_PENALTY_LOAD_SHED * load_shed_penalty_factor
        
        print(f"弃电惩罚系数: {self.PENALTY_CURTAILMENT:.2f} 元/MWh")
        print(f"切负荷惩罚系数: {self.PENALTY_LOAD_SHED:.2f} 元/MWh")
        
        # 加载配置文件
        self.system_constants = self._load_json(system_constants_path)
        
        # 加载典型日数据（12个月）
        self.typical_days_dir = Path(typical_days_dir)
        self.typical_days_data = self._load_typical_days()
        self.typical_days_weights = [1.0 / 12] * 12  # 均等权重
        
        print(f"[OK] 加载{len(self.typical_days_data)}个典型日（12个月）")
        print(f"典型日权重: 均等权重 1/12\n")
        
        # 初始化组件
        self.thermal_units: Dict[str, ThermalUnit] = {}
        self.hydro_units: Dict[str, HydroUnit] = {}
        self.psh_units: Dict[str, PSHUnit] = {}
        self.existing_psh: Dict[str, PSHUnit] = {}  # 已建抽蓄
        self.transmission_lines: Dict[str, TransmissionLine] = {}
        self.buses: Dict[str, PowerBus] = {}
        
        # 网络参数
        self.base_power_mva = 1000.0  # 湖南电网基准功率 1000 MVA
        
        # 构建系统组件
        self._build_thermal_units()
        self._build_hydro_units()
        self._build_existing_psh()
        self._build_candidate_psh_units()
        self._build_transmission_lines()
        self._build_buses()
        
        print(f"[OK] 系统组件构建完成: {len(self.thermal_units)}台火电, "
              f"{len(self.hydro_units)}台水电, "
              f"{len(self.existing_psh)}座已建抽蓄, "
              f"{len(self.psh_units)}个候选PSH站点, "
              f"{len(self.transmission_lines)}条线路, "
              f"{len(self.buses)}个节点\n")
    
    def _load_json(self, path: str) -> dict:
        """加载JSON配置文件"""
        with open(path, 'r', encoding='utf-8') as f:
            return json.load(f)
    
    def _load_typical_days(self) -> List[Dict]:
        """
        加载12个月的典型日数据
        
        Returns:
            List of Dict，每个包含24小时的负荷和新能源数据
        """
        typical_days = []
        
        for month in range(1, 13):
            file_path = self.typical_days_dir / f"typical_day_month{month:02d}.json"
            
            if not file_path.exists():
                raise FileNotFoundError(f"典型日文件不存在: {file_path}")
            
            with open(file_path, 'r', encoding='utf-8') as f:
                day_data = json.load(f)
            
            typical_days.append(day_data)
            print(f"  加载月份 {month:2d}: {len(day_data)} 小时数据")
        
        return typical_days
    
    def _build_thermal_units(self):
        """构建火电机组"""
        thermal_data = self.system_constants['thermal_units']
        
        for unit_id, params in thermal_data.items():
            bus_id = f"B{params['bus_id']}"
            self.thermal_units[unit_id] = ThermalUnit(
                ThermalUnitParameters(
                    unit_id=unit_id,
                    bus_id=bus_id,
                    pmin_mw=params['pmin_mw'],
                    pmax_mw=params['pmax_mw'],
                    cost_coef=params['cost_coef'],
                    ramp_up_mw=params['ramp_up_mw'],
                    ramp_down_mw=params['ramp_down_mw']
                )
            )
    
    def _build_hydro_units(self):
        """构建水电机组"""
        hydro_data = self.system_constants['hydro_units']
        
        for unit_id, params in hydro_data.items():
            bus_id = f"B{params['bus_id']}"
            self.hydro_units[unit_id] = HydroUnit(
                HydroUnitParameters(
                    unit_id=unit_id,
                    bus_id=bus_id,
                    pmin_mw=params['pmin_mw'],
                    pmax_mw=params['pmax_mw'],
                    daily_limit_mwh=params['daily_limit_mwh'],
                    ramp_up_mw=params['ramp_up_mw'],
                    ramp_down_mw=params['ramp_down_mw'],
                    generation_cost=params['generation_cost']
                )
            )
    
    def _build_existing_psh(self):
        """构建已建抽蓄电站
        
        按照实际抽蓄特性，容量应为装机功率的6倍（满负荷运转6小时）
        """
        psh_data = self.system_constants.get('existing_psh', {})
        
        for unit_id, params in psh_data.items():
            bus_id = f"B{params['bus_id']}"
            power_mw = params['power_capacity_mw']
            # 容量为装机功率的6倍
            energy_mwh = power_mw * 6.0
            
            self.existing_psh[unit_id] = PSHUnit(
                PSHUnitParameters(
                    unit_id=unit_id,
                    bus_id=bus_id,
                    min_power_capacity=power_mw,
                    max_power_capacity=power_mw,
                    min_energy_capacity=energy_mwh,
                    max_energy_capacity=energy_mwh,
                    charge_efficiency=params['efficiency'],
                    discharge_efficiency=params['efficiency'],
                    initial_soc=0.5,  # 初始SOC 50%
                    final_soc=0.5     # 终末SOC 50%（确保能量平衡）
                )
            )
            print(f"  已建抽蓄: {unit_id} @ {bus_id}, "
                  f"功率={power_mw}MW, "
                  f"容量={energy_mwh}MWh (6h满负荷)")
    
    def _build_candidate_psh_units(self):
        """
        构建候选抽蓄站点
        
        根据需求：
        - 最多2个站点
        - 容量范围：3000-12000 MWh
        - 每天最多一抽一放
        """
        # 这里需要定义候选站点位置
        # 示例：假设在Bus 30, 50, 70有候选站点
        candidate_sites = {
            'PSH_C1': {'bus_id': 30, 'name': '候选站点1'},
            'PSH_C2': {'bus_id': 50, 'name': '候选站点2'},
            'PSH_C3': {'bus_id': 70, 'name': '候选站点3'},
            'PSH_C4': {'bus_id': 80, 'name': '候选站点4'},
            'PSH_C5': {'bus_id': 90, 'name': '候选站点5'}
        }
        
        for psh_id, site in candidate_sites.items():
            bus_id = f"B{site['bus_id']}"
            
            self.psh_units[psh_id] = PSHUnit(
                PSHUnitParameters(
                    unit_id=psh_id,
                    bus_id=bus_id,
                    min_power_capacity=0.0,  # 功率无上下界，由容量约束确定
                    max_power_capacity=12000.0,  # 足够大的值
                    min_energy_capacity=0.0,  # 未安装时可以为0
                    max_energy_capacity=12000.0,  # 容量上限12000MWh
                    charge_efficiency=0.75,
                    discharge_efficiency=0.90,
                    initial_soc=0.5,  # 初始SOC 50%
                    final_soc=0.5     # 终末SOC 50%（确保能量平衡）
                )
            )
    
    def _build_transmission_lines(self):
        """构建输电线路"""
        lines_data = self.system_constants['transmission_lines']
        
        for line_id, params in lines_data.items():
            from_bus = f"B{params['from_bus']}"
            to_bus = f"B{params['to_bus']}"
            
            self.transmission_lines[line_id] = TransmissionLine(
                TransmissionLineParameters(
                    line_id=line_id,
                    from_bus=from_bus,
                    to_bus=to_bus,
                    reactance_pu=params['reactance_pu'],
                    capacity_mw=params['capacity_mw']
                )
            )
    
    def _build_buses(self):
        """构建母线节点"""
        buses_data = self.system_constants['buses']
        
        # 设置参考节点（平衡节点）- 假设是Bus 1
        reference_bus = 1
        
        for bus_num, bus_info in buses_data.items():
            bus_id = f"B{bus_num}"
            is_ref = (int(bus_num) == reference_bus)
            
            self.buses[bus_id] = PowerBus(
                PowerBusParameters(
                    bus_id=bus_id,
                    bus_type="slack" if is_ref else "PQ",
                    base_voltage_kv=525.0,
                    is_reference=is_ref
                )
            )
    
    def solve_multi_day_benders(self,
                                max_iterations: int = 50,
                                optimality_gap: float = 0.005,
                                verbose: bool = True) -> Dict:
        """
        多日Benders分解主循环（12个月典型日）
        
        Args:
            max_iterations: 最大迭代次数
            optimality_gap: 收敛容差
            verbose: 是否打印详细信息
            
        Returns:
            结果字典
        """
        if verbose:
            print("\n" + "=" * 80)
            print("开始Benders分解迭代...")
            print("=" * 80 + "\n")
        
        iteration = 0
        lower_bound = -np.inf
        upper_bound = np.inf
        benders_cuts = []
        
        best_solution = None
        best_upper_bound = float('inf')
        
        subproblem_history = {i: [] for i in range(12)}
        
        iteration_history = []
        capacity_evolution = []
        
        while iteration < max_iterations:
            iteration += 1
            
            if verbose:
                print(f"\n{'='*80}")
                print(f"迭代 {iteration}/{max_iterations}")
                print(f"{'='*80}")
            
            # Step 1: 求解Master问题
            master_result = self._solve_master_problem(benders_cuts)
            
            if not master_result['feasible']:
                print("Master问题不可行，停止迭代")
                break
            
            lower_bound = master_result['objective']
            psh_capacity = master_result['psh_capacity']
            
            if verbose:
                print(f"\nMaster结果:")
                print(f"  下界 (LB): {lower_bound:,.2f} 元/年")
                print(f"  PSH配置:")
                for psh_id, cap in psh_capacity.items():
                    if cap['installed']:
                        print(f"    {psh_id}: 功率={cap['power_mw']:.1f}MW, "
                              f"容量={cap['energy_mwh']:.1f}MWh")
            
            # Step 2: 求解12个月的子问题
            total_operation_cost = 0.0
            all_feasible = True
            new_cuts = []
            all_sub_results = []  # 收集所有子问题结果用于输出
            
            for month_idx in range(12):
                month_data = self.typical_days_data[month_idx]
                weight = self.typical_days_weights[month_idx]
                
                sub_result = self._solve_subproblem(
                    month_data, psh_capacity, month_idx
                )
                
                subproblem_history[month_idx].append(sub_result)
                all_sub_results.append(sub_result)  # 收集结果
                
                if not sub_result['feasible']:
                    all_feasible = False
                    if verbose:
                        print(f"  月份 {month_idx+1}: 不可行")
                    
                    # 生成可行性割
                    feas_cut = self._generate_feasibility_cut(psh_capacity)
                    new_cuts.append(feas_cut)
                    break
                else:
                    op_cost = sub_result['operation_cost']
                    total_operation_cost += op_cost * weight * 365
                    
                    if verbose:
                        thermal_cost = sub_result.get('thermal_cost', 0.0)
                        curtail_penalty = sub_result.get('curtailment_penalty', 0.0)
                        shed_penalty = sub_result.get('load_shed_penalty', 0.0)
                        print(f"  月份 {month_idx+1}: 运行成本={op_cost:,.0f}元/日 "
                              f"(火电={thermal_cost:,.0f}, 弃电惩罚={curtail_penalty:,.0f}, 切负荷惩罚={shed_penalty:,.0f})")
                    
                    # 生成最优性割
                    opt_cut = self._generate_optimality_cut(
                        sub_result, psh_capacity, weight, month_idx, 
                        iteration, subproblem_history[month_idx]
                    )
                    new_cuts.append(opt_cut)
            
            # Step 3: 更新上界
            if all_feasible:
                current_upper_bound = master_result['investment_cost'] + total_operation_cost
                
                if current_upper_bound < best_upper_bound:
                    best_upper_bound = current_upper_bound
                    upper_bound = current_upper_bound
                    best_solution = {
                        'psh_capacity': psh_capacity,
                        'investment_cost': master_result['investment_cost'],
                        'operation_cost': total_operation_cost,
                        'objective': current_upper_bound,
                        'iteration': iteration,
                        'typical_day_results': all_sub_results  # 保存子问题结果
                    }
                
                if verbose:
                    print(f"\n上界 (UB): {upper_bound:,.2f} 元/年")
                    print(f"  投资成本: {master_result['investment_cost']:,.2f} 元/年")
                    print(f"  运行成本: {total_operation_cost:,.2f} 元/年")
            
            # Step 4: 添加割平面
            benders_cuts.extend(new_cuts)
            
            # Step 5: 检查收敛
            if upper_bound < float('inf') and lower_bound > -float('inf'):
                gap = (upper_bound - lower_bound) / max(abs(upper_bound), 1e-6)
                
                if verbose:
                    print(f"\nGap: {gap*100:.4f}%")
                
                if gap <= optimality_gap:
                    if verbose:
                        print(f"\n✓ 收敛！Gap={gap*100:.4f}% <= {optimality_gap*100}%")
                    
                    return {
                        'feasible': True,
                        'converged': True,
                        'iterations': iteration,
                        'gap': gap,
                        'iteration_history': iteration_history,
                        **best_solution
                    }
            
            # 记录历史
            iteration_history.append({
                'iteration': iteration,
                'lower_bound': lower_bound,
                'upper_bound': upper_bound if upper_bound < float('inf') else None,
                'gap': gap if upper_bound < float('inf') else None
            })
        
        # 达到最大迭代次数
        if verbose:
            print(f"\n达到最大迭代次数 {max_iterations}")
        
        if best_solution:
            return {
                'feasible': True,
                'converged': False,
                'iterations': iteration,
                'gap': gap if upper_bound < float('inf') else float('inf'),
                'iteration_history': iteration_history,
                **best_solution
            }
        else:
            return {
                'feasible': False,
                'converged': False,
                'message': '未找到可行解'
            }
    
    def _solve_master_problem(self, benders_cuts: List) -> Dict:
        """
        求解Master问题: PSH选址定容
        
        约束：
        - 最多2个站点
        - 容量范围：3000-12000 MWh
        """
        model = gp.Model("Master_Hunan")
        model.Params.OutputFlag = 0
        
        # 添加PSH变量
        for psh in self.psh_units.values():
            psh.add_variables(model, 24, is_master_problem=True)
        
        # 添加PSH约束
        for psh in self.psh_units.values():
            psh.add_constraints(model, 24, is_master_problem=True)
        
        # 为每个月添加theta变量
        num_months = 12
        theta = model.addVars(num_months, lb=0.0, name="theta")
        
        # 目标函数
        annual_to_daily_factor = 1.0 / 366.0
        psh_invest_cost_per_mwh_daily = 12000 * annual_to_daily_factor
        
        total_investment_cost = gp.quicksum(
            psh.vars['energy_capacity'] * psh_invest_cost_per_mwh_daily * 366
            for psh in self.psh_units.values()
        )
        
        weighted_operation_cost = gp.quicksum(
            theta[i] * self.typical_days_weights[i] * 365
            for i in range(num_months)
        )
        
        model.setObjective(total_investment_cost + weighted_operation_cost, GRB.MINIMIZE)
        
        # PSH容量约束：安装时 3000-12000 MWh
        for psh_id, psh in self.psh_units.items():
            # 如果安装，则容量至少3000 MWh
            model.addConstr(
                psh.vars['energy_capacity'] >= 3000.0 * psh.vars['installed'],
                name=f"psh_min_cap_{psh_id}"
            )
            # 如果安装，则容量不超过12000 MWh（上界已在变量定义中）
            # 如果不安装，则容量为0（已在PSHUnit的cap_link约束中）
            
            # 功率-容量配比约束：容量应为功率的4-8倍（抽蓄满负荷运转4-8小时）
            model.addConstr(
                psh.vars['energy_capacity'] >= 4.0 * psh.vars['power_capacity'],
                name=f"psh_energy_power_ratio_min_{psh_id}"
            )
            model.addConstr(
                psh.vars['energy_capacity'] <= 8.0 * psh.vars['power_capacity'],
                name=f"psh_energy_power_ratio_max_{psh_id}"
            )
        
        # 最多建设2个PSH站点
        total_installed = gp.quicksum(
            psh.vars['installed'] for psh in self.psh_units.values()
        )
        model.addConstr(total_installed <= 2, name="max_two_psh_sites")
        
        # 添加Benders割
        for cut_idx, cut in enumerate(benders_cuts):
            if cut['type'] == 'feasibility':
                # 可行性割
                lhs = gp.quicksum(
                    cut['coeffs'].get(psh_id, 0.0) * psh.vars['energy_capacity']
                    for psh_id, psh in self.psh_units.items()
                )
                model.addConstr(lhs >= cut['rhs'], name=f"feas_cut_{cut_idx}")
            
            elif cut['type'] == 'optimality':
                # 最优性割
                month_idx = cut['month_idx']
                intercept = cut['operation_cost']
                
                sensitivity_expr = gp.quicksum(
                    cut['sensitivity'].get(psh_id, 0.0) * 
                    (psh.vars['energy_capacity'] - cut['capacity_bar'].get(psh_id, 0.0))
                    for psh_id, psh in self.psh_units.items()
                )
                
                model.addConstr(
                    theta[month_idx] >= intercept + sensitivity_expr,
                    name=f"opt_cut_m{month_idx}_i{cut_idx}"
                )
        
        # 同步模型到求解器
        model.update()
        
        # 求解
        model.optimize()
        
        # 调试信息
        if model.Status == GRB.INFEASIBLE:
            print("\n[DEBUG] Master问题不可行")
            # IIS计算非常耗时，仅调试时启用
            # model.computeIIS()
            # print("不可行约束：")
            # for c in model.getConstrs():
            #     if c.IISConstr:
            #         print(f"  {c.ConstrName}")
        
        if model.Status == GRB.OPTIMAL:
            psh_capacity = {}
            for psh_id, psh in self.psh_units.items():
                installed = psh.vars['installed'].X > 0.5
                psh_capacity[psh_id] = {
                    'installed': installed,
                    'power_mw': psh.vars['power_capacity'].X if installed else 0.0,
                    'energy_mwh': psh.vars['energy_capacity'].X if installed else 0.0
                }
            
            investment_cost = sum(
                cap['energy_mwh'] * 12000 * annual_to_daily_factor * 366
                for cap in psh_capacity.values() if cap['installed']
            )
            
            return {
                'feasible': True,
                'objective': model.ObjVal,
                'psh_capacity': psh_capacity,
                'investment_cost': investment_cost
            }
        else:
            return {'feasible': False}
    
    def _solve_subproblem(self, month_data: List[Dict],
                         psh_capacity: Dict,
                         month_idx: int) -> Dict:
        """
        求解子问题: 给定PSH容量下的单日调度优化
        
        Args:
            month_data: 24小时时序数据（loads和renewable字典）
            psh_capacity: PSH容量配置
            month_idx: 月份索引（0-11）
            
        Returns:
            结果字典
        """
        model = gp.Model(f"Subproblem_Month{month_idx+1}")
        model.Params.OutputFlag = 0
        model.Params.QCPDual = 1
        
        T = range(24)
        
        # 添加变量
        for thermal in self.thermal_units.values():
            thermal.add_variables(model, 24)
        
        for hydro in self.hydro_units.values():
            hydro.add_variables(model, 24)
        
        # 候选PSH
        for psh_id, psh in self.psh_units.items():
            cap = psh_capacity[psh_id]
            if cap['installed']:
                psh.add_variables(
                    model, 24, 
                    is_master_problem=False,
                    fixed_power_capacity=cap['power_mw'],
                    fixed_energy_capacity=cap['energy_mwh']
                )
        
        # 已建PSH
        for psh in self.existing_psh.values():
            psh.add_variables(
                model, 24, 
                is_master_problem=False,
                fixed_power_capacity=psh.params.max_power_capacity,
                fixed_energy_capacity=psh.params.max_energy_capacity
            )
        
        for line in self.transmission_lines.values():
            line.add_variables(model, 24)
        
        for bus in self.buses.values():
            bus.add_variables(model, 24)
        
        # 新能源实际出力和弃电变量（按节点）
        renewable_buses = set()
        for hour_data in month_data:
            renewable_buses.update(hour_data['renewable'].keys())
        
        renewable_actual = {}
        renewable_curtail = {}
        for bus_num in renewable_buses:
            bus_id = f"B{bus_num}"
            renewable_actual[bus_id] = model.addVars(T, lb=0.0, name=f"renewable_actual_{bus_id}")
            renewable_curtail[bus_id] = model.addVars(T, lb=0.0, name=f"renewable_curtail_{bus_id}")
        
        # 切负荷变量
        load_shed = model.addVars(self.buses.keys(), T, lb=0.0, name="load_shed")
        
        # 添加约束
        for thermal in self.thermal_units.values():
            thermal.add_constraints(model, 24)
        
        for hydro in self.hydro_units.values():
            hydro.add_constraints(model, 24)
        
        # PSH约束（候选+已建）
        for psh_id, psh in self.psh_units.items():
            if psh_capacity[psh_id]['installed']:
                psh.add_constraints(model, 24, is_master_problem=False)
        
        for psh in self.existing_psh.values():
            psh.add_constraints(model, 24, is_master_problem=False)
        
        # DC潮流约束
        for line in self.transmission_lines.values():
            for t in T:
                theta_from = self.buses[line.params.from_bus].get_theta(t)
                theta_to = self.buses[line.params.to_bus].get_theta(t)
                line.add_flow_constraint(model, t, theta_from, theta_to, self.base_power_mva)
        
        # 新能源平衡约束
        for t in T:
            for bus_num in renewable_buses:
                bus_id = f"B{bus_num}"
                # JSON键是字符串
                renewable_gen = month_data[t]['renewable'].get(str(bus_num), 0.0)
                
                model.addConstr(
                    renewable_actual[bus_id][t] + renewable_curtail[bus_id][t] == renewable_gen,
                    name=f"renewable_balance_{bus_id}_t{t}"
                )
        
        # 节点功率平衡约束
        for t in T:
            hour_data = month_data[t]
            
            for bus_id, bus in self.buses.items():
                bus_num = int(bus_id[1:])
                
                # 发电侧
                generation = gp.LinExpr()
                
                # 火电
                for thermal in self.thermal_units.values():
                    if thermal.params.bus_id == bus_id:
                        generation += thermal.get_power(t)
                
                # 水电
                for hydro in self.hydro_units.values():
                    if hydro.params.bus_id == bus_id:
                        generation += hydro.get_power(t)
                
                # 候选PSH
                for psh_id, psh in self.psh_units.items():
                    if psh.params.bus_id == bus_id and psh_capacity[psh_id]['installed']:
                        generation += psh.get_net_injection(t)
                
                # 已建PSH
                for psh in self.existing_psh.values():
                    if psh.params.bus_id == bus_id:
                        generation += psh.get_net_injection(t)
                
                # 新能源
                if bus_id in renewable_actual:
                    generation += renewable_actual[bus_id][t]
                
                # 负荷侧 - JSON键是字符串
                load_mw = hour_data['loads'].get(str(bus_num), 0.0)
                actual_load = load_mw - load_shed[bus_id, t]
                
                # 潮流净流出
                net_flow = gp.LinExpr()
                for line in self.transmission_lines.values():
                    if line.params.from_bus == bus_id:
                        net_flow += line.get_flow(t)
                    elif line.params.to_bus == bus_id:
                        net_flow -= line.get_flow(t)
                
                # 功率平衡
                model.addConstr(
                    generation == actual_load + net_flow,
                    name=f"power_balance_{bus_id}_t{t}"
                )
        
        # 全局约束
        # 1. 可再生能源利用率 ≥ 50% (弃电率 ≤ 50%) - 松弛约束用于调试
        # JSON键是字符串
        renewable_total = sum(
            month_data[t]['renewable'].get(str(bus_num), 0.0)
            for t in T for bus_num in renewable_buses
        )
        
        if renewable_total > 0:
            curtailment_total = gp.quicksum(
                renewable_curtail[bus_id][t]
                for bus_id in renewable_curtail.keys() for t in T
            )
            
            model.addConstr(
                curtailment_total <= 0.02 * renewable_total,
                name="renewable_utilization_50pct"
            )
        
        # 2. 切负荷 ≤ 30% 总负荷 - 松弛约束用于调试
        total_load = sum(
            month_data[t]['loads'].get(bus_num, 0.0)
            for t in T for bus_num in month_data[t]['loads'].keys()
        )
        
        load_shed_total = gp.quicksum(
            load_shed[bus_id, t] for bus_id in self.buses.keys() for t in T
        )
        
        model.addConstr(
            load_shed_total <= 0 * total_load,
            name="load_shed_limit_30pct"
        )
        
        # 3. 线路容量：最大负载率110% - 松弛约束用于调试（允许一定过载）
        for line in self.transmission_lines.values():
            for t in T:
                flow = line.get_flow(t)
                capacity = line.params.capacity_mw * 0.80  # 允许10%过载
                model.addConstr(flow <= capacity, name=f"line_cap_pos_{line.params.line_id}_t{t}")
                model.addConstr(flow >= -capacity, name=f"line_cap_neg_{line.params.line_id}_t{t}")
        
        # 目标函数
        thermal_cost = gp.quicksum(
            thermal.get_generation_cost(24) for thermal in self.thermal_units.values()
        )
        
        curtailment_penalty = gp.quicksum(
            renewable_curtail[bus_id][t]
            for bus_id in renewable_curtail.keys() for t in T
        ) * self.PENALTY_CURTAILMENT
        
        load_shed_penalty = load_shed_total * self.PENALTY_LOAD_SHED
        
        total_cost = thermal_cost + curtailment_penalty + load_shed_penalty
        model.setObjective(total_cost, GRB.MINIMIZE)
        
        # 同步模型到求解器
        model.update()
        
        # 求解
        model.optimize()
        
        if model.Status == GRB.OPTIMAL:
            # ============ 诊断输出：检查约束 ============
            try:
                # 打印DC潮流约束是否binding
                dc_flow_constr = [c for c in model.getConstrs() if 'dc_powerflow' in c.ConstrName]
                if dc_flow_constr:
                    binding_count = sum(1 for c in dc_flow_constr if abs(c.Pi) > 1e-5)
                    print(f"[诊断] DC潮流约束: 总数={len(dc_flow_constr)}, 紧约束={binding_count}")
                
                # 打印线路容量约束
                line_cap_constr = [c for c in model.getConstrs() if 'line_cap' in c.ConstrName]
                if line_cap_constr:
                    binding_count = sum(1 for c in line_cap_constr if abs(c.Pi) > 1e-5)
                    print(f"[诊断] 线路容量约束: 总数={len(line_cap_constr)}, 紧约束={binding_count}")
                
                # 打印弃电硬约束
                renewable_constr = [c for c in model.getConstrs() if 'renewable_utilization' in c.ConstrName or 'renewable_hard' in c.ConstrName]
                if renewable_constr:
                    for c in renewable_constr:
                        print(f"[诊断] {c.ConstrName}: RHS={c.RHS:.0f}, 对偶值={c.Pi:.2f}")
            except:
                pass
            
            # 提取成本分解
            thermal_cost_val = thermal_cost.getValue()
            curtailment_penalty_val = curtailment_penalty.getValue()
            load_shed_penalty_val = load_shed_penalty.getValue()
            
            # 计算物理指标
            total_load_shed = sum(load_shed[bus_id, t].X for bus_id in self.buses.keys() for t in T)
            total_curtailment = sum(renewable_curtail[bus_id][t].X for bus_id in renewable_actual.keys() for t in T)
            total_renewable = sum(
                month_data[t]['renewable'].get(str(bus_num), 0.0)
                for t in T for bus_num in renewable_buses
            )
            # 提取所有负荷节点
            load_buses_set = set()
            for hour_data in month_data:
                load_buses_set.update(hour_data['loads'].keys())
            
            total_load = sum(
                month_data[t]['loads'].get(str(bus_num), 0.0)
                for t in T for bus_num in load_buses_set
            )
            
            # 计算性能指标
            renewable_utilization = ((total_renewable - total_curtailment) / total_renewable * 100) if total_renewable > 0 else 100.0
            supply_reliability = ((total_load - total_load_shed) / total_load * 100) if total_load > 0 else 100.0
            
            # 提取时序调度数据
            hourly_dispatch = {
                'thermal_generation': {
                    unit_id: [thermal.get_power(t).X for t in T]
                    for unit_id, thermal in self.thermal_units.items()
                },
                'hydro_generation': {
                    unit_id: [hydro.get_power(t).X for t in T]
                    for unit_id, hydro in self.hydro_units.items()
                },
                'renewable_actual': {
                    bus_id: [renewable_actual[bus_id][t].X for t in T]
                    for bus_id in renewable_actual.keys()
                },
                'renewable_curtail': {
                    bus_id: [renewable_curtail[bus_id][t].X for t in T]
                    for bus_id in renewable_curtail.keys()
                },
                'load': {
                    bus_id: [month_data[t]['loads'].get(str(int(bus_id[1:])), 0.0) for t in T]
                    for bus_id in self.buses.keys()
                },
                'load_shed': {
                    bus_id: [load_shed[bus_id, t].X for t in T]
                    for bus_id in self.buses.keys()
                }
            }
            
            # 如果有PSH，添加PSH调度数据
            psh_discharge_data = {}
            psh_charge_data = {}
            for psh_id, psh in self.psh_units.items():
                if psh_capacity.get(psh_id, {}).get('installed', False):
                    psh_discharge_data[psh_id] = [psh.vars['discharge'][t].X for t in T]
                    psh_charge_data[psh_id] = [psh.vars['charge'][t].X for t in T]
            
            # 添加已建PSH的调度数据
            for psh_id, psh in self.existing_psh.items():
                psh_discharge_data[psh_id] = [psh.vars['discharge'][t].X for t in T]
                psh_charge_data[psh_id] = [psh.vars['charge'][t].X for t in T]
            
            if psh_discharge_data:
                hourly_dispatch['psh_discharge'] = psh_discharge_data
                hourly_dispatch['psh_charge'] = psh_charge_data
            
            # 添加节点相角数据（用于潮流验证可视化）
            voltage_angles = {}
            for bus_id, bus in self.buses.items():
                if bus.params.is_reference:
                    # 参考节点相角固定为0
                    voltage_angles[bus_id] = [0.0 for t in T]
                else:
                    # 提取优化结果中的相角值
                    voltage_angles[bus_id] = [bus.vars['theta'][t].X for t in T]
            
            hourly_dispatch['voltage_angles'] = voltage_angles
            
            return {
                'feasible': True,
                'operation_cost': model.ObjVal,
                'cost_breakdown': {
                    'thermal_cost': thermal_cost_val,
                    'curtailment_penalty': curtailment_penalty_val,
                    'load_shed_penalty': load_shed_penalty_val
                },
                'physical_metrics': {
                    'load_shedding_mwh': total_load_shed,
                    'curtailment_mwh': total_curtailment
                },
                'performance_indicators': {
                    'renewable_utilization': renewable_utilization,
                    'supply_reliability': supply_reliability
                },
                'hourly_dispatch': hourly_dispatch,
                'psh_duals': {}  # 简化实现
            }
        else:
            print(f"    [子问题不可行] 月份{month_idx+1}, 状态码={model.Status}")
            if model.Status == GRB.INFEASIBLE:
                print("    子问题不可行（IIS计算已禁用以提高速度）")
                # IIS计算非常耗时，仅调试时启用
                # print("    计算IIS...")
                # model.computeIIS()
                # infeas_constrs = [c.ConstrName for c in model.getConstrs() if c.IISConstr]
                # print(f"    不可行约束数量: {len(infeas_constrs)}")
                # if len(infeas_constrs) <= 10:
                #     for c in infeas_constrs:
                #         print(f"      - {c}")
            return {'feasible': False}
    
    def _generate_feasibility_cut(self, psh_capacity: Dict) -> Dict:
        """生成可行性割"""
        installed_count = sum(1 for cap in psh_capacity.values() if cap['installed'])
        
        if installed_count == 0:
            # 强制至少安装一个PSH
            return {
                'type': 'feasibility',
                'coeffs': {psh_id: 1.0 for psh_id in self.psh_units.keys()},
                'rhs': 3000.0
            }
        else:
            # 要求增加容量
            return {
                'type': 'feasibility',
                'coeffs': {psh_id: 1.0 for psh_id in self.psh_units.keys()},
                'rhs': sum(cap['energy_mwh'] for cap in psh_capacity.values()) + 1000.0
            }
    
    def _generate_optimality_cut(self, sub_result: Dict,
                                  psh_capacity: Dict,
                                  weight: float,
                                  month_idx: int,
                                  iteration: int = 1,
                                  previous_results: List = None) -> Dict:
        """生成最优性割"""
        operation_cost = sub_result['operation_cost']
        
        sensitivity = {}
        capacity_bar = {}
        
        # 简化：使用零灵敏度
        for psh_id, cap in psh_capacity.items():
            if cap['installed']:
                sensitivity[psh_id] = 0.0
                capacity_bar[psh_id] = cap['energy_mwh']
        
        return {
            'type': 'optimality',
            'month_idx': month_idx,
            'operation_cost': operation_cost,
            'sensitivity': sensitivity,
            'capacity_bar': capacity_bar,
            'weight': weight
        }


def run_hunan_grid_benders(system_constants_path: str = None,
                           typical_days_dir: str = None,
                           output_dir: str = "data/step5_hunan",
                           max_iterations: int = 50,
                           optimality_gap: float = 0.005):
    """
    运行湖南电网Benders分解优化
    """
    print("\n" + "="*80)
    print(" "*20 + "湖南电网Benders分解优化")
    print("="*80 + "\n")
    
    # 默认路径
    if system_constants_path is None:
        # 查找最新的系统常量文件
        preprocess_dir = Path("data/step1_preprocess_hunan")
        const_files = list(preprocess_dir.glob("system_constants_hunan_*.json"))
        if not const_files:
            raise FileNotFoundError("未找到系统常量文件")
        system_constants_path = max(const_files, key=lambda p: p.stat().st_mtime)
        print(f"使用系统常量: {system_constants_path}\n")
    
    if typical_days_dir is None:
        typical_days_dir = "data/step1_preprocess_hunan/typical_days"
    
    # 创建输出目录
    output_path = Path(output_dir)
    output_path.mkdir(parents=True, exist_ok=True)
    timestamp = datetime.now().strftime("%Y%m%d_%H%M%S")
    
    # 初始化模型
    model = HunanGridBendersModel(
        system_constants_path=str(system_constants_path),
        typical_days_dir=typical_days_dir
    )
    
    # 求解
    result = model.solve_multi_day_benders(
        max_iterations=max_iterations,
        optimality_gap=optimality_gap,
        verbose=True
    )
    
    # 输出结果
    if result['feasible']:
        print("\n" + "="*80)
        print("湖南电网Benders分解完成！")
        print("="*80)
        
        print(f"\n收敛状态: {'已收敛' if result['converged'] else '未完全收敛'}")
        print(f"迭代次数: {result['iterations']}")
        if not result['converged']:
            print(f"[WARNING] 未完全收敛，建议增加max_iterations")
        print(f"Gap: {result['gap']*100:.4f}%")
        print(f"\n总成本: {result['objective']:,.2f} 元/年")
        print(f"  投资成本: {result['investment_cost']:,.2f} 元/年")
        print(f"  运行成本: {result['operation_cost']:,.2f} 元/年")
        
        print("\n最优PSH配置:")
        installed = [(pid, cap) for pid, cap in result['psh_capacity'].items() if cap['installed']]
        for psh_id, cap in installed:
            print(f"  {psh_id}: 功率={cap['power_mw']:.1f}MW, 容量={cap['energy_mwh']:.1f}MWh")
        
        print("\n各典型日运行情况:")
        total_thermal = 0
        total_curtail_pen = 0
        total_shed_pen = 0
        
        for month_idx, month_result in enumerate(result['typical_day_results']):
            if month_result['feasible']:
                weight = model.typical_days_weights[month_idx]
                op_cost = month_result['operation_cost']
                cb = month_result['cost_breakdown']
                
                thermal_annual = cb['thermal_cost'] * weight * 365
                curtail_annual = cb['curtailment_penalty'] * weight * 365
                shed_annual = cb['load_shed_penalty'] * weight * 365
                
                total_thermal += thermal_annual
                total_curtail_pen += curtail_annual
                total_shed_pen += shed_annual
                
                print(f"  月份{month_idx+1}: 权重={weight:.4f}, 日成本={op_cost:,.2f}元/日")
        
        print("\n年化成本分解:")
        print(f"  火电成本: {total_thermal:,.2f} 元/年 ({total_thermal/result['objective']*100:.1f}%)")
        print(f"  弃电惩罚: {total_curtail_pen:,.2f} 元/年 ({total_curtail_pen/result['objective']*100:.1f}%)")
        print(f"  切负荷惩罚: {total_shed_pen:,.2f} 元/年 ({total_shed_pen/result['objective']*100:.1f}%)")
        
        # 保存详细结果到JSON（与step5_multiObjectiveBenders格式一致）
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
                    'power_capacity_mw': cap['power_mw'],
                    'energy_capacity_mwh': cap['energy_mwh']
                }
                for pid, cap in result['psh_capacity'].items()
            },
            'typical_day_results': [
                {
                    'day_index': i,
                    'weight': model.typical_days_weights[i],
                    'operation_cost_yuan_per_day': mr['operation_cost'],
                    'cost_breakdown': {
                        'thermal_cost': mr['cost_breakdown']['thermal_cost'],
                        'curtailment_penalty': mr['cost_breakdown']['curtailment_penalty'],
                        'load_shed_penalty': mr['cost_breakdown']['load_shed_penalty']
                    },
                    'physical_metrics': {
                        'load_shedding_mwh': mr['physical_metrics']['load_shedding_mwh'],
                        'curtailment_mwh': mr['physical_metrics']['curtailment_mwh']
                    },
                    'performance_indicators': mr['performance_indicators'],
                    'hourly_dispatch': mr.get('hourly_dispatch', {})
                }
                for i, mr in enumerate(result['typical_day_results'])
            ],
            'iteration_history': result.get('iteration_history', [])
        }
        
        # 保存结果
        result_file = output_path / f"multiday_benders_result_{timestamp}.json"
        with open(result_file, 'w', encoding='utf-8') as f:
            json.dump(result_summary, f, indent=2, ensure_ascii=False)
        
        print(f"\n结果已保存: {result_file}")
    else:
        print("\n未找到可行解")
    
    return result


if __name__ == "__main__":
    # 运行湖南电网Benders分解
    run_hunan_grid_benders(
        output_dir="data/step5_multidim",  # 使用与step5_multiObjectiveBenders一致的输出目录
        max_iterations=50,
        optimality_gap=0.005
    )
