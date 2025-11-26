"""
改进的参数化数据生成系统

基于原有CSV数据，支持参数化调整（容量倍数、波动性等）
"""

import pandas as pd
import numpy as np
from pathlib import Path
from typing import Dict, Tuple, Optional
from .config import DataGenerationConfig


class OriginalDataLoader:
    """加载原有的CSV参考数据"""
    
    def __init__(self, config: DataGenerationConfig):
        self.config = config
        self.data_dir = Path(config.DATA_DIR)
        
    
    def load_renewable_data(self, month: int) -> Optional[pd.DataFrame]:
        """
        加载某月的外受电数据
        
        Args:
            month: 月份（1-12）
        
        Returns:
            DataFrame with columns [11, 81, 86] and 24 hour rows
        """
        
        csv_file = self.data_dir / f"src/{month}月_外受电典型日发电.csv"
        
        if not csv_file.exists():
            print(f"⚠️  未找到文件: {csv_file}")
            return None
        
        try:
            df = pd.read_csv(csv_file, index_col=0)
            print(f"✓ 加载{month}月外受电数据: {csv_file.name}")
            return df
        except Exception as e:
            print(f"✗ 加载{month}月外受电失败: {e}")
            return None
    
    
    def load_load_data(self, month: int) -> Optional[pd.DataFrame]:
        """
        加载某月的负荷数据
        
        Args:
            month: 月份（1-12）
        
        Returns:
            DataFrame with node columns and 24 hour rows
        """
        
        csv_file = self.data_dir / f"src/{month}月_所有城市典型日负荷.csv"
        
        if not csv_file.exists():
            print(f"⚠️  未找到文件: {csv_file}")
            return None
        
        try:
            df = pd.read_csv(csv_file, index_col=0)
            print(f"✓ 加载{month}月负荷数据: {csv_file.name}")
            return df
        except Exception as e:
            print(f"✗ 加载{month}月负荷失败: {e}")
            return None


class ParametricDataGenerator:
    """基于原有数据的参数化生成器"""
    
    def __init__(self, config: DataGenerationConfig, scenario_name: str = "custom"):
        self.config = config
        self.scenario_name = scenario_name
        self.loader = OriginalDataLoader(config)
        self.output_dir = Path(config.OUTPUT_DIR)
        self.output_dir.mkdir(parents=True, exist_ok=True)
        
        print("="*80)
        print(f"参数化数据生成器初始化 - 场景: {scenario_name}")
        print("="*80)
    
    
    def apply_renewable_adjustment(self, renewable_df: pd.DataFrame, month: int) -> pd.DataFrame:
        """
        对外受电数据应用参数调整
        
        Args:
            renewable_df: 原始外受电数据
            month: 月份
        
        Returns:
            调整后的数据
        """
        
        adjusted = renewable_df.copy()
        
        # 获取配置的新能源容量
        renewable_config = self.config.get_renewable_by_node()
        
        # 对每个节点应用容量调整
        for bus_id, configured_capacity in renewable_config.items():
            if bus_id in [11, 81, 86]:  # 只调整外受电节点
                # 获取原始数据的最大值（装机容量）
                if bus_id in adjusted.columns:
                    original_max = adjusted[bus_id].max()
                    
                    # 计算倍数
                    if original_max > 0:
                        multiplier = configured_capacity / original_max
                        adjusted[bus_id] = adjusted[bus_id] * multiplier
                        print(f"  Bus {bus_id}: 应用倍数 {multiplier:.2f}x (装机: {configured_capacity:.0f} MW)")
        
        # 应用日波动
        if self.config.DAILY_VOLATILITY_FACTOR > 0:
            volatility = self.config.DAILY_VOLATILITY_FACTOR
            noise = np.random.normal(1.0, volatility * 0.1, adjusted.shape)
            adjusted = adjusted * noise
            adjusted = adjusted.clip(lower=0)  # 确保非负
            print(f"  应用日波动: ±{volatility*100:.0f}%")
        
        return adjusted
    
    
    def apply_load_adjustment(self, load_df: pd.DataFrame, month: int) -> pd.DataFrame:
        """
        对负荷数据应用参数调整
        
        Args:
            load_df: 原始负荷数据
            month: 月份
        
        Returns:
            调整后的数据
        """
        
        adjusted = load_df.copy()
        
        # 当前数据的峰谷比
        hourly_totals = adjusted.sum(axis=1)
        current_peak = hourly_totals.max()
        current_valley = hourly_totals.min()
        current_ratio = current_peak / current_valley if current_valley > 0 else 1.0
        
        # 计算需要的调整倍数
        target_ratio = self.config.PEAK_VALLEY_RATIO
        if current_ratio > 0:
            # 这是一个近似调整，通过改变峰值和谷值的相对强度
            ratio_multiplier = target_ratio / current_ratio
            
            # 应用调整：加强峰值和减弱谷值
            for col in adjusted.columns:
                col_values = adjusted[col].values
                col_mean = col_values.mean()
                col_centered = col_values - col_mean
                
                # 增加偏差以改变峰谷比
                adjusted[col] = col_mean + col_centered * ratio_multiplier
                adjusted[col] = adjusted[col].clip(lower=0)  # 确保非负
            
            print(f"  峰谷比调整: {current_ratio:.2f} → {self.config.PEAK_VALLEY_RATIO:.2f}x")
        
        # 应用日波动
        if self.config.DAILY_VOLATILITY_FACTOR > 0:
            volatility = self.config.DAILY_VOLATILITY_FACTOR
            noise = np.random.normal(1.0, volatility * 0.05, adjusted.shape)
            adjusted = adjusted * noise
            adjusted = adjusted.clip(lower=0)
            print(f"  应用日波动: ±{volatility*100:.0f}%")
        
        return adjusted
    
    
    def generate_all_months(self) -> Tuple[Path, Dict]:
        """
        生成所有12个月的参数化数据
        
        Returns:
            (输出目录, 汇总统计)
        """
        
        print("\n" + "="*80)
        print("开始生成参数化数据（所有12个月）")
        print("="*80)
        
        output_typical_days = self.output_dir / "typical_days"
        output_typical_days.mkdir(parents=True, exist_ok=True)
        
        summary_list = []
        
        for month in range(1, 13):
            print(f"\n📅 处理{month}月...")
            
            # 加载原有数据
            renewable_df = self.loader.load_renewable_data(month)
            load_df = self.loader.load_load_data(month)
            
            if renewable_df is None or load_df is None:
                print(f"  ⚠️  跳过{month}月（数据不完整）")
                continue
            
            # 应用参数调整
            print(f"  应用新能源调整...")
            renewable_adjusted = self.apply_renewable_adjustment(renewable_df, month)
            
            print(f"  应用负荷调整...")
            load_adjusted = self.apply_load_adjustment(load_df, month)
            
            # 合并数据
            merged_data = []
            for hour in range(len(load_adjusted)):
                hour_label = load_adjusted.index[hour]
                
                # 提取小时编号
                try:
                    hour_num = int(hour_label.split()[-1]) - 1  # "Hour 1" -> 0
                except:
                    hour_num = hour
                
                hour_data = {
                    'hour': hour_num,
                    'loads': load_adjusted.iloc[hour].to_dict(),
                    'renewable': renewable_adjusted.iloc[hour].to_dict()
                }
                merged_data.append(hour_data)
            
            # 保存JSON
            import json
            output_file = output_typical_days / f"typical_day_month{month:02d}.json"
            with open(output_file, 'w', encoding='utf-8') as f:
                json.dump(merged_data, f, indent=2, ensure_ascii=False)
            
            # 计算统计
            total_load = load_adjusted.sum().sum()
            total_renewable = renewable_adjusted.sum().sum()
            
            summary_item = {
                'month': month,
                'total_load_mwh': total_load,
                'total_renewable_mwh': total_renewable,
                'renewable_ratio': total_renewable / total_load if total_load > 0 else 0,
            }
            summary_list.append(summary_item)
            
            print(f"  ✓ {month}月完成: 负荷={total_load:.0f} MWh, "
                  f"新能源={total_renewable:.0f} MWh, "
                  f"占比={summary_item['renewable_ratio']:.1%}")
        
        # 保存汇总
        summary_df = pd.DataFrame(summary_list)
        summary_file = self.output_dir / "typical_days_summary.csv"
        summary_df.to_csv(summary_file, index=False, encoding='utf-8-sig')
        print(f"\n✓ 汇总保存: {summary_file}")
        
        return output_typical_days, summary_df.to_dict('records')
    
    
    def validate_against_original(self, month: int = 1) -> Dict:
        """
        验证生成的数据与原始数据的对比
        
        Args:
            month: 要对比的月份
        
        Returns:
            对比报告
        """
        
        print(f"\n验证{month}月数据...")
        
        renewable_orig = self.loader.load_renewable_data(month)
        load_orig = self.loader.load_load_data(month)
        
        renewable_adj = self.apply_renewable_adjustment(renewable_orig.copy(), month)
        load_adj = self.apply_load_adjustment(load_orig.copy(), month)
        
        report = {
            'renewable_original_mwh': renewable_orig.sum().sum(),
            'renewable_adjusted_mwh': renewable_adj.sum().sum(),
            'renewable_multiplier': renewable_adj.sum().sum() / renewable_orig.sum().sum() if renewable_orig.sum().sum() > 0 else 1.0,
            'load_original_mwh': load_orig.sum().sum(),
            'load_adjusted_mwh': load_adj.sum().sum(),
            'load_multiplier': load_adj.sum().sum() / load_orig.sum().sum() if load_orig.sum().sum() > 0 else 1.0,
        }
        
        print(f"  新能源: {report['renewable_original_mwh']:.0f} → {report['renewable_adjusted_mwh']:.0f} MWh "
              f"(×{report['renewable_multiplier']:.2f})")
        print(f"  负荷: {report['load_original_mwh']:.0f} → {report['load_adjusted_mwh']:.0f} MWh "
              f"(×{report['load_multiplier']:.2f})")
        
        return report
