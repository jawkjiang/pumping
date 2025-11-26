"""
对比测试：Step5b vs Step7

Step5b: 固定转速机组
Step7: DFI vs 固定转速机组选择

目的：找出Step7为什么子问题持续无可行解
"""

import json
from pathlib import Path
from step5b_hunan_benders import HunanGridBendersModel as Step5bModel
from step7_dfi_fixed_speed_comparison import DFIFixedSpeedBendersModel as Step7Model

def compare_system_constants():
    """对比系统常量"""
    print("="*80)
    print("1. 系统常量对比")
    print("="*80)
    
    # 查找最新的系统常量文件
    preprocess_dir = Path("data/step1_preprocess_hunan")
    const_files = list(preprocess_dir.glob("system_constants_hunan_*.json"))
    if not const_files:
        raise FileNotFoundError("未找到系统常量文件")
    system_constants_path = max(const_files, key=lambda p: p.stat().st_mtime)
    
    with open(system_constants_path, 'r', encoding='utf-8') as f:
        constants = json.load(f)
    
    print(f"系统常量文件: {system_constants_path}\n")
    print(f"火电机组数: {len(constants['thermal_units'])}")
    print(f"水电机组数: {len(constants['hydro_units'])}")
    print(f"已建PSH数: {len(constants.get('existing_psh', {}))}")
    print(f"线路数: {len(constants['transmission_lines'])}")
    print(f"节点数: {len(constants['buses'])}\n")
    
    return system_constants_path

def compare_models_initialization(system_constants_path):
    """对比模型初始化"""
    print("="*80)
    print("2. 模型初始化对比")
    print("="*80)
    
    typical_days_dir = "data/step1_preprocess_hunan/typical_days"
    
    # 初始化Step5b模型
    print("\n初始化Step5b模型...")
    step5b_model = Step5bModel(
        system_constants_path=str(system_constants_path),
        typical_days_dir=typical_days_dir
    )
    
    print(f"Step5b组件统计:")
    print(f"  火电: {len(step5b_model.thermal_units)}")
    print(f"  水电: {len(step5b_model.hydro_units)}")
    print(f"  已建PSH: {len(step5b_model.existing_psh)}")
    print(f"  候选PSH: {len(step5b_model.psh_units)}")
    print(f"  线路: {len(step5b_model.transmission_lines)}")
    print(f"  节点: {len(step5b_model.buses)}")
    
    # 初始化Step7模型
    print("\n初始化Step7模型...")
    step7_model = Step7Model(
        system_constants_path=str(system_constants_path),
        typical_days_dir=typical_days_dir
    )
    
    print(f"Step7组件统计:")
    print(f"  火电: {len(step7_model.thermal_units)}")
    print(f"  水电: {len(step7_model.hydro_units)}")
    print(f"  已建PSH: {len(step7_model.existing_psh)}")
    print(f"  候选PSH: {len(step7_model.psh_units)}")
    print(f"  线路: {len(step7_model.transmission_lines)}")
    print(f"  节点: {len(step7_model.buses)}")
    
    # 检查候选PSH配置差异
    print("\n候选PSH配置对比:")
    print("\nStep5b PSH配置:")
    for psh_id, psh in step5b_model.psh_units.items():
        print(f"  {psh_id}: bus={psh.params.bus_id}, "
              f"P_max={psh.params.max_power_capacity}, "
              f"E_max={psh.params.max_energy_capacity}")
    
    print("\nStep7 PSH配置:")
    for psh_id, psh in step7_model.psh_units.items():
        print(f"  {psh_id}: bus={psh.params.bus_id}, "
              f"P_max={psh.params.max_power_capacity}, "
              f"E_max={psh.params.max_energy_capacity}, "
              f"psh_type={psh.params.psh_type}")
    
    return step5b_model, step7_model

def test_single_subproblem(model, month_idx=0, force_psh=True):
    """测试单个子问题的可行性"""
    print("="*80)
    print(f"3. 测试单月子问题可行性 (Month {month_idx+1})")
    print("="*80)
    
    month_data = model.typical_days_data[month_idx]
    
    # 创建一个强制安装PSH的配置（为了测试）
    if force_psh:
        print("\n测试配置: 强制安装所有候选PSH")
        psh_capacity = {}
        for psh_id, psh in model.psh_units.items():
            # Step7需要psh_type，Step5b不需要但也不会使用
            psh_capacity[psh_id] = {
                'installed': True,
                'power_mw': 2000.0,  # 2000MW
                'energy_mwh': 8000.0,  # 8000MWh (4h满负荷)
                'psh_type': psh.params.psh_type if hasattr(psh.params, 'psh_type') else 'fixed_speed'
            }
    else:
        print("\n测试配置: 无PSH安装")
        psh_capacity = {}
        for psh_id, psh in model.psh_units.items():
            psh_capacity[psh_id] = {
                'installed': False,
                'power_mw': 0.0,
                'energy_mwh': 0.0,
                'psh_type': psh.params.psh_type if hasattr(psh.params, 'psh_type') else 'fixed_speed'
            }
    
    # 添加已建PSH信息
    for psh_id, psh in model.existing_psh.items():
        psh_capacity[psh_id] = {
            'installed': True,
            'power_mw': psh.params.max_power_capacity,
            'energy_mwh': psh.params.max_energy_capacity,
            'psh_type': psh.params.psh_type if hasattr(psh.params, 'psh_type') else 'fixed_speed'
        }
    
    print(f"\nPSH配置:")
    for psh_id, cap in psh_capacity.items():
        if cap['installed']:
            print(f"  {psh_id}: P={cap['power_mw']:.0f}MW, E={cap['energy_mwh']:.0f}MWh")
    
    # 求解子问题
    print(f"\n求解子问题...")
    result = model._solve_subproblem(month_data, psh_capacity, month_idx)
    
    if result['feasible']:
        print(f"[OK] 子问题可行")
        print(f"  运行成本: {result['operation_cost']:,.2f} 元/日")
        print(f"  成本分解:")
        print(f"    火电成本: {result['cost_breakdown']['thermal_cost']:,.2f}")
        print(f"    弃电惩罚: {result['cost_breakdown']['curtailment_penalty']:,.2f}")
        print(f"    切负荷惩罚: {result['cost_breakdown']['load_shed_penalty']:,.2f}")
        print(f"  性能指标:")
        pi = result['performance_indicators']
        print(f"    可再生能源利用率: {pi['renewable_utilization']:.2f}%")
        print(f"    供电可靠性: {pi['supply_reliability']:.2f}%")
    else:
        print(f"[FAIL] 子问题不可行")
    
    return result

def test_first_master_problem(model):
    """测试第一次master问题求解"""
    print("="*80)
    print("4. 测试第一次Master问题求解")
    print("="*80)
    
    print("\n求解Master问题 (无Benders割)...")
    master_result = model._solve_master_problem(benders_cuts=[])
    
    if master_result['feasible']:
        print(f"[OK] Master问题可行")
        print(f"  目标函数值: {master_result['objective']:,.2f} 元/年")
        print(f"  投资成本: {master_result['investment_cost']:,.2f} 元/年")
        print(f"  PSH配置:")
        for psh_id, cap in master_result['psh_capacity'].items():
            if cap['installed']:
                psh_type = "DFI" if isinstance(cap, dict) and cap.get('is_dfi') else "FixedSpeed"
                print(f"    {psh_id}: P={cap['power_capacity']:.0f}MW, "
                      f"E={cap['energy_capacity']:.0f}MWh, "
                      f"类型={psh_type}")
            else:
                print(f"    {psh_id}: 未安装")
    else:
        print(f"[FAIL] Master问题不可行")
    
    return master_result

def main():
    print("\n" + "="*80)
    print("Step5b vs Step7 对比测试")
    print("="*80 + "\n")
    
    # 1. 对比系统常量
    system_constants_path = compare_system_constants()
    
    # 2. 对比模型初始化
    step5b_model, step7_model = compare_models_initialization(system_constants_path)
    
    # 3. 测试Step5b的子问题
    print("\n" + "="*80)
    print("测试Step5b模型")
    print("="*80)
    result_5b = test_single_subproblem(step5b_model, month_idx=0, force_psh=True)
    
    # 4. 测试Step7的子问题
    print("\n" + "="*80)
    print("测试Step7模型")
    print("="*80)
    result_7 = test_single_subproblem(step7_model, month_idx=0, force_psh=True)
    
    # 5. 测试无PSH情况
    print("\n" + "="*80)
    print("测试Step7模型 (无PSH)")
    print("="*80)
    result_7_no_psh = test_single_subproblem(step7_model, month_idx=0, force_psh=False)
    
    # 6. 测试Master问题
    print("\n" + "="*80)
    print("测试Master问题")
    print("="*80)
    print("\nStep5b Master问题:")
    master_5b = test_first_master_problem(step5b_model)
    
    print("\nStep7 Master问题:")
    master_7 = test_first_master_problem(step7_model)
    
    print("\n" + "="*80)
    print("测试完成")
    print("="*80 + "\n")

if __name__ == "__main__":
    main()
