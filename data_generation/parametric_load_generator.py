# -*- coding: utf-8 -*-
"""
参数化负荷生成系统 - 基于 loadDetail_dump.py

在原有dump方法的基础上，支持参数调整：
- 峰谷比调整
- 随机波动幅度调整  
- 保持能量约束
"""

import numpy as np
import pandas as pd
import json
import calendar
from pathlib import Path
from typing import Dict, List, Tuple


class ParametricLoadGenerator:
    """基于原有dump方法的参数化负荷生成器"""
    
    def __init__(self, config):
        """
        初始化
        
        Args:
            config: 包含PEAK_VALLEY_RATIO, DAILY_VOLATILITY_FACTOR等参数的配置对象
        """
        self.config = config
        self.node_data = None
        self.node_mapping = {}
        self.city_to_substations = {}
        self.city_load_data = {}
        self.template_curve = None
        
        self._init_mappings()
    
    
    def _init_mappings(self):
        """初始化节点和城市的映射"""
        
        # 1. 读取Excel中的节点信息
        try:
            excel_path = Path(self.config.DATA_DIR) / "src/Hunan_PSP_Input1107.xlsx"
            if excel_path.exists():
                node_data = pd.read_excel(excel_path, sheet_name="BusData")
                self.node_mapping = dict(zip(node_data["Bus"], node_data["Name"]))
                print(f"✓ 加载节点映射: {len(self.node_mapping)} 个节点")
        except Exception as e:
            print(f"⚠️  无法读取Excel: {e}")
        
        # 2. 城市到变电站的映射
        self.city_to_substations = {
            "郴州": ["湘东南", "湘船山", "湘郴西"],
            "株洲": ["湘东府", "湘云田", "湘艳宗", "湘艳山", "湘艳黔"],
            "怀化": ["湘五民", "湘怀北", "湘民丰", "湘民长", "湘边城"],
            "衡阳": ["湘南岸", "湘古亭", "湘喜阳", "湘雁城", "湘衡南"],
            "岳阳": ["湘复兴", "湘复孱", "湘安宁", "湘宗元", "湘水城", "湘浏阳", "湘洞庭", "湘浏阳", "湘长阳", "湘罗城"],
            "长沙": ["湘大托", "湘星城", "湘春华", "湘望城", "湘长北", "湘长县", "湘长沙", "湘长牌", "湘牌楼", "湘牌长", "湘浏阳"],
            "娄底": ["湘娄南"],
            "常德": ["湘常东", "湘澧州"],
            "益阳": ["湘梁州"],
            "张家界": ["湘张家"],
            "永州": ["湘建宁", "湘永南", "湘永西"],
            "湘潭": ["湘沙坪", "湘紫霞"],
            "湘西": ["湘苏耽"],
            "邵阳": ["湘岗复", "湘岗市", "湘岗艾", "湘邵西"],
        }
        
        # 3. 加载城市级负荷数据
        try:
            city_load_path = Path(self.config.DATA_DIR) / "test/city_load_data.json"
            if city_load_path.exists():
                with open(city_load_path, 'r', encoding='utf-8') as f:
                    self.city_load_data = json.load(f)
                print(f"✓ 加载城市负荷数据: {len(self.city_load_data)} 个城市")
            else:
                print(f"⚠️  未找到城市负荷数据: {city_load_path}")
        except Exception as e:
            print(f"⚠️  加载城市负荷数据失败: {e}")
        
        # 4. 初始化模板曲线
        self._init_template_curve()
    
    
    def _init_template_curve(self):
        """初始化基础模板曲线（96点原始数据聚合为24小时）"""
        
        # 原始96点负荷曲线（来自dump方法）
        template_curve_raw = np.array([
            838.2265, 831.7402, 815.2346, 792.3562, 785.6416, 793.1419, 783.8492, 780.2083,
            766.6637, 762.7345, 753.5397, 747.1609, 752.2131, 750.2225, 748.2834, 740.1212,
            729.9662, 731.0298, 733.6451, 749.9102, 744.7223, 756.8128, 763.8823, 761.3212,
            751.8459, 798.8838, 837.2107, 867.0861, 934.1315, 929.6366, 1010.6409, 987.1156,
            992.6666, 966.1214, 980.9329, 964.4006, 985.3328, 1018.1042, 1012.4888, 947.7225,
            970.3059, 922.7545, 942.1822, 957.5271, 901.3284, 854.2537, 810.9321, 813.7174,
            844.7617, 858.692, 912.3369, 913.514, 919.9386, 906.2743, 883.5464, 907.1408,
            873.9759, 882.994, 888.9084, 879.8965, 891.8516, 914.1899, 910.3122, 907.9472,
            922.6756, 935.9478, 905.5952, 861.8734, 881.0353, 853.0687, 861.2015, 837.3465,
            845.1378, 848.1768, 812.3073, 808.9461, 812.418, 796.6344, 801.9385, 789.3957,
            798.8556, 792.0942, 802.1679, 776.2556, 777.5281, 814.8134, 821.3026, 807.5069,
            852.567, 883.529, 870.3244, 867.0099, 812.0787, 814.7801, 808.6955, 797.4713
        ])
        
        # 聚合为24小时
        template_24h = np.array([np.mean(template_curve_raw[i*4:(i+1)*4]) for i in range(24)])
        
        # 基础峰谷比增强
        self.template_curve = self._enhance_peak_valley(template_24h, enhancement_factor=1.5)
    
    
    def _enhance_peak_valley(self, curve: np.ndarray, enhancement_factor: float = 1.5) -> np.ndarray:
        """
        增强负荷曲线的峰谷差
        
        Args:
            curve: 原始曲线
            enhancement_factor: 增强系数（>1表示拉大峰谷差）
        
        Returns:
            增强后的曲线
        """
        curve_mean = curve.mean()
        enhanced = curve_mean + (curve - curve_mean) * enhancement_factor
        return np.maximum(enhanced, 0)  # 确保非负
    
    
    def _synthesize_hourly_curve(self, pmax: float, pmin: float, energy_gwh: float, 
                                 month: int, random_variation: float = None) -> List[float]:
        """
        生成符合能量约束的24小时典型日负荷曲线
        
        参数:
            pmax: 最大负荷(MW)
            pmin: 最小负荷(MW)
            energy_gwh: 用电量(GWh) = 100 MWh 单位 × 100 / 1000
            month: 月份(1-12)
            random_variation: 随机波动幅度(相对于负荷范围的比例)
        
        返回:
            24小时负荷曲线列表
        """
        
        # 确定随机波动幅度
        if random_variation is None:
            random_variation = self.config.DAILY_VOLATILITY_FACTOR
        
        # 1. 线性映射：将归一化的模板曲线映射到[pmin, pmax]范围
        norm_template = (self.template_curve - self.template_curve.min()) / \
                        (self.template_curve.max() - self.template_curve.min())
        L = pmin + (pmax - pmin) * norm_template
        
        # 2. 添加随机波动（高斯噪声）
        load_range = pmax - pmin
        noise = np.random.normal(0, random_variation * load_range, len(L))
        L_with_noise = L + noise
        
        # 3. 能量匹配：调整曲线使其满足能量约束
        # 目标平均值 = 用电量 / 月份天数 / 24小时
        days_in_month = calendar.monthrange(2025, month)[1]
        target_avg = (energy_gwh * 1000) / (days_in_month * 24)  # 转换为MWh/h
        current_avg = L_with_noise.mean()
        
        if current_avg != pmin:
            k = (target_avg - pmin) / (current_avg - pmin)
            L_final = pmin + k * (L_with_noise - pmin)
        else:
            L_final = L_with_noise
        
        # 4. 约束在合理范围内
        L_final = np.clip(L_final, pmin * 0.5, pmax * 1.2)
        
        return L_final.tolist()
    
    
    def _apply_peak_valley_adjustment(self, curve: List[float], target_ratio: float) -> List[float]:
        """
        调整负荷曲线以达到目标峰谷比
        
        Args:
            curve: 原始24小时曲线
            target_ratio: 目标峰谷比
        
        Returns:
            调整后的曲线
        """
        
        curve_arr = np.array(curve)
        current_peak = curve_arr.max()
        current_valley = curve_arr.min()
        current_ratio = current_peak / current_valley if current_valley > 0 else 1.0
        
        if current_ratio > 0 and target_ratio > 0:
            # 计算需要的比例因子
            ratio_factor = target_ratio / current_ratio
            
            # 对曲线应用增强
            curve_mean = curve_arr.mean()
            adjusted = curve_mean + (curve_arr - curve_mean) * ratio_factor
            adjusted = np.maximum(adjusted, 0)
            
            return adjusted.tolist()
        
        return curve
    
    
    def generate_month(self, month: int) -> Dict:
        """
        生成某月的参数化负荷数据
        
        Args:
            month: 月份(1-12)
        
        Returns:
            {
                'hour': 小时序号,
                'loads': {node_id: 负荷值(MW), ...}
            }
        """
        
        if not self.city_load_data:
            print(f"⚠️  城市负荷数据未加载")
            return []
        
        month_str = f"{month}月"
        print(f"\n生成{month_str}负荷数据...")
        
        # 用于存储所有节点的负荷
        node_loads = {}  # {node_id: [24小时负荷值]}
        
        # 对每个城市进行处理
        for city, months_data in self.city_load_data.items():
            if city == "合计" or month_str not in months_data:
                continue
            
            city_data = months_data[month_str]
            pmax = city_data["最大负荷"]
            pmin = city_data["最小负荷"]
            energy_100m_kwh = city_data["用电量"]  # 单位：100百万千瓦时 = GWh * 0.1
            
            # 生成该城市的24小时负荷曲线
            curve_24 = self._synthesize_hourly_curve(pmax, pmin, energy_100m_kwh / 100.0, month)
            
            # 应用峰谷比调整
            target_ratio = self.config.PEAK_VALLEY_RATIO
            if target_ratio > 0:
                curve_24 = self._apply_peak_valley_adjustment(curve_24, target_ratio)
            
            # 获取该城市对应的变电站
            city_substations = self.city_to_substations.get(city, [])
            num_substations = len(city_substations)
            
            if num_substations > 0:
                # 将负荷均匀分配给变电站（带小幅随机偏差）
                base_load = np.array(curve_24) / num_substations
                
                for idx, substation in enumerate(city_substations):
                    # 为每个变电站添加独立的小幅随机偏差（±2%）
                    substation_variation = 1.0 + np.random.uniform(-0.02, 0.02, len(base_load))
                    load_per_substation = base_load * substation_variation
                    
                    # 查找该变电站对应的节点ID
                    node_id = None
                    for bus_id, name in self.node_mapping.items():
                        if name == substation:
                            node_id = bus_id
                            break
                    
                    if node_id is not None:
                        node_loads[node_id] = load_per_substation.tolist()
        
        # 组织输出格式
        month_data = []
        for hour in range(24):
            hour_data = {
                'hour': hour,
                'loads': {}
            }
            for node_id, load_curve in node_loads.items():
                hour_data['loads'][node_id] = load_curve[hour]
            month_data.append(hour_data)
        
        # 统计信息
        total_load = sum(sum(h['loads'].values()) for h in month_data)
        print(f"  ✓ {month_str}负荷总计: {total_load:.0f} MWh")
        
        return month_data
    
    
    def generate_all_months(self) -> Tuple[Path, Dict]:
        """
        生成所有12个月的参数化负荷数据
        
        Returns:
            (输出目录, 汇总统计)
        """
        
        output_dir = Path(self.config.OUTPUT_DIR)
        output_dir.mkdir(parents=True, exist_ok=True)
        
        output_typical_days = output_dir / "typical_days"
        output_typical_days.mkdir(parents=True, exist_ok=True)
        
        summary_list = []
        
        print("\n" + "="*80)
        print(f"生成参数化负荷数据 (峰谷比={self.config.PEAK_VALLEY_RATIO:.1f}, "
              f"波动={self.config.DAILY_VOLATILITY_FACTOR*100:.0f}%)")
        print("="*80)
        
        for month in range(1, 13):
            try:
                month_data = self.generate_month(month)
                
                if month_data:
                    # 保存JSON
                    import json
                    output_file = output_typical_days / f"typical_day_month{month:02d}.json"
                    with open(output_file, 'w', encoding='utf-8') as f:
                        json.dump(month_data, f, indent=2, ensure_ascii=False)
                    
                    # 统计
                    total_load = sum(sum(h['loads'].values()) for h in month_data)
                    summary_list.append({
                        'month': month,
                        'total_load_mwh': total_load,
                        'num_nodes': len(month_data[0]['loads'])
                    })
                
            except Exception as e:
                print(f"  ✗ {month}月生成失败: {e}")
        
        # 保存汇总
        summary_df = pd.DataFrame(summary_list)
        summary_file = output_dir / "load_summary.csv"
        summary_df.to_csv(summary_file, index=False)
        
        print(f"\n✓ 所有月份生成完成，保存到: {output_typical_days}")
        
        return output_typical_days, summary_list
