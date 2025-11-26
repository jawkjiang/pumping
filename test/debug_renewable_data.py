"""
检查month_data中的可再生能源数据到底是什么
"""

import json

with open('data/step1_preprocess_hunan/typical_days/typical_day_month07.json', 'r', encoding='utf-8') as f:
    month_data = json.load(f)

print("检查可再生能源数据")
print("="*80)

# 看第一个小时
t = 0
hour_data = month_data[t]

print(f"\n第{t}小时的可再生能源数据：")
print(f"Keys: {hour_data['renewable'].keys()}")

for bus_num, value in hour_data['renewable'].items():
    print(f"  Bus {bus_num}: {value} MW")

# 统计所有小时
print(f"\n24小时可再生能源总发电（按小时求和）：")
hourly_total = []
for t in range(24):
    total = sum(month_data[t]['renewable'].values())
    hourly_total.append(total)
    if t < 5 or t >= 20:
        print(f"  Hour {t}: {total:.0f} MW")
    elif t == 5:
        print(f"  ...")

print(f"\n24小时平均可再生能源: {sum(hourly_total)/24:.0f} MW")
print(f"日发电量: {sum(hourly_total):.0f} MWh")

# 按节点统计
print(f"\n按节点统计（全天合计）：")
node_total = {}
for t in range(24):
    for bus_num, value in month_data[t]['renewable'].items():
        if bus_num not in node_total:
            node_total[bus_num] = 0
        node_total[bus_num] += value

for bus_num in sorted(node_total.keys(), key=lambda x: int(x)):
    print(f"  Bus {bus_num}: {node_total[bus_num]:.0f} MWh")

print(f"\n总计: {sum(node_total.values()):.0f} MWh")
