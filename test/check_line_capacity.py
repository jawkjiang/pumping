"""
检查线路容量分布，找出瓶颈
"""

import json
from pathlib import Path

# 加载系统常量获取线路信息
preprocess_dir = Path("data/step1_preprocess_hunan")
const_files = list(preprocess_dir.glob("system_constants_hunan_*.json"))
system_constants_path = max(const_files, key=lambda p: p.stat().st_mtime)

with open(system_constants_path, 'r', encoding='utf-8') as f:
    constants = json.load(f)

lines_data = constants['transmission_lines']

print("=" * 80)
print("湖南电网线路容量统计")
print("=" * 80)
print()

capacities = [float(line['capacity_mw']) for line in lines_data.values()]

print(f"总线路数: {len(lines_data)}")
print(f"最小容量: {min(capacities):.1f} MW")
print(f"最大容量: {max(capacities):.1f} MW") 
print(f"平均容量: {sum(capacities)/len(capacities):.1f} MW")
print()

# 按容量分布
print("容量分布:")
for low in [0, 1000, 3000, 6000, 10000]:
    high = low + 2000 if low < 10000 else 20000
    count = sum(1 for c in capacities if low <= c < high)
    if count > 0:
        print(f"  {low:5d}-{high:6d} MW: {count:3d} 条")

print()
print("=" * 80)
print("关键问题")
print("=" * 80)
print()
print("第12小时弃电932.6MW，说明：")
print()
print("✓ 外受电不是瓶颈（只需538.4MW）")
print("✓ 火电可以直接降低（933MW，很容易）")
print()
print("❓ 那么真正的瓶颈是什么？")
print()
print("【最可能的原因】：")
print("  某条（或多条）输电线路已饱和或接近饱和")
print()
print("  举例：")
print("  - 若新能源在Bus 11, 81, 86")
print("  - 而负荷在其他地区")
print("  - 连接这两个区域的线路可能成为瓶颈")
print("  - 无法再承载932.6MW的新能源潮流")
print("  - 即使降火电，也是物理不可能")
print()

print("=" * 80)
print("诊断建议")
print("=" * 80)
print()
print("下一步需要从优化结果中提取：")
print("  1. 第12小时各线路的实际潮流")
print("  2. 各线路的容量限制")
print("  3. 计算使用率 = 潮流 / 容量")
print("  4. 找出使用率 > 95% 的线路")
print()
print("这就是真正的瓶颈！")
