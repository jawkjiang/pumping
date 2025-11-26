"""
场景生成示例

演示如何使用参数化数据生成系统创建不同测试场景。
"""

from pathlib import Path
import sys

# 添加项目路径
project_root = Path(__file__).parent.parent
sys.path.insert(0, str(project_root))

from data_generation import SyntheticDataGenerator, Scenarios


def generate_baseline_scenario():
    """
    生成基础场景（当前配置）
    
    特点：
    - 新能源装机: 16,720 MW (3个集中式)
    - 峰谷比: 2.0 (接近平坦)
    - 新能源占比: ~22%
    """
    
    print("\n" + "█" * 80)
    print("场景1：基础配置")
    print("█" * 80)
    
    generator = SyntheticDataGenerator(Scenarios.baseline(), "baseline")
    constants_file, typical_days_dir, summary_df = generator.generate_all_months()
    report = generator.validate_data()
    
    print("\n✓ 基础场景生成完成")
    print(f"  常数文件: {constants_file}")
    print(f"  典型日数据: {typical_days_dir}")
    
    return constants_file, typical_days_dir


def generate_high_renewable_scenario():
    """
    生成高新能源场景
    
    特点：
    - 新能源装机: 22,720 MW (增加6000 MW)
    - 峰谷比: 2.0
    - 新能源占比: ~30%
    
    优点: 新能源充足，可测试弃电情况
    """
    
    print("\n" + "█" * 80)
    print("场景2：高新能源配置")
    print("█" * 80)
    
    generator = SyntheticDataGenerator(Scenarios.high_renewable(), "high_renewable")
    constants_file, typical_days_dir, summary_df = generator.generate_all_months()
    report = generator.validate_data()
    
    print("\n✓ 高新能源场景生成完成")
    print(f"  常数文件: {constants_file}")
    print(f"  典型日数据: {typical_days_dir}")
    
    return constants_file, typical_days_dir


def generate_high_volatility_scenario():
    """
    生成高波动场景
    
    特点：
    - 新能源装机: 16,720 MW
    - 峰谷比: 3.0 (高波动)
    - 日波动因子: 0.5 (±50%)
    - 新能源占比: ~22% (但波动大)
    
    优点: 负荷波动大，对储能充电/放电周期多，适合展示储能调度
    """
    
    print("\n" + "█" * 80)
    print("场景3：高波动配置")
    print("█" * 80)
    
    generator = SyntheticDataGenerator(Scenarios.high_volatility(), "high_volatility")
    constants_file, typical_days_dir, summary_df = generator.generate_all_months()
    report = generator.validate_data()
    
    print("\n✓ 高波动场景生成完成")
    print(f"  常数文件: {constants_file}")
    print(f"  典型日数据: {typical_days_dir}")
    
    return constants_file, typical_days_dir


def generate_distributed_renewable_scenario():
    """
    生成分布式新能源场景
    
    特点：
    - 新能源装机: 21,720 MW (16,720 + 5,000)
    - 分布式新能源: 5,000 MW 分散在10个节点
    - 峰谷比: 2.0
    - 新能源占比: ~30%
    
    优点: 分布式新能源绕过DC功角约束，可运行更多新能源
    """
    
    print("\n" + "█" * 80)
    print("场景4：分布式新能源配置")
    print("█" * 80)
    
    generator = SyntheticDataGenerator(Scenarios.distributed_renewable(), "distributed_renewable")
    constants_file, typical_days_dir, summary_df = generator.generate_all_months()
    report = generator.validate_data()
    
    print("\n✓ 分布式新能源场景生成完成")
    print(f"  常数文件: {constants_file}")
    print(f"  典型日数据: {typical_days_dir}")
    
    return constants_file, typical_days_dir


def generate_combined_high_scenario():
    """
    生成综合高级场景 ⭐ 推荐用于测试储能价值
    
    特点：
    - 新能源装机: 27,720 MW (16,720 + 5,000 + 6,000)
    - 分布式新能源: 5,000 MW
    - 峰谷比: 3.0 (高波动)
    - 日波动因子: 0.5
    - 新能源占比: ~40%+
    
    关键特性:
    1. ✓ 新能源充分 (40%+ 占比) → 有充电机会
    2. ✓ 负荷波动大 (峰谷比3.0) → 有放电机会
    3. ✓ 分布式新能源 → 减轻DC功角压力
    4. ✓ 每日多个峰/谷周期 → 多次储能循环
    
    预期结果:
    - 储能价值明显
    - 适合展示储能在高新能源时代的调度作用
    """
    
    print("\n" + "█" * 80)
    print("场景5：综合高级配置 ⭐ 推荐")
    print("█" * 80)
    
    generator = SyntheticDataGenerator(Scenarios.combined_high_scenario(), "combined_high")
    constants_file, typical_days_dir, summary_df = generator.generate_all_months()
    report = generator.validate_data()
    
    print("\n✓ 综合高级场景生成完成")
    print(f"  常数文件: {constants_file}")
    print(f"  典型日数据: {typical_days_dir}")
    
    return constants_file, typical_days_dir


def main():
    """
    主函数：生成所有场景
    """
    
    print("=" * 80)
    print("数据生成系统 - 多场景示例")
    print("=" * 80)
    
    print("\n本系统支持以下参数化场景：")
    print("1. baseline             - 基础配置（当前数据）")
    print("2. high_renewable       - 高新能源配置（增加新能源装机）")
    print("3. high_volatility      - 高波动配置（增加负荷波动性）")
    print("4. distributed_renewable- 分布式新能源配置（减轻功角约束）")
    print("5. combined_high ⭐     - 综合高级配置（推荐用于测试储能）")
    
    # 生成所有场景
    scenarios = [
        ("baseline", generate_baseline_scenario),
        ("high_renewable", generate_high_renewable_scenario),
        ("high_volatility", generate_high_volatility_scenario),
        ("distributed_renewable", generate_distributed_renewable_scenario),
        ("combined_high", generate_combined_high_scenario),
    ]
    
    results = {}
    
    for scenario_name, generator_func in scenarios:
        try:
            constants_file, typical_days_dir = generator_func()
            results[scenario_name] = {
                'status': 'success',
                'constants_file': str(constants_file),
                'typical_days_dir': str(typical_days_dir)
            }
        except Exception as e:
            print(f"\n✗ {scenario_name} 生成失败: {e}")
            import traceback
            traceback.print_exc()
            results[scenario_name] = {
                'status': 'failed',
                'error': str(e)
            }
    
    # 总结
    print("\n" + "=" * 80)
    print("生成结果总结")
    print("=" * 80)
    
    success_count = sum(1 for r in results.values() if r['status'] == 'success')
    failed_count = sum(1 for r in results.values() if r['status'] == 'failed')
    
    print(f"\n✓ 成功: {success_count} 个场景")
    print(f"✗ 失败: {failed_count} 个场景")
    
    if success_count > 0:
        print("\n生成的数据存储位置：")
        output_base = project_root / "data" / "output"
        print(f"  {output_base}")
        print("\n各场景可用于以下用途：")
        print("  - baseline: 与当前数据对比")
        print("  - high_renewable: 测试新能源消纳")
        print("  - high_volatility: 测试储能调度")
        print("  - distributed_renewable: 测试分散式新能源")
        print("  - combined_high: 测试高新能源+高波动+分散式综合场景 ⭐")
    
    print("\n" + "=" * 80)


if __name__ == '__main__':
    main()
