"""
分析弃电原因：是否由于网架传输能力限制导致
"""

import json
import numpy as np
from pathlib import Path

def analyze_curtailment_reasons(result_file: str):
    """分析弃电/切负荷原因"""
    
    with open(result_file, 'r', encoding='utf-8') as f:
        data = json.load(f)
    
    print("\n" + "="*80)
    print("弃电/切负荷原因分析")
    print("="*80 + "\n")
    
    # 分析每个典型日
    for day_result in data['typical_day_results']:
        day_idx = day_result['day_index']
        weight = day_result['weight']
        hourly = day_result.get('hourly_dispatch', {})
        
        if not hourly:
            continue
        
        print(f"【典型日{day_idx}】")
        print("-" * 60)
        
        # 提取负荷和新能源数据
        total_load = np.zeros(24)
        total_renewable_avail = np.zeros(24)
        renewable_actual = np.zeros(24)
        curtailment = np.zeros(24)
        load_shed = np.zeros(24)
        
        if 'load' in hourly:
            for bus_id, load_list in hourly['load'].items():
                total_load += np.array(load_list)
        
        if 'renewable_actual' in hourly:
            for bus_id, actual_list in hourly['renewable_actual'].items():
                renewable_actual += np.array(actual_list)
        
        if 'renewable_curtail' in hourly:
            for bus_id, curtail_list in hourly['renewable_curtail'].items():
                curtailment += np.array(curtail_list)
        
        if 'load_shed' in hourly:
            for bus_id, shed_list in hourly['load_shed'].items():
                load_shed += np.array(shed_list)
        
        # 总可再生能源可用量
        total_renewable_avail = renewable_actual + curtailment
        
        # 提取发电数据
        thermal_gen = np.zeros(24)
        hydro_gen = np.zeros(24)
        psh_net = np.zeros(24)
        external_power = np.zeros(24)
        
        if 'thermal_generation' in hourly:
            for unit_id, gen_list in hourly['thermal_generation'].items():
                thermal_gen += np.array(gen_list)
        
        if 'hydro_generation' in hourly:
            for unit_id, gen_list in hourly['hydro_generation'].items():
                hydro_gen += np.array(gen_list)
        
        if 'psh_discharge' in hourly and 'psh_charge' in hourly:
            discharge_total = np.zeros(24)
            charge_total = np.zeros(24)
            for psh_id, d_list in hourly['psh_discharge'].items():
                discharge_total += np.array(d_list)
            for psh_id, c_list in hourly['psh_charge'].items():
                charge_total += np.array(c_list)
            psh_net = discharge_total - charge_total
        
        if 'renewable_actual' in hourly:
            for bus_id, actual_list in hourly['renewable_actual'].items():
                bus_num = int(bus_id[1:])
                if bus_num in [11, 81, 86]:
                    external_power += np.array(actual_list)
        
        # 分析弃电现象
        curtailment_hours = np.where(curtailment > 1)[0]
        
        if len(curtailment_hours) > 0:
            print(f"弃电发生小时: {list(curtailment_hours)}")
            print(f"弃电总量: {curtailment.sum():.1f} MWh")
            print(f"可用新能源: {total_renewable_avail.sum():.1f} MWh")
            print(f"实际消纳: {renewable_actual.sum():.1f} MWh")
            print(f"消纳率: {renewable_actual.sum()/total_renewable_avail.sum()*100:.1f}%\n")
            
            # 分析弃电时的系统状态
            for hour in curtailment_hours[:3]:  # 只分析前3个弃电小时
                print(f"  第{hour}小时弃电{curtailment[hour]:.1f}MWh时的系统状态:")
                print(f"    负荷: {total_load[hour]:.1f}MW")
                print(f"    火电出力: {thermal_gen[hour]:.1f}MW")
                print(f"    水电出力: {hydro_gen[hour]:.1f}MW")
                print(f"    外受电: {external_power[hour]:.1f}MW")
                print(f"    储能净注入: {psh_net[hour]:.1f}MW")
                
                total_gen = thermal_gen[hour] + hydro_gen[hour] + external_power[hour] + renewable_actual[hour] + max(psh_net[hour], 0)
                actual_load = total_load[hour] - load_shed[hour]
                print(f"    总供电: {total_gen:.1f}MW")
                print(f"    实际负荷: {actual_load:.1f}MW")
                print(f"    可用新能源: {total_renewable_avail[hour]:.1f}MW (消纳{renewable_actual[hour]:.1f}MW, 弃{curtailment[hour]:.1f}MW)")
                
                # 问题分析
                if total_gen < actual_load:
                    print(f"    >>> 问题: 供电不足，应该消纳更多新能源，但无法满足负荷")
                elif thermal_gen[hour] > 0:
                    margin = total_gen - actual_load
                    print(f"    >>> 分析: 系统有{margin:.1f}MW裕度，火电{thermal_gen[hour]:.1f}MW未降低")
                    if margin > renewable_actual[hour]:
                        print(f"    >>> 原因推测: 火电可能有最小出力约束或爬坡约束")
                print()
        else:
            print("无弃电现象\n")
        
        # 分析切负荷现象
        if load_shed.sum() > 1:
            print(f"切负荷总量: {load_shed.sum():.1f} MWh")
            print(f"切负荷率: {load_shed.sum()/total_load.sum()*100:.2f}%\n")
        
        print()


if __name__ == "__main__":
    result_file = Path("data/step5_multidim")
    
    result_files = list(result_file.glob("multiday_benders_result_*.json"))
    if result_files:
        latest_file = max(result_files, key=lambda p: p.stat().st_mtime)
        print(f"分析结果文件: {latest_file.name}\n")
        analyze_curtailment_reasons(str(latest_file))
    else:
        print(f"未找到结果文件")
