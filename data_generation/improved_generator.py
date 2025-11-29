# -*- coding: utf-8 -*-
"""
改进的综合数据生成系统

整合：
1. 原始CSV负荷数据 + 参数化调整
2. 原始CSV外受电数据 + 容量倍数调整
"""

import pandas as pd
import numpy as np
import json
from pathlib import Path
from typing import Dict, Tuple, Optional
from datetime import datetime

from .parametric_load_generator import ParametricLoadGenerator


class ImprovedDataGenerator:
    """改进的数据生成系统"""
    
    def __init__(self, config, scenario_name: str = "custom"):
        self.config = config
        self.scenario_name = scenario_name
        self.output_dir = Path(config.OUTPUT_DIR)
        self.output_dir.mkdir(parents=True, exist_ok=True)
        
        # 初始化负荷生成器
        self.load_generator = ParametricLoadGenerator(config)
        
        print("="*80)
        print(f"改进的数据生成系统 - 场景: {scenario_name}")
        print("="*80)
        print(f"参数配置:")
        print(f"  - 峰谷比: {config.PEAK_VALLEY_RATIO:.1f}")
        print(f"  - 日波动: {config.DAILY_VOLATILITY_FACTOR*100:.0f}%")
        print(f"  - 新能源容量:")
        for name, cfg in config.EXTERNAL_RENEWABLE.items():
            print(f"      {name}: {cfg['installed_mw']} MW")
    
    
    def _load_original_renewable(self, month: int) -> Optional[pd.DataFrame]:
        """加载原始外受电CSV数据"""
        
        csv_path = Path(self.config.DATA_DIR) / f"src/{month}月_外受电典型日发电.csv"
        
        if not csv_path.exists():
            print(f"  ⚠️  未找到{month}月外受电数据")
            return None
        
        try:
            df = pd.read_csv(csv_path, index_col=0)
            # 将列名转换为整数（CSV列名可能是字符串）
            df.columns = df.columns.astype(int)
            return df
        except Exception as e:
            print(f"  ✗ 加载{month}月外受电数据失败: {e}")
            return None
    
    
    def _apply_renewable_adjustment(self, renewable_df: pd.DataFrame, month: int) -> pd.DataFrame:
        """
        对外受电数据应用参数调整
        
        核心逻辑：
        1. 保持原始曲线形状（小时变化特性）
        2. 通过倍数调整装机容量
        3. 保持相对比例
        """
        
        adjusted = renewable_df.copy()
        renewable_by_node = self.config.get_renewable_by_node()
        
        # 对每个节点应用容量调整
        for bus_id in [11, 81, 86]:
            if bus_id not in adjusted.columns:
                continue
            
            # 获取该节点配置的新能源容量
            configured_capacity = renewable_by_node.get(bus_id, 0)
            
            # 获取原始数据中该节点的最大值（装机容量指示）
            original_max = adjusted[bus_id].max()
            
            if original_max > 0 and configured_capacity > 0:
                # 计算倍数
                multiplier = configured_capacity / original_max
                
                # 应用倍数
                adjusted[bus_id] = adjusted[bus_id] * multiplier
                
                print(f"  Bus {bus_id}: 应用倍数 {multiplier:.2f}x "
                      f"(原始峰值={original_max:.0f} MW → 配置={configured_capacity:.0f} MW)")
        
        return adjusted
    
    
    def generate_all_months(self) -> Tuple[Path, Dict]:
        """
        生成所有12个月的完整数据
        
        Returns:
            (输出目录, 汇总统计)
        """
        
        print("\n" + "="*80)
        print("开始生成完整数据（所有12个月）")
        print("="*80)
        
        # 生成参数化负荷
        print("\n📊 第1步：生成参数化负荷数据...")
        load_output_dir, load_summary = self.load_generator.generate_all_months()
        
        # 处理外受电和合并
        print("\n⚡ 第2步：处理外受电数据并合并...")
        
        output_typical_days = self.output_dir / "typical_days_with_renewable"
        output_typical_days.mkdir(parents=True, exist_ok=True)
        
        summary_list = []
        
        for month in range(1, 13):
            print(f"\n  处理{month}月...")
            
            try:
                # 加载原始外受电数据
                renewable_df = self._load_original_renewable(month)
                if renewable_df is None:
                    print(f"    ⚠️  跳过{month}月（无外受电数据）")
                    continue
                
                # 应用容量调整
                renewable_adjusted = self._apply_renewable_adjustment(renewable_df, month)
                
                # 加载对应月份的负荷数据JSON
                load_json_file = load_output_dir / f"typical_day_month{month:02d}.json"
                if not load_json_file.exists():
                    print(f"    ⚠️  未找到{month}月负荷JSON文件")
                    continue
                
                with open(load_json_file, 'r', encoding='utf-8') as f:
                    load_data = json.load(f)
                
                # 合并数据
                merged_data = []
                for hour_idx in range(24):
                    # 从负荷数据中获取该小时
                    load_hour = load_data[hour_idx]
                    
                    # 从外受电数据中获取该小时
                    renewable_hour_values = {}
                    hour_label = f"Hour {hour_idx + 1}"
                    
                    # 检查该小时是否存在于外受电数据中
                    if hour_label in renewable_adjusted.index:
                        for bus_id in [11, 81, 86]:
                            if bus_id in renewable_adjusted.columns:
                                try:
                                    value = float(renewable_adjusted.loc[hour_label, bus_id])
                                    if value > 0:  # 只保存非零值
                                        renewable_hour_values[bus_id] = value
                                except (KeyError, ValueError, TypeError):
                                    pass
                    
                    # 合并
                    merged_hour = {
                        'hour': hour_idx,
                        'loads': load_hour['loads'],
                        'renewable': renewable_hour_values
                    }
                    merged_data.append(merged_hour)
                
                # 保存合并后的JSON
                output_file = output_typical_days / f"typical_day_month{month:02d}.json"
                with open(output_file, 'w', encoding='utf-8') as f:
                    json.dump(merged_data, f, indent=2, ensure_ascii=False)
                
                # 计算统计
                total_load = sum(sum(h['loads'].values()) for h in merged_data)
                total_renewable = sum(sum(h['renewable'].values()) for h in merged_data)
                
                summary_item = {
                    'month': month,
                    'total_load_mwh': total_load,
                    'total_renewable_mwh': total_renewable,
                    'renewable_ratio': total_renewable / total_load if total_load > 0 else 0,
                }
                summary_list.append(summary_item)
                
                print(f"    ✓ {month}月完成:")
                print(f"      - 负荷: {total_load:.0f} MWh")
                print(f"      - 外受电: {total_renewable:.0f} MWh")
                print(f"      - 新能源占比: {summary_item['renewable_ratio']:.1%}")
                
            except Exception as e:
                print(f"    ✗ {month}月处理失败: {e}")
                import traceback
                traceback.print_exc()
        
        # 保存汇总
        summary_df = pd.DataFrame(summary_list)
        summary_file = self.output_dir / f"data_summary_{self.scenario_name}_{datetime.now().strftime('%Y%m%d_%H%M%S')}.csv"
        summary_df.to_csv(summary_file, index=False)
        
        print(f"\n✓ 数据生成完成!")
        print(f"  输出目录: {output_typical_days}")
        print(f"  汇总文件: {summary_file}")
        
        return output_typical_days, summary_list
    
    
    def validate_generation(self, month: int = 1) -> Dict:
        """验证生成的数据"""
        
        print(f"\n验证{month}月数据...")
        
        output_file = self.output_dir / "typical_days_with_renewable" / f"typical_day_month{month:02d}.json"
        
        if not output_file.exists():
            print(f"  ⚠️  数据文件不存在: {output_file}")
            return {}
        
        with open(output_file, 'r', encoding='utf-8') as f:
            data = json.load(f)
        
        # 统计
        total_load = sum(sum(h['loads'].values()) for h in data)
        total_renewable = sum(sum(h['renewable'].values()) for h in data)
        
        # 计算峰谷比
        hourly_loads = [sum(h['loads'].values()) for h in data]
        peak = max(hourly_loads)
        valley = min(hourly_loads)
        actual_peak_valley_ratio = peak / valley if valley > 0 else 1.0
        
        report = {
            'total_load_mwh': total_load,
            'total_renewable_mwh': total_renewable,
            'renewable_ratio': total_renewable / total_load if total_load > 0 else 0,
            'peak_mw': peak,
            'valley_mw': valley,
            'actual_peak_valley_ratio': actual_peak_valley_ratio,
            'configured_peak_valley_ratio': self.config.PEAK_VALLEY_RATIO,
        }
        
        print(f"  - 总负荷: {total_load:.0f} MWh")
        print(f"  - 外受电: {total_renewable:.0f} MWh")
        print(f"  - 新能源占比: {report['renewable_ratio']:.1%}")
        print(f"  - 峰谷比: {actual_peak_valley_ratio:.2f}x (配置: {report['configured_peak_valley_ratio']:.1f}x)")
        
        return report
