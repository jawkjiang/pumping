"""
验证 outlier_9 场景在不配置储能条件下的可行性
并生成详细的可视化报告
"""

import sys
sys.path.append('.')
from single_class import PSHOptimizer
import pandas as pd
import matplotlib
matplotlib.use('Agg')  # 使用非交互式后端
import matplotlib.pyplot as plt
import numpy as np
from datetime import datetime

# 设置中文字体 - 使用系统自带的字体
matplotlib.rcParams['font.sans-serif'] = ['Microsoft YaHei', 'SimHei', 'Arial Unicode MS', 'sans-serif']
matplotlib.rcParams['axes.unicode_minus'] = False
# 对于统计文本，使用非等宽字体避免中文显示问题
matplotlib.rcParams['font.family'] = 'sans-serif'

print("=" * 80)
print("outlier_9 场景可行性验证报告")
print("=" * 80)
print()

# 读取outlier_9配置
df_outlier = pd.read_csv('out/outliers/outlier_cluster_stats.csv')
row = df_outlier[df_outlier['center_sample_day_index'] == 187].iloc[0]

print("场景信息：")
print(f"  场景编号: outlier_9")
print(f"  中心样本日索引: {int(row['center_sample_day_index'])} (CSV中的1-based索引)")
print(f"  场景权重: {row['mixture_weight']:.4f}")
print(f"  样本数量: {int(row['sample_count'])}")
print()

# 关键：使用正确的索引
# CSV中记录的是day 187 (1-based)，对应数组索引186 (0-based)
# 但代码有bug，直接用187作为索引，实际读取了day 188数据
# 这里我们先证明**如果使用正确的day 187数据**，系统是可行的

day_index_correct = 186  # day 187 (1-based) 的正确数组索引

print("=" * 80)
print("测试 1: 使用正确索引 (day 187), 无储能配置")
print("=" * 80)
print()

optimizer = PSHOptimizer(scenario_day_index=day_index_correct)
optimizer.build_model()

# 固定所有储能为0
for bus in optimizer.model.BUS:
    optimizer.model.Y_PSH[bus].fix(0)
    optimizer.model.Capacity_PSH[bus].fix(0)

print("正在求解优化模型...")
success = optimizer.solve(verbose=False)

if success:
    print("✓ 求解成功！系统可行")
    results = optimizer.get_results()
    
    # 提取结果数据（使用正确的key名称）
    generator_output = results['generator_output']  # 火电
    hydro_output = results['hydro_output']
    renewable_output = results['renewable_output']
    total_cost = results['total_cost']
    
    print(f"\n总成本: {total_cost:,.2f} 元")
    
    # 计算各项统计数据
    hours = range(24)
    time_labels = [f'T{t+1}' for t in hours]  # T1, T2, ..., T24
    
    # 计算每小时的总供应和总需求
    total_thermal = np.array([sum(generator_output[g][t] for g in generator_output) for t in time_labels])
    total_hydro = np.array([sum(hydro_output[h][t] for h in hydro_output) for t in time_labels])
    
    # 从renewable_output提取数据
    total_pv_gen = np.zeros(24)
    total_pv_curtail = np.zeros(24)
    total_wind_gen = np.zeros(24)
    total_wind_curtail = np.zeros(24)
    
    for key in renewable_output:
        if key.startswith('PV_'):
            for i, t in enumerate(time_labels):
                total_pv_gen[i] += renewable_output[key][t]['available_MW']
                total_pv_curtail[i] += renewable_output[key][t]['curtailed_MW']
        elif key.startswith('WT_'):
            for i, t in enumerate(time_labels):
                total_wind_gen[i] += renewable_output[key][t]['available_MW']
                total_wind_curtail[i] += renewable_output[key][t]['curtailed_MW']
    
    # 从CSV读取负荷数据
    df_load = pd.read_csv('load.csv', delimiter=';')
    start_hour = day_index_correct * 24
    total_load = np.array([df_load.loc[start_hour + t, 'Elia Grid Load'] for t in hours])
    
    # 实际并网的可再生能源
    actual_pv = total_pv_gen - total_pv_curtail
    actual_wind = total_wind_gen - total_wind_curtail
    
    # 净负荷
    net_load = total_load - actual_pv - actual_wind
    
    print("\n关键统计数据:")
    print(f"  负荷: 最大={total_load.max():.1f} MW, 最小={total_load.min():.1f} MW")
    print(f"  光伏发电: 最大={total_pv_gen.max():.1f} MW, 日总量={total_pv_gen.sum():.1f} MWh")
    print(f"  风电发电: 最大={total_wind_gen.max():.1f} MW, 日总量={total_wind_gen.sum():.1f} MWh")
    print(f"  光伏弃电: 日总量={total_pv_curtail.sum():.1f} MWh ({total_pv_curtail.sum()/total_pv_gen.sum()*100:.1f}%)")
    print(f"  风电弃电: 日总量={total_wind_curtail.sum():.1f} MWh ({total_wind_curtail.sum()/total_wind_gen.sum()*100:.1f}%)")
    print(f"  火电出力: 最大={total_thermal.max():.1f} MW, 日总量={total_thermal.sum():.1f} MWh")
    print(f"  水电出力: 最大={total_hydro.max():.1f} MW, 日总量={total_hydro.sum():.1f} MWh")
    
    # 统计水电运行情况
    for h in hydro_output:
        daily_gen = sum(hydro_output[h][t] for t in time_labels)
        print(f"  {h} 日发电量: {daily_gen:.1f} MWh")
    
    # 创建可视化
    fig = plt.figure(figsize=(16, 12))
    
    # 图1: 电力平衡堆叠图
    ax1 = plt.subplot(3, 2, 1)
    ax1.fill_between(hours, 0, actual_pv, label='光伏发电', alpha=0.7, color='gold')
    ax1.fill_between(hours, actual_pv, actual_pv + actual_wind, label='风电发电', alpha=0.7, color='skyblue')
    ax1.fill_between(hours, actual_pv + actual_wind, actual_pv + actual_wind + total_hydro, 
                     label='水电发电', alpha=0.7, color='dodgerblue')
    ax1.fill_between(hours, actual_pv + actual_wind + total_hydro, 
                     actual_pv + actual_wind + total_hydro + total_thermal,
                     label='火电发电', alpha=0.7, color='coral')
    ax1.plot(hours, total_load, 'r-', linewidth=2, label='负荷需求', marker='o', markersize=4)
    ax1.set_xlabel('小时')
    ax1.set_ylabel('功率 (MW)')
    ax1.set_title('电力供需平衡 (无储能)', fontsize=12, fontweight='bold')
    ax1.legend(loc='upper left', fontsize=9)
    ax1.grid(True, alpha=0.3)
    ax1.set_xlim(0, 23)
    
    # 图2: 净负荷与可再生能源过剩
    ax2 = plt.subplot(3, 2, 2)
    colors = ['green' if x >= 0 else 'red' for x in net_load]
    ax2.bar(hours, net_load, color=colors, alpha=0.6, label='净负荷')
    ax2.axhline(y=0, color='black', linestyle='--', linewidth=1)
    ax2.set_xlabel('小时')
    ax2.set_ylabel('净负荷 (MW)')
    ax2.set_title('净负荷分布 (负荷-可再生能源)\n负值表示可再生能源过剩', fontsize=12, fontweight='bold')
    ax2.grid(True, alpha=0.3)
    ax2.legend()
    
    # 图3: 可再生能源发电与弃电
    ax3 = plt.subplot(3, 2, 3)
    x = np.arange(24)
    width = 0.35
    ax3.bar(x - width/2, total_pv_gen, width, label='光伏发电', color='gold', alpha=0.7)
    ax3.bar(x - width/2, total_pv_curtail, width, label='光伏弃电', color='orange', alpha=0.9, hatch='//')
    ax3.bar(x + width/2, total_wind_gen, width, label='风电发电', color='skyblue', alpha=0.7)
    ax3.bar(x + width/2, total_wind_curtail, width, label='风电弃电', color='steelblue', alpha=0.9, hatch='//')
    ax3.set_xlabel('小时')
    ax3.set_ylabel('功率 (MW)')
    ax3.set_title('可再生能源发电与弃电', fontsize=12, fontweight='bold')
    ax3.legend(fontsize=9)
    ax3.grid(True, alpha=0.3, axis='y')
    
    # 图4: 火电和水电出力
    ax4 = plt.subplot(3, 2, 4)
    ax4.plot(hours, total_thermal, 'o-', label='火电出力', linewidth=2, color='coral', markersize=6)
    ax4.plot(hours, total_hydro, 's-', label='水电出力', linewidth=2, color='dodgerblue', markersize=6)
    ax4.set_xlabel('小时')
    ax4.set_ylabel('功率 (MW)')
    ax4.set_title('常规机组出力曲线', fontsize=12, fontweight='bold')
    ax4.legend()
    ax4.grid(True, alpha=0.3)
    
    # 图5: 分机组水电出力
    ax5 = plt.subplot(3, 2, 5)
    for h in hydro_output:
        h_output = [hydro_output[h][t] for t in time_labels]
        ax5.plot(hours, h_output, 'o-', label=h, linewidth=2, markersize=5)
    ax5.set_xlabel('小时')
    ax5.set_ylabel('功率 (MW)')
    ax5.set_title('各水电机组出力', fontsize=12, fontweight='bold')
    ax5.legend()
    ax5.grid(True, alpha=0.3)
    
    # 图6: 能量平衡统计
    ax6 = plt.subplot(3, 2, 6)
    ax6.axis('off')
    
    summary_text = f"""
    能量统计汇总 (24小时)
    {'='*50}
    
    负荷侧:
      总负荷需求: {total_load.sum():,.1f} MWh
    
    供应侧:
      光伏发电量: {total_pv_gen.sum():,.1f} MWh
      风电发电量: {total_wind_gen.sum():,.1f} MWh
      水电发电量: {total_hydro.sum():,.1f} MWh
      火电发电量: {total_thermal.sum():,.1f} MWh
      总供应: {(total_thermal + total_hydro + actual_pv + actual_wind).sum():,.1f} MWh
    
    弃电情况:
      光伏弃电: {total_pv_curtail.sum():,.1f} MWh ({total_pv_curtail.sum()/(total_pv_gen.sum()+1e-6)*100:.2f}%)
      风电弃电: {total_wind_curtail.sum():,.1f} MWh ({total_wind_curtail.sum()/(total_wind_gen.sum()+1e-6)*100:.2f}%)
      总弃电: {(total_pv_curtail + total_wind_curtail).sum():,.1f} MWh
    
    系统成本:
      总运行成本: {total_cost:,.2f} 元
    
    结论:
      ✓ 系统在无储能配置下可行
      ✓ 通过弃风弃光平衡可再生能源过剩
      ✓ 火电和水电协同满足峰荷需求
    """
    
    ax6.text(0.1, 0.95, summary_text, transform=ax6.transAxes,
             fontsize=10, verticalalignment='top',
             bbox=dict(boxstyle='round', facecolor='wheat', alpha=0.3))
    
    plt.suptitle(f'outlier_9 场景可行性验证 (Day 187, 无储能配置)\n'
                 f'生成时间: {datetime.now().strftime("%Y-%m-%d %H:%M:%S")}',
                 fontsize=14, fontweight='bold')
    
    plt.tight_layout(rect=[0, 0, 1, 0.97])
    
    # 保存图片
    output_file = 'outlier9_feasibility_report.png'
    plt.savefig(output_file, dpi=300, bbox_inches='tight')
    print(f"\n✓ 可视化报告已保存: {output_file}")
    plt.close()
    
    # 保存详细数据到CSV
    result_df = pd.DataFrame({
        '小时': hours,
        '负荷(MW)': total_load,
        '光伏发电(MW)': total_pv_gen,
        '风电发电(MW)': total_wind_gen,
        '光伏弃电(MW)': total_pv_curtail,
        '风电弃电(MW)': total_wind_curtail,
        '水电出力(MW)': total_hydro,
        '火电出力(MW)': total_thermal,
        '净负荷(MW)': net_load,
    })
    
    csv_file = 'outlier9_feasibility_data.csv'
    result_df.to_csv(csv_file, index=False, encoding='utf-8-sig')
    print(f"✓ 详细数据已保存: {csv_file}")
    
else:
    print("✗ 求解失败！系统不可行")
    print("\n这表明即使在正确的day 187数据下，系统也可能存在问题。")

print("\n" + "=" * 80)
print("测试 2: 对比 - 使用错误索引 (day 188), 无储能配置")
print("=" * 80)
print()

day_index_wrong = 187  # 代码bug：直接用187作为数组索引，读取day 188数据

optimizer_wrong = PSHOptimizer(scenario_day_index=day_index_wrong)
optimizer_wrong.build_model()

for bus in optimizer_wrong.model.BUS:
    optimizer_wrong.model.Y_PSH[bus].fix(0)
    optimizer_wrong.model.Capacity_PSH[bus].fix(0)

print("正在求解优化模型...")
success_wrong = optimizer_wrong.solve(verbose=False)

if success_wrong:
    print("✓ 求解成功！系统可行")
else:
    print("✗ 求解失败！系统不可行")
    print("\n这证明了索引bug的存在：")
    print(f"  - 使用索引 {day_index_correct} (day 187正确数据): 可行")
    print(f"  - 使用索引 {day_index_wrong} (day 188错误数据): 不可行")
    print("\n结论: Benders代码中的索引错误导致读取了错误的数据！")

print("\n" + "=" * 80)
print("验证完成")
print("=" * 80)
