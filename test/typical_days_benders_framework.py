"""
多日Benders分解框架 - 供新窗口使用

目标：选取典型日，对每个典型日求解Benders，综合确定PSH配置

使用方法：
1. 选择典型日（高负荷、低负荷、平均等）
2. 对每个典型日调用 solve_single_day_benders()
3. 综合多日结果确定最终PSH配置
4. 验证最终配置在所有典型日的表现
"""

from step3_baseModelVerify import PowerSystemModel
import pandas as pd
import numpy as np
from pathlib import Path
from datetime import datetime

def select_typical_days(timeseries_path: str, n_days: int = 10) -> list:
    """
    选取典型日
    
    策略：
    1. 最高负荷日（前3天）
    2. 最低负荷日（前2天）
    3. 中等负荷日（3天）
    4. 高可再生日（2天）
    
    Args:
        timeseries_path: 时序数据路径
        n_days: 典型日数量
        
    Returns:
        典型日索引列表
    """
    df = pd.read_csv(timeseries_path)
    df['day'] = df['hour'] // 24
    
    # 按日聚合
    daily_stats = df.groupby('day').agg({
        'load_mw': ['sum', 'max', 'mean'],
        'pv_mw': 'sum',
        'wind_mw': 'sum'
    }).reset_index()
    
    daily_stats.columns = ['day', 'load_sum', 'load_max', 'load_mean', 
                          'pv_sum', 'wind_sum']
    daily_stats['renewable_sum'] = daily_stats['pv_sum'] + daily_stats['wind_sum']
    
    typical_days = []
    
    # 1. 最高负荷日（前3天）
    high_load_days = daily_stats.nlargest(3, 'load_sum')['day'].tolist()
    typical_days.extend(high_load_days)
    print(f"最高负荷日: {high_load_days}")
    
    # 2. 最低负荷日（前2天）
    low_load_days = daily_stats.nsmallest(2, 'load_sum')['day'].tolist()
    typical_days.extend(low_load_days)
    print(f"最低负荷日: {low_load_days}")
    
    # 3. 中等负荷日（选3个接近中位数的日子）
    median_load = daily_stats['load_sum'].median()
    daily_stats['load_diff'] = abs(daily_stats['load_sum'] - median_load)
    medium_load_days = daily_stats.nsmallest(3, 'load_diff')['day'].tolist()
    typical_days.extend([d for d in medium_load_days if d not in typical_days])
    print(f"中等负荷日: {medium_load_days[:3]}")
    
    # 4. 高可再生日（前2天）
    high_renewable_days = daily_stats.nlargest(2, 'renewable_sum')['day'].tolist()
    typical_days.extend([d for d in high_renewable_days if d not in typical_days])
    print(f"高可再生日: {high_renewable_days}")
    
    return typical_days[:n_days]


def solve_multiple_days_benders(system_model: PowerSystemModel, 
                                typical_days: list,
                                max_iterations: int = 30,
                                optimality_gap: float = 0.005,
                                verbose: bool = True) -> dict:
    """
    多日Benders求解
    
    Args:
        system_model: 电力系统模型
        typical_days: 典型日索引列表
        max_iterations: 每日最大迭代次数
        optimality_gap: 收敛间隙
        verbose: 是否打印详细信息
        
    Returns:
        包含每日结果和综合配置的字典
    """
    results = {}
    
    for day_idx in typical_days:
        if verbose:
            print(f"\n{'='*80}")
            print(f"求解 Day {day_idx}")
            print(f"{'='*80}")
        
        day_data = system_model.get_day_data(day_idx)
        result = system_model.solve_single_day_benders(
            day_data=day_data,
            day_index=day_idx,
            max_iterations=max_iterations,
            optimality_gap=optimality_gap,
            verbose=verbose
        )
        
        results[day_idx] = result
        
        if verbose:
            if result['feasible']:
                print(f"✓ Day {day_idx} 收敛: {result['objective']:,.0f} 元/天")
                # 打印PSH配置
                for psh_id, cap in result['psh_capacity'].items():
                    if cap['installed']:
                        print(f"  {psh_id}: {cap['energy_capacity']:.0f} MWh")
            else:
                print(f"✗ Day {day_idx} 失败: {result.get('reason', 'unknown')}")
    
    return results


def synthesize_psh_configuration(results: dict, strategy: str = 'voting') -> dict:
    """
    综合多日结果确定最终PSH配置
    
    策略：
    - 'union': 取并集（最保守，只要有一天需要就建）
    - 'intersection': 取交集（最激进，所有天都需要才建）
    - 'voting': 投票机制（超过阈值比例的天需要才建）
    - 'weighted': 加权投票（高负荷日权重更高）
    
    Args:
        results: 多日Benders求解结果
        strategy: 综合策略
        
    Returns:
        最终PSH配置
    """
    psh_votes = {}  # {psh_id: [installed_count, total_days]}
    
    # 统计每个站点被选中的次数
    for day_idx, result in results.items():
        if not result['feasible']:
            continue
            
        for psh_id, cap in result['psh_capacity'].items():
            if psh_id not in psh_votes:
                psh_votes[psh_id] = {'count': 0, 'total': 0, 
                                    'avg_capacity': 0, 'capacities': []}
            
            psh_votes[psh_id]['total'] += 1
            if cap['installed']:
                psh_votes[psh_id]['count'] += 1
                psh_votes[psh_id]['capacities'].append(cap['energy_capacity'])
    
    # 计算平均容量
    for psh_id in psh_votes:
        if psh_votes[psh_id]['capacities']:
            psh_votes[psh_id]['avg_capacity'] = np.mean(psh_votes[psh_id]['capacities'])
    
    # 应用综合策略
    final_config = {}
    
    if strategy == 'union':
        # 并集：只要有一天需要就建
        for psh_id, votes in psh_votes.items():
            installed = votes['count'] > 0
            final_config[psh_id] = {
                'installed': installed,
                'power_capacity': votes['avg_capacity'] / 4 if installed else 0.0,
                'energy_capacity': votes['avg_capacity'] if installed else 0.0
            }
    
    elif strategy == 'intersection':
        # 交集：所有天都需要才建
        for psh_id, votes in psh_votes.items():
            installed = votes['count'] == votes['total']
            final_config[psh_id] = {
                'installed': installed,
                'power_capacity': votes['avg_capacity'] / 4 if installed else 0.0,
                'energy_capacity': votes['avg_capacity'] if installed else 0.0
            }
    
    elif strategy == 'voting':
        # 投票：超过60%的天需要才建
        threshold = 0.6
        for psh_id, votes in psh_votes.items():
            ratio = votes['count'] / votes['total'] if votes['total'] > 0 else 0
            installed = ratio >= threshold
            final_config[psh_id] = {
                'installed': installed,
                'power_capacity': votes['avg_capacity'] / 4 if installed else 0.0,
                'energy_capacity': votes['avg_capacity'] if installed else 0.0
            }
    
    elif strategy == 'weighted':
        # 加权投票：高负荷日权重更高（待实现）
        raise NotImplementedError("Weighted strategy not implemented yet")
    
    return final_config, psh_votes


def verify_configuration(system_model: PowerSystemModel,
                        psh_config: dict,
                        test_days: list,
                        verbose: bool = True) -> dict:
    """
    验证PSH配置在测试日上的表现
    
    Args:
        system_model: 电力系统模型
        psh_config: PSH配置
        test_days: 测试日索引列表
        verbose: 是否打印详细信息
        
    Returns:
        验证结果统计
    """
    results = []
    
    for day_idx in test_days:
        day_data = system_model.get_day_data(day_idx)
        sub_result = system_model._solve_subproblem(day_data, psh_config)
        
        if sub_result['status'] == 'optimal':
            results.append({
                'day': day_idx,
                'feasible': True,
                'total_cost': sub_result['operation_cost'],
                'load_shed': sub_result['load_shed_mwh'],
                'psh_charge': sub_result['psh_charge_mwh'],
                'psh_discharge': sub_result['psh_discharge_mwh']
            })
        else:
            results.append({
                'day': day_idx,
                'feasible': False
            })
    
    # 统计
    df = pd.DataFrame(results)
    
    stats = {
        'feasible_days': df['feasible'].sum(),
        'total_days': len(test_days),
        'avg_cost': df[df['feasible']]['total_cost'].mean(),
        'avg_load_shed': df[df['feasible']]['load_shed'].mean(),
        'total_load_shed': df[df['feasible']]['load_shed'].sum(),
        'avg_psh_charge': df[df['feasible']]['psh_charge'].mean(),
        'avg_psh_discharge': df[df['feasible']]['psh_discharge'].mean()
    }
    
    if verbose:
        print("\n" + "="*80)
        print("验证结果统计")
        print("="*80)
        print(f"可行天数: {stats['feasible_days']}/{stats['total_days']}")
        print(f"平均成本: {stats['avg_cost']:,.0f} 元/天")
        print(f"平均切负荷: {stats['avg_load_shed']:,.0f} MWh/天")
        print(f"总切负荷: {stats['total_load_shed']:,.0f} MWh")
        print(f"PSH平均充电: {stats['avg_psh_charge']:,.0f} MWh/天")
        print(f"PSH平均放电: {stats['avg_psh_discharge']:,.0f} MWh/天")
    
    return stats, df


def main_typical_days_workflow():
    """
    典型日Benders分解完整流程
    """
    print("\n" + "="*80)
    print(" "*20 + "典型日Benders分解流程")
    print("="*80)
    
    # 1. 初始化模型
    print("\n[1/5] 初始化电力系统模型...")
    system_model = PowerSystemModel(
        system_constants_path="step1_systemConstants_20251030_204710.json",
        network_topology_path="network_topology.json",
        timeseries_data_path="data/step1_preprocess/step1_timeseriesData_20251030_204710.csv"
    )
    
    # 2. 选取典型日
    print("\n[2/5] 选取典型日...")
    typical_days = select_typical_days(
        "data/step1_preprocess/step1_timeseriesData_20251030_204710.csv",
        n_days=10
    )
    print(f"选定典型日: {typical_days}")
    
    # 3. 多日Benders求解
    print("\n[3/5] 多日Benders求解...")
    results = solve_multiple_days_benders(
        system_model,
        typical_days,
        max_iterations=30,
        optimality_gap=0.005,
        verbose=True
    )
    
    # 4. 综合PSH配置
    print("\n[4/5] 综合PSH配置...")
    final_config, votes = synthesize_psh_configuration(results, strategy='voting')
    
    print("\n最终PSH配置（投票策略，阈值60%）:")
    for psh_id, config in final_config.items():
        if config['installed']:
            vote_info = votes[psh_id]
            print(f"  {psh_id}: {config['energy_capacity']:.0f} MWh "
                  f"(投票: {vote_info['count']}/{vote_info['total']})")
    
    # 5. 验证配置
    print("\n[5/5] 验证最终配置...")
    stats, verify_df = verify_configuration(
        system_model,
        final_config,
        typical_days,
        verbose=True
    )
    
    # 保存结果
    timestamp = datetime.now().strftime("%Y%m%d_%H%M%S")
    output_dir = Path("data/typical_days_benders")
    output_dir.mkdir(parents=True, exist_ok=True)
    
    verify_df.to_csv(output_dir / f"verification_{timestamp}.csv", index=False)
    print(f"\n结果已保存至: {output_dir / f'verification_{timestamp}.csv'}")
    
    return {
        'typical_days': typical_days,
        'benders_results': results,
        'final_config': final_config,
        'votes': votes,
        'verification_stats': stats,
        'verification_details': verify_df
    }


if __name__ == "__main__":
    # 运行完整流程
    workflow_results = main_typical_days_workflow()
    
    print("\n" + "="*80)
    print("流程完成！")
    print("="*80)
