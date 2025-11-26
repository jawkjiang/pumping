# -*- coding: utf-8 -*-
"""
改进系统快速测试
"""

import sys
from pathlib import Path

project_root = Path(__file__).parent.parent
sys.path.insert(0, str(project_root))

from data_generation.config import DataGenerationConfig, Scenarios
from data_generation.improved_generator import ImprovedDataGenerator


def test_baseline_scenario():
    """测试基础场景"""
    print("\n" + "="*80)
    print("TEST: 基础场景 (保持原有数据)")
    print("="*80)
    
    config = DataGenerationConfig()
    print(f"\n配置:")
    print(f"  - 外受电装机: {sum(c['installed_mw'] for c in config.EXTERNAL_RENEWABLE.values()):.0f} MW")
    print(f"  - 峰谷比: {config.PEAK_VALLEY_RATIO:.1f}")
    print(f"  - 日波动: {config.DAILY_VOLATILITY_FACTOR*100:.0f}%")
    
    generator = ImprovedDataGenerator(config, "baseline")
    output_dir, summary = generator.generate_all_months()
    
    # 验证
    generator.validate_generation(1)
    generator.validate_generation(7)
    
    return True


def test_high_volatility_scenario():
    """测试高波动场景"""
    print("\n" + "="*80)
    print("TEST: 高波动场景")
    print("="*80)
    
    config = Scenarios.high_volatility()
    print(f"\n配置:")
    print(f"  - 外受电装机: {sum(c['installed_mw'] for c in config.EXTERNAL_RENEWABLE.values()):.0f} MW")
    print(f"  - 峰谷比: {config.PEAK_VALLEY_RATIO:.1f}")
    print(f"  - 日波动: {config.DAILY_VOLATILITY_FACTOR*100:.0f}%")
    
    generator = ImprovedDataGenerator(config, "high_volatility")
    output_dir, summary = generator.generate_all_months()
    
    # 验证
    generator.validate_generation(1)
    
    return True


def test_combined_scenario():
    """测试组合高难度场景"""
    print("\n" + "="*80)
    print("TEST: 综合高难度场景 (高新能源 + 高波动 + 分布式)")
    print("="*80)
    
    config = Scenarios.combined_high_scenario()
    print(f"\n配置:")
    print(f"  - 外受电装机: {sum(c['installed_mw'] for c in config.EXTERNAL_RENEWABLE.values()):.0f} MW")
    print(f"  - 分布式新能源: {sum(c['installed_mw'] for c in config.DISTRIBUTED_RENEWABLE.values()):.0f} MW")
    print(f"  - 峰谷比: {config.PEAK_VALLEY_RATIO:.1f}")
    print(f"  - 日波动: {config.DAILY_VOLATILITY_FACTOR*100:.0f}%")
    
    generator = ImprovedDataGenerator(config, "combined_high")
    output_dir, summary = generator.generate_all_months()
    
    # 验证
    generator.validate_generation(1)
    generator.validate_generation(7)
    
    return True


if __name__ == '__main__':
    try:
        success = test_baseline_scenario()
        success = test_high_volatility_scenario() and success
        success = test_combined_scenario() and success
        
        if success:
            print("\n" + "="*80)
            print("✓ 所有测试通过!")
            print("="*80)
        
    except Exception as e:
        print(f"\n✗ 测试失败: {e}")
        import traceback
        traceback.print_exc()
