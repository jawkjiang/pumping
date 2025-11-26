"""
抽水蓄能电站单元基类
Pumped Storage Hydroelectric Unit Base Class

支持多种PSH类型：
1. FixedSpeedPSH（固定转速）：只能以最大功率抽水，允许任意功率放水，一天一抽一放限制
2. DFIPSH（双馈）：允许任意功率抽水和放水，无一天一抽一放限制，投资成本为普通PSH的120%

设计原则:
- 使用dataclass简化参数管理
- 提供虚拟方法供子类重载(容量约束、运行约束等)
- 分离物理参数与决策变量
"""

from dataclasses import dataclass, field
from typing import Optional, Dict, Any, Literal
import gurobipy as gp
from gurobipy import GRB


@dataclass
class PSHUnitParameters:
    """抽蓄单元物理参数"""
    unit_id: str  # 单元ID (如 "PSH1", "PSH2")
    bus_id: str  # 所在节点ID (如 "B1", "B2")
    psh_type: Literal["fixed_speed", "dfi"] = "fixed_speed"  # PSH类型
    
    # 容量参数
    min_power_capacity: float = 0.0  # 最小装机容量 (MW)
    max_power_capacity: float = 3000.0  # 最大装机容量 (MW)
    min_energy_capacity: float = 0.0  # 最小储能容量 (MWh)
    max_energy_capacity: float = 12000.0  # 最大储能容量 (MWh)
    
    # 运行参数
    charge_efficiency: float = 0.75  # 抽水效率
    discharge_efficiency: float = 0.90  # 发电效率
    round_trip_efficiency: float = 0.675  # 往返效率 (0.75*0.90)
    
    # 爬坡参数
    ramp_rate: float = 1.0  # 爬坡速率 (标幺值/小时, 1.0表示无限制)
    
    # 成本参数（基础成本）
    power_investment_cost: float = 5000.0  # 功率投资成本 (元/kW)
    energy_investment_cost: float = 2000.0  # 储能投资成本 (元/kWh)
    operation_cost: float = 0.0  # 运行成本 (元/MWh)
    dfi_cost_multiplier: float = 1.2  # DFI机投资成本倍数（相对于固定转速）
    
    # 其他约束
    initial_soc: float = 0.5  # 初始SOC (标幺值)
    final_soc: Optional[float] = None  # 终止SOC (None表示不约束)
    soc_min: float = 0.1  # 最小SOC (标幺值)
    soc_max: float = 0.9  # 最大SOC (标幺值)


class PSHUnit:
    """
    抽水蓄能单元基类
    
    职责:
    1. 存储单元物理参数
    2. 创建Gurobi决策变量（包括PSH类型选择）
    3. 添加基础约束条件
    4. 提供虚拟方法供子类重载
    
    支持的PSH类型：
    - fixed_speed: 固定转速，只能最大功率抽水，一天一抽一放
    - dfi: 双馈，任意功率抽放，无一天一抽一放限制，成本为普通PSH的120%
    
    使用示例:
    >>> params = PSHUnitParameters(unit_id="PSH1", bus_id="B6", psh_type="dfi")
    >>> psh = PSHUnit(params)
    >>> psh.add_variables(model, time_horizon=24)
    >>> psh.add_constraints(model)
    """
    
    def __init__(self, params: PSHUnitParameters):
        self.params = params
        self.vars: Dict[str, Any] = {}  # 存储Gurobi变量引用
        
    def add_variables(self, model: gp.Model, time_horizon: int, 
                     is_master_problem: bool = True,
                     fixed_power_capacity: Optional[float] = None,
                     fixed_energy_capacity: Optional[float] = None,
                     fixed_psh_type: Optional[str] = None):
        """
        向模型添加决策变量
        
        Args:
            model: Gurobi模型
            time_horizon: 时间长度(小时数)
            is_master_problem: True=主问题(包含选址定容和类型), False=子问题(仅运行变量)
            fixed_power_capacity: 子问题中使用的固定功率容量
            fixed_energy_capacity: 子问题中使用的固定储能容量
            fixed_psh_type: 子问题中使用的固定PSH类型 ("fixed_speed" 或 "dfi")
        """
        uid = self.params.unit_id
        T = range(time_horizon)
        
        # 清空之前的变量引用(重要!)
        self.vars = {}
        
        # Master问题变量: 选址+定容+类型
        if is_master_problem:
            self.vars['installed'] = model.addVar(
                vtype=GRB.BINARY, name=f"installed_{uid}"
            )
            self.vars['power_capacity'] = model.addVar(
                lb=self.params.min_power_capacity,
                ub=self.params.max_power_capacity,
                vtype=GRB.CONTINUOUS,
                name=f"P_cap_{uid}"
            )
            self.vars['energy_capacity'] = model.addVar(
                lb=self.params.min_energy_capacity,
                ub=self.params.max_energy_capacity,
                vtype=GRB.CONTINUOUS,
                name=f"E_cap_{uid}"
            )
            # PSH类型选择变量
            # is_dfi = 1: DFI机类型（任意功率抽放，成本为普通PSH的120%）
            # is_dfi = 0: 固定转速类型（最大功率抽水，一天一抽一放）
            self.vars['is_dfi'] = model.addVar(
                vtype=GRB.BINARY, name=f"is_dfi_{uid}"
            )
        else:
            # 子问题: 存储固定容量值和类型
            self.vars['fixed_power_capacity'] = fixed_power_capacity or 0.0
            self.vars['fixed_energy_capacity'] = fixed_energy_capacity or 0.0
            self.vars['fixed_psh_type'] = fixed_psh_type or self.params.psh_type
        
        # Subproblem变量: 运行状态
        self.vars['charge'] = model.addVars(
            T, lb=0.0, vtype=GRB.CONTINUOUS, name=f"P_charge_{uid}"
        )
        self.vars['discharge'] = model.addVars(
            T, lb=0.0, vtype=GRB.CONTINUOUS, name=f"P_discharge_{uid}"
        )
        self.vars['soc'] = model.addVars(
            T, lb=0.0, ub=1.0, vtype=GRB.CONTINUOUS, name=f"SOC_{uid}"
        )
        
        # 辅助变量: 充放电状态(避免同时充放电)
        self.vars['charging_state'] = model.addVars(
            T, vtype=GRB.BINARY, name=f"u_charge_{uid}"
        )
        
    def add_constraints(self, model: gp.Model, time_horizon: int,
                       is_master_problem: bool = True):
        """
        添加基础约束条件
        
        可被子类重载以修改约束逻辑
        """
        uid = self.params.unit_id
        T = range(time_horizon)
        
        # 1. 容量约束
        if is_master_problem:
            self._add_capacity_constraints(model, T)
        
        # 2. 运行约束
        self._add_operation_constraints(model, T)
        
        # 3. 能量平衡约束
        self._add_energy_balance_constraints(model, T)
        
        # 4. SOC边界约束
        self._add_soc_constraints(model, T)
        
    def _add_capacity_constraints(self, model: gp.Model, T):
        """容量约束 (虚拟方法,可重载)"""
        uid = self.params.unit_id
        installed = self.vars['installed']
        P_cap = self.vars['power_capacity']
        E_cap = self.vars['energy_capacity']
        
        # 如果不安装,容量必须为0
        M = self.params.max_power_capacity
        model.addConstr(P_cap <= M * installed, name=f"cap_link_P_{uid}")
        
        M_e = self.params.max_energy_capacity
        model.addConstr(E_cap <= M_e * installed, name=f"cap_link_E_{uid}")
        
    def _add_operation_constraints(self, model: gp.Model, T):
        """
        运行约束: 充放电功率上限 (虚拟方法,可重载)
        
        支持两种PSH类型的约束：
        1. FixedSpeedPSH: 只能最大功率抽水，允许任意放水，一天一抽一放
        2. DFIPSH: 任意功率抽放，无一天一抽一放限制
        """
        uid = self.params.unit_id
        P_charge = self.vars['charge']
        P_discharge = self.vars['discharge']
        u_charge = self.vars['charging_state']
        
        # 确定PSH类型和容量
        if 'power_capacity' in self.vars:
            # Master问题：容量是变量
            P_cap = self.vars['power_capacity']
            # 检查是否支持类型选择（仅在显式添加is_dfi时）
            if 'is_dfi' in self.vars:
                is_dfi = self.vars['is_dfi']
                is_variable = True
            else:
                # 向后兼容step5b：使用固定类型
                is_variable = False
                psh_type = self.params.psh_type
        elif 'fixed_power_capacity' in self.vars:
            # Subproblem：容量固定，类型也固定
            P_cap = self.vars['fixed_power_capacity']
            psh_type = self.vars['fixed_psh_type']
            is_variable = False
        else:
            P_cap = self.params.max_power_capacity
            psh_type = self.params.psh_type
            is_variable = False
        
        # 根据PSH类型添加不同的约束
        if is_variable:
            # Master问题中，需要处理两种类型的约束（仅当支持类型选择时）
            self._add_operation_constraints_variable_type(model, T, P_cap, is_dfi)
        else:
            # Subproblem中或Master中（向后兼容），类型已知
            if psh_type == "dfi":
                self._add_operation_constraints_dfi(model, T, P_cap)
            else:  # fixed_speed
                self._add_operation_constraints_fixed_speed(model, T, P_cap)
    
    def _add_operation_constraints_variable_type(self, model: gp.Model, T, P_cap, is_dfi):
        """
        Master问题中的运行约束：根据is_dfi变量动态选择约束
        """
        uid = self.params.unit_id
        P_charge = self.vars['charge']
        P_discharge = self.vars['discharge']
        u_charge = self.vars['charging_state']
        
        # 大M值
        M_large = 100000
        
        for t in T:
            # ===== DFI约束: 任意功率抽放 =====
            # 如果is_dfi=1: 允许任意抽水和放电
            # 如果is_dfi=0: 执行固定转速约束
            
            # 抽水约束
            model.addConstr(
                P_charge[t] <= P_cap * u_charge[t] + M_large * is_dfi,
                name=f"charge_limit_dfi_or_fixed_{uid}_t{t}"
            )
            
            # ===== 固定转速约束: 最大功率抽水 =====
            # 如果is_dfi=0: 只能最大功率或0抽水
            model.addConstr(
                P_charge[t] >= (P_cap - 1e-3) * u_charge[t] - M_large * is_dfi,
                name=f"charge_min_fixed_speed_{uid}_t{t}"
            )
            model.addConstr(
                P_charge[t] <= P_cap * u_charge[t] + M_large * is_dfi,
                name=f"charge_max_fixed_speed_{uid}_t{t}"
            )
            
            # 放电约束（两种类型都相同）
            model.addConstr(
                P_discharge[t] <= P_cap * (1 - u_charge[t]),
                name=f"discharge_limit_{uid}_t{t}"
            )
    
    def _add_operation_constraints_dfi(self, model: gp.Model, T, P_cap):
        """
        DFI机运行约束：允许任意功率抽水和放水
        """
        uid = self.params.unit_id
        P_charge = self.vars['charge']
        P_discharge = self.vars['discharge']
        
        for t in T:
            # DFI允许任意功率抽水
            model.addConstr(
                P_charge[t] <= P_cap,
                name=f"charge_limit_dfi_{uid}_t{t}"
            )
            # DFI允许任意功率放电
            model.addConstr(
                P_discharge[t] <= P_cap,
                name=f"discharge_limit_dfi_{uid}_t{t}"
            )
            # DFI可以同时抽水和放电（不需要charging_state约束）
    
    def _add_operation_constraints_fixed_speed(self, model: gp.Model, T, P_cap):
        """
        固定转速PSH运行约束：只能最大功率抽水，任意功率放电，一天一抽一放
        """
        uid = self.params.unit_id
        P_charge = self.vars['charge']
        P_discharge = self.vars['discharge']
        u_charge = self.vars['charging_state']
        
        for t in T:
            # 固定转速：只能最大功率或0抽水
            model.addConstr(
                P_charge[t] >= (P_cap - 1e-3) * u_charge[t],
                name=f"charge_min_fixed_speed_{uid}_t{t}"
            )
            model.addConstr(
                P_charge[t] <= P_cap * u_charge[t],
                name=f"charge_max_fixed_speed_{uid}_t{t}"
            )
            
            # 放电约束
            model.addConstr(
                P_discharge[t] <= P_cap * (1 - u_charge[t]),
                name=f"discharge_limit_fixed_speed_{uid}_t{t}"
            )
        
        # 一天一抽一放限制：最多1小时抽水
        model.addConstr(
            gp.quicksum(u_charge[t] for t in T) <= 1,
            name=f"one_charge_per_day_{uid}"
        )
            
    def _add_energy_balance_constraints(self, model: gp.Model, T):
        """能量平衡约束 (虚拟方法,可重载)"""
        uid = self.params.unit_id
        P_charge = self.vars['charge']
        P_discharge = self.vars['discharge']
        SOC = self.vars['soc']
        
        if 'energy_capacity' in self.vars:
            E_cap = self.vars['energy_capacity']
            is_variable = True
        elif 'fixed_energy_capacity' in self.vars:
            E_cap = self.vars['fixed_energy_capacity']
            is_variable = False
        else:
            E_cap = self.params.max_energy_capacity
            is_variable = False
        
        eta_c = self.params.charge_efficiency
        eta_d = self.params.discharge_efficiency
        SOC_init = self.params.initial_soc
        
        for t in T:
            if t == 0:
                # 初始时刻
                if is_variable:
                    model.addConstr(
                        SOC[t] * E_cap == SOC_init * E_cap + 
                        eta_c * P_charge[t] - P_discharge[t] * eta_d,
                        name=f"energy_balance_{uid}_t{t}"
                    )
                else:
                    # E_cap是常数
                    model.addConstr(
                        SOC[t] == SOC_init + 
                        (eta_c * P_charge[t] - P_discharge[t] * eta_d) / (E_cap + 1e-6),
                        name=f"energy_balance_{uid}_t{t}"
                    )
            else:
                if is_variable:
                    model.addConstr(
                        SOC[t] * E_cap == SOC[t-1] * E_cap + 
                        eta_c * P_charge[t] - P_discharge[t] * eta_d,
                        name=f"energy_balance_{uid}_t{t}"
                    )
                else:
                    # E_cap是常数
                    model.addConstr(
                        SOC[t] == SOC[t-1] + 
                        (eta_c * P_charge[t] - P_discharge[t] * eta_d) / (E_cap + 1e-6),
                        name=f"energy_balance_{uid}_t{t}"
                    )
        
    def _add_soc_constraints(self, model: gp.Model, T):
        """SOC边界约束 (虚拟方法,可重载)"""
        uid = self.params.unit_id
        SOC = self.vars['soc']
        
        for t in T:
            model.addConstr(
                SOC[t] >= self.params.soc_min,
                name=f"soc_min_{uid}_t{t}"
            )
            model.addConstr(
                SOC[t] <= self.params.soc_max,
                name=f"soc_max_{uid}_t{t}"
            )
        
        # 终止SOC约束(如果指定)
        if self.params.final_soc is not None:
            model.addConstr(
                SOC[T[-1]] == self.params.final_soc,
                name=f"soc_final_{uid}"
            )
            
    def get_investment_cost(self) -> gp.LinExpr:
        """
        计算投资成本表达式
        
        DFI机成本 = 固定转速成本 * dfi_cost_multiplier
        
        Returns:
            Gurobi线性表达式
        """
        if 'power_capacity' not in self.vars:
            return 0.0
        
        P_cap = self.vars['power_capacity']
        E_cap = self.vars['energy_capacity']
        is_dfi = self.vars['is_dfi']
        
        c_P = self.params.power_investment_cost
        c_E = self.params.energy_investment_cost
        dfi_mult = self.params.dfi_cost_multiplier
        
        # 基础成本（固定转速）
        base_cost = P_cap * 1000 * c_P + E_cap * 1000 * c_E
        
        # DFI额外成本 = (dfi_mult - 1) * base_cost * is_dfi
        # 总成本 = base_cost * (1 + (dfi_mult - 1) * is_dfi)
        #       = base_cost + (dfi_mult - 1) * base_cost * is_dfi
        dfi_extra_cost = (dfi_mult - 1.0) * base_cost * is_dfi
        
        # 注意: kW转MW, kWh转MWh
        return base_cost + dfi_extra_cost
    
    def get_operation_cost(self, time_horizon: int) -> gp.LinExpr:
        """
        计算运行成本表达式
        
        Returns:
            Gurobi线性表达式: sum_t (P_charge + P_discharge) * c_op
        """
        T = range(time_horizon)
        P_charge = self.vars['charge']
        P_discharge = self.vars['discharge']
        c_op = self.params.operation_cost
        
        return gp.quicksum(
            (P_charge[t] + P_discharge[t]) * c_op for t in T
        )
    
    def get_net_injection(self, t: int) -> gp.LinExpr:
        """
        获取t时刻的净注入功率 (放电-充电)
        
        Args:
            t: 时刻索引
            
        Returns:
            Gurobi表达式: P_discharge[t] - P_charge[t]
        """
        return self.vars['discharge'][t] - self.vars['charge'][t]


# 示例: 子类可以重载约束
class AdvancedPSHUnit(PSHUnit):
    """
    高级抽蓄单元 (示例子类)
    
    可重载方法添加额外约束,例如:
    - 爬坡约束
    - 最小运行时间约束
    - 分段成本函数
    """
    
    def _add_operation_constraints(self, model: gp.Model, T):
        """重载: 添加爬坡约束"""
        # 先调用父类方法
        super()._add_operation_constraints(model, T)
        
        # 添加爬坡约束
        if self.params.ramp_rate < 1.0:
            uid = self.params.unit_id
            P_charge = self.vars['charge']
            P_discharge = self.vars['discharge']
            
            if 'power_capacity' in self.vars:
                P_cap = self.vars['power_capacity']
            else:
                P_cap = self.params.max_power_capacity
            
            ramp_limit = self.params.ramp_rate * P_cap
            
            for t in range(1, len(T)):
                # 充电爬坡
                model.addConstr(
                    P_charge[t] - P_charge[t-1] <= ramp_limit,
                    name=f"ramp_up_charge_{uid}_t{t}"
                )
                model.addConstr(
                    P_charge[t-1] - P_charge[t] <= ramp_limit,
                    name=f"ramp_down_charge_{uid}_t{t}"
                )
                # 放电爬坡
                model.addConstr(
                    P_discharge[t] - P_discharge[t-1] <= ramp_limit,
                    name=f"ramp_up_discharge_{uid}_t{t}"
                )
                model.addConstr(
                    P_discharge[t-1] - P_discharge[t] <= ramp_limit,
                    name=f"ramp_down_discharge_{uid}_t{t}"
                )
