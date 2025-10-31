"""
单场景抽水蓄能投资运行优化类
用于对单个典型日场景进行抽水蓄能投资决策和运行调度优化
"""

from pyomo.environ import *
import pandas as pd
import numpy as np


class PSHOptimizer:
    """抽水蓄能单场景优化器"""
    
    def __init__(self, scenario_day_index=None):
        """
        初始化优化器
        
        Parameters:
        scenario_day_index: int, 场景对应的天数索引（0-365），如果为None则使用默认输入数据
        """
        self.scenario_day_index = scenario_day_index
        self.model = None
        self.solved = False
        
        # 常数定义
        self.ANNUAL_TO_DAILY_FACTOR = 1/366  # 年化成本折算到日
        self.PSH_INITIAL_LEVEL_RATIO = 0.5  # 初始水位为库容的50%
        
    def build_model(self):
        """构建优化模型"""
        self.model = ConcreteModel()
        
        # 1. 定义集合
        self._define_sets()
        
        # 2. 读取输入参数
        self._load_parameters()
        
        # 3. 加载场景数据
        self._load_scenario_data()
        
        # 4. 定义变量
        self._define_variables()
        
        # 5. 构建约束
        self._build_constraints()
        
        # 6. 定义目标函数
        self._define_objective()
        
        print(f"模型构建完成 - 场景天数: {self.scenario_day_index}")
        
    def _define_sets(self):
        """定义集合"""
        m = self.model
        
        m.T   = Set(initialize=[f'T{i+1}' for i in range(24)], doc='Number of Hours')
        m.I   = Set(initialize=[f'G{i+1}' for i in range(4)], doc='Number of Generators')
        m.H   = Set(initialize=[f'H{i+1}' for i in range(2)], doc='Number of Hydro units')
        m.LD  = Set(initialize=[f'L{i+1}' for i in range(2)], doc='Number of Loads')
        m.PV  = Set(initialize=[f'PV{i+1}' for i in range(1)], doc='Number of PV units')
        m.WT  = Set(initialize=[f'WT{i+1}' for i in range(1)], doc='Number of Wind Turbines')
        m.BUS = Set(initialize=[f'B{i+1}' for i in range(6)], doc='Number of Buses')
        
        # 创建NODE集合作为BUS的别名
        alias_set = Set(initialize=m.BUS)
        m.add_component('NODE', alias_set)
        
    def _load_parameters(self):
        """读取参数数据"""
        m = self.model
        
        # 基准功率
        m.Sbase = Param(initialize=1000, doc='Base Power')
        
        # 抽水蓄能系统参数
        m.PSH_InvestCost_per_MWh = Param(initialize=12000 * self.ANNUAL_TO_DAILY_FACTOR, 
                                       doc='PSH Investment Cost per MWh (Daily)')
        m.PSH_Max_Capacity = Param(initialize=40000, doc='Maximum PSH Capacity (MWh)')
        m.PSH_Power_Ratio = Param(initialize=0.125, doc='P_max = Capacity * Ratio (8-hour storage)')
        m.PSH_Min_Capacity = Param(initialize=4000, doc='Minimum PSH Capacity (MWh)')
        m.ETA_PUMP = Param(initialize=0.85, doc='Pumping Efficiency')
        
        # 发电机参数
        self._load_generator_data()
        
        # 水电参数
        self._load_hydro_data()
        
        # 负荷、光伏、风电基准容量
        self._load_base_capacities()
        
        # 网络连接矩阵
        self._load_network_data()
        
    def _load_generator_data(self):
        """加载发电机数据"""
        m = self.model
        
        excel_file = 'PSP_Input.xlsx'
        df = pd.read_excel(excel_file, sheet_name='GENDATA', index_col=0)
        df.index = df.index.str.strip()
        
        data = {
            'B'    : df['B'].to_dict(),
            'RU'   : df['RU'].to_dict(),
            'RD'   : df['RD'].to_dict(),
            'Pmin' : df['PMIN'].to_dict(),
            'Pmax' : df['PMAX'].to_dict(),
        }
        
        m.B    = Param(m.I, initialize=data['B'])
        m.RU   = Param(m.I, initialize=data['RU'])
        m.RD   = Param(m.I, initialize=data['RD'])
        m.Pmin = Param(m.I, initialize=data['Pmin'])
        m.Pmax = Param(m.I, initialize=data['Pmax'])
        
    def _load_hydro_data(self):
        """加载水电数据"""
        m = self.model
        
        excel_file = 'PSP_Input.xlsx'
        df_hyd = pd.read_excel(excel_file, sheet_name='HYDDATA', index_col=0)
        df_hyd.index = df_hyd.index.str.strip()
        
        hyd_data = {
            'B_hyd'    : df_hyd['B'].to_dict(),
            'RU_hyd'   : df_hyd['RU'].to_dict(),
            'RD_hyd'   : df_hyd['RD'].to_dict(),
            'Pmin_hyd' : df_hyd['PMIN'].to_dict(),
            'Pmax_hyd' : df_hyd['PMAX'].to_dict(),
        }
        
        m.B_hyd    = Param(m.H, initialize=hyd_data['B_hyd'])
        m.RU_hyd   = Param(m.H, initialize=hyd_data['RU_hyd'])
        m.RD_hyd   = Param(m.H, initialize=hyd_data['RD_hyd'])
        m.Pmin_hyd = Param(m.H, initialize=hyd_data['Pmin_hyd'])
        m.Pmax_hyd = Param(m.H, initialize=hyd_data['Pmax_hyd'])
        
        # 水电日发电量上限
        hyd_daily_limit_data = {}
        for h in m.H:
            hyd_daily_limit_data[h] = df_hyd.loc[h, 'B']
        m.Hyd_Daily_Limit = Param(m.H, initialize=hyd_daily_limit_data, 
                                doc='Daily hydro generation limit (MWh)')
        
    def _load_base_capacities(self):
        """加载基准容量数据"""
        m = self.model
        
        # 负荷基准
        busdata_dict = {
            'L1': 0.5,
            'L2': 0.5,
        }
        m.LoadMW = Param(m.LD, initialize=busdata_dict, mutable=True)
        
        # 光伏基准容量
        pvdata_dict = {
            'PV1': 1.0,  # 1 MW PV capacity
        }
        m.PVMW = Param(m.PV, initialize=pvdata_dict, mutable=True)
        
        # 风电基准容量
        wtdata_dict = {
            'WT1': 1.0,  # 1 MW Wind Turbine capacity
        }
        m.WTMW = Param(m.WT, initialize=wtdata_dict, mutable=True)
        
    def _load_scenario_data(self):
        """加载场景时序数据"""
        m = self.model
        
        if self.scenario_day_index is None:
            # 使用Excel文件中的默认数据
            self._load_default_timeseries()
        else:
            # 从CSV文件加载指定天数的数据
            self._load_timeseries_from_csv()
            
    def _load_default_timeseries(self):
        """从Excel文件加载默认时序数据"""
        m = self.model
        excel_file = 'PSP_Input.xlsx'
        
        # 负荷数据
        df_load = pd.read_excel(excel_file, sheet_name='LoadData', index_col=0)
        df_load.index = df_load.index.str.strip()
        df_load_filtered = df_load.iloc[:24, :]
        load_data = {'LOAD': df_load_filtered['D'].to_dict()}
        m.LoadT = Param(m.T, initialize=load_data['LOAD'])
        
        # 光伏数据
        df_pv = pd.read_excel(excel_file, sheet_name='PVDATA', index_col=0)
        df_pv.index = df_pv.index.str.strip()
        df_pv_filtered = df_pv.iloc[:24, :]
        pv_data = {'PV': df_pv_filtered['D'].to_dict()}
        m.PVT = Param(m.T, initialize=pv_data['PV'])
        
        # 风电数据
        df_wt = pd.read_excel(excel_file, sheet_name='WTDATA', index_col=0)
        df_wt.index = df_wt.index.str.strip()
        df_wt_filtered = df_wt.iloc[:24, :]
        wt_data = {'WT': df_wt_filtered['D'].to_dict()}
        m.WTT = Param(m.T, initialize=wt_data['WT'])
        
    def _load_timeseries_from_csv(self):
        """从CSV文件加载指定天数的时序数据"""
        m = self.model
        
        # 读取负荷数据 - 从第day_index*24行开始的24行
        df_load = pd.read_csv('load.csv', sep=';')
        start_hour = self.scenario_day_index * 24
        end_hour = start_hour + 24
        load_values = df_load.iloc[start_hour:end_hour, 1].values  # 第二列是负荷数据
        load_data = {f'T{i+1}': load_values[i] for i in range(24)}
        m.LoadT = Param(m.T, initialize=load_data)
        
        # 读取光伏数据
        df_pv = pd.read_csv('pv.csv', sep=';')
        pv_values = df_pv.iloc[start_hour:end_hour, 1].values  # 第二列是光伏数据
        pv_data = {f'T{i+1}': pv_values[i] for i in range(24)}
        m.PVT = Param(m.T, initialize=pv_data)
        
        # 读取风电数据
        df_wind = pd.read_csv('wind.csv', sep=';')
        wind_values = df_wind.iloc[start_hour:end_hour, 1].values  # 第二列是风电数据
        wind_data = {f'T{i+1}': wind_values[i] for i in range(24)}
        m.WTT = Param(m.T, initialize=wind_data)
        
    def _load_network_data(self):
        """加载网络连接数据"""
        m = self.model
        
        # 负荷连接矩阵
        def load_connectivity_init(model, bus):
            connectivity = {
                'B3': ['L1'],
                'B4': ['L2'],
            }
            return connectivity.get(bus, [])
        
        m.LoadConnect = Param(m.BUS, m.LD, 
                            initialize=lambda model, bus, dmnd: 1 if dmnd in load_connectivity_init(model, bus) else 0, 
                            default=0)
        
        # 发电机连接矩阵
        def gen_connectivity_init(model, bus):
            connectivity = {
                'B1': ['G1'],
                'B2': ['G2'],
                'B6': ['G3', 'G4'],
            }
            return connectivity.get(bus, [])
        
        m.GBconect = Param(m.BUS, m.I, 
                         initialize=lambda model, bus, gen: 1 if gen in gen_connectivity_init(model, bus) else 0, 
                         default=0)
        
        # 光伏连接矩阵
        def pv_connectivity_init(model, bus):
            connectivity = {
                'B2': ['PV1'],
            }
            return connectivity.get(bus, [])
        
        m.PVConnect = Param(m.BUS, m.PV, 
                          initialize=lambda model, bus, pv: 1 if pv in pv_connectivity_init(model, bus) else 0, 
                          default=0)
        
        # 风电连接矩阵
        def wt_connectivity_init(model, bus):
            connectivity = {
                'B5': ['WT1'],
            }
            return connectivity.get(bus, [])
        
        m.WTConnect = Param(m.BUS, m.WT, 
                          initialize=lambda model, bus, wt: 1 if wt in wt_connectivity_init(model, bus) else 0, 
                          default=0)
        
        # 水电连接矩阵
        def hyd_connectivity_init(model, bus):
            connectivity = {
                'B3': ['H1'],
                'B4': ['H2'],
            }
            return connectivity.get(bus, [])
        
        m.HydConnect = Param(m.BUS, m.H, 
                           initialize=lambda model, bus, hyd: 1 if hyd in hyd_connectivity_init(model, bus) else 0, 
                           default=0)
        
        # 线路连接和参数
        self._load_line_data()
        
    def _load_line_data(self):
        """加载线路数据"""
        m = self.model
        
        file_path = "PSP_Input.xlsx"
        sheet_name = "LineData"
        df = pd.read_excel(file_path, sheet_name=sheet_name)
        
        # 线路连接关系
        connectivity_data = {
            (f'B{int(row["From"])}', f'B{int(row["To"])}'): True
            for _, row in df.iterrows()
        }
        
        m.CONEX = Param(m.BUS, m.NODE, initialize=0, mutable=True)
        for (bus, node) in connectivity_data:
            m.CONEX[bus, node] = 1
            m.CONEX[node, bus] = 1  # 对称性
            
        # 线路参数
        branch_data = {
            (f'B{int(row["From"])}', f'B{int(row["To"])}'): {'X': row['X'], 'LIMIT': row['LIMIT']}
            for _, row in df.iterrows()
        }
        
        m.X = Param(m.BUS, m.NODE, initialize=0, mutable=True)
        m.LIMIT = Param(m.BUS, m.NODE, initialize=0, mutable=True)
        
        for (bus, node), values in branch_data.items():
            m.X[bus, node] = values['X']
            m.LIMIT[bus, node] = values['LIMIT']
            if (node, bus) not in branch_data:
                m.X[node, bus] = values['X']
                m.LIMIT[node, bus] = values['LIMIT']
                
        # 电纳参数
        def initialize_Bij(model, bus, node):
            if model.CONEX[bus, node].value == 1 and model.X[bus, node].value != 0:
                return 1 / model.X[bus, node]
            elif model.CONEX[node, bus].value == 1 and model.X[node, bus].value != 0:
                return 1 / model.X[node, bus]
            else:
                return 0
                
        m.Bij = Param(m.BUS, m.NODE, initialize=initialize_Bij, mutable=False)
        
    def _define_variables(self):
        """定义决策变量"""
        m = self.model
        
        # 电力系统基本变量
        m.Pij = Var(m.BUS, m.NODE, m.T, domain=Reals, doc='Transmission Power Flow')
        m.DELTA = Var(m.BUS, m.T, domain=Reals, doc='Voltage Angle')
        m.P = Var(m.I, m.T, domain=NonNegativeReals, doc='Active Power')
        m.P_hyd = Var(m.H, m.T, domain=NonNegativeReals, doc='Hydro Power Output')
        
        # 抽水蓄能投资决策变量
        m.Y_PSH = Var(m.BUS, domain=Binary, doc='Binary investment decision for PSH at a bus')
        m.Capacity_PSH = Var(m.BUS, domain=NonNegativeReals, doc='Invested PSH reservoir capacity (MWh)')
        
        # 抽水蓄能运行变量
        m.Reservoir_Level = Var(m.BUS, m.T, domain=NonNegativeReals, doc='Upper reservoir water level at a bus')
        m.P_Generate = Var(m.BUS, m.T, domain=NonNegativeReals, doc='PSH generation power at a bus')
        m.P_Pump = Var(m.BUS, m.T, domain=NonNegativeReals, doc='PSH pumping power at a bus')
        
        # 运行模式二进制变量
        m.U_Generate = Var(m.BUS, m.T, domain=Binary, doc='Binary Variable for PSH generation mode')
        m.U_Pump = Var(m.BUS, m.T, domain=Binary, doc='Binary Variable for PSH pumping mode')
        
        # 一天一充放辅助变量
        m.Start_Generate = Var(m.BUS, m.T, domain=Binary, doc='Binary variable to indicate the start of generation')
        m.Start_Pump = Var(m.BUS, m.T, domain=Binary, doc='Binary variable to indicate the start of pumping')
        
        # 弃风弃光变量
        m.P_PV_actual = Var(m.PV, m.T, domain=NonNegativeReals, doc='Actual PV output')
        m.P_WT_actual = Var(m.WT, m.T, domain=NonNegativeReals, doc='Actual Wind output')
        m.P_PV_curtail = Var(m.PV, m.T, domain=NonNegativeReals, doc='Curtailed PV power')
        m.P_WT_curtail = Var(m.WT, m.T, domain=NonNegativeReals, doc='Curtailed Wind power')
        
        # 分段弃电量变量
        m.Curtail_Low = Var(m.T, domain=NonNegativeReals, doc='Low-cost curtailment amount')
        m.Curtail_High = Var(m.T, domain=NonNegativeReals, doc='High-cost curtailment amount')
        
        # 切负荷变量
        m.Load_Shed = Var(m.BUS, m.T, domain=NonNegativeReals, doc='Load shedding at bus b in time t')
        
        # 设置变量边界
        self._set_variable_bounds()
        
    def _set_variable_bounds(self):
        """设置变量边界"""
        m = self.model
        
        # 松弛母线设定
        slack_bus = 'B1'
        for t in m.T:
            m.DELTA[slack_bus, t].fix(0)
            
        # 线路功率流和电压角边界
        for bus in m.BUS:
            for node in m.NODE:
                for t in m.T:
                    pij_max_value = +m.LIMIT[bus, node] / m.Sbase
                    pij_min_value = -m.LIMIT[bus, node] / m.Sbase
                    delta_max_value = +np.pi / 2
                    delta_min_value = -np.pi / 2
                    
                    m.Pij[bus, node, t].setlb(pij_min_value)
                    m.Pij[bus, node, t].setub(pij_max_value)
                    m.DELTA[bus, t].setlb(delta_min_value)
                    m.DELTA[bus, t].setub(delta_max_value)
                    
        # 发电机功率边界
        for i in m.I:
            for t in m.T:
                pmax_value = m.Pmax[i] / m.Sbase
                pmin_value = m.Pmin[i] / m.Sbase
                m.P[i, t].setlb(pmin_value)
                m.P[i, t].setub(pmax_value)
                
        # 水电功率边界
        for h in m.H:
            for t in m.T:
                pmax_hyd_value = m.Pmax_hyd[h] / m.Sbase
                pmin_hyd_value = m.Pmin_hyd[h] / m.Sbase
                m.P_hyd[h, t].setlb(pmin_hyd_value)
                m.P_hyd[h, t].setub(pmax_hyd_value)
                
    def _build_constraints(self):
        """构建约束"""
        m = self.model
        
        # 添加额外参数
        m.ETA_TURB = Param(initialize=0.90, doc='Turbine Efficiency')
        m.ETA_RT = Param(initialize=0.85*0.90, doc='Round-trip Efficiency')
        m.Curtail_Cost_Low = Param(initialize=20, doc='Low curtailment penalty cost when utilization > 90%')
        m.Curtail_Cost_High = Param(initialize=200, doc='High curtailment penalty cost when utilization < 90%')
        m.Utilization_Threshold = Param(initialize=0.9, doc='Renewable utilization threshold')
        m.Load_Shed_Cost = Param(initialize=10000, doc='Load shedding penalty cost ($/MWh)')
        
        # 1. 抽水蓄能初始和终期水位约束
        def initial_reservoir_rule(model, bus, t):
            if t == 'T1':
                return model.Reservoir_Level[bus, t] == 0.5 * model.Capacity_PSH[bus] / model.Sbase
            else:
                return Constraint.Skip
        m.Initial_Reservoir = Constraint(m.BUS, m.T, rule=initial_reservoir_rule)
        
        def final_reservoir_rule(model, bus):
            return model.Reservoir_Level[bus, 'T24'] == 0.5 * model.Capacity_PSH[bus] / model.Sbase
        m.Final_Reservoir = Constraint(m.BUS, rule=final_reservoir_rule)
        
        # 2. 抽水蓄能运行约束
        def operation_mode_rule(model, bus, t):
            return model.U_Generate[bus, t] + model.U_Pump[bus, t] <= 1
        m.PSH_operation_mode = Constraint(m.BUS, m.T, rule=operation_mode_rule)
        
        def PSH_pump_max_rule(model, bus, t):
            return model.P_Pump[bus, t] * model.Sbase <= model.Capacity_PSH[bus] * model.PSH_Power_Ratio
        m.PSH_Pump_Max = Constraint(m.BUS, m.T, rule=PSH_pump_max_rule)
        
        def PSH_gen_max_rule(model, bus, t):
            return model.P_Generate[bus, t] * model.Sbase <= model.Capacity_PSH[bus] * model.PSH_Power_Ratio
        m.PSH_Gen_Max = Constraint(m.BUS, m.T, rule=PSH_gen_max_rule)
        
        def pumping_logic_rule(model, bus, t):
            P_pump_max_possible = 1000
            return model.P_Pump[bus, t] <= P_pump_max_possible * model.Y_PSH[bus] / model.Sbase
        m.Pumping_Logic = Constraint(m.BUS, m.T, rule=pumping_logic_rule)
        
        def generating_logic_rule(model, bus, t):
            P_gen_max_possible = 1000
            return model.P_Generate[bus, t] <= P_gen_max_possible * model.Y_PSH[bus] / model.Sbase
        m.Generating_Logic = Constraint(m.BUS, m.T, rule=generating_logic_rule)
        
        def pump_mode_rule(model, bus, t):
            return model.P_Pump[bus, t] <= 1000 * model.U_Pump[bus, t] / model.Sbase
        m.Pump_Mode = Constraint(m.BUS, m.T, rule=pump_mode_rule)
        
        def generate_mode_rule(model, bus, t):
            return model.P_Generate[bus, t] <= 1000 * model.U_Generate[bus, t] / model.Sbase
        m.Generate_Mode = Constraint(m.BUS, m.T, rule=generate_mode_rule)
        
        # 3. 弃风弃光约束
        def pv_balance_rule(model, pv, t):
            available_power = model.PVT[t] * model.PVMW[pv].value / model.Sbase
            return model.P_PV_actual[pv, t] + model.P_PV_curtail[pv, t] == available_power
        m.PV_Balance = Constraint(m.PV, m.T, rule=pv_balance_rule)
        
        def wt_balance_rule(model, wt, t):
            available_power = model.WTT[t] * model.WTMW[wt].value / model.Sbase
            return model.P_WT_actual[wt, t] + model.P_WT_curtail[wt, t] == available_power
        m.WT_Balance = Constraint(m.WT, m.T, rule=wt_balance_rule)
        
        def curtailment_segmentation_rule(model, t):
            total_curtail = (sum(model.P_PV_curtail[pv, t] for pv in model.PV) + 
                           sum(model.P_WT_curtail[wt, t] for wt in model.WT)) * model.Sbase
            return total_curtail == model.Curtail_Low[t] + model.Curtail_High[t]
        m.Curtailment_Segmentation = Constraint(m.T, rule=curtailment_segmentation_rule)
        
        def curtailment_low_limit_rule(model, t):
            total_available = (sum(model.PVT[t] * model.PVMW[pv].value for pv in model.PV) + 
                             sum(model.WTT[t] * model.WTMW[wt].value for wt in model.WT))
            threshold_amount = total_available * (1 - model.Utilization_Threshold.value)
            return model.Curtail_Low[t] <= threshold_amount
        m.Curtailment_Low_Limit = Constraint(m.T, rule=curtailment_low_limit_rule)
        
        # 4. 功率平衡约束
        def balance_rule(model, bus, t):
            gen_injection = sum(model.P[i, t] for i in model.I if model.GBconect[bus, i])
            hyd_injection = sum(model.P_hyd[h, t] for h in model.H if model.HydConnect[bus, h])
            pv_injection = sum(model.P_PV_actual[pv, t] for pv in model.PV if model.PVConnect[bus, pv])
            wt_injection = sum(model.P_WT_actual[wt, t] for wt in model.WT if model.WTConnect[bus, wt])
            psh_injection = model.P_Generate[bus, t] - model.P_Pump[bus, t]
            
            # 实际负荷 = 原始负荷 - 切负荷
            actual_load = sum((model.LoadT[t] * model.LoadMW[ld].value) / model.Sbase 
                            for ld in model.LD if model.LoadConnect[bus, ld]) - model.Load_Shed[bus, t]
            flow_withdrawal = sum(model.Pij[bus, node, t] for node in model.BUS if model.CONEX[node, bus].value)
            
            return gen_injection + hyd_injection + pv_injection + wt_injection + psh_injection == actual_load + flow_withdrawal
        m.BALANCE = Constraint(m.BUS, m.T, rule=balance_rule)
        
        # 5. 传输约束
        def transmission_rule(model, bus, node, t):
            if model.CONEX[bus, node].value:
                return model.Pij[bus, node, t] == model.Bij[bus, node] * (model.DELTA[bus, t] - model.DELTA[node, t])
            else:
                return Constraint.Skip
        m.TRANSMISSION = Constraint(m.BUS, m.NODE, m.T, rule=transmission_rule)
        
        # 6. 爬坡约束
        def Ramp_Up_rule(model, I, T):
            if T != 'T24':
                next_time = f'T{int(T[1:]) + 1}'
                return model.P[I, next_time] - model.P[I, T] <= model.RU[I]
            else:
                return -model.P[I, T] <= model.RU[I]
        m.Ramp_Up = Constraint(m.I, m.T, rule=Ramp_Up_rule)
        
        def Ramp_Down_rule(model, I, T):
            if T == 'T1':
                return -model.P[I, T] <= model.RD[I]
            else:
                prev_time = f'T{int(T[1:]) - 1}'
                return -model.P[I, T] + model.P[I, prev_time] <= model.RD[I]
        m.Ramp_Down = Constraint(m.I, m.T, rule=Ramp_Down_rule)
        
        # 7. 水电约束
        def Hyd_Ramp_Up_rule(model, H, T):
            if T != 'T24':
                next_time = f'T{int(T[1:]) + 1}'
                return model.P_hyd[H, next_time] - model.P_hyd[H, T] <= model.RU_hyd[H]
            else:
                return -model.P_hyd[H, T] <= model.RU_hyd[H]
        m.Hyd_Ramp_Up = Constraint(m.H, m.T, rule=Hyd_Ramp_Up_rule)
        
        def Hyd_Ramp_Down_rule(model, H, T):
            if T == 'T1':
                return -model.P_hyd[H, T] <= model.RD_hyd[H]
            else:
                prev_time = f'T{int(T[1:]) - 1}'
                return -model.P_hyd[H, T] + model.P_hyd[H, prev_time] <= model.RD_hyd[H]
        m.Hyd_Ramp_Down = Constraint(m.H, m.T, rule=Hyd_Ramp_Down_rule)
        
        def Hyd_Daily_Limit_rule(model, H):
            daily_generation = sum(model.P_hyd[H, t] * model.Sbase for t in model.T)
            return daily_generation <= model.Hyd_Daily_Limit[H]
        m.Hyd_Daily_Generation_Limit = Constraint(m.H, rule=Hyd_Daily_Limit_rule)
        
        # 8. 抽水蓄能水库动态约束
        def reservoir_level_rule(model, bus, T):
            if T == 'T1':
                return (model.Reservoir_Level[bus, T] == 
                       0.5 * model.Capacity_PSH[bus] / model.Sbase + 
                       model.P_Pump[bus, T] * model.ETA_PUMP - 
                       model.P_Generate[bus, T] / model.ETA_TURB)
            elif T != 'T1':
                prev_time = f'T{int(T[1:]) - 1}'
                return (model.Reservoir_Level[bus, T] == 
                       model.Reservoir_Level[bus, prev_time] + 
                       model.P_Pump[bus, T] * model.ETA_PUMP - 
                       model.P_Generate[bus, T] / model.ETA_TURB)
            else:
                return Constraint.Skip
        m.Reservoir_Dynamics = Constraint(m.BUS, m.T, rule=reservoir_level_rule)
        
        # 9. 抽水蓄能运行约束（投资约束由主问题处理）
        def reservoir_capacity_rule(model, bus, t):
            # 确保水库水位不超过100%容量
            return model.Reservoir_Level[bus, t] * model.Sbase <= model.Capacity_PSH[bus]
        m.Reservoir_Capacity = Constraint(m.BUS, m.T, rule=reservoir_capacity_rule)
        
        def reservoir_min_level_rule(model, bus, t):
            # 确保水库水位不低于0%容量（为模拟抽水蓄能电站的可持续日循环调度）
            return model.Reservoir_Level[bus, t] * model.Sbase >= 0.0 * model.Capacity_PSH[bus]
        m.Reservoir_Min_Level = Constraint(m.BUS, m.T, rule=reservoir_min_level_rule)
        
        # 10. 一天一充放约束
        def start_generate_rule(model, bus, t):
            if t == 'T1':
                return model.Start_Generate[bus, t] >= model.U_Generate[bus, t]
            else:
                prev_t = f'T{int(t[1:]) - 1}'
                return model.Start_Generate[bus, t] >= model.U_Generate[bus, t] - model.U_Generate[bus, prev_t]
        m.Define_Start_Generate = Constraint(m.BUS, m.T, rule=start_generate_rule)
        
        def start_pump_rule(model, bus, t):
            if t == 'T1':
                return model.Start_Pump[bus, t] >= model.U_Pump[bus, t]
            else:
                prev_t = f'T{int(t[1:]) - 1}'
                return model.Start_Pump[bus, t] >= model.U_Pump[bus, t] - model.U_Pump[bus, prev_t]
        m.Define_Start_Pump = Constraint(m.BUS, m.T, rule=start_pump_rule)
        
        def limit_generate_cycles_rule(model, bus):
            return sum(model.Start_Generate[bus, t] for t in model.T) <= 1
        m.Limit_Generate_Cycles = Constraint(m.BUS, rule=limit_generate_cycles_rule)
        
        def limit_pump_cycles_rule(model, bus):
            return sum(model.Start_Pump[bus, t] for t in model.T) <= 1
        m.Limit_Pump_Cycles = Constraint(m.BUS, rule=limit_pump_cycles_rule)
        
        # 11. 切负荷约束
        def load_shed_limit_rule(model, bus, t):
            # 切负荷不能超过该母线的总负荷
            total_load_at_bus = sum((model.LoadT[t] * model.LoadMW[ld].value) / model.Sbase 
                                  for ld in model.LD if model.LoadConnect[bus, ld])
            return model.Load_Shed[bus, t] <= total_load_at_bus
        m.Load_Shed_Limit = Constraint(m.BUS, m.T, rule=load_shed_limit_rule)
        
        # 12. 弃电率上限硬约束（全天总弃电率不超过20%）
        def max_curtailment_rate_rule(model):
            total_available = sum(sum(model.PVT[t] * model.PVMW[pv].value for pv in model.PV) + 
                                 sum(model.WTT[t] * model.WTMW[wt].value for wt in model.WT) 
                                 for t in model.T)
            total_curtail = sum((sum(model.P_PV_curtail[pv, t] for pv in model.PV) + 
                                sum(model.P_WT_curtail[wt, t] for wt in model.WT)) * model.Sbase 
                               for t in model.T)
            if total_available > 0:
                return total_curtail <= 0.2 * total_available  # 最多弃电20%
            else:
                return Constraint.Skip
        m.Max_Curtailment_Rate = Constraint(rule=max_curtailment_rate_rule)
        
        # 13. 切负荷率上限硬约束（全天总切负荷率不超过3%）
        def max_load_shed_rate_rule(model):
            total_load = sum(sum((model.LoadT[t] * model.LoadMW[ld].value) for ld in model.LD) for t in model.T)
            total_shed = sum(sum(model.Load_Shed[bus, t] for bus in model.BUS) for t in model.T) * model.Sbase
            if total_load > 0:
                return total_shed <= 0.03 * total_load  # 最多切负荷3%
            else:
                return Constraint.Skip
        m.Max_Load_Shed_Rate = Constraint(rule=max_load_shed_rate_rule)
        
    def _define_objective(self):
        """定义目标函数"""
        m = self.model
        
        def objective_model_rule(model):
            # 发电机运行成本
            gen_cost = sum(model.B[i] * model.P[i, t] for i in model.I for t in model.T) * model.Sbase
            
            # 弃风弃光惩罚成本
            curtailment_cost = sum(
                model.Curtail_Cost_Low * model.Curtail_Low[t] + 
                model.Curtail_Cost_High * model.Curtail_High[t] 
                for t in model.T
            )
            
            # 切负荷惩罚成本
            load_shed_cost = sum(
                model.Load_Shed_Cost * model.Load_Shed[bus, t] * model.Sbase
                for bus in model.BUS for t in model.T
            )
            
            # 注意：投资成本在多场景优化中由主问题统一计算，此处不包含
            return gen_cost + curtailment_cost + load_shed_cost
            
        m.cost = Objective(rule=objective_model_rule, sense=minimize, doc='Objective Function')
        
    def solve(self, solver='gurobi', verbose=True):
        """求解模型
        
        Parameters:
        solver: str, 求解器名称，默认'gurobi'
        verbose: bool, 是否显示求解输出，默认True
        """
        if self.model is None:
            raise ValueError("模型尚未构建，请先调用build_model()")
            
        solver_obj = SolverFactory(solver)
        
        # 关闭Gurobi输出
        if solver == 'gurobi':
            if not verbose:
                solver_obj.options['LogToConsole'] = 0
                solver_obj.options['OutputFlag'] = 0
        
        results = solver_obj.solve(self.model, tee=verbose)
        
        if results.solver.termination_condition == TerminationCondition.optimal:
            self.solved = True
            if verbose:
                print("求解成功!")
                
            return True
        else:
            if verbose:
                print(f"求解失败: {results.solver.termination_condition}")
                
                # 如果是不可解，尝试计算 IIS (Irreducible Inconsistent Subsystem)
                if results.solver.termination_condition == TerminationCondition.infeasible:
                    print("\n" + "=" * 80)
                    print("检测到不可解，尝试诊断约束冲突...")
                    print("=" * 80)
                    try:
                        # 使用 Gurobi 计算 IIS
                        if solver == 'gurobi':
                            solver_obj.options['ResultFile'] = 'infeasible.ilp'
                            print("正在计算不可解子系统 (IIS)，这可能需要一些时间...")
                            # 重新求解以生成 IIS
                            results_iis = solver_obj.solve(self.model, tee=False)
                            print("IIS 已保存到 infeasible.ilp 文件")
                    except Exception as e:
                        print(f"计算 IIS 时出错: {e}")
                        
            return False
            
    def get_results(self):
        """获取求解结果"""
        if not self.solved:
            print("模型尚未成功求解")
            return None
            
        m = self.model
        results = {}
        
        # 总成本
        results['total_cost'] = value(m.cost)
        
        # 抽水蓄能投资结果
        results['psh_investment'] = {}
        for bus in m.BUS:
            if value(m.Y_PSH[bus]) > 0.5:  # 二进制变量大于0.5认为是投资
                results['psh_investment'][bus] = {
                    'capacity_MWh': value(m.Capacity_PSH[bus]),
                    'power_MW': value(m.Capacity_PSH[bus]) * m.PSH_Power_Ratio.value
                }
        
        # 抽水蓄能运行结果
        results['psh_operation'] = {}
        for bus in m.BUS:
            if value(m.Y_PSH[bus]) > 0.5:
                results['psh_operation'][bus] = {}
                for t in m.T:
                    results['psh_operation'][bus][t] = {
                        'generation_MW': value(m.P_Generate[bus, t]) * m.Sbase.value,
                        'pumping_MW': value(m.P_Pump[bus, t]) * m.Sbase.value,
                        'reservoir_level_MWh': value(m.Reservoir_Level[bus, t]) * m.Sbase.value,
                        'generation_mode': value(m.U_Generate[bus, t]),
                        'pumping_mode': value(m.U_Pump[bus, t])
                    }
        
        # 发电机运行结果
        results['generator_output'] = {}
        for i in m.I:
            results['generator_output'][i] = {}
            for t in m.T:
                results['generator_output'][i][t] = value(m.P[i, t]) * m.Sbase.value
                
        # 水电运行结果
        results['hydro_output'] = {}
        for h in m.H:
            results['hydro_output'][h] = {}
            for t in m.T:
                results['hydro_output'][h][t] = value(m.P_hyd[h, t]) * m.Sbase.value
                
        # 新能源运行结果
        results['renewable_output'] = {}
        for pv in m.PV:
            results['renewable_output'][f'PV_{pv}'] = {}
            for t in m.T:
                results['renewable_output'][f'PV_{pv}'][t] = {
                    'available_MW': value(m.PVT[t] * m.PVMW[pv].value),
                    'actual_MW': value(m.P_PV_actual[pv, t]) * m.Sbase.value,
                    'curtailed_MW': value(m.P_PV_curtail[pv, t]) * m.Sbase.value
                }
                
        for wt in m.WT:
            results['renewable_output'][f'WT_{wt}'] = {}
            for t in m.T:
                results['renewable_output'][f'WT_{wt}'][t] = {
                    'available_MW': value(m.WTT[t] * m.WTMW[wt].value),
                    'actual_MW': value(m.P_WT_actual[wt, t]) * m.Sbase.value,
                    'curtailed_MW': value(m.P_WT_curtail[wt, t]) * m.Sbase.value
                }
        
        # 弃电惩罚成本
        results['curtailment_cost'] = {}
        for t in m.T:
            results['curtailment_cost'][t] = {
                'low_cost_MWh': value(m.Curtail_Low[t]),
                'high_cost_MWh': value(m.Curtail_High[t])
            }
            
        # 切负荷统计
        results['load_shedding'] = {}
        total_load_shed = 0
        for bus in m.BUS:
            for t in m.T:
                load_shed_value = value(m.Load_Shed[bus, t]) * m.Sbase.value
                if load_shed_value > 0.01:  # 只记录有意义的切负荷值
                    if bus not in results['load_shedding']:
                        results['load_shedding'][bus] = {}
                    results['load_shedding'][bus][t] = load_shed_value
                    total_load_shed += load_shed_value
                    
        results['total_load_shed_MW'] = total_load_shed
            
        return results
        
    def print_summary(self):
        """打印优化结果摘要"""
        if not self.solved:
            print("模型尚未成功求解")
            return
            
        results = self.get_results()
        
        print(f"\n=== 场景 {self.scenario_day_index} 优化结果摘要 ===")
        print(f"总成本: ${results['total_cost']:.2f}")
        
        # 抽水蓄能投资
        if results['psh_investment']:
            print("\n抽水蓄能投资决策:")
            for bus, data in results['psh_investment'].items():
                print(f"  {bus}: 容量 {data['capacity_MWh']:.1f} MWh, 功率 {data['power_MW']:.1f} MW")
        else:
            print("\n未投资抽水蓄能电站")
            
        # 新能源利用率
        total_renewable_available = 0
        total_renewable_curtailed = 0
        
        for resource, data in results['renewable_output'].items():
            for t, values in data.items():
                total_renewable_available += values['available_MW']
                total_renewable_curtailed += values['curtailed_MW']
                
        if total_renewable_available > 0:
            utilization_rate = (total_renewable_available - total_renewable_curtailed) / total_renewable_available
            print(f"\n新能源消纳率: {utilization_rate:.1%}")
            print(f"弃电量: {total_renewable_curtailed:.1f} MW")
            
        # 切负荷统计
        if results['total_load_shed_MW'] > 0:
            print(f"\n总切负荷量: {results['total_load_shed_MW']:.1f} MW")
            print("切负荷详情:")
            for bus, shed_data in results['load_shedding'].items():
                for t, shed_value in shed_data.items():
                    print(f"  {bus} {t}: {shed_value:.1f} MW")
        else:
            print("\n未发生切负荷")
        
        print("="*50)


if __name__ == "__main__":
    # 测试代码
    optimizer = PSHOptimizer(scenario_day_index=1)
    optimizer.build_model()
    optimizer.solve()
    optimizer.print_summary()
    print("单场景优化器测试完成!")
