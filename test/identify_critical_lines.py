"""
找出真正的瓶颈线路：哪些线路的容量限制最严格
"""

import json
from collections import defaultdict

# 加载数据
with open('data/step1_preprocess_hunan/system_constants_hunan_20251121_124825.json', 'r', encoding='utf-8') as f:
    sys_const = json.load(f)

with open('data/step1_preprocess_hunan/typical_days/typical_day_month07.json', 'r', encoding='utf-8') as f:
    day_data = json.load(f)

print("="*80)
print("找出真正的瓶颈线路：网络通道容量分析")
print("="*80)

renewable_nodes = {'11', '81', '86'}
main_load_nodes = ['43', '17', '56', '28']

# 统计每条线路在"新能源疏散"中的关键性
line_criticality = defaultdict(float)

for line_id, line in sys_const['transmission_lines'].items():
    from_bus = str(line['from_bus'])
    to_bus = str(line['to_bus'])
    capacity = line['capacity_mw']
    
    # 评分指标：
    # 1. 经过新能源节点的线路 → 高优先级
    # 2. 连接新能源节点到负荷中心的线路 → 极高优先级
    # 3. 容量相对较小的线路 → 更容易成为瓶颈
    
    criticality = 0
    
    # 直接从新能源节点出发
    if from_bus in renewable_nodes or to_bus in renewable_nodes:
        criticality += 10 / capacity  # 容量越小，优先级越高
        
    # 连接到主要负荷节点
    if from_bus in main_load_nodes or to_bus in main_load_nodes:
        criticality += 5 / capacity
    
    line_criticality[line_id] = criticality

# 排序并显示最关键的线路
sorted_lines = sorted(line_criticality.items(), key=lambda x: -x[1])[:20]

print("\n最关键的20条线路（优先升级）：\n")
print(f"{'Rank':>4} {'LineID':>6} {'From':>4} {'To':>4} {'Current Cap':>12} {'Utilization %':>15}")
print("-" * 70)

for i, (line_id, criticality) in enumerate(sorted_lines, 1):
    line = sys_const['transmission_lines'][line_id]
    from_bus = str(line['from_bus'])
    to_bus = str(line['to_bus'])
    capacity = line['capacity_mw']
    
    from_info = sys_const['buses'].get(from_bus, {})
    to_info = sys_const['buses'].get(to_bus, {})
    
    from_name = from_info.get('bus_name', '')[:4]
    to_name = to_info.get('bus_name', '')[:4]
    
    # 估算利用率
    # 新能源节点容量 / 线路容量
    renewable_cap = 0
    if from_bus in renewable_nodes:
        renewable_cap = int(from_bus) * 1000  # 粗估
    if to_bus in renewable_nodes:
        renewable_cap = int(to_bus) * 1000
    
    utilization = (renewable_cap / capacity * 100) if capacity > 0 else 0
    
    print(f"{i:4d} {line_id:>6} {from_bus:>4} {to_bus:>4} {capacity:>12.0f} {utilization:>14.1f}%")

print("\n" + "="*80)
print("瓶颈分析")
print("="*80)

# 特别关注与新能源节点直接相连的线路
print("\n与新能源节点直接相连的所有线路：\n")

for ren_node in renewable_nodes:
    print(f"\nBus {ren_node}:")
    connected = []
    
    for line_id, line in sys_const['transmission_lines'].items():
        from_bus = str(line['from_bus'])
        to_bus = str(line['to_bus'])
        capacity = line['capacity_mw']
        
        if from_bus == ren_node or to_bus == ren_node:
            neighbor = to_bus if from_bus == ren_node else from_bus
            connected.append((line_id, neighbor, capacity))
    
    # 按容量排序
    connected.sort(key=lambda x: -x[2])
    
    total_cap = sum(c[2] for c in connected)
    
    for line_id, neighbor, capacity in connected:
        neighbor_info = sys_const['buses'].get(neighbor, {})
        neighbor_name = neighbor_info.get('bus_name', '未知')
        print(f"  {line_id:>6} → Bus {neighbor:>2} ({neighbor_name:12}): {capacity:>8.0f} MW")
    
    print(f"  Total outgoing capacity: {total_cap:.0f} MW")
    
    # 与新能源容量比较
    ren_cap = int(ren_node) * 1000 if int(ren_node) < 20 else (8720 // 3)
    if ren_node == '11':
        ren_cap = 3120
    elif ren_node == '81':
        ren_cap = 1600
    else:
        ren_cap = 4000
    
    if total_cap < ren_cap:
        deficit = ren_cap - total_cap
        print(f"  ⚠️  BOTTLENECK! Cannot fully evacuate {deficit:.0f} MW")

print("\n" + "="*80)
print("优化建议")
print("="*80)
print("""
如果要让系统能够完全利用新能源，应该优先升级：

1. 与新能源节点相连的线路（特别是容量最小的那些）
2. 连接新能源节点到主要负荷中心的关键通道

升级策略：
- 找出每个新能源节点周围的"最小容量线路"
- 将其升级至能完全疏散该节点新能源的水平
- 或者考虑在新能源节点附近建设抽蓄电站来消纳波动
""")
