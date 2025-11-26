import json
import pandas as pd
import numpy as np

# 装机容量 (MW)
# 宁湘、祁韶都是 8000 MW，但雅中直流只有 2000 MW
CAPACITY_NINGXIANG = 8000
CAPACITY_QISHAO = 8000
CAPACITY_YAZHONG = 4000  # 雅中直流实际容量只有 2000 MW

# 宁湘直流（湘南换流站, Bus 11）
ningxiang = {
    "春季": [0.32, 0.32, 0.32, 0.32, 0.32, 0.32, 0.32, 0.32, 0.32, 0.32, 0.32,
           0.85, 0.85, 0.85, 0.85, 0.85, 0.85, 0.85, 0.33, 0.33, 0.63, 0.63, 0.33, 0.33],
    "夏季": [0.39]*10 + [1.0]*7 + [0.39]*4 + [0.66]*3,
    "秋季": [0.32]*10 + [0.8]*7 + [0.33]*2 + [0.47]*2 + [0.33]*3,
    "冬季": [0.32]*10 + [1.0]*7 + [0.33]*2 + [0.61]*2 + [0.33]*3,
}

month_to_season = {
    1: "冬季", 2: "春季", 3: "春季", 4: "春季", 5: "春季",
    6: "夏季", 7: "夏季", 8: "夏季",
    9: "秋季", 10: "秋季", 11: "秋季", 12: "冬季"
}

ningxiang_monthly = {m: ningxiang[month_to_season[m]] for m in range(1, 13)}


# 祁韶直流（湘韶山换流站, Bus 86）
pattern_A = [0.5]*11 + [1.0]*7 + [0.75]*4 + [0.5]*2   # 1–2月、7–8月
pattern_B = [0.3]*11 + [0.68]*7 + [0.3]*6             # 3–6月、9–12月

qishao_monthly = {
    **{m: pattern_A for m in [1, 2, 7, 8]},
    **{m: pattern_B for m in [3, 4, 5, 6, 9, 10, 11, 12]}
}


# 雅中直流（湘长沙特高压, Bus 81）
yazhong_monthly = {}

for m in [1, 2, 12]:
    yazhong_monthly[m] = [0.2]*9 + [0.5]*13 + [0.2]*2
for m in [3, 4]:
    yazhong_monthly[m] = [0.2]*9 + [0.4]*13 + [0.2]*2
yazhong_monthly[5] = [0.2]*9 + [0.6]*13 + [0.2]*2
yazhong_monthly[6] = [0.1]*9 + [0.8]*13 + [0.1]*2
for m in [7, 8]:
    yazhong_monthly[m] = [0.2]*9 + [1.0]*13 + [0.2]*2
yazhong_monthly[9] = [0.4]*9 + [0.8]*13 + [0.4]*2
yazhong_monthly[10] = [0.2]*9 + [0.8]*13 + [0.2]*2
yazhong_monthly[11] = [0.1]*9 + [0.6]*13 + [0.1]*2


# === 汇总为多联络线结构 ===
interconnector_profiles = {
    "Bus11_宁湘直流": ningxiang_monthly,
    "Bus86_祁韶直流": qishao_monthly,
    "Bus81_雅中直流": yazhong_monthly
}

# === 生成 CSV 文件（按月份输出） ===
# 节点ID映射
bus_mapping = {
    11: "Bus11_宁湘直流",
    86: "Bus86_祁韶直流", 
    81: "Bus81_雅中直流"
}

# 按月份组织数据
for month in range(1, 13):
    monthly_generation = {}
    
# 按月份组织数据
for month in range(1, 13):
    monthly_generation = {}
    
    # 宁湘直流 (Bus 11)
    profile_ningxiang = interconnector_profiles["Bus11_宁湘直流"][month]
    generation_ningxiang = [coef * CAPACITY_NINGXIANG for coef in profile_ningxiang]
    monthly_generation[11] = generation_ningxiang
    
    # 祁韶直流 (Bus 86)
    profile_qishao = interconnector_profiles["Bus86_祁韶直流"][month]
    generation_qishao = [coef * CAPACITY_QISHAO for coef in profile_qishao]
    monthly_generation[86] = generation_qishao
    
    # 雅中直流 (Bus 81) - 只有 2000 MW
    profile_yazhong = interconnector_profiles["Bus81_雅中直流"][month]
    generation_yazhong = [coef * CAPACITY_YAZHONG for coef in profile_yazhong]
    monthly_generation[81] = generation_yazhong
    
    # 创建 DataFrame，行为小时，列为节点序号
    df = pd.DataFrame(monthly_generation, index=[f"Hour {i+1}" for i in range(24)])
    # 按节点序号排序列
    df = df.reindex(sorted(df.columns), axis=1)
    # 保存到 CSV
    df.to_csv(f"{month}月_外受电典型日发电.csv", encoding='utf-8-sig')
    print(f"已生成: {month}月_外受电典型日发电.csv，包含 {len(df.columns)} 个节点")

print(f"\n共生成 12 个月份的外受电发电数据文件")
print(f"装机容量: 宁湘={CAPACITY_NINGXIANG} MW, 祁韶={CAPACITY_QISHAO} MW, 雅中={CAPACITY_YAZHONG} MW")

# 输出 JSON 格式供调试
print("\n" + "="*50)
print("JSON 格式数据预览:")
print(json.dumps(interconnector_profiles, ensure_ascii=False, indent=2))