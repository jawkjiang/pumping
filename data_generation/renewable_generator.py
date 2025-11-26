"""
新能源数据生成器

负责根据配置生成各月份的新能源（太阳能+风电）发电数据。
支持集中式（三大直流）和分布式新能源。
"""

import numpy as np
import pandas as pd
from pathlib import Path
from typing import Dict
from .config import DataGenerationConfig


class RenewableGenerator:
    """新能源数据生成器"""
    
    def __init__(self, config: DataGenerationConfig):
        self.config = config
    
    
    def get_solar_pattern(self, month: int) -> np.ndarray:
        """
        获取太阳能日发电曲线
        
        典型特征：
        - 上午逐渐上升（日出）
        - 中午达到高峰（12-13点）
        - 下午逐渐下降（日落）
        - 晚上和清晨无发电
        
        Args:
            month: 月份（1-12）
        
        Returns:
            24小时相对发电系数（0-1）
        """
        
        # 基础太阳能曲线（基于太阳辐照）
        base_solar = np.array([
            0.00, 0.00, 0.00, 0.00, 0.00, 0.00,  # 0-5h: 夜间
            0.05, 0.15, 0.35, 0.60, 0.80, 0.95,  # 6-11h: 上升
            1.00, 0.98, 0.90, 0.75, 0.55, 0.30,  # 12-17h: 高峰 + 下降
            0.10, 0.00, 0.00, 0.00, 0.00, 0.00,  # 18-23h: 黄昏 + 夜间
        ])
        
        # 月份季节性调整（南方冬季日照时间短，夏季长）
        season = self.config.MONTH_TO_SEASON[month]
        season_multipliers = {
            'winter': 0.70,    # 冬季日照强度弱
            'spring': 0.85,
            'summer': 1.00,    # 夏季日照最强
            'autumn': 0.90
        }
        
        pattern = base_solar * season_multipliers.get(season, 1.0)
        return pattern
    
    
    def get_wind_pattern(self, month: int) -> np.ndarray:
        """
        获取风电日发电曲线
        
        典型特征：
        - 风电相对随机，但有日变规律
        - 夜间风速通常较强（新能源储能充电机会）
        - 白天风速较弱
        
        Args:
            month: 月份（1-12）
        
        Returns:
            24小时相对发电系数（0-1）
        """
        
        # 基础风电曲线（夜间风强、白天风弱）
        base_wind = np.array([
            0.60, 0.65, 0.70, 0.75, 0.78, 0.75,  # 0-5h: 夜间强风
            0.70, 0.50, 0.35, 0.30, 0.25, 0.20,  # 6-11h: 日出后风减弱
            0.18, 0.15, 0.20, 0.25, 0.30, 0.40,  # 12-17h: 白天风弱
            0.50, 0.60, 0.68, 0.72, 0.75, 0.68,  # 18-23h: 傍晚风增强
        ])
        
        # 季节性调整
        season = self.config.MONTH_TO_SEASON[month]
        season_multipliers = {
            'winter': 1.10,    # 冬季风强
            'spring': 0.95,
            'summer': 0.80,    # 夏季风弱
            'autumn': 1.00
        }
        
        pattern = base_wind * season_multipliers.get(season, 1.0)
        return np.clip(pattern, 0, 1)
    
    
    def generate_renewable_curve(self, month: int, capacity_mw: float, 
                                solar_ratio: float = 0.6) -> np.ndarray:
        """
        生成新能源发电曲线
        
        Args:
            month: 月份
            capacity_mw: 装机容量（MW）
            solar_ratio: 太阳能占比（0-1），默认60% 太阳能 + 40% 风电
        
        Returns:
            24小时发电曲线（MW）
        """
        
        solar_pattern = self.get_solar_pattern(month)
        wind_pattern = self.get_wind_pattern(month)
        
        # 加入月度容量因子调整
        season = self.config.MONTH_TO_SEASON[month]
        capacity_factor = self.config.CAPACITY_FACTOR_SEASONAL.get(season, 0.4)
        
        # 融合太阳能和风电
        combined_pattern = (solar_ratio * solar_pattern + 
                           (1 - solar_ratio) * wind_pattern)
        
        # 应用容量因子
        hourly_renewable = capacity_mw * combined_pattern * capacity_factor
        
        # 加入小的随机波动（模拟实际发电的不确定性）
        noise = np.random.normal(0, hourly_renewable * 0.05)
        hourly_renewable = np.maximum(hourly_renewable + noise, 0)
        
        return hourly_renewable
    
    
    def generate_month(self, month: int) -> Dict:
        """
        生成某个月份的24小时新能源数据
        
        Args:
            month: 月份（1-12）
        
        Returns:
            {hour: {renewable: {node_id: generation_mw}}}
        """
        
        month_data = []
        
        for hour in range(24):
            hour_renewable = {}
            
            # 处理外受电（汇总在三个特高压站）
            for source_name, source_config in self.config.EXTERNAL_RENEWABLE.items():
                capacity_mw = source_config['installed_mw']
                
                # 生成发电曲线
                hourly_gen = self.generate_renewable_curve(month, capacity_mw)
                
                # 分配到该源的所有节点
                for node_id in source_config['nodes']:
                    hour_renewable[node_id] = hourly_gen[hour]
            
            # 处理分布式新能源
            for source_name, source_config in self.config.DISTRIBUTED_RENEWABLE.items():
                capacity_mw = source_config['installed_mw']
                
                # 分布式新能源主要是太阳能，不受DC潮流功角限制
                # 可以设置更高的容量因子
                solar_ratio = 0.95  # 95%太阳能，5%风电
                hourly_gen = self.generate_renewable_curve(month, capacity_mw, solar_ratio)
                
                for node_id in source_config['nodes']:
                    hour_renewable[node_id] = hourly_gen[hour]
            
            month_data.append({
                'hour': hour,
                'renewable': hour_renewable
            })
        
        return month_data
    
    
    def generate_all_months(self) -> Dict[int, list]:
        """
        生成所有12个月的新能源数据
        
        Returns:
            {month: [hourly_renewable_data]}
        """
        
        all_months = {}
        
        for month in range(1, 13):
            try:
                month_data = self.generate_month(month)
                all_months[month] = month_data
                print(f"✓ 生成{month}月新能源数据")
            except Exception as e:
                print(f"✗ 生成{month}月新能源数据失败: {e}")
        
        return all_months
    
    
    def get_statistics(self, month: int) -> Dict:
        """
        获取某月新能源的统计信息
        
        Args:
            month: 月份
        
        Returns:
            统计信息字典
        """
        
        month_data = self.generate_month(month)
        
        hourly_values = []
        for hour_data in month_data:
            total = sum(hour_data['renewable'].values())
            hourly_values.append(total)
        
        hourly_values = np.array(hourly_values)
        
        return {
            'month': month,
            'total_capacity_mw': self.config.get_total_renewable_capacity(),
            'daily_generation_mwh': hourly_values.sum(),
            'hourly_min_mw': hourly_values.min(),
            'hourly_max_mw': hourly_values.max(),
            'hourly_mean_mw': hourly_values.mean(),
            'capacity_factor': hourly_values.sum() / (24 * self.config.get_total_renewable_capacity())
        }


class CentralizedRenewableGenerator(RenewableGenerator):
    """仅生成集中式外受电（三大直流）"""
    
    def generate_month(self, month: int) -> Dict:
        """生成集中式新能源数据"""
        
        month_data = []
        
        for hour in range(24):
            hour_renewable = {}
            
            # 只处理外受电
            for source_name, source_config in self.config.EXTERNAL_RENEWABLE.items():
                capacity_mw = source_config['installed_mw']
                hourly_gen = self.generate_renewable_curve(month, capacity_mw)
                
                for node_id in source_config['nodes']:
                    hour_renewable[node_id] = hourly_gen[hour]
            
            month_data.append({
                'hour': hour,
                'renewable': hour_renewable
            })
        
        return month_data


class DistributedRenewableGenerator(RenewableGenerator):
    """仅生成分布式新能源"""
    
    def generate_month(self, month: int) -> Dict:
        """生成分布式新能源数据"""
        
        month_data = []
        
        for hour in range(24):
            hour_renewable = {}
            
            # 只处理分布式
            for source_name, source_config in self.config.DISTRIBUTED_RENEWABLE.items():
                capacity_mw = source_config['installed_mw']
                solar_ratio = 0.95  # 分布式主要是太阳能
                hourly_gen = self.generate_renewable_curve(month, capacity_mw, solar_ratio)
                
                for node_id in source_config['nodes']:
                    hour_renewable[node_id] = hourly_gen[hour]
            
            month_data.append({
                'hour': hour,
                'renewable': hour_renewable
            })
        
        return month_data


if __name__ == '__main__':
    # 测试用例
    config = DataGenerationConfig()
    generator = RenewableGenerator(config)
    
    # 获取统计信息
    for month in [1, 7]:  # 冬季和夏季
        stats = generator.get_statistics(month)
        print(f"\n{month}月新能源统计:")
        print(f"  总装机: {stats['total_capacity_mw']:.0f} MW")
        print(f"  日发电: {stats['daily_generation_mwh']:.0f} MWh")
        print(f"  小时最小: {stats['hourly_min_mw']:.0f} MW")
        print(f"  小时最大: {stats['hourly_max_mw']:.0f} MW")
        print(f"  容量因子: {stats['capacity_factor']:.2%}")
