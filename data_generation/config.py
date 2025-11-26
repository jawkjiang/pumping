"""
数据生成系统全局配置

这个配置文件集中管理所有参数，使数据生成过程参数化和可控。
"""

import numpy as np
from dataclasses import dataclass, field
from typing import Dict, List, Tuple


@dataclass
class DataGenerationConfig:
    """数据生成配置类"""
    
    # ============ 1. 新能源配置 ============
    
    # 外受电（汇总在三个特高压站）
    EXTERNAL_RENEWABLE = {
        'Bus_11_宁湘直流': {
            'installed_mw': 8000,
            'distribution': 'centralized',
            'nodes': [11],
            'description': '宁夏-湘南直流'
        },
        'Bus_86_祁韶直流': {
            'installed_mw': 8000,
            'distribution': 'centralized',
            'nodes': [86],
            'description': '贵州-湘韶山直流'
        },
        'Bus_81_雅中直流': {
            'installed_mw': 2000,  # 注意：实际容量只有2000MW，不是8000MW
            'distribution': 'centralized',
            'nodes': [81],
            'description': '云南-长沙直流（经过长沙特高压）'
        }
    }
    
    # 分布式新能源（可选，用于提高新能源占比同时降低功角约束）
    DISTRIBUTED_RENEWABLE = {
        # 示例：在负荷较大的节点增加分布式新能源
        # 'Bus_43_梁州': {
        #     'installed_mw': 500,
        #     'distribution': 'distributed',
        #     'nodes': [43],
        #     'description': '梁州地区分布式光伏'
        # },
    }
    
    # 新能源容量因子曲线（按月份）
    # 定义了月度的容量因子模式，乘以装机容量得到该月平均发电能力
    CAPACITY_FACTOR_SEASONAL = {
        'winter': 0.35,   # 冬季（1月、12月）
        'spring': 0.40,   # 春季（2-4月）
        'summer': 0.60,   # 夏季（5-8月）
        'autumn': 0.45,   # 秋季（9-11月）
    }
    
    MONTH_TO_SEASON = {
        1: 'winter', 2: 'spring', 3: 'spring', 4: 'spring', 5: 'spring',
        6: 'summer', 7: 'summer', 8: 'summer',
        9: 'autumn', 10: 'autumn', 11: 'autumn', 12: 'winter'
    }
    
    # ============ 2. 负荷配置 ============
    
    # 负荷波动性参数
    LOAD_BASE_MWH = 30470  # 平均日负荷，MWh
    PEAK_VALLEY_RATIO = 2.0  # 峰值负荷 / 谷值负荷，推荐 2.0-3.5
    DAILY_VOLATILITY_FACTOR = 0.25  # 日内波动系数，推荐 0.1-0.5
    
    # 负荷分布到节点的方法
    # 'proportional': 按现有配置比例分配
    # 'uniform': 均匀分配
    # 'custom': 自定义分配
    LOAD_DISTRIBUTION_METHOD = 'proportional'
    
    # 如果选择 custom，定义自定义负荷分配
    NODAL_LOAD_WEIGHTS = {}  # {node_id: weight} 如果为空则使用 proportional
    
    # 负荷节点列表（当没有加载CSV数据时使用）
    # 这些是湖南电网中有负荷的节点
    LOAD_NODES = list(range(1, 51))  # 默认：1-50节点都有负荷
    
    # ============ 3. DC潮流参数 ============
    
    BASE_POWER_MVA = 1000  # 基准功率（MVA），用于标幺值转换
    ANGLE_LIMIT_RAD = np.pi  # 节点相角差限制（弧度），±π 表示 ±180度
    
    # ============ 4. 模型参数 ============
    
    # 火电约束
    THERMAL_MIN_OUTPUT_RATIO = 0.3  # 火电最小出力占比（占总容量的30%）
    THERMAL_RAMP_RATE = 0.5  # 爬坡速率（每小时，占总容量的50%）
    
    # 水电约束
    HYDRO_DAILY_LIMIT_FACTOR = 0.4  # 水电日发电量上限因子（占容量×24h的40%）
    
    # 储能约束
    BATTERY_EFFICIENCY = 0.90  # 往返效率
    BATTERY_POWER_TO_ENERGY_RATIO = 0.25  # 功率容量 / 能量容量比
    
    # ============ 5. 优化惩罚系数 ============
    
    PENALTY_CURTAILMENT = 10000  # 弃电惩罚（元/MWh）
    PENALTY_LOAD_SHEDDING = 100000  # 切负荷惩罚（元/MWh）
    
    # ============ 6. 输出配置 ============
    
    OUTPUT_DIR = "data/output"
    DATA_DIR = "data"  # 数据目录
    EXCEL_PATH = "data/src/Hunan_PSP_Input1107.xlsx"
    LOAD_DATA_DIR = "data/src"
    
    
    @classmethod
    def get_total_renewable_capacity(cls) -> float:
        """计算总新能源装机容量"""
        external = sum(v['installed_mw'] for v in cls.EXTERNAL_RENEWABLE.values())
        distributed = sum(v['installed_mw'] for v in cls.DISTRIBUTED_RENEWABLE.values())
        return external + distributed
    
    
    @classmethod
    def get_renewable_by_node(cls) -> Dict[int, float]:
        """按节点统计新能源容量"""
        renewable_by_node = {}
        
        for source_name, source_config in {**cls.EXTERNAL_RENEWABLE, **cls.DISTRIBUTED_RENEWABLE}.items():
            for node_id in source_config['nodes']:
                if node_id not in renewable_by_node:
                    renewable_by_node[node_id] = 0
                renewable_by_node[node_id] += source_config['installed_mw']
        
        return renewable_by_node
    
    
    @classmethod
    def validate(cls) -> Tuple[bool, List[str]]:
        """
        验证配置的合理性
        
        Returns:
            (is_valid, error_messages)
        """
        errors = []
        
        # 检查新能源容量
        if cls.get_total_renewable_capacity() == 0:
            errors.append("新能源总装机容量为0")
        
        # 检查负荷波动性
        if cls.PEAK_VALLEY_RATIO < 1.5:
            errors.append(f"峰谷比 {cls.PEAK_VALLEY_RATIO} 过低，推荐 2.0-3.5")
        if cls.PEAK_VALLEY_RATIO > 5.0:
            errors.append(f"峰谷比 {cls.PEAK_VALLEY_RATIO} 过高，推荐 2.0-3.5")
        
        # 检查波动性系数
        if cls.DAILY_VOLATILITY_FACTOR < 0 or cls.DAILY_VOLATILITY_FACTOR > 1:
            errors.append(f"日内波动系数 {cls.DAILY_VOLATILITY_FACTOR} 应在 0-1 之间")
        
        # 检查相角差限制
        if cls.ANGLE_LIMIT_RAD > np.pi:
            errors.append(f"相角差限制 {cls.ANGLE_LIMIT_RAD:.3f} 超过 π，物理上不合理")
        
        return len(errors) == 0, errors
    
    
    @classmethod
    def print_summary(cls):
        """打印配置摘要"""
        print("="*80)
        print("数据生成配置摘要")
        print("="*80)
        
        print(f"\n📊 新能源配置:")
        print(f"  总装机容量: {cls.get_total_renewable_capacity():.0f} MW")
        print(f"  外受电: {sum(v['installed_mw'] for v in cls.EXTERNAL_RENEWABLE.values()):.0f} MW")
        print(f"  分布式: {sum(v['installed_mw'] for v in cls.DISTRIBUTED_RENEWABLE.values()):.0f} MW")
        
        print(f"\n📈 负荷配置:")
        print(f"  平均日负荷: {cls.LOAD_BASE_MWH:.0f} MWh")
        print(f"  峰谷比: {cls.PEAK_VALLEY_RATIO:.2f}")
        print(f"  日内波动系数: {cls.DAILY_VOLATILITY_FACTOR:.2f}")
        
        print(f"\n⚡ DC潮流参数:")
        print(f"  基准功率: {cls.BASE_POWER_MVA:.0f} MVA")
        print(f"  相角差限制: ±{cls.ANGLE_LIMIT_RAD/np.pi:.2f}π")
        
        print(f"\n💰 惩罚系数:")
        print(f"  弃电: {cls.PENALTY_CURTAILMENT:.0f} 元/MWh")
        print(f"  切负荷: {cls.PENALTY_LOAD_SHEDDING:.0f} 元/MWh")
        
        # 验证
        is_valid, errors = cls.validate()
        if is_valid:
            print(f"\n✅ 配置验证通过")
        else:
            print(f"\n⚠️  配置警告:")
            for error in errors:
                print(f"  - {error}")


# ============ 预定义场景 ============

class Scenarios:
    """预定义的数据生成场景"""
    
    @staticmethod
    def baseline() -> DataGenerationConfig:
        """基础配置（当前状态）"""
        return DataGenerationConfig()
    
    
    @staticmethod
    def high_renewable() -> DataGenerationConfig:
        """高比例新能源场景"""
        config = DataGenerationConfig()
        
        # 增加50%的新能源容量
        config.EXTERNAL_RENEWABLE['Bus_11_宁湘直流']['installed_mw'] = 12000
        config.EXTERNAL_RENEWABLE['Bus_86_祁韶直流']['installed_mw'] = 12000
        config.EXTERNAL_RENEWABLE['Bus_81_雅中直流']['installed_mw'] = 3000
        
        return config
    
    
    @staticmethod
    def high_volatility() -> DataGenerationConfig:
        """高波动负荷场景"""
        config = DataGenerationConfig()
        
        # 增加负荷波动性
        config.PEAK_VALLEY_RATIO = 3.0
        config.DAILY_VOLATILITY_FACTOR = 0.4
        
        return config
    
    
    @staticmethod
    def distributed_renewable() -> DataGenerationConfig:
        """分布式新能源场景"""
        config = DataGenerationConfig()
        
        # 添加分布式新能源，降低功角约束压力
        distributed_nodes = [17, 19, 20, 23, 43, 58, 62, 69, 75, 76]
        config.DISTRIBUTED_RENEWABLE = {
            f'Bus_{node}_分布式': {
                'installed_mw': 500,
                'distribution': 'distributed',
                'nodes': [node],
                'description': f'节点{node}分布式光伏'
            }
            for node in distributed_nodes
        }
        
        return config
    
    
    @staticmethod
    def combined_high_scenario() -> DataGenerationConfig:
        """组合高难度场景：高新能源 + 高波动 + 分布式"""
        config = DataGenerationConfig()
        
        # 高新能源
        config.EXTERNAL_RENEWABLE['Bus_11_宁湘直流']['installed_mw'] = 12000
        config.EXTERNAL_RENEWABLE['Bus_86_祁韶直流']['installed_mw'] = 12000
        config.EXTERNAL_RENEWABLE['Bus_81_雅中直流']['installed_mw'] = 3000
        
        # 高波动
        config.PEAK_VALLEY_RATIO = 3.0
        config.DAILY_VOLATILITY_FACTOR = 0.5
        
        # 分布式
        distributed_nodes = [17, 19, 20, 23, 43, 58, 62, 69, 75, 76]
        config.DISTRIBUTED_RENEWABLE = {
            f'Bus_{node}_分布式': {
                'installed_mw': 500,
                'distribution': 'distributed',
                'nodes': [node],
                'description': f'节点{node}分布式光伏'
            }
            for node in distributed_nodes
        }
        
        return config


if __name__ == '__main__':
    # 打印基础配置
    print("基础场景:")
    DataGenerationConfig.print_summary()
    
    print("\n" + "="*80)
    print("高新能源场景:")
    Scenarios.high_renewable().print_summary()
    
    print("\n" + "="*80)
    print("组合高难度场景:")
    Scenarios.combined_high_scenario().print_summary()
