#!/usr/bin/env python
# -*- coding: utf-8 -*-
"""
测试 outlier_9 场景的基本可行性
不包含抽水蓄能，只用最基本的线性规划检查是否存在可行解
"""

import pandas as pd
import numpy as np
from pyomo.environ import *

def test_scenario_feasibility(scenario_day=187):
    """
    测试指定场景日的基本可行性
    
    Parameters:
    -----------
    scenario_day : int
        场景对应的天数（1-365），outlier_9 对应第 187 天
    """
    
    print("=" * 80)
    print(f"测试场景第 {scenario_day} 天的基本可行性（不含抽水蓄能）")
    print("=" * 80)
    
    # 1. 读取系统数据
    print("\n1. 读取系统参数...")
    excel_file = 'PSP_Input.xlsx'
    
    # 发电机数据 - 直接使用索引，不需要总线信息
    df_gen = pd.read_excel(excel_file, sheet_name='GENDATA')
    gen_data = {
        'Pmax': df_gen['PMAX'].tolist(),
        'Pmin': df_gen['PMIN'].tolist(),
        'cost': df_gen['B'].tolist()  # 线性成本系数
    }
    print(f"   火电机组: {len(gen_data['Pmax'])} 台，总容量 {sum(gen_data['Pmax']):.0f} MW")
    
    # 水电数据 - 直接使用索引，不需要总线信息
    df_hyd = pd.read_excel(excel_file, sheet_name='HYDDATA')
    hyd_data = {
        'Pmax': df_hyd['PMAX'].tolist(),
        'Pmin': df_hyd['PMIN'].tolist(),
        'daily_limit': df_hyd['B'].tolist()
    }
    print(f"   水电机组: {len(hyd_data['Pmax'])} 台，总容量 {sum(hyd_data['Pmax']):.0f} MW")
    print(f"   水电日能量限制: {sum(hyd_data['daily_limit']):.0f} MWh")
    print(f"   (简化模型：忽略网络约束，只验证总功率平衡)")
    
    # 新增：网络数据
    print("\n1a. 读取网络参数...")
    df_line = pd.read_excel(excel_file, sheet_name='LineData')
    line_data = {
        (f"B{int(row['From'])}", f"B{int(row['To'])}"): {
            'reactance': row['X'],
            'limit': row['LIMIT']
        } for _, row in df_line.iterrows()
    }
    print(f"   输电线路: {len(line_data)} 条")
    
    # *** 关键修正：标幺值转换 ***
    S_BASE = 1000  # 基准功率 1000 MVA (与single_class.py一致)
    print(f"   基准功率: {S_BASE} MVA (用于标幺值转换)")
    print(f"   注意: DC潮流方程中的电抗是标幺值，需要转换功率！")
    
    # 新增：硬编码的节点连接信息
    gen_bus_map = {'G1': 'B1', 'G2': 'B2', 'G3': 'B6', 'G4': 'B6'}
    hyd_bus_map = {'H1': 'B3', 'H2': 'B4'}
    # 假设负荷平均分配到B3和B4
    load_bus_map = {'B3': 0.5, 'B4': 0.5} 
    pv_bus_map = {'PV1': 'B2'}
    wt_bus_map = {'WT1': 'B5'}
    
    # 2. 读取场景数据
    print(f"\n2. 读取第 {scenario_day} 天的负荷和新能源数据...")
    
    # 负荷数据（使用分号分隔符）
    df_load = pd.read_csv('load.csv', sep=';')
    start_idx = (scenario_day - 1) * 24
    end_idx = start_idx + 24
    scenario_load = df_load.iloc[start_idx:end_idx, 1].values  # 第二列是负荷
    
    # 风电数据
    df_wind = pd.read_csv('wind.csv', sep=';')
    scenario_wind = df_wind.iloc[start_idx:end_idx, 1].values
    
    # 光伏数据
    df_pv = pd.read_csv('pv.csv', sep=';')
    scenario_pv = df_pv.iloc[start_idx:end_idx, 1].values
    
    print(f"   24小时负荷: 均值 {np.mean(scenario_load):.1f} MW, 峰值 {np.max(scenario_load):.1f} MW")
    print(f"   24小时风电: 均值 {np.mean(scenario_wind):.1f} MW, 峰值 {np.max(scenario_wind):.1f} MW")
    print(f"   24小时光伏: 均值 {np.mean(scenario_pv):.1f} MW, 峰值 {np.max(scenario_pv):.1f} MW")
    
    net_load = scenario_load - scenario_wind - scenario_pv
    print(f"   24小时净负荷: 均值 {np.mean(net_load):.1f} MW, 峰值 {np.max(net_load):.1f} MW")
    print(f"   日总能量: 负荷 {np.sum(scenario_load):.1f} MWh, 风光 {np.sum(scenario_wind + scenario_pv):.1f} MWh")
    
    # 3. 构建简化的线性规划模型
    print("\n3. 构建简化的可行性检验模型 (含网络约束)...")
    print("   约束: 节点功率平衡, 线路潮流约束")
    print("   目标: 最小化切负荷")
    
    m = ConcreteModel()
    
    # 集合
    m.T = RangeSet(1, 24)  # 24小时
    m.G = RangeSet(1, len(gen_data['Pmax']))  # 火电机组
    m.H = RangeSet(1, len(hyd_data['Pmax']))  # 水电机组
    m.BUS = Set(initialize=[f'B{i+1}' for i in range(6)])
    
    # 新增：线路集合
    m.LINES = Set(initialize=line_data.keys(), dimen=2)

    # 变量
    m.P_gen = Var(m.G, m.T, domain=NonNegativeReals, bounds=lambda m, g, t: (gen_data['Pmin'][g-1], gen_data['Pmax'][g-1]))
    m.P_hyd = Var(m.H, m.T, domain=NonNegativeReals, bounds=lambda m, h, t: (0, hyd_data['Pmax'][h-1]))
    m.Load_Shed = Var(m.BUS, m.T, domain=NonNegativeReals) # 切负荷改为按节点
    m.Wind_Curtail = Var(m.T, domain=NonNegativeReals, bounds=lambda m, t: (0, scenario_wind[t-1]))
    m.PV_Curtail = Var(m.T, domain=NonNegativeReals, bounds=lambda m, t: (0, scenario_pv[t-1]))
    
    # 新增：网络变量
    m.DELTA = Var(m.BUS, m.T, domain=Reals, bounds=(-np.pi, np.pi)) # 电压相角
    m.Pij = Var(m.LINES, m.T, domain=Reals) # 线路有功潮流 (实际功率 MW，非标幺值)
    
    # 固定松弛节点相角
    for t in m.T:
        m.DELTA['B1', t].fix(0)

    # 约束1: 节点功率平衡 (替换原来的总体平衡)
    def nodal_power_balance_rule(model, b, t):
        # 注入功率
        gen_in = sum(model.P_gen[g, t] for g in model.G if gen_bus_map[f'G{g}'] == b)
        hyd_in = sum(model.P_hyd[h, t] for h in model.H if hyd_bus_map[f'H{h}'] == b)
        pv_in = (scenario_pv[t-1] - model.PV_Curtail[t]) if pv_bus_map['PV1'] == b else 0
        wt_in = (scenario_wind[t-1] - model.Wind_Curtail[t]) if wt_bus_map['WT1'] == b else 0
        
        # 流出功率
        load_out = scenario_load[t-1] * load_bus_map.get(b, 0)
        
        # 潮流
        flow_out = sum(model.Pij[b, j, t] for j in model.BUS if (b, j) in model.LINES)
        flow_in = sum(model.Pij[j, b, t] for j in model.BUS if (j, b) in model.LINES)
        
        return gen_in + hyd_in + pv_in + wt_in + model.Load_Shed[b, t] + flow_in - flow_out == load_out
    m.NodalPowerBalance = Constraint(m.BUS, m.T, rule=nodal_power_balance_rule)

    # 新增约束: DC潮流方程
    def dc_flow_rule(model, b, j, t):
        if (b,j) in model.LINES:
            reactance = line_data[(b,j)]['reactance']
            # *** 关键修正: 标幺值转换 ***
            # Pij (MW) = S_BASE (MVA) × (θ_i - θ_j) / X_pu
            return model.Pij[b, j, t] == S_BASE * (1 / reactance) * (model.DELTA[b, t] - model.DELTA[j, t])
        return Constraint.Skip
    m.DCFlow = Constraint(m.BUS, m.BUS, m.T, rule=dc_flow_rule)

    # 新增约束: 线路容量限制
    def line_limit_rule(model, b, j, t):
        if (b,j) in model.LINES:
            limit = line_data[(b,j)]['limit']
            return model.Pij[b, j, t] <= limit
        return Constraint.Skip
    m.LineLimitUpper = Constraint(m.BUS, m.BUS, m.T, rule=line_limit_rule)

    def line_limit_lower_rule(model, b, j, t):
        if (b,j) in model.LINES:
            limit = line_data[(b,j)]['limit']
            return model.Pij[b, j, t] >= -limit
        return Constraint.Skip
    m.LineLimitLower = Constraint(m.BUS, m.BUS, m.T, rule=line_limit_lower_rule)

    # 约束2: 水电日能量限制 (不变)
    def hydro_daily_limit_rule(model, h):
        return sum(model.P_hyd[h, t] for t in model.T) <= hyd_data['daily_limit'][h-1]
    m.HydDailyLimit = Constraint(m.H, rule=hydro_daily_limit_rule)
    
    # 目标函数: 最小化切负荷（表示是否可行）
    def objective_rule(model):
        # 切负荷惩罚
        load_shed_penalty = sum(model.Load_Shed[b, t] for b in model.BUS for t in model.T) * 10000
        
        # 运行成本（次要，使用线性成本）
        gen_cost = sum(gen_data['cost'][g-1] * model.P_gen[g, t] 
                      for g in model.G for t in model.T)
        
        # 弃风弃光惩罚（很小，只是为了避免不必要的弃电）
        curtail_penalty = sum(model.Wind_Curtail[t] + model.PV_Curtail[t] for t in model.T) * 10
        
        return load_shed_penalty + gen_cost + curtail_penalty
    m.Objective = Objective(rule=objective_rule, sense=minimize)
    
    # 4. 求解
    print("\n4. 求解模型...")
    solver = SolverFactory('gurobi')
    results = solver.solve(m, tee=False)
    
    # 5. 分析结果
    print("\n" + "=" * 80)
    print("求解结果")
    print("=" * 80)
    
    if results.solver.termination_condition == TerminationCondition.optimal:
        print("✓ 模型有最优解 - 场景本身是可行的！\n")
        
        # 详细输出目标函数各项成本
        total_load_shed = sum(value(m.Load_Shed[b, t]) for b in m.BUS for t in m.T)
        load_shed_cost = total_load_shed * 10000
        
        gen_cost = sum(gen_data['cost'][g-1] * value(m.P_gen[g, t]) 
                      for g in m.G for t in m.T)
        
        total_wind_curtail = sum(value(m.Wind_Curtail[t]) for t in m.T)
        total_pv_curtail = sum(value(m.PV_Curtail[t]) for t in m.T)
        curtail_cost = (total_wind_curtail + total_pv_curtail) * 10
        
        total_cost = value(m.Objective)
        
        print("="*80)
        print("【目标函数各项成本详情】")
        print("="*80)
        print(f"切负荷惩罚成本:    {load_shed_cost:>15,.2f} 元  (切负荷 {total_load_shed:.2f} MWh × 10,000)")
        print(f"火电运行成本:      {gen_cost:>15,.2f} 元")
        print(f"弃风弃光惩罚成本:  {curtail_cost:>15,.2f} 元  (弃电 {total_wind_curtail+total_pv_curtail:.2f} MWh × 10)")
        print(f"{'-'*80}")
        print(f"总成本:            {total_cost:>15,.2f} 元")
        print("="*80)
        print()
        
        # 火电详细成本
        print("【火电各机组成本明细】")
        for g in m.G:
            gen_output = sum(value(m.P_gen[g, t]) for t in m.T)
            gen_cost_g = gen_data['cost'][g-1] * gen_output
            print(f"G{g} (成本系数 {gen_data['cost'][g-1]:>3} 元/MWh): 发电 {gen_output:>8.1f} MWh × {gen_data['cost'][g-1]:>3} = {gen_cost_g:>12,.2f} 元")
        print()
        
        # 统计切负荷
        if total_load_shed > 0.01:
            print(f"⚠️  存在切负荷: {total_load_shed:.2f} MWh")
            print("   切负荷时段:")
            for t in m.T:
                for b in m.BUS:
                    shed = value(m.Load_Shed[b, t])
                    if shed > 0.01:
                        print(f"     {b} @ T{t:02d}: {shed:.2f} MW")
        else:
            print("✓ 无切负荷 - 完全可行!")
        
        # 统计弃风弃光
        total_wind_curtail = sum(value(m.Wind_Curtail[t]) for t in m.T)
        total_pv_curtail = sum(value(m.PV_Curtail[t]) for t in m.T)
        if total_wind_curtail + total_pv_curtail > 0.01:
            print(f"\n弃风弃光: 风 {total_wind_curtail:.2f} MWh, 光 {total_pv_curtail:.2f} MWh")
        
        # 统计火电和水电使用
        print("\n发电统计:")
        gen_total = sum(value(m.P_gen[g, t]) for g in m.G for t in m.T)
        print(f"  火电日发电量: {gen_total:.1f} MWh")
        
        for h in m.H:
            hyd_gen = sum(value(m.P_hyd[h, t]) for t in m.T)
            limit = hyd_data['daily_limit'][h-1]
            usage = hyd_gen / limit * 100 if limit > 0 else 0
            print(f"  水电H{h}日发电量: {hyd_gen:.1f} MWh / {limit:.1f} MWh ({usage:.1f}%)")
        
        # 能量平衡验证
        print("\n能量平衡验证:")
        supply = gen_total + sum(sum(value(m.P_hyd[h, t]) for t in m.T) for h in m.H)
        supply += sum(scenario_wind[t-1] - value(m.Wind_Curtail[t]) for t in m.T)
        supply += sum(scenario_pv[t-1] - value(m.PV_Curtail[t]) for t in m.T)
        supply += total_load_shed
        demand = sum(scenario_load)
        print(f"  供给: {supply:.1f} MWh")
        print(f"  需求: {demand:.1f} MWh")
        print(f"  差值: {supply - demand:.3f} MWh (应接近0)")
        
        # 时段功率平衡检查
        print("\n时段功率检查 (选取几个关键时段):")
        critical_hours = [np.argmax(net_load) + 1, np.argmin(net_load) + 1, 12]  # 峰值、谷值、中午
        for t in critical_hours:
            for b in m.BUS:
                gen_in = sum(value(m.P_gen[g, t]) for g in m.G if gen_bus_map[f'G{g}'] == b)
                hyd_in = sum(value(m.P_hyd[h, t]) for h in m.H if hyd_bus_map[f'H{h}'] == b)
                pv_in = (scenario_pv[t-1] - value(m.PV_Curtail[t])) if pv_bus_map['PV1'] == b else 0
                wt_in = (scenario_wind[t-1] - value(m.Wind_Curtail[t])) if wt_bus_map['WT1'] == b else 0
                load_out = scenario_load[t-1] * load_bus_map.get(b, 0)
                shed_in = value(m.Load_Shed[b, t])
                
                flow_out = sum(value(m.Pij[b, j, t]) for j in m.BUS if (b, j) in m.LINES)
                flow_in = sum(value(m.Pij[j, b, t]) for j in m.BUS if (j, b) in m.LINES)
                
                balance = gen_in + hyd_in + pv_in + wt_in + shed_in + flow_in - flow_out - load_out
                print(f"  {b} @ T{t:02d}: 注入 {gen_in+hyd_in+pv_in+wt_in+shed_in:.1f} - 负荷 {load_out:.1f} + 净潮流 {flow_in-flow_out:.1f} = {balance:.3f}")
        
        print("\n线路潮流检查 (T22 - 峰值负荷时段):")
        t = 22
        for b, j in m.LINES:
            flow = value(m.Pij[b, j, t])
            limit = line_data[(b,j)]['limit']
            usage = flow / limit * 100 if limit > 0 else 0
            print(f"  L({b}-{j}): {flow:8.1f} MW / {limit:8.1f} MW ({usage:5.1f}%)")

        print("\n" + "=" * 80)
        print("结论: 场景在考虑网络约束后依然可行，问题很可能在Benders分解算法或PSH约束上！")
        print("=" * 80)
        
        return True
        
    else:
        print(f"❌ 模型不可行: {results.solver.termination_condition}")
        print("\n可能原因:")
        print("  1. 火电 + 水电容量不足以满足峰值负荷")
        print("  2. 水电日能量限制过严")
        print("  3. 数据本身有问题")
        print("  4. 输电线路容量成为瓶颈")
        
        print("\n" + "=" * 80)
        print("结论: 场景在考虑网络约束后不可行！")
        print("=" * 80)
        
        return False

if __name__ == "__main__":
    # 测试 outlier_9 (第187天)
    test_scenario_feasibility(scenario_day=187)
    
    print("\n\n")
    print("=" * 80)
    print("如果上述测试显示场景可行，则说明：")
    print("  1. 原模型的约束过于严格（特别是PSH相关约束）")
    print("  2. Benders分解的cut可能有问题")
    print("  3. 需要检查子问题求解器的设置")
    print("如果不可行，则说明是网络瓶颈问题。")
    print("=" * 80)
