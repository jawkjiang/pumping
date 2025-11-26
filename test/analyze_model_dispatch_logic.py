"""
分析为什么模型倾向于保持高火电出力而不是完全关闭

关键问题：
1. 火电成本: 300 元/MWh
2. 弃电惩罚: 10000 元/MWh
3. 切负荷惩罚: 10000 元/MWh

直观上，若有充足的外受电，为何还要运行火电？
"""

import json
from pathlib import Path

# 加载最新的结果
result_files = list(Path("data/step5_multidim").glob("multiday_benders_result_*.json"))
if result_files:
    result_file = max(result_files, key=lambda x: x.stat().st_mtime)
    print(f"分析结果文件: {result_file}\n")
    
    with open(result_file, 'r', encoding='utf-8') as f:
        result = json.load(f)
else:
    print("未找到结果文件")
    result = None

print("=" * 80)
print("模型权衡机制分析")
print("=" * 80)
print()

if result:
    # 分析第一个典型日（月份1）
    day0_result = result['typical_day_results'][0]
    dispatch = day0_result['hourly_dispatch']
    
    print("【典型日0（1月）- 24小时分析】")
    print("-" * 80)
    print()
    
    thermal_gen = dispatch['thermal_generation']
    hydro_gen = dispatch['hydro_generation']
    renewable_actual = dispatch['renewable_actual']
    renewable_curtail = dispatch['renewable_curtail']
    loads = dispatch['load']
    
    print("小时  火电生成  水电生成  新能源实际  弃电    负荷      能量平衡")
    print("      (MW)     (MW)      (MW)      (MW)    (MW)      (MW)")
    print("-" * 80)
    
    for t in range(24):
        thermal_total = sum(gen[t] if t < len(gen) else 0 for gen in thermal_gen.values())
        hydro_total = sum(gen[t] if t < len(gen) else 0 for gen in hydro_gen.values())
        renewable_total = sum(gen[t] if t < len(gen) else 0 for gen in renewable_actual.values())
        curtail_total = sum(curtail[t] if t < len(curtail) else 0 for curtail in renewable_curtail.values())
        load_total = sum(l[t] if t < len(l) else 0 for l in loads.values())
        
        balance = thermal_total + hydro_total + renewable_total - load_total
        
        print(f"{t:2d}    {thermal_total:7.1f}  {hydro_total:7.1f}    {renewable_total:7.1f}    "
              f"{curtail_total:7.1f}  {load_total:7.1f}    {balance:+7.1f}")
    
    print()
    print("【成本分解分析】")
    print("-" * 80)
    
    cb = day0_result['cost_breakdown']
    thermal_cost = cb['thermal_cost']
    curtail_cost = cb['curtailment_penalty']
    shed_cost = cb['load_shed_penalty']
    total = thermal_cost + curtail_cost + shed_cost
    
    print(f"火电成本:     {thermal_cost:12,.2f} 元 ({thermal_cost/total*100:5.1f}%)")
    print(f"弃电惩罚:     {curtail_cost:12,.2f} 元 ({curtail_cost/total*100:5.1f}%)")
    print(f"切负荷惩罚:   {shed_cost:12,.2f} 元 ({shed_cost/total*100:5.1f}%)")
    print(f"-" * 40)
    print(f"总成本:       {total:12,.2f} 元")
    
    print()
    print("【物理指标】")
    print("-" * 80)
    
    pm = day0_result['physical_metrics']
    print(f"切负荷:       {pm['load_shedding_mwh']:10.1f} MWh")
    print(f"弃电:         {pm['curtailment_mwh']:10.1f} MWh")
    
    pi = day0_result['performance_indicators']
    print(f"新能源利用率: {pi['renewable_utilization']:10.1f}%")
    print(f"供电可靠性:   {pi['supply_reliability']:10.1f}%")
    
    print()
    print("=" * 80)
    print("模型决策逻辑推断")
    print("=" * 80)
    print()
    
    # 计算关键指标
    total_thermal = sum(cb['thermal_cost'] for cb in [d['cost_breakdown'] for d in result['typical_day_results']])
    total_curtail_annual = sum(cb['curtailment_penalty'] * result['typical_day_results'][i]['weight'] * 365 
                               for i, cb in enumerate([d['cost_breakdown'] for d in result['typical_day_results']]))
    
    avg_thermal_per_day = total_thermal / 12  # 平均每个典型日的火电成本
    
    print("1. 成本对比")
    print("-" * 80)
    print(f"   火电成本: {thermal_cost:,.2f} 元/天")
    print(f"   弃电惩罚: {curtail_cost:,.2f} 元/天")
    print()
    print(f"   若要用新能源替代火电1MW:")
    print(f"   - 增加弃电：+1 MWh × 10000 = +10000元/小时 = +240000元/天")
    print(f"   - 减少火电：-1 MWh × 300 = -300元/小时 = -7200元/天")
    print(f"   - 净成本增加：+232800元/天")
    print(f"   ❌ 不值得替换！")
    print()
    
    print("2. 能量平衡的约束")
    print("-" * 80)
    print("   负荷平衡约束: 火电 + 水电 + 新能源实际 = 负荷 + 切负荷 + 潮流净输出")
    print()
    print("   问题：即使有充足的外受电和新能源，")
    print("   优化器也需要火电来：")
    print("   - 提供稳定的基础负荷")
    print("   - 减少可能的弃电（弃电成本太高）")
    print("   - 调节网络潮流")
    print()
    
    print("3. 为什么不完全关闭火电？")
    print("-" * 80)
    print("   假设场景：关闭所有火电")
    print(f"   - 负荷: {load_total:.1f} MW")
    print(f"   - 需要从外受电+水电+新能源供应")
    print(f"   - 若外受电有限制 → 必须增加新能源消纳或弃电")
    print(f"   - 弃电1 MWh成本: 10000元 >> 火电成本300元/MWh")
    print()
    print("   ✓ 保持火电运行是经济合理的选择")
    print()
    
    print("=" * 80)
    print("根本原因")
    print("=" * 80)
    print()
    print("火电 vs 弃电的经济学权衡：")
    print()
    print("  火电成本:    300 元/MWh  ← 便宜")
    print("  弃电惩罚:  10000 元/MWh  ← 极度昂贵")
    print()
    print("  结论: 运行火电比弃电便宜33倍")
    print()
    print("即使有充足的新能源资源，由于弃电惩罚极高，")
    print("优化器依然倾向于：")
    print("  1. 运行火电消耗负荷")
    print("  2. 最小化弃电")
    print("  3. 利用PSH/水电灵活调节")
    print()
    print("=" * 80)

else:
    print("【参数设置分析】")
    print("-" * 80)
    print()
    print("目标函数 = Σ(火电成本) + Σ(弃电惩罚) + Σ(切负荷惩罚)")
    print()
    print("其中：")
    print("  火电成本 = 300 元/MWh × 发电量")
    print("  弃电惩罚 = 10000 元/MWh × 弃电量")
    print("  切负荷惩罚 = 10000 元/MWh × 切负荷量")
    print()
    print("关键权衡：")
    print("  - 为了避免付出10000元/MWh的弃电惩罚")
    print("  - 优化器倾向运行火电（只需300元/MWh）")
    print("  - 这是理性的经济决策")
    print()
    print("如果要改变这个行为，需要：")
    print("  1. 降低弃电惩罚系数（允许更多弃电）")
    print("  2. 增加PSH/储能容量（消纳更多新能源）")
    print("  3. 提高火电成本系数（鼓励减少火电）")
    print()
