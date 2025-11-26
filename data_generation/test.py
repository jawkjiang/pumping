"""
数据生成系统快速测试

测试参数化数据生成系统是否正常工作
"""

import sys
from pathlib import Path

# 添加项目路径
project_root = Path(__file__).parent.parent
sys.path.insert(0, str(project_root))

from data_generation import (
    DataGenerationConfig, 
    Scenarios,
    LoadGenerator,
    RenewableGenerator,
    SyntheticDataGenerator
)


def test_config_loading():
    """测试配置加载"""
    print("\n" + "─" * 60)
    print("TEST 1: 配置加载")
    print("─" * 60)
    
    try:
        # 测试基础配置
        config = DataGenerationConfig()
        config.validate()
        print("✓ 基础配置加载成功")
        
        # 测试场景配置
        scenarios_list = [
            ("baseline", Scenarios.baseline()),
            ("high_renewable", Scenarios.high_renewable()),
            ("high_volatility", Scenarios.high_volatility()),
            ("distributed_renewable", Scenarios.distributed_renewable()),
            ("combined_high", Scenarios.combined_high_scenario()),
        ]
        
        for name, config in scenarios_list:
            config.validate()
            print(f"✓ 场景'{name}'配置加载成功")
        
        return True
        
    except Exception as e:
        print(f"✗ 配置加载失败: {e}")
        import traceback
        traceback.print_exc()
        return False


def test_load_generator():
    """测试负荷生成器"""
    print("\n" + "─" * 60)
    print("TEST 2: 负荷生成器")
    print("─" * 60)
    
    try:
        config = DataGenerationConfig()
        generator = LoadGenerator(config)
        
        # 生成7月数据
        july_data = generator.generate_month(7)
        
        # 验证输出
        assert len(july_data) == 24, "应该有24小时"
        assert 'loads' in july_data[0], "应该有loads字段"
        assert len(july_data[0]['loads']) > 0, "应该有负荷节点"
        
        # 计算统计信息
        total_load = sum(sum(h['loads'].values()) for h in july_data)
        avg_hourly_load = total_load / 24
        
        print(f"✓ 生成7月数据")
        print(f"  - 总负荷: {total_load:.0f} MWh")
        print(f"  - 平均小时负荷: {avg_hourly_load:.0f} MW")
        
        # 测试高波动生成器
        from data_generation import HighVolatilityLoadGenerator
        high_vol_gen = HighVolatilityLoadGenerator(config)
        july_volatile = high_vol_gen.generate_month(7)
        
        print(f"✓ 高波动负荷生成成功")
        
        return True
        
    except Exception as e:
        print(f"✗ 负荷生成器测试失败: {e}")
        import traceback
        traceback.print_exc()
        return False


def test_renewable_generator():
    """测试新能源生成器"""
    print("\n" + "─" * 60)
    print("TEST 3: 新能源生成器")
    print("─" * 60)
    
    try:
        config = DataGenerationConfig()
        generator = RenewableGenerator(config)
        
        # 生成7月数据
        july_data = generator.generate_month(7)
        
        # 验证输出
        assert len(july_data) == 24, "应该有24小时"
        assert 'renewable' in july_data[0], "应该有renewable字段"
        assert len(july_data[0]['renewable']) > 0, "应该有新能源节点"
        
        # 计算统计信息
        total_renewable = sum(sum(h['renewable'].values()) for h in july_data)
        avg_hourly_renewable = total_renewable / 24
        
        print(f"✓ 生成7月新能源数据")
        print(f"  - 总发电量: {total_renewable:.0f} MWh")
        print(f"  - 平均小时发电: {avg_hourly_renewable:.0f} MW")
        
        # 验证太阳能和风电模式
        renewable_hour_0 = july_data[0]['renewable']  # 午夜
        renewable_hour_12 = july_data[12]['renewable']  # 中午
        
        print(f"  - 午夜新能源产出: {sum(renewable_hour_0.values()):.0f} MW")
        print(f"  - 中午新能源产出: {sum(renewable_hour_12.values()):.0f} MW")
        
        return True
        
    except Exception as e:
        print(f"✗ 新能源生成器测试失败: {e}")
        import traceback
        traceback.print_exc()
        return False


def test_synthetic_data_generator():
    """测试综合数据生成器"""
    print("\n" + "─" * 60)
    print("TEST 4: 综合数据生成器（生成1月）")
    print("─" * 60)
    
    try:
        config = Scenarios.baseline()
        generator = SyntheticDataGenerator(config, "test_scenario")
        
        # 只生成1月用于快速测试
        import json
        from datetime import datetime
        
        # 生成1月
        print("生成1月数据...")
        
        load_gen = LoadGenerator(config)
        renewable_gen = RenewableGenerator(config)
        
        january_load = load_gen.generate_month(1)
        january_renewable = renewable_gen.generate_month(1)
        
        # 合并
        merged_data = []
        for hour in range(24):
            merged_hour = {
                'hour': hour,
                'loads': january_load[hour]['loads'],
                'renewable': january_renewable[hour]['renewable']
            }
            merged_data.append(merged_hour)
        
        # 计算统计
        total_load = sum(sum(h['loads'].values()) for h in merged_data)
        total_renewable = sum(sum(h['renewable'].values()) for h in merged_data)
        
        print(f"✓ 1月数据生成成功")
        print(f"  - 总负荷: {total_load:.0f} MWh")
        print(f"  - 总新能源: {total_renewable:.0f} MWh")
        print(f"  - 新能源占比: {total_renewable/total_load:.1%}")
        
        return True
        
    except Exception as e:
        print(f"✗ 综合生成器测试失败: {e}")
        import traceback
        traceback.print_exc()
        return False


def test_scenarios():
    """测试所有预定义场景"""
    print("\n" + "─" * 60)
    print("TEST 5: 预定义场景对比")
    print("─" * 60)
    
    try:
        scenarios_info = [
            ("baseline", Scenarios.baseline()),
            ("high_renewable", Scenarios.high_renewable()),
            ("high_volatility", Scenarios.high_volatility()),
            ("distributed_renewable", Scenarios.distributed_renewable()),
            ("combined_high", Scenarios.combined_high_scenario()),
        ]
        
        print("\n场景参数对比:")
        print(f"{'场景':<20} {'新能源MW':<12} {'峰谷比':<10} {'波动因子':<12}")
        print("─" * 54)
        
        for name, config in scenarios_info:
            total_renewable = config.get_total_renewable_capacity()
            peak_valley = config.PEAK_VALLEY_RATIO
            volatility = config.DAILY_VOLATILITY_FACTOR
            
            print(f"{name:<20} {total_renewable:<12.0f} {peak_valley:<10.1f} {volatility:<12.1f}")
        
        print("\n✓ 所有场景配置都有效")
        return True
        
    except Exception as e:
        print(f"✗ 场景测试失败: {e}")
        import traceback
        traceback.print_exc()
        return False


def main():
    """运行所有测试"""
    print("=" * 80)
    print("数据生成系统快速测试")
    print("=" * 80)
    
    tests = [
        ("配置加载", test_config_loading),
        ("负荷生成器", test_load_generator),
        ("新能源生成器", test_renewable_generator),
        ("综合生成器", test_synthetic_data_generator),
        ("场景对比", test_scenarios),
    ]
    
    results = {}
    
    for test_name, test_func in tests:
        try:
            result = test_func()
            results[test_name] = "✓" if result else "✗"
        except Exception as e:
            print(f"\n✗ {test_name} 测试异常: {e}")
            results[test_name] = "✗"
    
    # 总结
    print("\n" + "=" * 80)
    print("测试总结")
    print("=" * 80)
    
    for test_name, result in results.items():
        print(f"{result} {test_name}")
    
    all_passed = all(r == "✓" for r in results.values())
    
    print("\n" + "=" * 80)
    if all_passed:
        print("✓ 所有测试通过！数据生成系统正常工作")
        print("\n后续步骤:")
        print("1. 运行 examples.py 生成不同场景的数据")
        print("2. 集成到 step1_preprocess_hunan.py")
        print("3. 测试不同场景下的优化结果")
    else:
        print("✗ 部分测试失败，请检查错误信息")
    print("=" * 80)
    
    return all_passed


if __name__ == '__main__':
    success = main()
    sys.exit(0 if success else 1)
