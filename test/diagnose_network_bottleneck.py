"""
诊断网络瓶颈：强制火电补足负荷

目的：在场景7存在大量弃电的情况下，如果我们强制火电发电等于：
  火电 = 负荷 - 外受电 - 水电 - 储能出力
  
看系统会违背哪些约束，从而找出真正的瓶颈。
"""

import json
import numpy as np
import gurobipy as gp
from gurobipy import GRB
from pathlib import Path
from typing import Dict, List, Tuple
import warnings
warnings.filterwarnings('ignore')

from step7_dfi_fixed_speed_comparison import DFIFixedSpeedBendersModel
from psh_unit import PSHUnit, PSHUnitParameters
from power_components import (
    ThermalUnit, ThermalUnitParameters,
    HydroUnit, HydroUnitParameters,
    TransmissionLine, TransmissionLineParameters,
    PowerBus, PowerBusParameters
)


class NetworkBottleneckDiagnostics:
    """诊断网络瓶颈"""
    
    def __init__(self, base_model: DFIFixedSpeedBendersModel):
        self.base_model = base_model
        self.thermal_units = base_model.thermal_units
        self.hydro_units = base_model.hydro_units
        self.psh_units = {**base_model.psh_units, **base_model.existing_psh}
        self.transmission_lines = base_model.transmission_lines
        self.buses = base_model.buses
        self.typical_days_data = base_model.typical_days_data
        
    def diagnose_month(self, month_idx: int) -> Dict:
        """
        诊断单个月份：强制火电补足负荷，找出违背的约束
        
        Args:
            month_idx: 月份索引(0-11)
        
        Returns:
            诊断结果
        """
        month_data = self.typical_days_data[month_idx]
        T = list(range(24))
        
        print(f"\n{'='*80}")
        print(f"诊断月份 {month_idx+1} (场景7 - 存在大量弃电)")
        print(f"{'='*80}")
        
        # 创建诊断模型
        model = gp.Model(f"diagnosis_month_{month_idx}")
        model.setParam('OutputFlag', 0)
        
        # ==================== 定义变量 ====================
        # 各类机组发电
        thermal_gen = {bus_id: [model.addVar(lb=0, name=f"thermal_{bus_id}_t{t}") 
                                for t in T]
                       for bus_id in self.thermal_units.keys()}
        
        hydro_gen = {bus_id: [model.addVar(lb=0, name=f"hydro_{bus_id}_t{t}") 
                              for t in T]
                     for bus_id in self.hydro_units.keys()}
        
        psh_gen = {psh_id: [model.addVar(lb=0, name=f"psh_gen_{psh_id}_t{t}") 
                            for t in T]
                   for psh_id in self.psh_units.keys()}
        
        psh_pump = {psh_id: [model.addVar(lb=0, name=f"psh_pump_{psh_id}_t{t}") 
                             for t in T]
                    for psh_id in self.psh_units.keys()}
        
        # 可再生能源
        renewable_gen = {bus_id: [model.addVar(lb=0, name=f"renewable_{bus_id}_t{t}") 
                                  for t in T]
                         for bus_id in month_data[0]['renewable'].keys()}
        
        renewable_curtail = {bus_id: [model.addVar(lb=0, name=f"curtail_{bus_id}_t{t}") 
                                      for t in T]
                             for bus_id in month_data[0]['renewable'].keys()}
        
        # 负荷
        all_buses_with_load = set()
        for t in T:
            all_buses_with_load.update(month_data[t]['loads'].keys())
        
        load_shed = {(bus_id, t): model.addVar(lb=0, name=f"load_shed_{bus_id}_t{t}")
                     for bus_id in all_buses_with_load for t in T}
        
        # 潮流
        line_flow = {(line_id, t): model.addVar(lb=-GRB.INFINITY, name=f"flow_{line_id}_t{t}")
                     for line_id in self.transmission_lines.keys() for t in T}
        
        # 外受电 (已知量，从数据读取)
        external_power = {t: month_data[t].get('external_power', 0.0) for t in T}
        
        model.update()
        
        # ==================== 约束 ====================
        # 1. 可再生能源与弃电的关系
        for bus_id in renewable_gen.keys():
            for t in T:
                available = float(month_data[t]['renewable'].get(bus_id, 0.0))
                model.addConstr(
                    renewable_gen[bus_id][t] + renewable_curtail[bus_id][t] == available,
                    name=f"renewable_balance_{bus_id}_t{t}"
                )
        
        # 2. 各节点功率平衡
        # 首先统计各类元件的节点位置
        renewable_buses = set(month_data[0]['renewable'].keys())
        
        for bus_id in self.buses.keys():
            for t in T:
                # 发电源
                generation = 0
                if bus_id in self.thermal_units:
                    generation += thermal_gen[bus_id][t]
                if bus_id in self.hydro_units:
                    generation += hydro_gen[bus_id][t]
                if bus_id in self.psh_units:
                    generation += psh_gen[bus_id][t] - psh_pump[bus_id][t]
                if bus_id in renewable_gen:
                    generation += renewable_gen[bus_id][t]
                
                # 外受电
                ext_power_val = external_power.get(t, 0.0) if bus_id in ['B11', 'B81', 'B86'] else 0
                
                # 潮流净流出
                net_flow = 0
                for line in self.transmission_lines.values():
                    from_bus_str = str(line.params.from_bus)
                    to_bus_str = str(line.params.to_bus)
                    if from_bus_str == bus_id:
                        net_flow += line_flow[(line.params.line_id, t)]
                    elif to_bus_str == bus_id:
                        net_flow -= line_flow[(line.params.line_id, t)]
                
                # 负荷
                load = float(month_data[t]['loads'].get(bus_id, 0.0))
                actual_load = load - load_shed[(bus_id, t)]
                
                # 功率平衡：生成 + 外受 = 负荷 + 潮流净流出
                model.addConstr(
                    generation + ext_power_val == actual_load + net_flow,
                    name=f"power_balance_{bus_id}_t{t}"
                )
        
        # 3. 线路容量约束
        for line in self.transmission_lines.values():
            for t in T:
                capacity = line.params.capacity_mw * 0.99
                model.addConstr(
                    line_flow[(line.params.line_id, t)] <= capacity,
                    name=f"line_cap_pos_{line.params.line_id}_t{t}"
                )
                model.addConstr(
                    line_flow[(line.params.line_id, t)] >= -capacity,
                    name=f"line_cap_neg_{line.params.line_id}_t{t}"
                )
        
        # 4. 机组出力范围
        for bus_id, thermal in self.thermal_units.items():
            for t in T:
                model.addConstr(
                    thermal_gen[bus_id][t] <= thermal.params.p_max,
                    name=f"thermal_max_{bus_id}_t{t}"
                )
        
        for bus_id, hydro in self.hydro_units.items():
            for t in T:
                model.addConstr(
                    hydro_gen[bus_id][t] <= hydro.params.p_max,
                    name=f"hydro_max_{bus_id}_t{t}"
                )
        
        # 5. PSH出力范围
        for psh_id, psh in self.psh_units.items():
            for t in T:
                model.addConstr(
                    psh_gen[psh_id][t] <= psh.params.p_max_discharge,
                    name=f"psh_gen_max_{psh_id}_t{t}"
                )
                model.addConstr(
                    psh_pump[psh_id][t] <= psh.params.p_max_pump,
                    name=f"psh_pump_max_{psh_id}_t{t}"
                )
        
        # ==================== 关键约束：强制火电补足 ====================
        # 对于有火电的节点，强制火电 = 负荷 - 外受 - 水电 - PSH净出力 - 新能源
        
        # 首先计算每个节点在每个时刻需要多少火电才能满足负荷
        # 我们通过添加约束来实现这个强制
        
        for bus_id in self.buses.keys():
            if bus_id not in self.thermal_units:
                continue  # 只对有火电的节点
            
            for t in T:
                # 需要供应的负荷
                load = float(month_data[t]['loads'].get(bus_id, 0.0))
                
                # 其他生成源
                other_gen = 0
                if bus_id in self.hydro_units:
                    other_gen += hydro_gen[bus_id][t]
                if bus_id in self.psh_units:
                    other_gen += psh_gen[bus_id][t] - psh_pump[bus_id][t]
                if bus_id in renewable_gen:
                    other_gen += renewable_gen[bus_id][t]  # 使用发电量，不弃电
                
                # 外受电（仅来自指定节点）
                ext_in = external_power.get(t, 0.0) if bus_id in ['B11', 'B81', 'B86'] else 0
                
                # 潮流净流出（通过功率平衡已经决定了）
                net_flow_out = 0
                for line in self.transmission_lines.values():
                    if line.params.from_bus == int(bus_id):
                        net_flow_out += line_flow[(line.params.line_id, t)]
                    elif line.params.to_bus == int(bus_id):
                        net_flow_out -= line_flow[(line.params.line_id, t)]
                
                # 强制火电：thermal_gen = load - ext_in - other_gen - net_flow_out + load_shed
                # 即：thermal_gen + other_gen + ext_in + net_flow_out - load + load_shed = 0
                # 但这通过功率平衡已经约束了，我们要额外约束火电必须至少满足某个需求
                
                # 更简单的做法：强制所有可再生能源都被使用（不弃电）
                # 这样就强制了其他机组必须配合
                model.addConstr(
                    renewable_curtail[bus_id][t] == 0,
                    name=f"force_no_curtail_{bus_id}_t{t}"
                )
        
        model.update()
        
        # ==================== 求解 ====================
        print("\n模型配置完成，开始求解...")
        print(f"变量数: {model.numVars}")
        print(f"约束数: {model.numConstrs}")
        
        model.optimize()
        
        # ==================== 分析结果 ====================
        result = {
            'month_idx': month_idx,
            'status': model.Status,
            'status_name': self._get_status_name(model.Status),
        }
        
        if model.Status == GRB.OPTIMAL:
            print(f"\n✓ 模型可行!")
            result['feasible'] = True
            result['obj_value'] = model.ObjVal
            
            # 分析各节点的火电出力
            total_thermal = 0
            thermal_by_bus = {}
            for bus_id in self.thermal_units.keys():
                gen_sum = sum(thermal_gen[bus_id][t].X for t in T)
                thermal_by_bus[bus_id] = gen_sum
                total_thermal += gen_sum
                print(f"  Bus {bus_id} 火电总发电: {gen_sum:.1f} MWh")
            
            result['thermal_generation'] = thermal_by_bus
            result['total_thermal'] = total_thermal
            
        else:  # 不可行
            print(f"\n✗ 模型不可行: {self._get_status_name(model.Status)}")
            result['feasible'] = False
            
            # 找出冲突的约束
            if model.Status == GRB.INFEASIBLE:
                print("\n分析不可行原因...")
                
                # 计算IIS
                model.computeIIS()
                print(f"约束IIS数: {model.numConstrs}")
                
                # 找出IIS中的关键约束
                iis_constrs = [c for c in model.getConstrs() if c.IISConstr]
                print(f"\n违背的约束 (前30个):")
                
                violation_summary = {}
                for i, constr in enumerate(iis_constrs[:30]):
                    print(f"  {i+1}. {constr.ConstrName}")
                    
                    # 分类统计
                    if 'line_cap' in constr.ConstrName:
                        line_id = constr.ConstrName.split('_')[3]
                        violation_summary['line_capacity'] = violation_summary.get('line_capacity', 0) + 1
                    elif 'power_balance' in constr.ConstrName:
                        violation_summary['power_balance'] = violation_summary.get('power_balance', 0) + 1
                    elif 'thermal_max' in constr.ConstrName:
                        violation_summary['thermal_max'] = violation_summary.get('thermal_max', 0) + 1
                    elif 'hydro_max' in constr.ConstrName:
                        violation_summary['hydro_max'] = violation_summary.get('hydro_max', 0) + 1
                    elif 'renewable' in constr.ConstrName:
                        violation_summary['renewable'] = violation_summary.get('renewable', 0) + 1
                    elif 'psh' in constr.ConstrName:
                        violation_summary['psh'] = violation_summary.get('psh', 0) + 1
                
                print(f"\n违背约束统计:")
                for constr_type, count in sorted(violation_summary.items(), key=lambda x: -x[1]):
                    print(f"  {constr_type}: {count}")
                
                result['violation_summary'] = violation_summary
                result['iis_constraints'] = [c.ConstrName for c in iis_constrs[:50]]
        
        return result
    
    def _get_status_name(self, status):
        """获取Gurobi状态名称"""
        status_names = {
            GRB.OPTIMAL: "OPTIMAL",
            GRB.INFEASIBLE: "INFEASIBLE",
            GRB.UNBOUNDED: "UNBOUNDED",
            GRB.INF_OR_UNBD: "INF_OR_UNBD",
            GRB.SUBOPTIMAL: "SUBOPTIMAL",
            GRB.INTERRUPTED: "INTERRUPTED"
        }
        return status_names.get(status, f"UNKNOWN({status})")


def main():
    # 初始化基础模型
    model = DFIFixedSpeedBendersModel(
        system_constants_path='data/step1_preprocess_hunan/system_constants_hunan_20251121_124825.json',
        typical_days_dir='data/step1_preprocess_hunan/typical_days'
    )
    
    # 创建诊断工具
    diagnostics = NetworkBottleneckDiagnostics(model)
    
    # 诊断所有月份（场景7中存在大量弃电）
    results = {}
    for month_idx in range(12):
        result = diagnostics.diagnose_month(month_idx)
        results[month_idx] = result
        
        if not result['feasible']:
            print(f"\n→ 月份{month_idx+1}不可行，说明网络约束是真正的瓶颈")
            break
    
    # 保存结果
    output_file = 'diagnosis_network_bottleneck.json'
    with open(output_file, 'w') as f:
        # 转换为可序列化格式
        serializable_results = {}
        for month_idx, result in results.items():
            r = dict(result)
            serializable_results[str(month_idx)] = r
        json.dump(serializable_results, f, indent=2, ensure_ascii=False)
    
    print(f"\n{'='*80}")
    print(f"诊断结果已保存到: {output_file}")
    print(f"{'='*80}")


if __name__ == '__main__':
    main()
