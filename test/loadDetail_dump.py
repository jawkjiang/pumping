import numpy as np
import pandas as pd
import json
import calendar

# 固定随机种子以保证结果可重复
np.random.seed(42)

# === 1. 读取 Excel 表格 (节点序号和变电站名称映射) ===
node_data = pd.read_excel("../data/src/Hunan_PSP_Input1107.xlsx", sheet_name="BusData")  # 替换成你的 Excel 文件路径

# 假设 Excel 表中有三列：Node ID, Name, Station
node_mapping = dict(zip(node_data["Bus"], node_data["Name"]))

# === 2. 市区与变电站节点映射 ===
city_to_substations = {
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

with open("./city_load_data.json", "r", encoding="utf-8") as f:
	monthly_data = json.load(f)

# === 3. 模板负荷曲线（示例：96点） ===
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

# 拉大峰谷差：通过增强对比度
def enhance_peak_valley(curve, enhancement_factor=1.5):
    """增强负荷曲线的峰谷差
    enhancement_factor: 增强系数，>1 会拉大峰谷差
    """
    curve_mean = curve.mean()
    enhanced_curve = curve_mean + (curve - curve_mean) * enhancement_factor
    return enhanced_curve

template_curve = enhance_peak_valley(template_curve_raw, enhancement_factor=1.5)

# === 4. 负荷曲线生成函数（摊派到变电站） ===
def synthesize_curve(norm_template, pmax, pmin, energy_100M_kWh, month_name, random_variation=0.03):
    """生成符合能量约束的24小时典型日负荷曲线
    
    参数:
        norm_template: 归一化的负荷模板
        pmax: 最大负荷
        pmin: 最小负荷
        energy_100M_kWh: 用电量（单位：100百万千瓦时）
        month_name: 月份名称（如 "1月"）
        random_variation: 随机波动幅度（相对于负荷范围的比例，默认3%）
    """
    # 1. 线性映射
    L = pmin + (pmax - pmin) * norm_template
    
    # 2. 添加随机波动（高斯噪声）
    load_range = pmax - pmin
    noise = np.random.normal(0, random_variation * load_range, len(L))
    L_with_noise = L + noise
    
    # 3. 能量匹配
    target_avg = energy_100M_kWh * 1e5 / (calendar.monthrange(2025, int(month_name.replace('月', '')))[1] * 24)
    current_avg = L_with_noise.mean()
    k = (target_avg - pmin) / (current_avg - pmin) if current_avg != pmin else 1.0
    L_final = pmin + k * (L_with_noise - pmin)
    
    # 确保不超出合理范围
    L_final = np.clip(L_final, pmin * 0.5, pmax * 1.2)
    
    # 4. 聚合为24小时
    L_24 = [float(np.mean(L_final[i*4:(i+1)*4])) for i in range(24)]
    return L_24

# === 5. 节点负荷分配 ===
def distribute_load(city, curve_24):
    """根据市区映射，将负荷分摊到各个变电站"""
    city_substations = city_to_substations.get(city, [])
    num_substations = len(city_substations)
    
    # 将负荷均匀分配给变电站（可以按实际需求修改为按权重分配）
    load_per_substation = np.array(curve_24) / num_substations
    # 根据节点序号映射，把变电站名称转为节点序号
    node_ids = [str(node_mapping.get(i + 1)) for i in range(len(city_substations))]
    
    return dict(zip(node_ids, load_per_substation))

# === 6. 生成输出并写入 CSV ===
# 首先按月份组织数据
monthly_output = {}

for city, months in monthly_data.items():
    for month, stats in months.items():
        if month == "2025年":
            continue
        
        if month not in monthly_output:
            monthly_output[month] = {}
        
        curve_24 = synthesize_curve(template_curve, stats["最大负荷"], stats["最小负荷"], stats["用电量"], month)
        
        # 获取该城市的变电站节点
        city_substations = city_to_substations.get(city, [])
        num_substations = len(city_substations)
        
        if num_substations > 0:
            # 将负荷均匀分配给变电站（并为每个变电站添加小幅随机偏差）
            base_load = np.array(curve_24) / num_substations
            
            # 为每个变电站节点分配负荷
            for idx, substation in enumerate(city_substations):
                # 为每个变电站添加独立的小幅随机偏差（±2%）
                substation_variation = 1.0 + np.random.uniform(-0.02, 0.02, len(base_load))
                load_per_substation = base_load * substation_variation
                
                # 找到该变电站对应的节点序号
                node_id = None
                for bus_id, name in node_mapping.items():
                    if name == substation:
                        node_id = bus_id
                        break
                
                if node_id is not None:
                    monthly_output[month][node_id] = load_per_substation.tolist()

# 为每个月生成一个 CSV 文件
for month, node_loads in monthly_output.items():
    # 创建 DataFrame，行为小时，列为节点序号
    df = pd.DataFrame(node_loads, index=[f"Hour {i+1}" for i in range(24)])
    # 按节点序号排序列
    df = df.reindex(sorted(df.columns), axis=1)
    # 保存到 CSV
    df.to_csv(f"{month}_所有城市典型日负荷.csv", encoding='utf-8-sig')
    print(f"已生成: {month}_所有城市典型日负荷.csv，包含 {len(df.columns)} 个节点")

print(f"\n共生成 {len(monthly_output)} 个月份的负荷数据文件")
