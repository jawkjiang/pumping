"""
湖南电网数据预处理脚本 - 集成版
Hunan Power Grid Data Preprocessing (Integrated)

功能：
1. 生成12个月典型日负荷数据（基于loadDetail_dump逻辑）
2. 生成12个月外受电数据（基于renewable_dump逻辑）
3. 生成分布式新能源到所有节点
4. 读取91节点电网拓扑
5. 输出系统常量JSON和典型日数据文件
"""

import pandas as pd
import json
import numpy as np
from pathlib import Path
from datetime import datetime
from typing import Dict, List
import calendar

# ============================================================================
# 参数配置区（所有可调参数在此）
# ============================================================================

# ============================================================================
# 参数配置区（所有可调参数在此）
# ============================================================================

# 1. 负荷曲线参数
LOAD_TEMPLATE_ENHANCEMENT = 0.5  # 基础模板峰谷差增强系数（1.0=不增强，保持原始；1.2-1.5=轻微增强）
LOAD_PEAK_VALLEY_RATIO = 1  # 目标峰谷比（最大负荷/最小负荷，推荐 1.2-1.5 更符合实际）
LOAD_DAILY_VOLATILITY = 0.05  # 日波动随机噪声系数（相对于负荷范围，0.03-0.1）
LOAD_SEASONAL_ADJUSTMENT = {
    'winter': 1.0,   # 冬季负荷调整倍数
    'spring': 1.0,
    'summer': 1.0,   # 夏季负荷高
    'autumn': 1.0,
}

# 2. 外受电装机容量（MW）
RENEWABLE_CAPACITY = {
    11: 8000,    # Bus11_宁湘直流
    86: 8000,    # Bus86_祁韶直流
    81: 0,    # Bus81_雅中直流
}

# 3. 分布式新能源参数
DISTRIBUTED_RENEWABLE_ENABLED = True  # 是否启用分布式新能源
DISTRIBUTED_WIND_PER_NODE = 80        # 每个节点的分布式风电容量（MW）
DISTRIBUTED_PV_PER_NODE = 200          # 每个节点的分布式光伏容量（MW）

# 风电和光伏的季节性调整系数
RENEWABLE_SEASONALITY = {
    'winter': {'wind': 1.1, 'pv': 0.7},
    'spring': {'wind': 0.9, 'pv': 0.9},
    'summer': {'wind': 0.7, 'pv': 1.2},
    'autumn': {'wind': 0.9, 'pv': 0.9},
}

# ============================================================================
# 固定数据（不需要改）
# ============================================================================

# 负荷模板曲线（96点）
# TEMPLATE_CURVE_RAW = np.array([
#     838.2265, 831.7402, 815.2346, 792.3562, 785.6416, 793.1419, 783.8492, 780.2083,
#     766.6637, 762.7345, 753.5397, 747.1609, 752.2131, 750.2225, 748.2834, 740.1212,
#     729.9662, 731.0298, 733.6451, 749.9102, 744.7223, 756.8128, 763.8823, 761.3212,
#     751.8459, 798.8838, 837.2107, 867.0861, 934.1315, 929.6366, 1010.6409, 987.1156,
#     992.6666, 966.1214, 980.9329, 964.4006, 985.3328, 1018.1042, 1012.4888, 947.7225,
#     970.3059, 922.7545, 942.1822, 957.5271, 901.3284, 854.2537, 810.9321, 813.7174,
#     844.7617, 858.692, 912.3369, 913.514, 919.9386, 906.2743, 883.5464, 907.1408,
#     873.9759, 882.994, 888.9084, 879.8965, 891.8516, 914.1899, 910.3122, 907.9472,
#     922.6756, 935.9478, 905.5952, 861.8734, 881.0353, 853.0687, 861.2015, 837.3465,
#     845.1378, 848.1768, 812.3073, 808.9461, 812.418, 796.6344, 801.9385, 789.3957,
#     798.8556, 792.0942, 802.1679, 776.2556, 777.5281, 814.8134, 821.3026, 807.5069,
#     852.567, 883.529, 870.3244, 867.0099, 812.0787, 814.7801, 808.6955, 797.4713
# ])

TEMPLATE_CURVE_RAW = np.array([17080.29197, 17019.208290625887, 16914.329201009958, 16705.723337011143,
                               16391.0875703151, 16161.736770953057, 16056.857681337126, 15918.555723442389,
                               15708.797544210527, 15499.039363873395, 15289.281179852052, 15094.506023257469,
                               14989.626933641537, 14890.51095, 14890.51095, 14890.51095,
                               14789.089723968706, 14684.210634352774, 14671.53285, 14671.53285,
                               14754.514234495022, 14859.393324110953, 15038.033170899267, 15247.79034550366,
                               15586.629129618757, 16006.145492871963, 16591.62357885062, 17325.7772157411,
                               18152.132157894735, 19096.04397401708, 19966.194324728316, 20700.347956829315,
                               21462.16134144699, 22301.190049443467, 23066.46009698718, 23485.976460240385,
                               23877.83306076814, 23982.712150384068, 24087.59124, 24297.34942402134,
                               24507.107608042683, 24621.206618847795, 24726.085708463725, 25090.280890278267,
                               25509.795244276505, 25620.43796, 25620.43796, 25144.449449522057,
                               24410.29581263158, 24028.812803015648, 23923.933713399718, 23868.61314,
                               23868.61314, 23828.27473775183, 23723.396150449636, 23618.517412689915,
                               23513.638318284506, 23430.65693, 23430.65693, 23417.979145647227,
                               23313.100056031297, 23218.594524204615, 23428.351703598462, 23638.10888299231,
                               24046.098979092443, 24465.615342345645, 25064.923831345648, 25694.198373830717,
                               26000.768344210526, 26210.52652344239, 26348.82848133713, 26453.707570953058,
                               26496.35036, 26496.35036, 26496.35036, 26496.35036,
                               26408.75953951636, 26199.001360284496, 25989.243181052632, 25779.48500182077,
                               25569.726821431, 25359.968637409656, 25117.939466637366, 24698.425112639132,
                               24278.910626170717, 23859.39426291751, 23439.877899664305, 22815.210894293214,
                               22185.933337896837, 21650.01567508966, 21125.622733789223, 20517.093772018477,
                               19887.81922953341, 19258.546836413367, 18629.275303021288, 18394.16058])

# 月份到季节的映射
MONTH_TO_SEASON = {
    1: 'winter', 2: 'spring', 3: 'spring', 4: 'spring', 5: 'spring',
    6: 'summer', 7: 'summer', 8: 'summer',
    9: 'autumn', 10: 'autumn', 11: 'autumn', 12: 'winter'
}

# 外受电（三条直流）的月度协议曲线 - 容量因子（不改）
NINGXIANG_PROFILE = {
    'winter': [0.32]*10 + [1.0]*7 + [0.33]*2 + [0.61]*2 + [0.33]*3,
    'spring': [0.32]*10 + [0.85]*7 + [0.85]*7,
    'summer': [0.39]*10 + [1.0]*7 + [0.39]*4 + [0.66]*3,
    'autumn': [0.32]*10 + [0.8]*7 + [0.33]*2 + [0.47]*2 + [0.33]*3,
}

QISHAO_PROFILE = {
    'winter': [0.5]*11 + [1.0]*7 + [0.75]*4 + [0.5]*2,
    'spring': [0.3]*11 + [0.68]*7 + [0.3]*6,
    'summer': [0.5]*11 + [1.0]*7 + [0.75]*4 + [0.5]*2,
    'autumn': [0.3]*11 + [0.68]*7 + [0.3]*6,
}

YAZHONG_PROFILE = {
    'winter': [0.2]*9 + [0.5]*13 + [0.2]*2,
    'spring': [0.2]*9 + [0.4]*13 + [0.2]*2,
    'summer': [0.2]*9 + [1.0]*13 + [0.2]*2,
    'autumn': [0.4]*9 + [0.8]*13 + [0.4]*2,
}

# 城市到变电站的映射
CITY_TO_SUBSTATIONS = {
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

# ============================================================================
# 新能源发电模板（24小时）
# ============================================================================

# 光伏（PV）24小时典型日发电曲线（归一化，0-1）
# 特点：双峰，上午9点开始上升，中午12-14点峰值，17点后快速下降
PV_TEMPLATE_24H = np.array([
    0.00, 0.00, 0.00, 0.00, 0.00, 0.00,     # 00-05点：日出前，无发电
    0.01, 0.03, 0.08, 0.15, 0.25, 0.35,     # 06-11点：日出后快速上升
    0.42, 0.45, 0.40, 0.32, 0.22, 0.10,     # 12-17点：中午高峰然后下降
    0.03, 0.01, 0.00, 0.00, 0.00, 0.00      # 18-23点：日落后，无发电
])

# 风电（Wind）24小时典型日发电曲线（归一化，0-1）
# 特点：相对平稳，略有变化，午间较高，晚间峰值
WIND_TEMPLATE_24H = np.array([
    0.35, 0.32, 0.30, 0.28, 0.26, 0.28,     # 00-05点：相对较低
    0.32, 0.38, 0.42, 0.45, 0.48, 0.50,     # 06-11点：逐渐增加
    0.52, 0.54, 0.56, 0.58, 0.60, 0.62,     # 12-17点：午间继续增加
    0.64, 0.65, 0.62, 0.58, 0.50, 0.42      # 18-23点：晚间高值，午夜前开始下降
])


# ============================================================================
# 主处理类
# ============================================================================

class HunanGridPreprocessor:
    """湖南电网数据预处理器 - 集成版"""
    
    def __init__(self, excel_path: str, city_load_json: str):
        """
        初始化预处理器
        
        Args:
            excel_path: Hunan_PSP_Input1107.xlsx路径
            city_load_json: city_load_data.json路径
        """
        self.excel_path = Path(excel_path)
        self.city_load_json = Path(city_load_json)
        
        # 数据容器
        self.bus_data = None
        self.line_data = None
        self.node_mapping = {}  # {bus_id: station_name}
        self.city_load_data = {}  # {city: {month_str: {pmax, pmin, energy}}}
        
        self.monthly_loads = {}  # {month: DataFrame}
        self.monthly_renewable = {}  # {month: DataFrame}
        
        np.random.seed(42)  # 固定随机种子
        
        print("=" * 80)
        print("湖南电网数据预处理器（集成版）")
        print("=" * 80)
        
    def load_excel_data(self):
        """加载Excel中的网架数据"""
        print("\n步骤1: 加载电网拓扑数据")
        print("-" * 60)
        
        # 读取节点数据
        self.bus_data = pd.read_excel(self.excel_path, sheet_name='BusData')
        self.bus_data = self.bus_data[pd.to_numeric(self.bus_data['Bus'], errors='coerce').notna()]
        self.bus_data['Bus'] = self.bus_data['Bus'].astype(int)
        
        # 建立节点映射
        self.node_mapping = dict(zip(self.bus_data['Bus'], self.bus_data['Name']))
        
        print(f"✓ 加载 {len(self.bus_data)} 个节点")
        
        # 读取线路数据
        self.line_data = pd.read_excel(self.excel_path, sheet_name='LineData')
        self.line_data = self.line_data[pd.to_numeric(self.line_data['From'], errors='coerce').notna()]
        self.line_data['From'] = self.line_data['From'].astype(int)
        self.line_data['To'] = self.line_data['To'].astype(int)
        
        print(f"✓ 加载 {len(self.line_data)} 条线路")
        
        # 统计机组情况
        thermal_count = (self.bus_data['Gen'] > 0).sum()
        hydro_count = (self.bus_data['Hyd'] > 0).sum()
        psh_existing = (self.bus_data['Pump'] > 0).sum()
        
        print(f"✓ 火电: {thermal_count} 台, 水电: {hydro_count} 台, 抽蓄: {psh_existing} 座")
    
    def load_city_data(self):
        """加载城市级负荷数据"""
        print("\n步骤2: 加载城市负荷数据")
        print("-" * 60)
        
        with open(self.city_load_json, 'r', encoding='utf-8') as f:
            self.city_load_data = json.load(f)
        
        print(f"✓ 加载 {len(self.city_load_data)} 个城市的负荷数据")
    
    def generate_monthly_loads(self):
        """生成12个月的负荷数据 - 采用逐城市独立生成方式（保持各城市峰谷特性）"""
        print("\n步骤3: 生成12个月负荷数据（逐城市独立生成）")
        print("-" * 60)
        
        # 生成24小时模板曲线（全系统共用）
        template_curve = self._enhance_peak_valley(
            TEMPLATE_CURVE_RAW, 
            LOAD_TEMPLATE_ENHANCEMENT
        )
        
        # ========== 断点1：检查模板曲线生成 ==========
        print("\n【断点1】模板曲线生成检查:")
        print(f"  原始模板: min={TEMPLATE_CURVE_RAW.min():.2f}, max={TEMPLATE_CURVE_RAW.max():.2f}, mean={TEMPLATE_CURVE_RAW.mean():.2f}")
        print(f"  增强后模板: min={template_curve.min():.2f}, max={template_curve.max():.2f}, mean={template_curve.mean():.2f}")
        print(f"  增强系数: {LOAD_TEMPLATE_ENHANCEMENT}")
        print(f"  增强前后的max差异: {(template_curve.max() - TEMPLATE_CURVE_RAW.max()):.2f}")
        
        # 归一化模板
        norm_template = (template_curve - template_curve.min()) / (template_curve.max() - template_curve.min())
        print(f"\n  归一化模板: min={norm_template.min():.6f}, max={norm_template.max():.6f}, mean={norm_template.mean():.6f}")
        
        # 针对每个月生成负荷
        for month in range(1, 13):
            monthly_generation = {}
            
            # 逐城市独立生成负荷曲线（保持各城市的独立峰谷特性）
            for city, months_data in self.city_load_data.items():
                if city == "合计" or city == "2025年":
                    continue
                
                month_str = f"{month}月"
                if month_str not in months_data:
                    continue
                
                city_data = months_data[month_str]
                pmax = city_data["最大负荷"]
                pmin = city_data["最小负荷"]
                energy = city_data["用电量"]
                
                # 为该城市独立生成24小时负荷曲线
                city_curve_24 = self._synthesize_curve(
                    norm_template, pmax, pmin, energy, month
                )
                
                # 获取该城市对应的变电站
                city_substations = CITY_TO_SUBSTATIONS.get(city, [])
                num_substations = len(city_substations)
                
                if num_substations > 0:
                    # 将负荷均匀分配给变电站
                    base_load = np.array(city_curve_24) / num_substations
                    
                    for idx, substation in enumerate(city_substations):
                        # 为每个变电站添加小幅随机偏差（±2%）
                        substation_variation = 1.0 + np.random.uniform(-0.02, 0.02, len(base_load))
                        load_per_substation = base_load * substation_variation
                        
                        # 查找该变电站对应的节点ID
                        node_id = None
                        for bus_id, name in self.node_mapping.items():
                            if name == substation:
                                node_id = bus_id
                                break
                        
                        if node_id is not None:
                            monthly_generation[node_id] = load_per_substation.tolist()
            
            # 转换为DataFrame
            df = pd.DataFrame(monthly_generation, index=[f"Hour {i+1}" for i in range(24)])
            df = df.reindex(sorted(df.columns), axis=1)
            self.monthly_loads[month] = df
            
            print(f"✓ 月份 {month:2d}: {df.shape[1]} 个节点的负荷数据")
    
    def validate_monthly_loads(self):
        """验证负荷数据的形状参数"""
        print("\n步骤3.5: 验证负荷数据质量")
        print("-" * 60)
        print(f"{'月份':<6} {'总能量':>12} {'最大值':>12} {'最小值':>12} {'峰谷比':>10} {'标准差':>10}")
        print("-" * 60)
        
        for month in range(1, 13):
            if month not in self.monthly_loads:
                continue
            
            df = self.monthly_loads[month]
            
            # 计算全系统负荷（所有节点求和）
            hourly_totals = df.sum(axis=1).values
            
            # 计算形状参数
            total_energy_mwh = float(np.sum(hourly_totals))  # 24小时总能量
            pmax = float(np.max(hourly_totals))
            pmin = float(np.min(hourly_totals))
            peak_valley_ratio = pmax / pmin if pmin > 0 else 0
            std_dev = float(np.std(hourly_totals))
            
            print(f"{month:2d}月   {total_energy_mwh:12.2f}  {pmax:12.2f}  {pmin:12.2f}  {peak_valley_ratio:10.4f}  {std_dev:10.2f}")
        
        print("-" * 60)
        print("\n参数说明：")
        print("  - 总能量: 24小时负荷曲线的面积（MWh）")
        print("  - 最大值: 24小时最大负荷（MW）")
        print("  - 最小值: 24小时最小负荷（MW）")
        print("  - 峰谷比: 最大值/最小值（理想值 1.2~1.5）")
        print("  - 标准差: 负荷波动程度（越小越平稳）")
    
    def generate_monthly_renewable(self):
        """生成12个月的新能源数据 - 分离风电和光伏"""
        print("\n步骤4: 生成12个月新能源数据（风电+光伏+外受电）")
        print("-" * 60)
        
        for month in range(1, 13):
            monthly_generation = {}
            season = MONTH_TO_SEASON[month]
            
            # ========== 外受电直流线路 ==========
            # 宁湘直流 (Bus 11)
            profile_ningxiang = NINGXIANG_PROFILE[season]
            generation_ningxiang = [coef * RENEWABLE_CAPACITY[11] for coef in profile_ningxiang]
            monthly_generation[11] = generation_ningxiang
            
            # 祁韶直流 (Bus 86)
            profile_qishao = QISHAO_PROFILE[season]
            generation_qishao = [coef * RENEWABLE_CAPACITY[86] for coef in profile_qishao]
            monthly_generation[86] = generation_qishao
            
            # 雅中直流 (Bus 81)
            profile_yazhong = YAZHONG_PROFILE[season]
            generation_yazhong = [coef * RENEWABLE_CAPACITY[81] for coef in profile_yazhong]
            monthly_generation[81] = generation_yazhong
            
            # ========== 分布式新能源（风电+光伏） ==========
            if DISTRIBUTED_RENEWABLE_ENABLED:
                seasonality = RENEWABLE_SEASONALITY[season]
                
                # 为所有节点添加分布式风电和光伏
                for bus_id in self.node_mapping.keys():
                    # 排除已有直流的节点（避免重复）
                    if bus_id not in [11, 81, 86]:
                        # 风电出力：按 WIND_TEMPLATE_24H 生成
                        wind_capacity = DISTRIBUTED_WIND_PER_NODE * seasonality['wind']
                        wind_generation = [wind_capacity * coef for coef in WIND_TEMPLATE_24H]
                        
                        # 光伏出力：按 PV_TEMPLATE_24H 生成
                        pv_capacity = DISTRIBUTED_PV_PER_NODE * seasonality['pv']
                        pv_generation = [pv_capacity * coef for coef in PV_TEMPLATE_24H]
                        
                        # 总新能源 = 风电 + 光伏
                        total_generation = [w + p for w, p in zip(wind_generation, pv_generation)]
                        
                        # 添加小幅随机波动（±5%）
                        noise = np.random.normal(1.0, 0.05, 24)
                        total_with_noise = [g * n for g, n in zip(total_generation, noise)]
                        
                        monthly_generation[bus_id] = total_with_noise
            
            # 转换为DataFrame
            df = pd.DataFrame(monthly_generation, index=[f"Hour {i+1}" for i in range(24)])
            df = df.reindex(sorted(df.columns), axis=1)
            self.monthly_renewable[month] = df
            
            num_distributed = len(df.columns) - 3 if DISTRIBUTED_RENEWABLE_ENABLED else 0
            
            print(f"✓ 月份 {month:2d}: 3条直流 + {num_distributed}个节点（风电+光伏混合）")
        
    def build_system_constants(self) -> Dict:
        """构建系统常量JSON"""
        print("\n步骤5: 构建系统常量参数")
        print("-" * 60)
        
        constants = {
            "metadata": {
                "description": "湖南电网系统常量参数（91节点）",
                "source": str(self.excel_path),
                "generated_at": datetime.now().isoformat(),
                "num_buses": len(self.bus_data),
                "num_lines": len(self.line_data)
            },
            "thermal_units": {},
            "hydro_units": {},
            "existing_psh": {},
            "transmission_lines": {},
            "buses": {}
        }
        
        # 火电机组
        thermal_buses = self.bus_data[self.bus_data['Gen'] > 0]
        for _, row in thermal_buses.iterrows():
            unit_id = f"G{row['Bus']}"
            pmax = float(row['Gen'])
            constants["thermal_units"][unit_id] = {
                "bus_id": int(row['Bus']),
                "bus_name": row['Name'],
                "pmax_mw": pmax,
                "pmin_mw": 0.0 * pmax,  # 最小出力为装机的30%
                "cost_coef": 300.0,
                "ramp_up_mw": 0.5 * pmax,    # 爬坡速率为装机的50%/小时
                "ramp_down_mw": 0.5 * pmax,  # 下爬速率为装机的50%/小时
                "generation_cost": 300.0     # 火电发电成本，单位元/MWh
            }
        print(f"✓ 提取 {len(constants['thermal_units'])} 个火电机组")
        
        # 水电机组
        hydro_buses = self.bus_data[self.bus_data['Hyd'] > 0]
        for _, row in hydro_buses.iterrows():
            unit_id = f"H{row['Bus']}"
            pmax = float(row['Hyd'])
            constants["hydro_units"][unit_id] = {
                "bus_id": int(row['Bus']),
                "bus_name": row['Name'],
                "pmax_mw": pmax,
                "pmin_mw": 0.0,
                "daily_limit_mwh": pmax * 24 * 0.4,
                "ramp_up_mw": pmax,         # 水电爬坡速率快，为装机的100%/小时
                "ramp_down_mw": pmax,       # 水电下爬速率快，为装机的100%/小时
                "generation_cost": 50.0     # 水电发电成本低，单位元/MWh
            }
        print(f"✓ 提取 {len(constants['hydro_units'])} 个水电机组")
        
        # 已建抽蓄
        psh_buses = self.bus_data[self.bus_data['Pump'] > 0]
        for _, row in psh_buses.iterrows():
            unit_id = f"PSH{row['Bus']}"
            power_mw = float(row['Pump'])
            constants["existing_psh"][unit_id] = {
                "bus_id": int(row['Bus']),
                "bus_name": row['Name'],
                "power_capacity_mw": power_mw,
                "energy_capacity_mwh": power_mw * 2,
                "efficiency": 0.75,
            }
        print(f"✓ 提取 {len(constants['existing_psh'])} 座已建抽蓄")
        
        # 输电线路
        for idx, row in self.line_data.iterrows():
            line_id = f"L{idx+1}"
            constants["transmission_lines"][line_id] = {
                "from_bus": int(row['From']),
                "to_bus": int(row['To']),
                "reactance_pu": float(row['X']),
                "capacity_mw": float(row['LIMIT'])
            }
        print(f"✓ 提取 {len(constants['transmission_lines'])} 条输电线路")
        
        # 所有节点
        for _, row in self.bus_data.iterrows():
            bus_id = int(row['Bus'])
            constants["buses"][bus_id] = {
                "bus_name": row['Name'],
                "has_thermal": row['Gen'] > 0,
                "has_hydro": row['Hyd'] > 0,
                "has_psh": row['Pump'] > 0
            }
        print(f"✓ 提取 {len(constants['buses'])} 个节点信息")
        
        return constants
    
    def generate_typical_day_files(self, output_dir: Path):
        """生成12个典型日数据文件"""
        print("\n步骤6: 生成典型日数据文件")
        print("-" * 60)
        
        typical_days_dir = output_dir / "typical_days"
        typical_days_dir.mkdir(parents=True, exist_ok=True)
        
        typical_days_summary = []
        
        for month in range(1, 13):
            if month not in self.monthly_loads:
                print(f"✗ 月份 {month} 无负荷数据")
                continue
            
            load_df = self.monthly_loads[month]
            renewable_df = self.monthly_renewable.get(month, None)
            
            # 构建典型日数据
            typical_day_data = []
            
            for hour_idx in range(24):
                hour_label = f"Hour {hour_idx + 1}"
                
                hour_data = {
                    "hour": hour_idx,
                    "loads": {},
                    "renewable": {}
                }
                
                # 负荷数据
                if hour_label in load_df.index:
                    for bus_id in load_df.columns:
                        load_mw = load_df.loc[hour_label, bus_id]
                        if not pd.isna(load_mw):
                            hour_data["loads"][int(bus_id)] = float(load_mw)
                
                # 新能源数据
                if renewable_df is not None and hour_label in renewable_df.index:
                    for bus_id in renewable_df.columns:
                        gen_mw = renewable_df.loc[hour_label, bus_id]
                        if not pd.isna(gen_mw):
                            hour_data["renewable"][int(bus_id)] = float(gen_mw)
                
                typical_day_data.append(hour_data)
            
            # 保存JSON
            output_file = typical_days_dir / f"typical_day_month{month:02d}.json"
            with open(output_file, 'w', encoding='utf-8') as f:
                json.dump(typical_day_data, f, indent=2, ensure_ascii=False)
            
            total_renewable = sum(sum(h["renewable"].values()) for h in typical_day_data)
            num_renewable_nodes = len(set().union(*[set(h["renewable"].keys()) for h in typical_day_data]))
            
            typical_days_summary.append({
                "month": month,
                "file": output_file.name,
                "num_load_nodes": len(load_df.columns),
                "num_renewable_nodes": num_renewable_nodes,
            })
            
            print(f"✓ 月份 {month:2d}: {output_file.name}")
        
        # 保存汇总
        summary_df = pd.DataFrame(typical_days_summary)
        summary_file = output_dir / "typical_days_summary.csv"
        summary_df.to_csv(summary_file, index=False, encoding='utf-8-sig')
        print(f"\n✓ 汇总: {summary_file}")
        
        return typical_days_summary
    
    def run(self, output_dir: str = "data/step1_preprocess_hunan"):
        """运行完整预处理流程"""
        output_path = Path(output_dir)
        output_path.mkdir(parents=True, exist_ok=True)
        timestamp = datetime.now().strftime("%Y%m%d_%H%M%S")
        
        # 1. 加载Excel
        self.load_excel_data()
        
        # 2. 加载城市数据
        self.load_city_data()
        
        # 3. 生成负荷
        self.generate_monthly_loads()
        
        # 3.5 验证负荷数据
        self.validate_monthly_loads()
        
        # 4. 生成外受电
        self.generate_monthly_renewable()
        
        # 5. 构建常量
        constants = self.build_system_constants()
        
        # 保存常量
        constants_file = output_path / f"system_constants_hunan_{timestamp}.json"
        with open(constants_file, 'w', encoding='utf-8') as f:
            json.dump(constants, f, indent=2, ensure_ascii=False)
        print(f"\n✓ 系统常量: {constants_file}")
        
        # 6. 生成典型日
        typical_days_summary = self.generate_typical_day_files(output_path)
        
        # 总结
        print("\n" + "=" * 80)
        print("✅ 数据预处理完成！")
        print("=" * 80)
        print(f"\n输出目录: {output_path}/")
        print(f"  - system_constants_hunan_*.json")
        print(f"  - typical_days/typical_day_month*.json (12个月)")
        print(f"  - typical_days_summary.csv")
        
        return constants_file, output_path / "typical_days"


def main():
    """主函数"""
    print("\n🚀 湖南电网数据预处理\n")
    
    # 配置路径
    excel_path = "data/src/Hunan_PSP_Input1107.xlsx"
    city_load_json = "data/src/city_load_data.json"
    output_dir = "data/step1_preprocess_hunan"
    
    # 创建预处理器并运行
    preprocessor = HunanGridPreprocessor(
        excel_path=excel_path,
        city_load_json=city_load_json
    )
    
    constants_file, typical_days_dir = preprocessor.run(output_dir)
    
    print("\n✨ 数据已准备就绪！\n")


# ============================================================================
# 辅助函数
# ============================================================================

def _enhance_peak_valley(curve: np.ndarray, enhancement_factor: float) -> np.ndarray:
    """增强负荷曲线的峰谷差"""
    curve_mean = curve.mean()
    enhanced = curve_mean + (curve - curve_mean) * enhancement_factor
    return np.maximum(enhanced, 0)

def _synthesize_curve(norm_template: np.ndarray, pmax: float, pmin: float, 
                      energy_100m_kwh: float, month: int) -> List[float]:
    """生成符合能量约束的24小时负荷曲线 - 正确方法
    
    关键思想：
    - norm_template: 定义负荷的时间形状（0~1 归一化）
    - energy: 决定曲线的绝对位置（平均值）
    - pmax/pmin: 仅用于最后的裁剪，不影响模板形状
    """
    # ========== 步骤1：计算目标平均负荷 ==========
    days_in_month = calendar.monthrange(2025, month)[1]
    energy_mwh = energy_100m_kwh * 1e5  # 转为 MWh
    target_avg = energy_mwh / (days_in_month * 24)  # 目标平均负荷 MW
    
    # ========== 步骤2：直接按模板缩放 ==========
    # 模板平均值
    template_mean = norm_template.mean()
    template_std = norm_template.std()
    
    # 方法：保持模板的相对形状不变，只改变平均值
    # 生成的负荷 = target_avg + (norm_template - template_mean) * scale
    # 其中 scale 是用来控制波动的幅度
    
    # 为了让负荷有合理的波动，使用标准差来计算 scale
    # 假设希望 ±1 标准差约等于 ±20% 的目标平均值
    scale = 0.2 * target_avg / template_std if template_std > 0 else 0
    
    L = target_avg + (norm_template - template_mean) * scale
    
    # ========== 步骤3：添加随机波动 ==========
    noise = np.random.normal(0, LOAD_DAILY_VOLATILITY * target_avg, len(L))
    L_with_noise = L + noise
    
    # ========== 步骤4：约束范围（pmax/pmin 仅用于裁剪） ==========
    L_final = np.clip(L_with_noise, pmin * 0.9, pmax * 1.1)
    
    # ========== 步骤5：聚合为24小时 ==========
    L_24 = [float(np.mean(L_final[i*4:(i+1)*4])) for i in range(24)]
    
    return L_24

# 将辅助函数绑定到类
HunanGridPreprocessor._enhance_peak_valley = staticmethod(_enhance_peak_valley)
HunanGridPreprocessor._synthesize_curve = staticmethod(_synthesize_curve)


if __name__ == '__main__':
    main()
