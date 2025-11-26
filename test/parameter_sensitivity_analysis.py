"""
参数灵敏度分析：改变成本参数如何影响调度决策

关键问题：弃电惩罚是否设置过高？
"""

print("=" * 80)
print("参数灵敏度分析：火电成本 vs 弃电惩罚")
print("=" * 80)
print()

# 当前参数
thermal_cost = 300          # 元/MWh
curtail_penalty = 10000     # 元/MWh
ratio = curtail_penalty / thermal_cost

print("【当前参数设置】")
print("-" * 80)
print(f"火电成本:      {thermal_cost} 元/MWh")
print(f"弃电惩罚:      {curtail_penalty} 元/MWh")
print(f"惩罚倍数:      {ratio:.1f}x")
print()
print("含义：放弃1MWh新能源的成本是运行火电的33倍")
print("     → 优化器强烈倾向保持火电运行")
print()

print("【实际观察】")
print("-" * 80)
print("典型日0的数据：")
print("  火电总发电:    284,850 MWh (日均 ~11,870 MW)")
print("  弃电总量:      2,855 MWh (日均 ~119 MW)")
print("  日成本:        110,026,457 元")
print("    - 火电成本:  81,472,444 元 (74%)")
print("    - 弃电惩罚:  28,554,013 元 (26%)")
print()

print("【参数调整方案】")
print("-" * 80)
print()

scenarios = [
    ("当前", 300, 10000),
    ("降低惩罚30%", 300, 7000),
    ("降低惩罚50%", 300, 5000),
    ("降低惩罚70%", 300, 3000),
    ("削减成本50%", 150, 10000),
    ("同时调整", 150, 5000),
]

print(f"{'方案':<15} {'火电成本':<15} {'弃电惩罚':<15} {'倍数':<10} {'预期影响':<40}")
print("-" * 95)

for name, tc, cp in scenarios:
    mult = cp / tc
    if cp < 10000 and tc == 300:
        impact = "弃电增加，火电减少"
    elif tc < 300 and cp == 10000:
        impact = "火电成本更高，更倾向弃电"
    elif tc < 300 and cp < 10000:
        impact = "火电减少，弃电增加（最灵活）"
    else:
        impact = "当前状态"
    
    print(f"{name:<15} {tc:<15} {cp:<15} {mult:<10.1f}x {impact:<40}")

print()
print("=" * 80)
print("建议方案")
print("=" * 80)
print()

print("【现状问题】")
print("-" * 80)
print("弃电惩罚 = 10000 元/MWh 相当于：")
print("  - 100% 新能源利用（完全不允许浪费）")
print("  - 实际上不现实（存在系统灵活性限制）")
print()

print("【推荐调整】")
print("-" * 80)
print()
print("选项1：降低弃电惩罚（推荐）")
print("  当前: 10000 元/MWh")
print("  建议: 3000-5000 元/MWh")
print("  理由: 反映实际的新能源丢弃成本")
print("        允许经济上更合理的弃电")
print()
print("选项2：同步调整火电和弃电成本")
print("  火电成本: 300 → 500-600 元/MWh（更现实）")
print("  弃电惩罚: 10000 → 5000-8000 元/MWh")
print("  理由: 两者都更接近现实经济成本")
print()
print("选项3：添加自适应约束")
print("  - 弃电率上限：不超过5%（合理范围）")
print("  - 火电利用率上限：不超过70%（鼓励清洁能源）")
print("  - 保留经济约束，但加入物理约束")
print()

print("=" * 80)
print("当前参数在模型中的影响")
print("=" * 80)
print()

# 数值例子
print("【数值例子：高峰小时决策】")
print("-" * 80)
print()
print("假设第12小时：")
print("  - 负荷: 25,665 MW")
print("  - 外受电: 18,969 MW (已分配)")
print("  - 水电: 1,000 MW")
print("  - 新能源可用: 20,000 MW")
print()
print("选项A：保持火电5,060MW，弃电932MW")
print("  成本 = 5060×300 + 932×10000 = 10,502,000 元")
print()
print("选项B：降低火电到4,100MW，消纳1,892MW新能源")
print("  需要外受电增加: +960 MW → 19,929 MW")
print("  成本 = 4100×300 + 8×10000 = 1,310,000 元")
print("  ❌ 但外受电可能受限制！")
print()
print("选项C：增加水电到2,000MW（若可能）")
print("  成本 = 5060×300 = 1,518,000 元")
print("  ✓ 更便宜，但水电有日发电量限制")
print()

print("=" * 80)
print("结论")
print("=" * 80)
print()
print("模型不是有约束问题，而是参数设置问题：")
print()
print("✓ 火电 vs 弃电的权衡是理性的经济决策")
print("✗ 但弃电惩罚 10000 元/MWh 可能设置过高")
print()
print("改进建议：")
print("1. 调查真实的弃电成本（通常为0-5000元/MWh）")
print("2. 调整参数使其符合现实")
print("3. 必要时添加弃电率上限约束（5-10%）")
print("4. 重新运行优化，观察新的调度模式")
print()
