"""
参数化数据生成系统集成指南

本文档说明如何将新的参数化数据生成系统集成到step1_preprocess_hunan.py中。
"""

# ============================================================================
# 1. 快速开始
# ============================================================================

"""
方式A: 使用预定义场景

from data_generation import SyntheticDataGenerator, Scenarios

# 选择场景
config = Scenarios.combined_high_scenario()  # 推荐用于测试储能

# 生成数据
generator = SyntheticDataGenerator(config, "my_scenario")
constants_file, typical_days_dir = generator.generate_all_months()[:2]
"""

# ============================================================================
# 2. 自定义配置
# ============================================================================

"""
方式B: 自定义参数

from data_generation import DataGenerationConfig, SyntheticDataGenerator

# 创建自定义配置
config = DataGenerationConfig()

# 调整参数
config.LOAD_BASE_MWH = 30000              # 日均负荷（MWh）
config.PEAK_VALLEY_RATIO = 3.0            # 峰谷比 (高波动)
config.DAILY_VOLATILITY_FACTOR = 0.5      # 日波动因子 (±50%)

# 调整新能源容量
config.EXTERNAL_RENEWABLE = {
    'CAPACITY_NINGXIANG': {'installed_mw': 8000, 'bus_id': 11},
    'CAPACITY_QISAO': {'installed_mw': 8000, 'bus_id': 86},
    'CAPACITY_YAZHONG': {'installed_mw': 4000, 'bus_id': 81},  # 增加
}

# 添加分布式新能源
config.DISTRIBUTED_RENEWABLE = {
    f'DG_{i}': {
        'bus_id': [1, 5, 10, 15, 20, 25, 30, 35, 40, 45][i],
        'installed_mw': 500,
        'pattern': 'solar'
    }
    for i in range(10)
}

# 验证配置
config.validate()
config.print_summary()

# 生成数据
generator = SyntheticDataGenerator(config, "custom_scenario")
constants_file, typical_days_dir, summary_df = generator.generate_all_months()
generator.validate_data()
"""

# ============================================================================
# 3. 配置参数说明
# ============================================================================

"""
关键参数说明：

【负荷参数】
- LOAD_BASE_MWH (int): 日均负荷，单位MWh
  默认值: 30470
  用途: 基础负荷量，越高意味着总体用电需求越大

- PEAK_VALLEY_RATIO (float): 峰谷比 (最大负荷 / 最小负荷)
  范围: 1.5 ~ 3.5
  默认值: 2.0
  低值(1.5-2.0): 负荷平坦，调度灵活性小
  高值(2.5-3.5): 负荷波动大，有利于展示储能价值 ⭐

- DAILY_VOLATILITY_FACTOR (float): 日内波动因子 (±%)
  范围: 0.0 ~ 0.5
  默认值: 0.0
  0.0: 无随机波动
  0.2-0.3: 温和波动
  0.5: 极端波动 ⭐

【新能源参数】
- EXTERNAL_RENEWABLE (dict): 集中式新能源配置
  字段:
    installed_mw (int): 装机容量，单位MW
    bus_id (int): 接入节点

- DISTRIBUTED_RENEWABLE (dict): 分布式新能源配置
  特点: 分散在多个节点，减轻DC功角约束压力
  容量: 通常500-2000 MW/个
  
- TOTAL_RENEWABLE_MULTIPLIER (float): 新能源倍数调整
  默认值: 1.0
  范围: 0.5 ~ 2.0
  作用: 快速调整所有新能源容量
  例: 1.5 = 所有新能源×1.5倍

【系统参数】
- BASE_POWER_MVA (int): 基准功率（单位MVA）
  默认值: 1000
  用途: DC潮流参数计算，通常无需改动

- ANGLE_LIMIT_RAD (float): 功角约束限制（弧度）
  默认值: π (180°)
  用途: DC潮流最大功角差，决定线路可通过功率
  
【火电/水电参数】
- THERMAL_MIN_OUTPUT_RATIO (float): 火电最小出力比
  默认值: 0.3 (30%)
  用途: 火电最小技术出力约束

- THERMAL_RAMP_RATE (float): 火电爬坡速率比
  默认值: 0.1 (10%/小时)

- HYDRO_DAILY_LIMIT_FACTOR (float): 水电日发电量上限系数
  默认值: 0.8 (装机*24*0.8)

【输出参数】
- OUTPUT_DIR (str): 输出目录路径
- DATA_DIR (str): 数据目录路径
"""

# ============================================================================
# 4. 预定义场景对比
# ============================================================================

"""
场景对比表：

┌─────────────────┬──────────┬─────────────┬──────────────┬─────────────┐
│ 场景             │新能源MW  │ 峰谷比      │ 分布式新能源 │ 推荐用途    │
├─────────────────┼──────────┼─────────────┼──────────────┼─────────────┤
│ baseline        │ 16,720   │ 2.0         │ 无           │ 对标当前    │
│ high_renewable  │ 22,720   │ 2.0         │ 无           │ 新能源消纳  │
│ high_volatility │ 16,720   │ 3.0         │ 无           │ 储能调度    │
│ distributed     │ 21,720   │ 2.0         │ 5,000 MW     │ 分散新能源  │
│ combined_high ⭐│ 27,720   │ 3.0         │ 5,000 MW     │ 综合测试    │
└─────────────────┴──────────┴─────────────┴──────────────┴─────────────┘

⭐ 推荐场景分析：
- 测试储能价值：combined_high_scenario()
  原因: 40%+ 新能源占比 + 峰谷比3.0 = 多次充放电机会
  
- 测试新能源消纳：high_renewable_scenario()
  原因: 30% 新能源占比 + 可能产生弃电
  
- 测试功角约束：distributed_renewable_scenario()
  原因: 分布式新能源能绕过功角约束，可验证约束影响
"""

# ============================================================================
# 5. 集成到step1_preprocess_hunan.py的方法
# ============================================================================

"""
集成步骤：

1. 导入模块
   from data_generation import SyntheticDataGenerator, Scenarios

2. 在处理逻辑前添加生成器调用：
   
   # 选择场景（可以通过命令行参数传入）
   scenario = sys.argv[1] if len(sys.argv) > 1 else "baseline"
   config = getattr(Scenarios, scenario + "()")
   
   # 生成数据
   generator = SyntheticDataGenerator(config, scenario)
   constants_file, typical_days_dir, summary_df = generator.generate_all_months()
   
3. 使用生成的数据文件
   - constants_file: 系统常数文件（JSON）
   - typical_days_dir: 典型日数据目录（JSON文件集合）

4. 后续处理保持不变
"""

# ============================================================================
# 6. 验证和调试
# ============================================================================

"""
验证步骤：

1. 配置验证
   config.validate()           # 检查参数范围和约束
   config.print_summary()      # 打印配置概览

2. 生成验证
   generator.validate_data()   # 检查生成数据合理性

3. 关键指标检查
   
   config.get_total_renewable_capacity()
   # 返回: 总新能源装机（MW）
   # 预期: ≥ 15,000 MW 时，有充分的新能源
   
   avg_daily_renewable = total_capacity * 24 * capacity_factor
   renewable_ratio = avg_daily_renewable / config.LOAD_BASE_MWH
   # 预期: 0.2 ~ 0.5 时，新能源占比合理
   
   4. 调试输出
   generator.config.print_summary()     # 当前配置
   summary_df  # 典型日汇总数据
"""

# ============================================================================
# 7. 常见问题解决
# ============================================================================

"""
Q1: 储能价值不明显，为什么？
A1: 检查以下参数：
   - 新能源占比 < 30%：增大TOTAL_RENEWABLE_MULTIPLIER
   - 峰谷比 < 2.5：增大PEAK_VALLEY_RATIO
   - 无分布式新能源：启用DISTRIBUTED_RENEWABLE
   → 建议使用 combined_high_scenario()

Q2: 如何快速增加新能源容量？
A2: 使用TOTAL_RENEWABLE_MULTIPLIER，例：
   config.TOTAL_RENEWABLE_MULTIPLIER = 1.5  # 容量×1.5倍
   或直接编辑各新能源的installed_mw

Q3: 如何模拟极端波动情况？
A3: 同时调整两个参数：
   config.PEAK_VALLEY_RATIO = 3.5           # 峰谷比极高
   config.DAILY_VOLATILITY_FACTOR = 0.5     # ±50%波动
   
Q4: DC功角约束会产生弃电吗？
A4: 会，在以下情况：
   - 新能源在功角受限节点（11, 81, 86）
   - 集中式新能源装机过大
   → 解决: 增加分布式新能源DISTRIBUTED_RENEWABLE

Q5: 如何验证生成的数据与当前数据一致？
A5: 使用baseline场景，对比输出JSON与当前数据的统计特性
"""

# ============================================================================
# 8. 性能和存储考虑
# ============================================================================

"""
性能指标：
- 生成12个月数据耗时: ~5-10 秒
- 输出文件大小: ~10-20 MB
- 内存占用: ~200-300 MB

优化建议：
- 按需生成特定月份而非全年
- 使用缓存避免重复生成
- 对大规模场景使用并行处理
"""

# ============================================================================
# 9. 扩展功能
# ============================================================================

"""
未来可扩展的功能：

1. 多风光互补模式
   - 类型: 'solar', 'wind', 'hydro', 'mixed'
   - 通过DISTRIBUTED_RENEWABLE的pattern字段配置

2. 负荷增长率
   - 支持年度或月度增长曲线
   - 参数: LOAD_GROWTH_RATE_PERCENT_PER_YEAR

3. 极端气象事件
   - 模拟极端天气导致的新能源波动
   - 参数: EXTREME_WEATHER_PROBABILITY

4. 系统备用要求
   - 火电/水电保留备用容量
   - 参数: RESERVE_REQUIREMENT_RATIO

5. 时间序列保真度提升
   - 使用实际风光数据的统计特性
   - 引入日相关性而非完全独立
"""

# ============================================================================
# 10. 使用示例代码
# ============================================================================

EXAMPLE_CODE = '''
"""
完整使用示例
"""

from pathlib import Path
from data_generation import SyntheticDataGenerator, Scenarios, DataGenerationConfig

# 方法1: 使用预定义高级场景（推荐）
print("生成综合高级场景...")
config = Scenarios.combined_high_scenario()
generator = SyntheticDataGenerator(config, "my_test_scenario")
constants_file, typical_days_dir, summary_df = generator.generate_all_months()
report = generator.validate_data()

# 方法2: 自定义参数
print("生成自定义场景...")
config = DataGenerationConfig()
config.PEAK_VALLEY_RATIO = 3.2
config.DAILY_VOLATILITY_FACTOR = 0.4
config.TOTAL_RENEWABLE_MULTIPLIER = 1.8

config.validate()
config.print_summary()

generator = SyntheticDataGenerator(config, "custom_scenario")
constants_file, typical_days_dir = generator.generate_all_months()[:2]

print(f"✓ 数据已生成")
print(f"  常数文件: {constants_file}")
print(f"  典型日目录: {typical_days_dir}")
'''

if __name__ == '__main__':
    print(__doc__)
    print(EXAMPLE_CODE)
