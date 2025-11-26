# 湖南电网数据生成系统

## 概述

本目录包含湖南电网模型的**参数化数据生成脚本**，用于生成可控的模拟数据。

## 核心问题与解决方案

### 当前面临的问题

1. **新能源容量受限**
   - 当前集中在 Bus 11/81/86 三个节点
   - 总量 8720 MW，受 DC 潮流功角限制
   - **解决方案**：添加分布式新能源到其他节点

2. **负荷波动性不足**
   - 当前负荷基本为常数或缓慢变化
   - 无法充分体现新能源波动性与负荷波动性的错配
   - **解决方案**：增加负荷的日内波动系数

3. **储能调度不合理**
   - 由于新能源不足 + 功角瓶颈，储能被迫低谷充、高峰放
   - 现在功角瓶颈解决后，储能利用率下降
   - **解决方案**：增加新能源占比，制造缺电时段

## 数据生成脚本结构

```
data_generation/
├── README.md (本文件)
├── config.py              # 全局配置和参数
├── generators/
│   ├── __init__.py
│   ├── load_generator.py   # 负荷数据生成
│   ├── renewable_generator.py  # 新能源数据生成
│   └── network_generator.py    # 网架数据生成 (从Excel读取)
├── synthetic_data.py       # 主脚本，协调各生成器
└── examples/
    ├── high_renewable_scenario.py     # 高比例新能源场景
    ├── high_volatility_load.py        # 高波动负荷场景
    └── distributed_renewable.py       # 分布式新能源场景
```

## 各模块说明

### 1. `config.py` - 全局配置

定义所有可调参数：

```python
class DataGenerationConfig:
    # 新能源配置
    RENEWABLE_SOURCES = {
        'Bus_11_宁湘': {'installed_mw': 8000, 'distribution': 'centralized'},
        'Bus_86_祁韶': {'installed_mw': 8000, 'distribution': 'centralized'},
        'Bus_81_雅中': {'installed_mw': 2000, 'distribution': 'centralized'},
        # ... 新增分布式新能源
    }
    
    # 负荷配置
    LOAD_VOLATILITY_FACTOR = 0.3  # 负荷波动系数（0.1-1.0）
    PEAK_VALLEY_RATIO = 2.5       # 峰谷比
    
    # DC潮流参数
    BASE_POWER_MVA = 1000
    ANGLE_LIMIT_RAD = np.pi       # 相角差限制
```

### 2. `load_generator.py` - 负荷生成

- **输入**：城市负荷数据 CSV + 波动性参数
- **处理**：
  1. 读取基础负荷曲线
  2. 应用日内波动（高峰/低谷比例）
  3. 分配到各节点
- **输出**：24小时负荷数据 (MW/hour)

**关键参数**：
- `peak_valley_ratio`: 峰谷负荷比（推荐 2.0-3.5）
- `daily_volatility`: 日内波动系数（推荐 0.2-0.5）
- `nodal_variance`: 节点间方差（推荐 0.1-0.3）

### 3. `renewable_generator.py` - 新能源生成

- **输入**：新能源节点 + 装机容量 + 容量因子曲线
- **处理**：
  1. 定义月度容量因子曲线（基于实际太阳辐照/风速）
  2. 生成24小时发电曲线
  3. 支持多种分布策略
- **输出**：24小时新能源发电 (MW/hour)

**新增功能**：
- **分布式新能源**：在 10+ 个负荷节点均匀分布
- **可配置容量因子**：月度、季度或自定义曲线

### 4. `network_generator.py` - 网架数据

- 从 Excel 读取节点和线路数据（保持不变）
- 添加参数验证

## 使用示例

### 场景 1：基础配置（当前状态）

```python
from data_generation.synthetic_data import SyntheticDataGenerator
from data_generation.config import DataGenerationConfig

config = DataGenerationConfig()
generator = SyntheticDataGenerator(config)
generator.generate_all_months()
```

### 场景 2：高比例新能源 + 高波动负荷

```python
config = DataGenerationConfig()
config.RENEWABLE_SOURCES['Bus_11_宁湘']['installed_mw'] = 12000  # 增加50%
config.LOAD_VOLATILITY_FACTOR = 0.5   # 波动性翻倍
config.PEAK_VALLEY_RATIO = 3.5        # 峰谷比增加

generator = SyntheticDataGenerator(config)
generator.generate_all_months()
```

### 场景 3：分布式新能源

```python
config = DataGenerationConfig()

# 添加分布式新能源到10个负荷节点
distributed_capacity = {
    'Bus_' + str(i): {'installed_mw': 500, 'distribution': 'distributed'}
    for i in [17, 19, 20, 23, 43, 58, 62, 69, 75, 76]
}
config.RENEWABLE_SOURCES.update(distributed_capacity)

# 总新能源容量现在是 8720 + 5000 = 13720 MW
generator = SyntheticDataGenerator(config)
generator.generate_all_months()
```

## 参数调整指南

### 为了体现储能价值，需要调整的参数

| 参数 | 当前值 | 目标值 | 效果 |
|-----|-------|-------|------|
| 总新能源容量 | 16720 MW | 20000+ MW | 增加新能源占比 |
| 分布式新能源 | 0 MW | 5000 MW | 降低功角约束 |
| 负荷波动系数 | 0.2 | 0.4-0.5 | 增加峰谷落差 |
| 峰谷比 | 2.0 | 2.5-3.5 | 扩大调度空间 |

### 验证数据合理性

```python
# 生成后检查关键指标
generator = SyntheticDataGenerator(config)
generator.validate_data()

# 输出：
# - 新能源占比 (推荐 30-50%)
# - 负荷峰谷比 (推荐 2.0-3.5)
# - 功角约束利用率 (推荐 70-90%)
# - 储能充放电机会 (推荐 >5次/天)
```

## 文件输出结构

```
data/step1_preprocess_hunan/
├── system_constants_hunan_20251124_XXXXXX.json
├── typical_days/
│   ├── typical_day_month01.json
│   ├── typical_day_month02.json
│   └── ...
└── typical_days_summary.csv
```

## 下一步工作

1. **实现 `config.py`** - 集中管理所有参数
2. **模块化负荷生成** - 支持多种波动模式
3. **模块化新能源生成** - 支持集中/分布式
4. **场景生成器** - 预定义常见场景
5. **数据验证工具** - 检查数据合理性
