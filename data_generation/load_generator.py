"""
负荷数据生成器

负责根据配置生成各月份的负荷数据，支持多种波动模式。
"""

import numpy as np
import pandas as pd
from pathlib import Path
from typing import Dict, Tuple
from .config import DataGenerationConfig


class LoadGenerator:
    """负荷数据生成器"""
    
    def __init__(self, config: DataGenerationConfig):
        self.config = config
        self.base_load_data = None
        
    
    def load_base_data(self, csv_file: str) -> pd.DataFrame:
        """
        加载基础负荷数据
        
        Args:
            csv_file: 包含城市负荷数据的CSV文件路径
        
        Returns:
            DataFrame with columns as city names and index as hour labels
        """
        try:
            df = pd.read_csv(csv_file, index_col=0)
            self.base_load_data = df
            print(f"✓ 加载基础负荷数据: {csv_file}")
            return df
        except Exception as e:
            print(f"✗ 无法加载负荷数据: {e}")
            return None
    
    
    def generate_hourly_curve(self, month: int, base_value: float) -> np.ndarray:
        """
        生成24小时的负荷曲线
        
        参数特性：
        - 工作日：低谷（0-6h）-> 上升 -> 高峰（11-15h）-> 下降 -> 晚峰（19-21h）-> 低谷
        - 双高峰模式：上午高峰 + 晚间高峰
        
        Args:
            month: 月份（1-12）
            base_value: 基础负荷值
        
        Returns:
            24小时的负荷曲线
        """
        
        # 双高峰工作日负荷模式（相对系数，0-1）
        typical_day_pattern = np.array([
            0.55, 0.50, 0.45, 0.42, 0.43, 0.45,  # 0-5h: 低谷
            0.50, 0.60, 0.75, 0.85, 0.92, 0.98,  # 6-11h: 上升到上午高峰
            0.95, 0.92, 0.90, 0.88, 0.85, 0.80,  # 12-17h: 下降
            0.82, 0.88, 0.95, 0.92, 0.80, 0.65,  # 18-23h: 晚间高峰
        ])
        
        # 按峰谷比调整
        peak_factor = self.config.PEAK_VALLEY_RATIO
        valley_min = 1 / (1 + (peak_factor - 1) * 0.5)  # 约0.4-0.5
        peak_max = valley_min * peak_factor  # 约0.8-1.0
        
        # 重新标度曲线
        pattern_min = typical_day_pattern.min()
        pattern_max = typical_day_pattern.max()
        pattern_range = pattern_max - pattern_min
        
        normalized_pattern = valley_min + (typical_day_pattern - pattern_min) / pattern_range * (peak_max - valley_min)
        
        # 加入日随机波动
        volatility = self.config.DAILY_VOLATILITY_FACTOR
        random_noise = np.random.normal(0, volatility * 0.05, 24)
        
        # 月份季节性调整
        season = self.config.MONTH_TO_SEASON[month]
        season_factors = {
            'winter': 1.10,   # 冬季负荷高
            'spring': 0.95,
            'summer': 1.05,   # 夏季高空调负荷
            'autumn': 0.90
        }
        season_factor = season_factors.get(season, 1.0)
        
        # 生成最终曲线
        hourly_load = base_value * normalized_pattern * (1 + random_noise) * season_factor
        hourly_load = np.maximum(hourly_load, 0)  # 确保非负
        
        return hourly_load
    
    
    def allocate_to_nodes(self, total_load: np.ndarray, month: int) -> Dict[int, np.ndarray]:
        """
        将总负荷分配到各个节点
        
        Args:
            total_load: 24小时总负荷
            month: 月份
        
        Returns:
            {node_id: [24小时负荷值]}
        """
        
        # 如果有加载的基础数据，使用它
        if self.base_load_data is not None:
            month_str = f"{month}月"
            if month_str in self.base_load_data.index:
                month_data = self.base_load_data.loc[month_str]
                
                # 按配置方法分配
                if self.config.LOAD_DISTRIBUTION_METHOD == 'proportional':
                    weights = month_data / month_data.sum()
                elif self.config.LOAD_DISTRIBUTION_METHOD == 'uniform':
                    weights = np.ones(len(month_data)) / len(month_data)
                elif self.config.LOAD_DISTRIBUTION_METHOD == 'custom':
                    weights = self.config.NODAL_LOAD_WEIGHTS
                else:
                    weights = month_data / month_data.sum()
                
                nodal_loads = {}
                for node_id, weight in enumerate(month_data.index):
                    try:
                        node_num = int(weight)
                        nodal_loads[node_num] = total_load * weights[weight]
                    except:
                        pass
                
                return nodal_loads
        
        # 如果没有加载的数据，使用配置中的均匀分配方案
        nodal_loads = {}
        if self.config.LOAD_DISTRIBUTION_METHOD == 'uniform' or self.base_load_data is None:
            # 均匀分配到所有负荷节点
            load_nodes = self.config.LOAD_NODES  # 从配置读取负荷节点列表
            num_nodes = len(load_nodes)
            
            if num_nodes > 0:
                for node_id in load_nodes:
                    nodal_loads[node_id] = total_load / num_nodes
            else:
                # 如果没有定义负荷节点，默认分配到节点1-50
                for node_id in range(1, 51):
                    nodal_loads[node_id] = total_load / 50
        elif self.config.LOAD_DISTRIBUTION_METHOD == 'custom':
            # 使用自定义权重
            for node_id, weight in self.config.NODAL_LOAD_WEIGHTS.items():
                nodal_loads[node_id] = total_load * weight
        
        return nodal_loads
    
    
    def generate_month(self, month: int) -> Dict:
        """
        生成某个月份的24小时负荷数据
        
        Args:
            month: 月份（1-12）
        
        Returns:
            [{hour: int, loads: {node_id: load_mw}}, ...]
        """
        
        # 生成24小时总负荷曲线
        total_load = self.generate_hourly_curve(month, self.config.LOAD_BASE_MWH / 24)
        
        # 分配到各节点
        nodal_loads = self.allocate_to_nodes(total_load, month)
        
        # 组织成输出格式
        month_data = []
        for hour in range(24):
            # 为每个节点创建该小时的负荷值
            loads_dict = {}
            for node_id, node_load_array in nodal_loads.items():
                # node_load_array 是一个包含24个值的numpy数组
                loads_dict[node_id] = float(node_load_array[hour])
            
            hour_data = {
                'hour': hour,
                'loads': loads_dict
            }
            month_data.append(hour_data)
        
        return month_data
    
    
    def generate_all_months(self, output_dir: Path) -> Dict[int, str]:
        """
        生成所有12个月的负荷数据
        
        Args:
            output_dir: 输出目录
        
        Returns:
            {month: 输出文件路径}
        """
        
        output_files = {}
        output_dir = Path(output_dir) / "typical_days"
        output_dir.mkdir(parents=True, exist_ok=True)
        
        for month in range(1, 13):
            try:
                month_data = self.generate_month(month)
                output_files[month] = month_data
                print(f"✓ 生成{month}月负荷数据")
            except Exception as e:
                print(f"✗ 生成{month}月负荷数据失败: {e}")
        
        return output_files


class HighVolatilityLoadGenerator(LoadGenerator):
    """高波动负荷生成器（覆盖 LoadGenerator 的模式）"""
    
    def generate_hourly_curve(self, month: int, base_value: float) -> np.ndarray:
        """
        生成高波动的24小时负荷曲线
        - 更大的峰谷差异
        - 随机波动更剧烈
        """
        
        # 更极端的双高峰模式
        typical_day_pattern = np.array([
            0.40, 0.35, 0.30, 0.28, 0.30, 0.35,  # 0-5h: 极低谷
            0.45, 0.65, 0.80, 0.90, 0.98, 1.00,  # 6-11h: 快速上升到上午高峰
            0.95, 0.90, 0.85, 0.80, 0.75, 0.70,  # 12-17h: 快速下降
            0.72, 0.85, 0.98, 0.95, 0.75, 0.50,  # 18-23h: 晚间高峰
        ])
        
        # 按峰谷比调整
        peak_factor = self.config.PEAK_VALLEY_RATIO
        valley_min = 1 / (1 + (peak_factor - 1) * 0.7)  # 更低的谷值
        peak_max = valley_min * peak_factor  # 更高的峰值
        
        pattern_min = typical_day_pattern.min()
        pattern_max = typical_day_pattern.max()
        pattern_range = pattern_max - pattern_min
        
        normalized_pattern = valley_min + (typical_day_pattern - pattern_min) / pattern_range * (peak_max - valley_min)
        
        # 更大的随机波动
        volatility = self.config.DAILY_VOLATILITY_FACTOR
        random_noise = np.random.normal(0, volatility * 0.1, 24)  # 更大的波动
        
        season = self.config.MONTH_TO_SEASON[month]
        season_factors = {
            'winter': 1.15,
            'spring': 0.95,
            'summer': 1.10,
            'autumn': 0.90
        }
        season_factor = season_factors.get(season, 1.0)
        
        hourly_load = base_value * normalized_pattern * (1 + random_noise) * season_factor
        hourly_load = np.maximum(hourly_load, 0)
        
        return hourly_load


if __name__ == '__main__':
    # 测试用例
    config = DataGenerationConfig()
    
    # 测试基础负荷生成
    generator = LoadGenerator(config)
    
    # 生成某月的数据
    month_data = generator.generate_month(7)  # 7月
    
    print(f"7月负荷数据示例:")
    print(f"第0小时: {month_data[0]}")
    print(f"第12小时: {month_data[12]}")
