"""
电力系统基础设施类
Power System Infrastructure Components

包含:
- ThermalUnit: 火电机组
- HydroUnit: 水电机组
- TransmissionLine: 输电线路
- PowerBus: 母线/节点
"""

from dataclasses import dataclass
from typing import Optional, Dict, Any
import gurobipy as gp
from gurobipy import GRB


@dataclass
class ThermalUnitParameters:
    """火电机组参数"""
    unit_id: str  # 机组ID (如 "G1", "G2")
    bus_id: str  # 所在节点
    pmin_mw: float = 0.0  # 最小出力 (MW)
    pmax_mw: float = 3000.0  # 最大出力 (MW)
    cost_coef: float = 40.0  # 发电成本系数 (元/MWh)
    ramp_up_mw: float = 2000.0  # 上爬坡速率 (MW/h)
    ramp_down_mw: float = 2000.0  # 下爬坡速率 (MW/h)
    startup_cost: float = 0.0  # 启动成本 (元)
    shutdown_cost: float = 0.0  # 停机成本 (元)
    min_up_time: int = 0  # 最小运行时间 (小时)
    min_down_time: int = 0  # 最小停机时间 (小时)


class ThermalUnit:
    """
    火电机组类
    
    职责:
    - 创建出力变量
    - 添加容量约束、爬坡约束
    - 计算发电成本
    """
    
    def __init__(self, params: ThermalUnitParameters):
        self.params = params
        self.vars: Dict[str, Any] = {}
        
    def add_variables(self, model: gp.Model, time_horizon: int):
        """添加决策变量"""
        uid = self.params.unit_id
        T = range(time_horizon)
        
        # 出力变量
        self.vars['power'] = model.addVars(
            T, lb=0.0, ub=self.params.pmax_mw,
            vtype=GRB.CONTINUOUS, name=f"P_thermal_{uid}"
        )
        
        # 可选: 开关状态变量(如果需要最小运行时间约束)
        if self.params.min_up_time > 0 or self.params.min_down_time > 0:
            self.vars['commitment'] = model.addVars(
                T, vtype=GRB.BINARY, name=f"u_thermal_{uid}"
            )
            
    def add_constraints(self, model: gp.Model, time_horizon: int):
        """添加运行约束"""
        uid = self.params.unit_id
        T = range(time_horizon)
        P = self.vars['power']
        
        # 1. 容量约束
        for t in T:
            if 'commitment' in self.vars:
                u = self.vars['commitment'][t]
                model.addConstr(
                    P[t] >= self.params.pmin_mw * u,
                    name=f"thermal_pmin_{uid}_t{t}"
                )
                model.addConstr(
                    P[t] <= self.params.pmax_mw * u,
                    name=f"thermal_pmax_{uid}_t{t}"
                )
            else:
                model.addConstr(
                    P[t] <= self.params.pmax_mw,
                    name=f"thermal_pmax_{uid}_t{t}"
                )
        
        # 2. 爬坡约束
        for t in range(1, time_horizon):
            model.addConstr(
                P[t] - P[t-1] <= self.params.ramp_up_mw,
                name=f"thermal_ramp_up_{uid}_t{t}"
            )
            model.addConstr(
                P[t-1] - P[t] <= self.params.ramp_down_mw,
                name=f"thermal_ramp_down_{uid}_t{t}"
            )
            
    def get_generation_cost(self, time_horizon: int) -> gp.LinExpr:
        """计算发电成本"""
        T = range(time_horizon)
        P = self.vars['power']
        c = self.params.cost_coef
        
        return gp.quicksum(P[t] * c for t in T)
    
    def get_power(self, t: int) -> gp.Var:
        """获取t时刻出力"""
        return self.vars['power'][t]


@dataclass
class HydroUnitParameters:
    """水电机组参数"""
    unit_id: str
    bus_id: str
    pmin_mw: float = 0.0
    pmax_mw: float = 1800.0
    daily_limit_mwh: float = 8640.0  # 日发电量上限
    ramp_up_mw: float = 9999.0  # 通常水电爬坡很快
    ramp_down_mw: float = 9999.0
    generation_cost: float = 0.0  # 水电成本通常为0


class HydroUnit:
    """
    水电机组类
    
    关键约束: 日发电量限制
    """
    
    def __init__(self, params: HydroUnitParameters):
        self.params = params
        self.vars: Dict[str, Any] = {}
        
    def add_variables(self, model: gp.Model, time_horizon: int):
        """添加决策变量"""
        uid = self.params.unit_id
        T = range(time_horizon)
        
        self.vars['power'] = model.addVars(
            T, lb=0.0, ub=self.params.pmax_mw,
            vtype=GRB.CONTINUOUS, name=f"P_hydro_{uid}"
        )
        
    def add_constraints(self, model: gp.Model, time_horizon: int):
        """添加运行约束"""
        uid = self.params.unit_id
        T = range(time_horizon)
        P = self.vars['power']
        
        # 1. 日发电量限制
        model.addConstr(
            gp.quicksum(P[t] for t in T) <= self.params.daily_limit_mwh,
            name=f"hydro_daily_limit_{uid}"
        )
        
        # 2. 爬坡约束(如果不是无限大)
        if self.params.ramp_up_mw < 9000:
            for t in range(1, time_horizon):
                model.addConstr(
                    P[t] - P[t-1] <= self.params.ramp_up_mw,
                    name=f"hydro_ramp_up_{uid}_t{t}"
                )
                model.addConstr(
                    P[t-1] - P[t] <= self.params.ramp_down_mw,
                    name=f"hydro_ramp_down_{uid}_t{t}"
                )
                
    def get_generation_cost(self, time_horizon: int) -> gp.LinExpr:
        """计算发电成本(通常为0)"""
        T = range(time_horizon)
        P = self.vars['power']
        c = self.params.generation_cost
        
        return gp.quicksum(P[t] * c for t in T)
    
    def get_power(self, t: int) -> gp.Var:
        """获取t时刻出力"""
        return self.vars['power'][t]


@dataclass
class TransmissionLineParameters:
    """输电线路参数"""
    line_id: str
    from_bus: str
    to_bus: str
    reactance_pu: float
    capacity_mw: float
    susceptance_pu: Optional[float] = None  # 电纳 = 1/电抗
    
    def __post_init__(self):
        if self.susceptance_pu is None:
            self.susceptance_pu = 1.0 / self.reactance_pu


class TransmissionLine:
    """
    输电线路类
    
    用于DC潮流计算:
    P_ij = B_ij * (theta_i - theta_j)
    """
    
    def __init__(self, params: TransmissionLineParameters):
        self.params = params
        self.vars: Dict[str, Any] = {}
        
    def add_variables(self, model: gp.Model, time_horizon: int):
        """添加潮流变量"""
        lid = self.params.line_id
        T = range(time_horizon)
        
        # 线路潮流(正向为从from到to)
        self.vars['flow'] = model.addVars(
            T, lb=-self.params.capacity_mw, ub=self.params.capacity_mw,
            vtype=GRB.CONTINUOUS, name=f"P_flow_{lid}"
        )
        
    def add_flow_constraint(self, model: gp.Model, t: int, 
                           theta_from: gp.Var, theta_to: gp.Var, 
                           base_power_mva: float = 100.0):
        """
        添加DC潮流约束
        
        Args:
            model: Gurobi模型
            t: 时刻
            theta_from: 起点节点相角变量
            theta_to: 终点节点相角变量
            base_power_mva: 基准功率(MVA), 用于标幺值转换
        """
        lid = self.params.line_id
        B_pu = self.params.susceptance_pu
        P_flow = self.vars['flow'][t]
        
        # DC潮流方程: P[MW] = B[p.u.] * S_base[MVA] * (theta_i - theta_j)[rad]
        B_mw = B_pu * base_power_mva  # 转换为MW/rad
        model.addConstr(
            P_flow == B_mw * (theta_from - theta_to),
            name=f"dc_powerflow_{lid}_t{t}"
        )
        
    def get_flow(self, t: int) -> gp.Var:
        """获取t时刻潮流"""
        return self.vars['flow'][t]


@dataclass
class PowerBusParameters:
    """母线节点参数"""
    bus_id: str
    bus_type: str  # "slack", "PV", "PQ"
    base_voltage_kv: float = 220.0
    is_reference: bool = False  # 是否为参考节点


class PowerBus:
    """
    母线/节点类
    
    职责:
    - 管理节点相角变量
    - 汇总节点注入功率
    - 添加功率平衡约束
    """
    
    def __init__(self, params: PowerBusParameters):
        self.params = params
        self.vars: Dict[str, Any] = {}
        
    def add_variables(self, model: gp.Model, time_horizon: int):
        """添加节点相角变量"""
        bid = self.params.bus_id
        T = range(time_horizon)
        
        if self.params.is_reference:
            # 参考节点相角固定为0
            self.vars['theta'] = {t: 0.0 for t in T}
        else:
            # 其他节点相角自由
            self.vars['theta'] = model.addVars(
                T, lb=-gp.GRB.INFINITY, ub=gp.GRB.INFINITY,
                vtype=GRB.CONTINUOUS, name=f"theta_{bid}"
            )
            
    def add_power_balance_constraint(self, model: gp.Model, t: int,
                                     generation: gp.LinExpr,
                                     load: float,
                                     renewable: float = 0.0,
                                     renewable_curtailment: Optional[gp.Var] = None,
                                     net_flow: gp.LinExpr = 0.0):
        """
        添加节点功率平衡约束
        
        Args:
            model: Gurobi模型
            t: 时刻
            generation: 节点总发电量(包括火电、水电、储能放电等)
            load: 节点负荷 (MW)
            renewable: 节点可再生出力 (MW)
            renewable_curtailment: 可再生弃电变量
            net_flow: 节点净流出功率(流出-流入)
        """
        bid = self.params.bus_id
        
        if renewable_curtailment is not None:
            renewable_injection = renewable - renewable_curtailment
        else:
            renewable_injection = renewable
        
        # 功率平衡: 发电 + 可再生 = 负荷 + 净流出
        model.addConstr(
            generation + renewable_injection == load + net_flow,
            name=f"power_balance_{bid}_t{t}"
        )
        
    def get_theta(self, t: int):
        """获取t时刻相角"""
        return self.vars['theta'][t]
