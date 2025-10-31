"""
解析 infeasible.ilp 文件，提取冲突约束的原始名称
"""

import re

print("=" * 70)
print("解析 IIS 文件")
print("=" * 70)
print()

# 读取 ILP 文件
with open('infeasible.ilp', 'r') as f:
    content = f.read()

# 提取所有约束名称
constraints = re.findall(r' c_[uel]_x\d+_:', content)
unique_constraints = sorted(set(constraints))

print(f"IIS 中包含 {len(unique_constraints)} 个唯一约束：")
print()

# 按类型分组
equality = [c for c in unique_constraints if '_e_' in c]
upper_bound = [c for c in unique_constraints if '_u_' in c]
lower_bound = [c for c in unique_constraints if '_l_' in c]

print(f"等式约束 (=):  {len(equality)}")
print(f"上界约束 (<=): {len(upper_bound)}")
print(f"下界约束 (>=): {len(lower_bound)}")
print()

print("前20个约束:")
for i, c in enumerate(unique_constraints[:20], 1):
    print(f"  {i}. {c}")

if len(unique_constraints) > 20:
    print(f"  ... (还有 {len(unique_constraints)-20} 个约束)")

print()
print("=" * 70)
print("约束类型统计：")
print("=" * 70)

# 尝试从约束ID推测约束类型
# 通常 x1331-x1604 是 PSH 相关约束
# x1925+ 是功率平衡约束
psh_constraints = [c for c in unique_constraints if 1331 <= int(re.search(r'x(\d+)_', c).group(1)) <= 1604]
power_balance = [c for c in unique_constraints if int(re.search(r'x(\d+)_', c).group(1)) >= 1925]

print(f"PSH 相关约束 (x1331-x1604): {len(psh_constraints)}")
print(f"功率平衡约束 (x1925+):     {len(power_balance)}")
