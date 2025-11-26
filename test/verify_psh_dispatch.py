"""
验证PSH充放电数据的合理性
检查是否存在显著的偏差或不平衡
"""

import json
import numpy as np
from pathlib import Path

def verify_psh_dispatch(result_file: str):
    """验证PSH充放电数据"""
    
    with open(result_file, 'r', encoding='utf-8') as f:
        data = json.load(f)
    
    print("\n" + "="*80)
    print("PSH充放电数据验证")
    print("="*80 + "\n")
    
    # 遍历每个典型日
    for day_result in data['typical_day_results']:
        day_idx = day_result['day_index']
        weight = day_result['weight']
        hourly = day_result.get('hourly_dispatch', {})
        
        if not hourly:
            print(f"典型日{day_idx}: 无时序数据\n")
            continue
        
        # 提取PSH数据
        psh_discharge_data = hourly.get('psh_discharge', {})
        psh_charge_data = hourly.get('psh_charge', {})
        
        if not psh_discharge_data and not psh_charge_data:
            print(f"典型日{day_idx}: 无PSH数据\n")
            continue
        
        print(f"【典型日{day_idx}】(权重={weight:.4f})")
        print("-" * 60)
        
        # 汇总所有PSH
        total_discharge = np.zeros(24)
        total_charge = np.zeros(24)
        
        for psh_id, discharge_list in psh_discharge_data.items():
            total_discharge += np.array(discharge_list)
            charge_list = psh_charge_data.get(psh_id, [0]*24)
            total_charge += np.array(charge_list)
            
            print(f"\n  {psh_id}:")
            print(f"    放电: {np.array(discharge_list).sum():.1f} MWh, 24小时分布:")
            print(f"      {[f'{x:.0f}' for x in discharge_list]}")
            print(f"    充电: {np.array(charge_list).sum():.1f} MWh, 24小时分布:")
            print(f"      {[f'{x:.0f}' for x in charge_list]}")
            
            # 检查是否有同时充放电的时刻（不合理）
            simultaneous = sum(1 for d, c in zip(discharge_list, charge_list) if d > 1e-3 and c > 1e-3)
            if simultaneous > 0:
                print(f"    WARNING: {simultaneous} hours with simultaneous charge/discharge!")
        
        print(f"\n  【日合计】")
        print(f"    总放电: {total_discharge.sum():.1f} MWh")
        print(f"    总充电: {total_charge.sum():.1f} MWh")
        net_injection = total_discharge.sum() - total_charge.sum()
        print(f"    净注入: {net_injection:.1f} MWh")
        
        # 每小时的净注入
        net_hourly = total_discharge - total_charge
        print(f"\n    每小时净注入 (放电-充电):")
        print(f"      {[f'{x:.0f}' for x in net_hourly]}")
        
        # 检查充放电比例
        total_gen = total_discharge.sum()
        if total_gen > 0:
            ratio = total_charge.sum() / total_gen
            print(f"\n    Charge/Discharge ratio: {ratio:.2f}")
            if ratio > 1.5:
                print(f"    WARNING: Charge power significantly larger than discharge power!")
        
        # 检查SOC合理性（如果有SOC数据）
        if 'psh_soc' in hourly:
            psh_soc = hourly['psh_soc']
            print(f"\n    PSH SOC (能量状态):")
            for psh_id, soc_list in psh_soc.items():
                soc_array = np.array(soc_list)
                print(f"      {psh_id}: 初始={soc_array[0]:.2f}, 最大={soc_array.max():.2f}, "
                      f"最小={soc_array.min():.2f}, 终态={soc_array[-1]:.2f}")
                
                # 检查终态是否等于初始态（能量守恒）
                if abs(soc_array[-1] - soc_array[0]) > 0.05:
                    print(f"      WARNING: SOC not conserved! Initial {soc_array[0]:.3f} != Final {soc_array[-1]:.3f}")
        
        print("\n" + "="*80 + "\n")


if __name__ == "__main__":
    result_file = Path("data/step5_multidim/multiday_benders_result_20251120_172304.json")
    
    if result_file.exists():
        verify_psh_dispatch(str(result_file))
    else:
        print(f"结果文件不存在: {result_file}")
