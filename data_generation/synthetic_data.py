"""
综合数据生成脚本

协调所有数据生成器，生成完整的系统数据。
"""

import json
import pandas as pd
from pathlib import Path
from typing import Dict, Tuple
from datetime import datetime

from .config import DataGenerationConfig, Scenarios
from .load_generator import LoadGenerator, HighVolatilityLoadGenerator
from .renewable_generator import RenewableGenerator


class SyntheticDataGenerator:
    """综合数据生成器"""
    
    def __init__(self, config: DataGenerationConfig, 
                 scenario_name: str = "custom"):
        """
        初始化数据生成器
        
        Args:
            config: 数据生成配置
            scenario_name: 场景名称（用于输出标注）
        """
        self.config = config
        self.scenario_name = scenario_name
        self.output_dir = Path(config.OUTPUT_DIR)
        self.output_dir.mkdir(parents=True, exist_ok=True)
        
        # 初始化各生成器
        self.load_generator = HighVolatilityLoadGenerator(config)
        self.renewable_generator = RenewableGenerator(config)
        
        print("="*80)
        print(f"数据生成器初始化 - 场景: {scenario_name}")
        print("="*80)
        config.print_summary()
    
    
    def generate_all_months(self) -> Tuple[Path, Dict]:
        """
        生成所有12个月的数据
        
        Returns:
            (system_constants_file, typical_days_dir)
        """
        
        print("\n" + "="*80)
        print("开始生成综合数据")
        print("="*80)
        
        timestamp = datetime.now().strftime("%Y%m%d_%H%M%S")
        
        # 1. 生成所有月份的负荷数据
        print("\n📊 生成负荷数据...")
        load_data_by_month = {}
        for month in range(1, 13):
            try:
                month_load = self.load_generator.generate_month(month)
                load_data_by_month[month] = month_load
            except Exception as e:
                print(f"✗ 生成{month}月负荷失败: {e}")
        
        # 2. 生成所有月份的新能源数据
        print("\n⚡ 生成新能源数据...")
        renewable_data_by_month = {}
        for month in range(1, 13):
            try:
                month_renewable = self.renewable_generator.generate_month(month)
                renewable_data_by_month[month] = month_renewable
            except Exception as e:
                print(f"✗ 生成{month}月新能源失败: {e}")
        
        # 3. 合并负荷和新能源数据
        print("\n🔗 合并数据...")
        typical_days_dir = self.output_dir / "typical_days"
        typical_days_dir.mkdir(parents=True, exist_ok=True)
        
        typical_days_summary = []
        
        for month in range(1, 13):
            if month not in load_data_by_month or month not in renewable_data_by_month:
                print(f"⚠️  月份{month}数据不完整，跳过")
                continue
            
            # 合并小时数据
            merged_month_data = []
            for hour in range(24):
                load_hour = load_data_by_month[month][hour]
                renewable_hour = renewable_data_by_month[month][hour]
                
                merged_hour = {
                    'hour': hour,
                    'loads': load_hour['loads'],
                    'renewable': renewable_hour['renewable']
                }
                merged_month_data.append(merged_hour)
            
            # 保存为JSON
            output_file = typical_days_dir / f"typical_day_month{month:02d}.json"
            with open(output_file, 'w', encoding='utf-8') as f:
                json.dump(merged_month_data, f, indent=2, ensure_ascii=False)
            
            # 计算统计信息
            total_load = sum(sum(h['loads'].values()) for h in merged_month_data)
            total_renewable = sum(sum(h['renewable'].values()) for h in merged_month_data)
            
            summary_item = {
                'month': month,
                'file': output_file.name,
                'total_load_mwh': total_load,
                'total_renewable_mwh': total_renewable,
                'renewable_ratio': total_renewable / total_load if total_load > 0 else 0,
                'num_load_nodes': len(merged_month_data[0]['loads']),
                'num_renewable_nodes': len(merged_month_data[0]['renewable'])
            }
            typical_days_summary.append(summary_item)
            
            print(f"✓ 月份{month:2d}: 总负荷={total_load:8.0f} MWh, "
                  f"新能源={total_renewable:8.0f} MWh, "
                  f"比例={summary_item['renewable_ratio']:5.1%}")
        
        # 4. 保存汇总信息
        summary_df = pd.DataFrame(typical_days_summary)
        summary_file = self.output_dir / "typical_days_summary.csv"
        summary_df.to_csv(summary_file, index=False, encoding='utf-8-sig')
        print(f"\n✓ 保存汇总信息: {summary_file}")
        
        # 5. 生成系统常数JSON
        print("\n📋 生成系统常数...")
        system_constants = self._build_system_constants()
        
        constants_file = self.output_dir / f"system_constants_hunan_{timestamp}_{self.scenario_name}.json"
        with open(constants_file, 'w', encoding='utf-8') as f:
            json.dump(system_constants, f, indent=2, ensure_ascii=False)
        print(f"✓ 保存系统常数: {constants_file}")
        
        return constants_file, typical_days_dir, summary_df
    
    
    def _build_system_constants(self) -> Dict:
        """
        构建系统常数JSON
        
        Returns:
            系统常数字典
        """
        
        from .network_generator import NetworkGenerator
        
        # 从Excel加载网架
        network_gen = NetworkGenerator(self.config)
        network_gen.load_excel_data()
        
        # 构建常数
        constants = {
            'metadata': {
                'scenario': self.scenario_name,
                'generated_at': datetime.now().isoformat(),
                'config': {
                    'total_renewable_mw': self.config.get_total_renewable_capacity(),
                    'peak_valley_ratio': self.config.PEAK_VALLEY_RATIO,
                    'daily_volatility_factor': self.config.DAILY_VOLATILITY_FACTOR,
                    'base_power_mva': self.config.BASE_POWER_MVA,
                    'angle_limit_rad': float(self.config.ANGLE_LIMIT_RAD)
                }
            },
            'thermal_units': {},
            'hydro_units': {},
            'transmission_lines': {},
            'buses': {}
        }
        
        # 填充网架数据（来自Excel）
        if network_gen.bus_data is not None:
            # 火电
            thermal_buses = network_gen.bus_data[network_gen.bus_data['Gen'] > 0]
            for _, row in thermal_buses.iterrows():
                unit_id = f"G{int(row['Bus'])}"
                constants['thermal_units'][unit_id] = {
                    'bus_id': int(row['Bus']),
                    'bus_name': row['Name'],
                    'pmax_mw': float(row['Gen']),
                    'pmin_mw': float(row['Gen']) * self.config.THERMAL_MIN_OUTPUT_RATIO,
                    'ramp_rate': float(row['Gen']) * self.config.THERMAL_RAMP_RATE,
                    'cost_coef': 300.0
                }
            
            # 水电
            hydro_buses = network_gen.bus_data[network_gen.bus_data['Hyd'] > 0]
            for _, row in hydro_buses.iterrows():
                unit_id = f"H{int(row['Bus'])}"
                constants['hydro_units'][unit_id] = {
                    'bus_id': int(row['Bus']),
                    'bus_name': row['Name'],
                    'pmax_mw': float(row['Hyd']),
                    'pmin_mw': 0.0,
                    'daily_limit_mwh': float(row['Hyd']) * 24 * self.config.HYDRO_DAILY_LIMIT_FACTOR,
                    'generation_cost': 0.0
                }
        
        if network_gen.line_data is not None:
            for idx, row in network_gen.line_data.iterrows():
                line_id = f"L{idx+1}"
                constants['transmission_lines'][line_id] = {
                    'from_bus': int(row['From']),
                    'to_bus': int(row['To']),
                    'reactance_pu': float(row['X']),
                    'capacity_mw': float(row['LIMIT']),
                    'b_mw_per_rad': 1/float(row['X']) * self.config.BASE_POWER_MVA  # DC潮流参数
                }
        
        # 新能源节点信息
        renewable_by_node = self.config.get_renewable_by_node()
        if network_gen.bus_data is not None:
            for _, row in network_gen.bus_data.iterrows():
                bus_id = int(row['Bus'])
                constants['buses'][bus_id] = {
                    'bus_name': row['Name'],
                    'station': row['Station'],
                    'has_thermal': row['Gen'] > 0,
                    'has_hydro': row['Hyd'] > 0,
                    'renewable_capacity_mw': renewable_by_node.get(bus_id, 0)
                }
        
        return constants
    
    
    def validate_data(self) -> Dict:
        """
        验证生成的数据合理性
        
        Returns:
            验证报告
        """
        
        print("\n" + "="*80)
        print("数据验证")
        print("="*80)
        
        report = {}
        
        # 检查新能源占比
        total_renewable_capacity = self.config.get_total_renewable_capacity()
        avg_daily_renewable = total_renewable_capacity * 24 * 0.4  # 平均容量因子40%
        renewable_ratio = avg_daily_renewable / self.config.LOAD_BASE_MWH
        
        report['renewable_ratio'] = renewable_ratio
        print(f"新能源占比: {renewable_ratio:.1%}")
        if renewable_ratio < 0.2:
            print("  ⚠️  占比过低，可能无法充分体现储能价值")
        elif renewable_ratio > 0.8:
            print("  ✓ 占比合理")
        
        # 检查峰谷比
        report['peak_valley_ratio'] = self.config.PEAK_VALLEY_RATIO
        print(f"峰谷比: {self.config.PEAK_VALLEY_RATIO:.2f}")
        if self.config.PEAK_VALLEY_RATIO < 2.0:
            print("  ⚠️  峰谷差异小，调度空间有限")
        elif self.config.PEAK_VALLEY_RATIO > 3.5:
            print("  ✓ 峰谷差异明显")
        
        # 检查新能源分布
        renewable_by_node = self.config.get_renewable_by_node()
        centralized_capacity = sum(self.config.EXTERNAL_RENEWABLE[k]['installed_mw'] 
                                  for k in self.config.EXTERNAL_RENEWABLE)
        distributed_capacity = sum(self.config.DISTRIBUTED_RENEWABLE[k]['installed_mw'] 
                                  for k in self.config.DISTRIBUTED_RENEWABLE)
        
        report['centralized_renewable_mw'] = centralized_capacity
        report['distributed_renewable_mw'] = distributed_capacity
        print(f"\n新能源分布:")
        print(f"  集中式: {centralized_capacity:.0f} MW")
        print(f"  分布式: {distributed_capacity:.0f} MW")
        if distributed_capacity / total_renewable_capacity < 0.1:
            print("  ⚠️  分布式新能源占比过低，功角约束压力大")
        elif distributed_capacity / total_renewable_capacity > 0.3:
            print("  ✓ 分布式新能源占比合理")
        
        return report


if __name__ == '__main__':
    # 示例：生成不同场景的数据
    
    # 场景1：基础配置
    print("=" * 80)
    print("场景1：基础配置")
    print("=" * 80)
    generator1 = SyntheticDataGenerator(DataGenerationConfig(), "baseline")
    generator1.generate_all_months()
    generator1.validate_data()
    
    # 场景2：高新能源 + 高波动
    print("\n\n" + "=" * 80)
    print("场景2：高新能源 + 高波动 + 分布式")
    print("=" * 80)
    generator2 = SyntheticDataGenerator(Scenarios.combined_high_scenario(), "high_scenario")
    generator2.generate_all_months()
    generator2.validate_data()
