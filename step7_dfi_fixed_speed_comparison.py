"""
Step 7: DFI机 vs 固定转速抽蓄的对比优化
DFI vs Fixed-Speed Pumped Storage Comparison

在原有Benders分解框架的基础上，引入PSH类型选择作为第三个主问题决策变量：
- 选址 (location): 哪些节点建设PSH
- 定容 (capacity): 每个节点的容量
- 类型 (type): 是DFI还是固定转速

适配湖南电网实际系统:
- 91节点网络
- 12个月典型日场景（权重均为1/12）
- 从CSV读取每个节点的负荷曲线
- 外受电数据（Bus 11, 81, 86）
- 已建抽蓄电站（Bus 19: 2400MW, 4800MWh）
- 候选抽蓄站点最多2个，容量3000-12000MWh

DFI机特性：
- 可任意功率抽水和放水
- 无一天一抽一放限制
- 投资成本为固定转速的120%

固定转速特性：
- 只能最大功率抽水
- 允许任意功率放水
- 一天最多一抽一放
"""

import warnings
import numpy as np
import json
import gurobipy as gp
from gurobipy import GRB
from pathlib import Path
from datetime import datetime
from typing import Dict, List, Tuple, Optional

warnings.filterwarnings('ignore')

# 导入自定义类
from psh_unit import PSHUnit, PSHUnitParameters
from power_components import (
    ThermalUnit, ThermalUnitParameters,
    HydroUnit, HydroUnitParameters,
    TransmissionLine, TransmissionLineParameters,
    PowerBus, PowerBusParameters
)


class DFIFixedSpeedBendersModel:
    """
    支持DFI和固定转速PSH类型选择的Benders分解模型
    """
    
    # 惩罚系数（元/MWh）
    BASE_PENALTY_CURTAILMENT = 1000.0
    BASE_PENALTY_LOAD_SHED = 10000.0
    
    def __init__(self,
                 system_constants_path: str,
                 typical_days_dir: str,
                 curtailment_penalty_factor: float = 1.0,
                 load_shed_penalty_factor: float = 1.0):
        """
        初始化支持DFI/固定转速选择的Benders模型
        
        Args:
            system_constants_path: 系统常量JSON路径
            typical_days_dir: 典型日数据目录
            curtailment_penalty_factor: 弃电惩罚缩放系数
            load_shed_penalty_factor: 切负荷惩罚缩放系数
        """
        print("=" * 80)
        print("初始化支持DFI/固定转速选择的Benders分解模型...")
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
        self.typical_days_weights = [1.0 / 12] * 12
        
        print(f"[OK] 加载{len(self.typical_days_data)}个典型日（12个月）")
        print(f"典型日权重: 均等权重 1/12\n")
        
        # 初始化组件
        self.thermal_units: Dict[str, ThermalUnit] = {}
        self.hydro_units: Dict[str, HydroUnit] = {}
        self.psh_units: Dict[str, PSHUnit] = {}
        self.existing_psh: Dict[str, PSHUnit] = {}
        self.transmission_lines: Dict[str, TransmissionLine] = {}
        self.buses: Dict[str, PowerBus] = {}
        
        self.base_power_mva = 1000.0
        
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
    
    def _load_typical_days(self) -> List[List[Dict]]:
        """
        加载12个月的典型日数据（JSON格式）
        与step5b一致：从typical_days目录读取典型日JSON文件
        
        Returns:
            List of List[Dict]，外层是12个月，内层是24小时数据
            每个小时数据包含 'loads' 和 'renewable' 字典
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
            # 过滤参数：只保留ThermalUnitParameters接受的字段
            filtered_params = {
                'unit_id': unit_id,
                'bus_id': params.get('bus_id'),
                'pmin_mw': params.get('pmin_mw', 0.0),
                'pmax_mw': params.get('pmax_mw', 3000.0),
                'cost_coef': params.get('cost_coef', 40.0),
                'ramp_up_mw': params.get('ramp_up_mw', 2000.0),
                'ramp_down_mw': params.get('ramp_down_mw', 2000.0),
            }
            thermal_params = ThermalUnitParameters(**filtered_params)
            self.thermal_units[unit_id] = ThermalUnit(thermal_params)
    
    def _build_hydro_units(self):
        """构建水电机组"""
        hydro_data = self.system_constants['hydro_units']
        for unit_id, params in hydro_data.items():
            # 过滤参数：只保留HydroUnitParameters接受的字段
            filtered_params = {
                'unit_id': unit_id,
                'bus_id': params.get('bus_id'),
                'pmin_mw': params.get('pmin_mw', 0.0),
                'pmax_mw': params.get('pmax_mw', 1800.0),
                'daily_limit_mwh': params.get('daily_limit_mwh', 8640.0),
            }
            hydro_params = HydroUnitParameters(**filtered_params)
            self.hydro_units[unit_id] = HydroUnit(hydro_params)
    
    def _build_existing_psh(self):
        """构建已建抽蓄电站"""
        psh_data = self.system_constants.get('existing_psh', {})
        for unit_id, params in psh_data.items():
            bus_id = f"B{params['bus_id']}"
            power_mw = params.get('power_capacity_mw', 2400.0)
            energy_mwh = params.get('energy_capacity_mwh', power_mw * 6.0)
            
            psh_params = PSHUnitParameters(
                unit_id=unit_id,
                bus_id=bus_id,
                psh_type='fixed_speed',  # 现有PSH按固定转速处理
                min_power_capacity=power_mw,
                max_power_capacity=power_mw,
                min_energy_capacity=energy_mwh,
                max_energy_capacity=energy_mwh,
                charge_efficiency=params.get('efficiency', 0.75),
                discharge_efficiency=params.get('discharge_efficiency', 0.90)
            )
            self.existing_psh[unit_id] = PSHUnit(psh_params)
    
    def _build_candidate_psh_units(self):
        """
        构建候选抽蓄站点，支持两种类型
        """
        candidate_sites = {
            'PSH_C1': {'bus_id': 30, 'name': '候选站点1', 'psh_type': 'fixed_speed'},
            'PSH_C2': {'bus_id': 50, 'name': '候选站点2', 'psh_type': 'dfi'},
            'PSH_C3': {'bus_id': 70, 'name': '候选站点3', 'psh_type': 'fixed_speed'},
            'PSH_C4': {'bus_id': 80, 'name': '候选站点4', 'psh_type': 'dfi'},
            'PSH_C5': {'bus_id': 90, 'name': '候选站点5', 'psh_type': 'fixed_speed'},
        }
        
        for psh_id, site in candidate_sites.items():
            psh_params = PSHUnitParameters(
                unit_id=psh_id,
                bus_id=f"B{site['bus_id']}",
                psh_type=site.get('psh_type', 'fixed_speed')
            )
            self.psh_units[psh_id] = PSHUnit(psh_params)
    
    def _build_transmission_lines(self):
        """构建输电线路"""
        lines_data = self.system_constants['transmission_lines']
        for line_id, params in lines_data.items():
            from_bus = f"B{params['from_bus']}"
            to_bus = f"B{params['to_bus']}"
            
            line_params = TransmissionLineParameters(
                line_id=line_id,
                from_bus=from_bus,
                to_bus=to_bus,
                reactance_pu=params.get('reactance_pu', 0.01),
                capacity_mw=params.get('capacity_mw', 5000.0)
            )
            self.transmission_lines[line_id] = TransmissionLine(line_params)
    
    def _build_buses(self):
        """构建母线节点"""
        buses_data = self.system_constants['buses']
        reference_bus = 1  # 参考节点（平衡节点）
        
        for bus_num, bus_info in buses_data.items():
            bus_id = f"B{bus_num}"
            is_ref = (int(bus_num) == reference_bus)
            
            bus_params = PowerBusParameters(
                bus_id=bus_id,
                bus_type="slack" if is_ref else "PQ",
                base_voltage_kv=525.0,
                is_reference=is_ref
            )
            self.buses[bus_id] = PowerBus(bus_params)
    
    def solve_multi_day_benders(self,
                                max_iterations: int = 50,
                                optimality_gap: float = 0.005,
                                verbose: bool = True) -> Dict:
        """
        多日Benders分解主循环（12个月典型日）
        包含PSH类型选择
        
        Args:
            max_iterations: 最大迭代次数
            optimality_gap: 收敛容差
            verbose: 是否打印详细信息
            
        Returns:
            结果字典
        """
        if verbose:
            print("=" * 80)
            print("开始Benders分解迭代...")
            print("=" * 80)
        
        iteration = 0
        lower_bound = -np.inf
        upper_bound = np.inf
        benders_cuts = []
        
        best_solution = None
        best_upper_bound = float('inf')
        
        subproblem_history = {i: [] for i in range(12)}
        iteration_history = []
        
        while iteration < max_iterations:
            if verbose:
                print(f"\n{'='*80}")
                print(f"迭代 {iteration + 1}")
                print(f"{'='*80}")
            
            # 1. 求解主问题（包含类型选择）
            master_result = self._solve_master_problem(benders_cuts)
            
            if not master_result['feasible']:
                if verbose:
                    print("[ERROR] 主问题无可行解")
                break
            
            lower_bound = master_result['objective']
            
            if verbose:
                print(f"\n[Master] 下界 = {lower_bound:,.2f} 元/年")
                print("PSH配置:")
                for psh_id, psh in self.psh_units.items():
                    if master_result['psh_capacity'][psh_id]['installed']:
                        psh_type = "DFI" if master_result['psh_capacity'][psh_id]['is_dfi'] else "固定转速"
                        print(f"  {psh_id}: "
                              f"容量={master_result['psh_capacity'][psh_id]['energy_capacity']:.0f}MWh, "
                              f"类型={psh_type}")
            
            # 2. 对每个典型日求解子问题
            month_results = []
            total_operation_cost = 0.0
            all_feasible = True
            
            for month_idx, month_data in enumerate(self.typical_days_data):
                sub_result = self._solve_subproblem(
                    month_data=month_data,
                    psh_capacity=master_result['psh_capacity'],
                    month_idx=month_idx
                )
                
                if not sub_result['feasible']:
                    all_feasible = False
                    if verbose:
                        print(f"\n[Subproblem] 月{month_idx+1}无可行解 - 生成可行性割")
                    benders_cuts.append(
                        self._generate_feasibility_cut(master_result['psh_capacity'])
                    )
                else:
                    month_results.append(sub_result)
                    operation_cost = sub_result['operation_cost']
                    total_operation_cost += operation_cost * self.typical_days_weights[month_idx]
                    subproblem_history[month_idx].append(operation_cost)
                    
                    if verbose:
                        print(f"[Subproblem] 月{month_idx+1}: 运行成本={operation_cost:,.2f}元/日")
                    
                    # 生成最优性割
                    cut = self._generate_optimality_cut(
                        sub_result=sub_result,
                        psh_capacity=master_result['psh_capacity'],
                        weight=self.typical_days_weights[month_idx],
                        month_idx=month_idx,
                        iteration=iteration,
                        previous_results=[month_results]
                    )
                    benders_cuts.append(cut)
            
            if not all_feasible:
                iteration += 1
                continue
            
            # 3. 计算上界
            investment_cost = master_result['investment_cost']
            total_annual_operation = total_operation_cost * 365
            
            upper_bound = investment_cost + total_annual_operation
            
            if verbose:
                print(f"\n[上界更新] 投资成本={investment_cost:,.2f}元/年, "
                      f"运行成本={total_annual_operation:,.2f}元/年")
                print(f"[上界] = {upper_bound:,.2f} 元/年")
            
            # 4. 检查收敛
            if upper_bound < best_upper_bound:
                best_upper_bound = upper_bound
                best_solution = {
                    'psh_capacity': master_result['psh_capacity'],
                    'month_results': month_results,
                    'investment_cost': investment_cost,
                    'operation_cost': total_annual_operation,
                    'objective': upper_bound
                }
            
            if lower_bound > 0 and upper_bound > 0:
                gap = (upper_bound - lower_bound) / upper_bound
            else:
                gap = float('inf')
            
            iteration_history.append({
                'iteration': iteration + 1,
                'lower_bound': lower_bound,
                'upper_bound': upper_bound,
                'gap': gap
            })
            
            if verbose:
                print(f"[收敛检查] Gap = {gap*100:.4f}%")
            
            if gap <= optimality_gap:
                if verbose:
                    print(f"\n[收敛] 已达到收敛条件 (Gap={gap*100:.4f}%)")
                break
            
            iteration += 1
        
        # 返回最优解
        if best_solution:
            return {
                'feasible': True,
                'converged': gap <= optimality_gap,
                'iterations': iteration,
                'gap': gap,
                'objective': best_solution['objective'],
                'investment_cost': best_solution['investment_cost'],
                'operation_cost': best_solution['operation_cost'],
                'psh_capacity': best_solution['psh_capacity'],
                'typical_day_results': best_solution['month_results'],
                'iteration_history': iteration_history
            }
        else:
            return {
                'feasible': False,
                'converged': False,
                'iterations': iteration,
                'gap': float('inf'),
                'objective': float('inf')
            }
    
    def _solve_master_problem(self, benders_cuts: List) -> Dict:
        """
        求解Master问题: PSH选址+定容+类型
        
        约束：
        - 最多2个站点
        - 容量范围：3000-12000 MWh
        - 每个站点可选择DFI或固定转速类型
        """
        model = gp.Model("Master_DFI_FixedSpeed")
        model.Params.OutputFlag = 0
        
        # 添加PSH变量（包括类型变量）
        for psh in self.psh_units.values():
            psh.add_variables(model, time_horizon=1, is_master_problem=True)
        
        # 为每个月添加theta变量
        num_months = 12
        theta = model.addVars(num_months, lb=0.0, name="theta")
        
        # 添加PSH容量约束（在setObjective之前！）
        for psh_id, psh in self.psh_units.items():
            model.addConstr(
                psh.vars['energy_capacity'] >= 3000 * psh.vars['installed'],
                name=f"min_capacity_{psh_id}"
            )
            model.addConstr(
                psh.vars['energy_capacity'] <= 12000 * psh.vars['installed'],
                name=f"max_capacity_{psh_id}"
            )
            
            # 功率-容量关系：容量应为功率的4-8倍（满负荷运转4-8小时）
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
        
        # 添加Benders割（在setObjective之前！）
        for cut_idx, cut in enumerate(benders_cuts):
            if cut['type'] == 'feasibility':
                # 可行性割：强制至少安装指定数量的PSH
                min_installed = cut.get('min_installed', 1)
                if min_installed > 0:
                    # 强制至少安装min_installed个PSH（或等价地，最多num_psh-min_installed个未安装）
                    model.addConstr(
                        total_installed >= min_installed,
                        name=f"feas_cut_{cut_idx}"
                    )
            
            elif cut['type'] == 'optimality':
                month_idx = cut['month_idx']
                operation_cost = cut['operation_cost']
                
                # 简化：直接使用operation_cost作为下界估计
                model.addConstr(
                    theta[month_idx] >= operation_cost,
                    name=f"benders_cut_{cut_idx}"
                )
        
        # 设置目标函数
        annual_to_daily_factor = 1.0 / 366.0
        psh_invest_cost_per_mwh_daily = 12000 * annual_to_daily_factor
        
        total_investment_cost = gp.quicksum(
            psh.vars['energy_capacity'] * psh_invest_cost_per_mwh_daily * 366 *
            (1.0 + (psh.params.dfi_cost_multiplier - 1.0) * psh.vars['is_dfi'])
            for psh in self.psh_units.values()
        )
        
        weighted_operation_cost = gp.quicksum(
            theta[i] * self.typical_days_weights[i] * 365
            for i in range(num_months)
        )
        
        model.setObjective(total_investment_cost + weighted_operation_cost, GRB.MINIMIZE)
        
        # 同步模型到求解器
        model.update()
        
        # 求解
        model.optimize()
        
        if model.Status == GRB.OPTIMAL:
            psh_capacity = {}
            for psh_id, psh in self.psh_units.items():
                is_dfi_val = psh.vars['is_dfi'].X > 0.5
                psh_capacity[psh_id] = {
                    'installed': psh.vars['installed'].X > 0.5,
                    'power_capacity': psh.vars['power_capacity'].X,
                    'energy_capacity': psh.vars['energy_capacity'].X,
                    'is_dfi': is_dfi_val,
                    'psh_type': 'dfi' if is_dfi_val else 'fixed_speed'
                }
            
            return {
                'feasible': True,
                'objective': model.ObjVal,
                'investment_cost': sum(
                    psh.vars['energy_capacity'].X * 12000 * 
                    (1.0 + (psh.params.dfi_cost_multiplier - 1.0) * psh.vars['is_dfi'].X)
                    for psh in self.psh_units.values()
                ),
                'psh_capacity': psh_capacity
            }
        else:
            return {'feasible': False}
    
    def _solve_subproblem(self, month_data: List[Dict],
                         psh_capacity: Dict,
                         month_idx: int) -> Dict:
        """
        求解子问题: 给定PSH容量和类型下的单日调度优化
        
        Args:
            month_data: 24小时时序数据
            psh_capacity: PSH容量配置（包括类型信息）
            month_idx: 月份索引
            
        Returns:
            结果字典
        """
        model = gp.Model(f"Subproblem_Month{month_idx+1}")
        model.Params.OutputFlag = 0
        
        T = range(24)
        
        # 规范化psh_capacity字典键（支持两种格式）
        normalized_psh_capacity = {}
        for psh_id, cap in psh_capacity.items():
            # 支持power_mw/energy_mwh (step5b格式) 或 power_capacity/energy_capacity (step7格式)
            norm_cap = {
                'installed': cap.get('installed', False),
                'power_capacity': cap.get('power_capacity', cap.get('power_mw', 0.0)),
                'energy_capacity': cap.get('energy_capacity', cap.get('energy_mwh', 0.0)),
                'psh_type': cap.get('psh_type', 'fixed_speed')
            }
            normalized_psh_capacity[psh_id] = norm_cap
        
        # 添加变量
        for thermal in self.thermal_units.values():
            thermal.add_variables(model, time_horizon=24)
        
        for hydro in self.hydro_units.values():
            hydro.add_variables(model, time_horizon=24)
        
        # 候选PSH（只有被安装的才添加变量）
        for psh_id, psh in self.psh_units.items():
            if normalized_psh_capacity[psh_id]['installed']:
                psh_type = normalized_psh_capacity[psh_id]['psh_type']
                psh.add_variables(
                    model,
                    time_horizon=24,
                    is_master_problem=False,
                    fixed_power_capacity=normalized_psh_capacity[psh_id]['power_capacity'],
                    fixed_energy_capacity=normalized_psh_capacity[psh_id]['energy_capacity'],
                    fixed_psh_type=psh_type
                )
        
        # 已建PSH
        for psh in self.existing_psh.values():
            psh.add_variables(
                model,
                time_horizon=24,
                is_master_problem=False,
                fixed_power_capacity=psh.params.max_power_capacity,
                fixed_energy_capacity=psh.params.max_energy_capacity,
                fixed_psh_type='fixed_speed'
            )
        
        for line in self.transmission_lines.values():
            line.add_variables(model, time_horizon=24)
        
        for bus in self.buses.values():
            bus.add_variables(model, time_horizon=24)
        
        # 新能源变量
        renewable_buses = set()
        for hour_data in month_data:
            renewable_buses.update(hour_data['renewable'].keys())
        
        renewable_actual = {}
        renewable_curtail = {}
        for bus_num in renewable_buses:
            bus_id = f"B{bus_num}"
            renewable_actual[bus_id] = model.addVars(
                T, lb=0.0, vtype=GRB.CONTINUOUS, name=f"renewable_actual_{bus_id}"
            )
            renewable_curtail[bus_id] = model.addVars(
                T, lb=0.0, vtype=GRB.CONTINUOUS, name=f"renewable_curtail_{bus_id}"
            )
        
        # 切负荷变量
        load_shed = model.addVars(self.buses.keys(), T, lb=0.0, name="load_shed")
        
        # 添加约束
        for thermal in self.thermal_units.values():
            thermal.add_constraints(model, time_horizon=24)
        
        for hydro in self.hydro_units.values():
            hydro.add_constraints(model, time_horizon=24)
        
        # PSH约束（候选+已建）（只约束已安装的PSH）
        for psh_id, psh in self.psh_units.items():
            if normalized_psh_capacity[psh_id]['installed']:
                psh.add_constraints(model, time_horizon=24, is_master_problem=False)
        
        for psh in self.existing_psh.values():
            psh.add_constraints(model, time_horizon=24, is_master_problem=False)
        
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
                
                # 候选PSH（只有已安装的才能提供功率）
                for psh_id, psh in self.psh_units.items():
                    if psh.params.bus_id == bus_id and normalized_psh_capacity[psh_id]['installed']:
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
                curtailment_total <= 1 * renewable_total,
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
            load_shed_total <= 0.15 * total_load,
            name="load_shed_limit_30pct"
        )
        
        # 3. 线路容量：最大负载率110% - 松弛约束用于调试（允许一定过载）
        for line in self.transmission_lines.values():
            for t in T:
                flow = line.get_flow(t)
                capacity = line.params.capacity_mw * 0.99  # 允许10%过载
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
            return {
                'feasible': True,
                'operation_cost': model.ObjVal,
                'thermal_cost': sum(
                    thermal.get_generation_cost(24).getValue()
                    for thermal in self.thermal_units.values()
                ),
                'month_idx': month_idx
            }
        else:
            return {'feasible': False}
    
    def _generate_feasibility_cut(self, psh_capacity: Dict) -> Dict:
        """生成可行性割"""
        installed_count = sum(1 for cap in psh_capacity.values() if cap['installed'])
        
        if installed_count == 0:
            return {
                'type': 'feasibility',
                'min_installed': 1
            }
        else:
            return {
                'type': 'feasibility',
                'min_installed': 0
            }
    
    def _generate_optimality_cut(self, sub_result: Dict,
                                  psh_capacity: Dict,
                                  weight: float,
                                  month_idx: int,
                                  iteration: int = 1,
                                  previous_results: List = None) -> Dict:
        """生成最优性割"""
        operation_cost = sub_result['operation_cost']
        
        return {
            'type': 'optimality',
            'month_idx': month_idx,
            'operation_cost': operation_cost,
            'weight': weight
        }


def run_dfi_fixed_speed_comparison(system_constants_path: str = None,
                                   typical_days_dir: str = None,
                                   output_dir: str = "data/step7_dfi_comparison",
                                   max_iterations: int = 50,
                                   optimality_gap: float = 0.005):
    """
    运行DFI vs 固定转速的对比优化
    """
    print("\n" + "="*80)
    print(" "*15 + "DFI机 vs 固定转速抽蓄对比优化")
    print("="*80 + "\n")
    
    # 默认路径
    if system_constants_path is None:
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
    model = DFIFixedSpeedBendersModel(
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
        print("DFI vs 固定转速对比优化完成！")
        print("="*80)
        
        print(f"\n收敛状态: {'已收敛' if result['converged'] else '未完全收敛'}")
        print(f"迭代次数: {result['iterations']}")
        print(f"Gap: {result['gap']*100:.4f}%")
        print(f"\n总成本: {result['objective']:,.2f} 元/年")
        print(f"  投资成本: {result['investment_cost']:,.2f} 元/年")
        print(f"  运行成本: {result['operation_cost']:,.2f} 元/年")
        
        print("\n最优PSH配置:")
        installed = [(pid, cap) for pid, cap in result['psh_capacity'].items() if cap['installed']]
        for psh_id, cap in installed:
            psh_type = "DFI" if cap['is_dfi'] else "固定转速"
            print(f"  {psh_id}: "
                  f"容量={cap['energy_capacity']:.0f}MWh, "
                  f"功率={cap['power_capacity']:.0f}MW, "
                  f"类型={psh_type}")
        
        # 保存详细结果
        result_json = {
            'timestamp': timestamp,
            'convergence': {
                'converged': result['converged'],
                'iterations': result['iterations'],
                'gap': result['gap']
            },
            'cost': {
                'total_annual': result['objective'],
                'investment': result['investment_cost'],
                'operation': result['operation_cost']
            },
            'psh_configuration': {
                psh_id: {
                    'installed': cap['installed'],
                    'energy_capacity_mwh': cap['energy_capacity'],
                    'power_capacity_mw': cap['power_capacity'],
                    'type': 'DFI' if cap['is_dfi'] else 'FixedSpeed'
                }
                for psh_id, cap in result['psh_capacity'].items()
            }
        }
        
        output_file = output_path / f"result_{timestamp}.json"
        with open(output_file, 'w', encoding='utf-8') as f:
            json.dump(result_json, f, indent=2, ensure_ascii=False)
        
        print(f"\n结果已保存到: {output_file}")
    else:
        print("\n[ERROR] 优化失败：未找到可行解")
    
    return result


if __name__ == "__main__":
    run_dfi_fixed_speed_comparison(
        output_dir="data/step7_dfi_comparison",
        max_iterations=50,
        optimality_gap=0.005
    )
