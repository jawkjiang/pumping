"""
Step 5a: 多维度Benders分解结果可视化
Visualization for Multi-Dimensional Benders Decomposition Results

生成图表：
1. 每个典型日的负荷-发电-储能平衡图（24小时时序）
2. 多维度成本分解饼图/柱状图
3. 性能指标雷达图（消纳率、供电可靠性、线路裕度）
4. Benders收敛曲线
5. PSH选址定容过程可视化
"""

import json
import pandas as pd
import numpy as np
import matplotlib.pyplot as plt
import matplotlib as mpl
from pathlib import Path
from datetime import datetime
from typing import Dict, List, Optional
import warnings
warnings.filterwarnings('ignore')


class Step5Painter:
    """Step 5 结果可视化类"""
    
    def __init__(self, result_file: str, style: str = "sci_large_12px"):
        """
        初始化可视化器
        
        Args:
            result_file: JSON结果文件路径
            style: matplotlib样式文件名（不含.mplstyle后缀）
        """
        self.result_file = Path(result_file)
        self.output_dir = Path("figures/step5")
        self.output_dir.mkdir(parents=True, exist_ok=True)
        
        # 加载数据
        with open(self.result_file, 'r', encoding='utf-8') as f:
            self.data = json.load(f)
        
        # 应用matplotlib样式
        style_file = Path(f"matplotlib_styles/{style}.mplstyle")
        if style_file.exists():
            plt.style.use(str(style_file))
            print(f"[OK] 应用样式: {style}")
        else:
            print(f"[WARNING] 样式文件不存在: {style_file}，使用默认样式")
        
        # 设置中文字体
        mpl.rcParams['font.sans-serif'] = ['SimHei', 'Arial Unicode MS', 'DejaVu Sans']
        mpl.rcParams['axes.unicode_minus'] = False
        
        print(f"[OK] 加载结果文件: {self.result_file.name}")
        print(f"[OK] 输出目录: {self.output_dir}")
    
    def plot_all(self):
        """生成所有图表"""
        print("\n" + "="*80)
        print("开始生成可视化图表...")
        print("="*80 + "\n")
        
        # 1. 成本分解图
        self.plot_cost_breakdown()
        
        # 2. 性能指标对比图
        self.plot_performance_indicators()
        
        # 3. PSH配置可视化
        self.plot_psh_configuration()
        
        # 4. 典型日成本分布
        self.plot_typical_day_costs()
        
        # 5. Benders收敛曲线（如果有迭代历史数据）
        if 'iteration_history' in self.data:
            self.plot_convergence_curve()
        else:
            print("[5/8] 跳过Benders收敛曲线（无迭代历史数据）")
        
        # 6. PSH选址定容过程（如果有历史数据）
        if 'capacity_evolution' in self.data:
            self.plot_capacity_evolution()
        else:
            print("[6/8] 跳过PSH容量演化（无容量演化数据）")
        
        # 7. 各典型日的24小时时序图
        self.plot_typical_day_dispatch()
        
        # 8. 各典型日的节点相角图（潮流验证）
        self.plot_voltage_angles()
        
        print("\n" + "="*80)
        print("所有图表生成完成！")
        print("="*80)
    
    def plot_cost_breakdown(self):
        """绘制年化成本分解图"""
        print("[1/6] 绘制成本分解图...")
        
        fig, ax = plt.subplots()
        
        # 提取成本数据
        total_cost = self.data['total_cost_yuan_per_year']
        investment_cost = self.data['investment_cost_yuan_per_year']
        operation_cost = self.data['operation_cost_yuan_per_year']
        
        # 从典型日结果计算各部分运行成本
        thermal_cost = 0
        curtailment_penalty = 0
        load_shed_penalty = 0
        
        for day_result in self.data['typical_day_results']:
            weight = day_result['weight']
            cb = day_result['cost_breakdown']
            thermal_cost += cb['thermal_cost'] * weight * 365
            curtailment_penalty += cb['curtailment_penalty'] * weight * 365
            load_shed_penalty += cb['load_shed_penalty'] * weight * 365
        
        # 饼图
        costs = [investment_cost, thermal_cost, curtailment_penalty, load_shed_penalty]
        labels = ['投资成本', '火电成本', '弃电惩罚', '切负荷惩罚']
        colors = ['#3498db', '#e74c3c', '#f39c12', '#9b59b6']
        
        # 过滤掉0值
        non_zero_costs = [(c, l, col) for c, l, col in zip(costs, labels, colors) if c > 0]
        if non_zero_costs:
            costs_nz, labels_nz, colors_nz = zip(*non_zero_costs)
            
            wedges, texts, autotexts = ax.pie(
                costs_nz, labels=labels_nz, colors=colors_nz, autopct='%1.1f%%',
                startangle=90, textprops={'fontsize': 10}
            )
            ax.set_title('年化成本构成', fontsize=14, fontweight='bold')
        
        plt.tight_layout()
        output_file = self.output_dir / "01_cost_breakdown.png"
        plt.savefig(output_file, dpi=300, bbox_inches='tight')
        plt.close()
        print(f"  ✓ 保存: {output_file.name}")
    
    def plot_performance_indicators(self):
        """绘制性能指标图"""
        print("[2/6] 绘制性能指标图...")
        
        fig, ax = plt.subplots()
        
        # 提取每个典型日的数据
        day_indices = [d['day_index'] for d in self.data['typical_day_results']]
        weights = [d['weight'] for d in self.data['typical_day_results']]
        
        # 从performance_indicators中提取数据
        supply_reliability = [d['performance_indicators']['supply_reliability'] 
                            for d in self.data['typical_day_results']]
        renewable_utilization = [d['performance_indicators']['renewable_utilization'] 
                                for d in self.data['typical_day_results']]
        
        # 绘制双轴图
        ax1 = ax
        ax2 = ax1.twinx()
        
        bars1 = ax1.bar([i-0.2 for i in day_indices], supply_reliability, 
                       width=0.4, color='#2ecc71', alpha=0.7, edgecolor='black', label='供电可靠性')
        bars2 = ax2.bar([i+0.2 for i in day_indices], renewable_utilization, 
                       width=0.4, color='#3498db', alpha=0.7, edgecolor='black', label='消纳率')
        
        ax1.set_xlabel('典型日编号', fontsize=11)
        ax1.set_ylabel('供电可靠性 (%)', fontsize=11, color='#2ecc71')
        ax2.set_ylabel('可再生能源消纳率 (%)', fontsize=11, color='#3498db')
        ax1.set_title('各典型日性能指标', fontsize=12, fontweight='bold')
        ax1.set_xticks(day_indices)
        ax1.tick_params(axis='y', labelcolor='#2ecc71')
        ax2.tick_params(axis='y', labelcolor='#3498db')
        ax1.grid(axis='y', alpha=0.3)
        
        # 添加图例
        lines1, labels1 = ax1.get_legend_handles_labels()
        lines2, labels2 = ax2.get_legend_handles_labels()
        ax1.legend(lines1 + lines2, labels1 + labels2, loc='lower right')
        
        plt.tight_layout()
        output_file = self.output_dir / "02_performance_indicators.png"
        plt.savefig(output_file, dpi=300, bbox_inches='tight')
        plt.close()
        print(f"  ✓ 保存: {output_file.name}")
    
    def plot_psh_configuration(self):
        """绘制PSH配置图"""
        print("[3/6] 绘制PSH配置图...")
        
        # 提取已安装的PSH
        installed_psh = {
            pid: config for pid, config in self.data['psh_configuration'].items()
            if config['installed']
        }
        
        if not installed_psh:
            print("  [INFO] 无PSH安装，跳过该图")
            return
        
        fig, ax = plt.subplots()
        
        psh_names = list(installed_psh.keys())
        power_caps = [installed_psh[p]['power_capacity_mw'] for p in psh_names]
        energy_caps = [installed_psh[p]['energy_capacity_mwh'] for p in psh_names]
        
        # 双轴柱状图
        x = range(len(psh_names))
        ax1 = ax
        ax2 = ax1.twinx()
        
        bars1 = ax1.bar([i-0.2 for i in x], power_caps, width=0.4, 
                       color='#e74c3c', alpha=0.8, edgecolor='black', label='功率容量')
        bars2 = ax2.bar([i+0.2 for i in x], energy_caps, width=0.4, 
                       color='#3498db', alpha=0.8, edgecolor='black', label='储能容量')
        
        ax1.set_xticks(x)
        ax1.set_xticklabels(psh_names, rotation=0)
        ax1.set_ylabel('功率容量 (MW)', fontsize=11, color='#e74c3c')
        ax2.set_ylabel('储能容量 (MWh)', fontsize=11, color='#3498db')
        ax1.set_title('PSH容量配置', fontsize=12, fontweight='bold')
        ax1.tick_params(axis='y', labelcolor='#e74c3c')
        ax2.tick_params(axis='y', labelcolor='#3498db')
        ax1.grid(axis='y', alpha=0.3)
        
        # 添加图例
        lines1, labels1 = ax1.get_legend_handles_labels()
        lines2, labels2 = ax2.get_legend_handles_labels()
        ax1.legend(lines1 + lines2, labels1 + labels2, loc='upper left')
        
        # 标注数值
        for i, cap in enumerate(power_caps):
            ax1.text(i-0.2, cap, f'{cap:.0f}', ha='center', va='bottom', fontsize=9, color='#e74c3c')
        for i, cap in enumerate(energy_caps):
            ax2.text(i+0.2, cap, f'{cap:.0f}', ha='center', va='bottom', fontsize=9, color='#3498db')
        
        plt.tight_layout()
        output_file = self.output_dir / "03_psh_configuration.png"
        plt.savefig(output_file, dpi=300, bbox_inches='tight')
        plt.close()
        print(f"  ✓ 保存: {output_file.name}")
    
    def plot_typical_day_costs(self):
        """绘制典型日成本分布"""
        print("[4/6] 绘制典型日成本分布...")
        
        fig, ax = plt.subplots()
        
        day_indices = [d['day_index'] for d in self.data['typical_day_results']]
        weights = [d['weight'] for d in self.data['typical_day_results']]
        daily_costs = [d['operation_cost_yuan_per_day'] for d in self.data['typical_day_results']]
        
        # 创建柱状图
        bars = ax.bar(day_indices, [c/1e6 for c in daily_costs], 
                      color='#3498db', alpha=0.7, edgecolor='black', linewidth=1.5)
        
        # 标注权重
        for i, (idx, w, cost) in enumerate(zip(day_indices, weights, daily_costs)):
            ax.text(idx, cost/1e6, f'{w*100:.1f}%', 
                   ha='center', va='bottom', fontsize=9, rotation=0)
        
        ax.set_xlabel('典型日编号', fontsize=12)
        ax.set_ylabel('运行成本 (百万元/日)', fontsize=12)
        ax.set_title('各典型日运行成本及权重分布', fontsize=14, fontweight='bold')
        ax.set_xticks(day_indices)
        ax.grid(axis='y', alpha=0.3, linestyle='--')
        
        # 添加加权平均线
        weighted_avg = sum(c*w for c, w in zip(daily_costs, weights))
        ax.axhline(y=weighted_avg/1e6, color='r', linestyle='--', 
                  linewidth=2, label=f'加权平均: {weighted_avg/1e6:.2f}百万元/日')
        ax.legend(fontsize=10)
        
        plt.tight_layout()
        output_file = self.output_dir / "04_typical_day_costs.png"
        plt.savefig(output_file, dpi=300, bbox_inches='tight')
        plt.close()
        print(f"  ✓ 保存: {output_file.name}")
    
    def plot_convergence_curve(self):
        """绘制Benders收敛曲线"""
        print("[5/6] 绘制Benders收敛曲线...")
        
        # 注意：这需要step5输出迭代历史数据
        if 'iteration_history' not in self.data:
            print("  [INFO] 缺少迭代历史数据，跳过该图")
            return
        
        history = self.data['iteration_history']
        iterations = [h['iteration'] for h in history]
        lower_bounds = [h['lower_bound'] for h in history]
        upper_bounds = [h['upper_bound'] if h['upper_bound'] is not None else float('inf') for h in history]
        gaps = [h['gap'] * 100 if h['gap'] is not None else None for h in history]
        
        fig, ax = plt.subplots()
        
        # 上下界收敛（过滤掉inf值）
        ax.plot(iterations, [lb/1e8 for lb in lower_bounds], 
                marker='o', label='下界 (Lower Bound)', linewidth=2, color='#3498db', markersize=6)
        
        # 过滤掉inf的上界
        finite_ub_indices = [i for i, ub in enumerate(upper_bounds) if ub < float('inf')]
        if finite_ub_indices:
            finite_iterations = [iterations[i] for i in finite_ub_indices]
            finite_upper_bounds = [upper_bounds[i]/1e8 for i in finite_ub_indices]
            ax.plot(finite_iterations, finite_upper_bounds, 
                    marker='s', label='上界 (Upper Bound)', linewidth=2, color='#e74c3c', markersize=6)
        ax.set_xlabel('迭代次数', fontsize=12)
        ax.set_ylabel('目标值 (亿元/年)', fontsize=12)
        ax.set_title('Benders分解收敛过程', fontsize=14, fontweight='bold')
        ax.legend(fontsize=11)
        ax.grid(alpha=0.3)
        
        plt.tight_layout()
        output_file = self.output_dir / "05_convergence_curve.png"
        plt.savefig(output_file, dpi=300, bbox_inches='tight')
        plt.close()
        print(f"  ✓ 保存: {output_file.name}")
    
    def plot_capacity_evolution(self):
        """绘制PSH容量演化过程"""
        print("[6/6] 绘制PSH容量演化...")
        
        # 注意：这需要step5输出每次迭代的PSH配置
        if 'capacity_evolution' not in self.data:
            print("  [INFO] 缺少容量演化数据，跳过该图")
            return
        
        evolution = self.data['capacity_evolution']
        
        fig, ax = plt.subplots()
        
        # 为每个PSH站点绘制容量演化
        psh_sites = list(evolution[0]['capacities'].keys())
        colors = plt.cm.tab10(np.linspace(0, 1, len(psh_sites)))
        
        for psh_id, color in zip(psh_sites, colors):
            iterations = [e['iteration'] for e in evolution]
            energy_caps = [e['capacities'][psh_id]['energy_capacity_mwh'] for e in evolution]
            
            # 只绘制有安装的PSH（capacity > 0）
            if max(energy_caps) > 0:
                ax.plot(iterations, energy_caps, marker='o', label=psh_id, 
                       linewidth=2, color=color, markersize=6)
        
        ax.set_xlabel('迭代次数', fontsize=12)
        ax.set_ylabel('储能容量 (MWh)', fontsize=12)
        ax.set_title('PSH储能容量演化过程', fontsize=14, fontweight='bold')
        ax.legend(fontsize=10)
        ax.grid(alpha=0.3)
        
        plt.tight_layout()
        output_file = self.output_dir / "06_capacity_evolution.png"
        plt.savefig(output_file, dpi=300, bbox_inches='tight')
        plt.close()
        print(f"  ✓ 保存: {output_file.name}")
    
    def plot_typical_day_dispatch(self):
        """绘制各典型日的24小时发电调度时序图"""
        print(f"[7/8] 绘制典型日时序调度图...")
        
        # 为每个典型日生成一张图
        for day_result in self.data['typical_day_results']:
            day_idx = day_result['day_index']
            weight = day_result['weight']
            hourly = day_result.get('hourly_dispatch', {})
            
            if not hourly:
                print(f"  [INFO] 典型日{day_idx}缺少时序数据，跳过")
                continue
            
            fig, ax = plt.subplots()
            
            hours = list(range(24))
            
            # 提取数据
            # 1. 水电出力（汇总所有水电机组）
            hydro_gen = np.zeros(24)
            if 'hydro_generation' in hourly:
                for unit_id, gen in hourly['hydro_generation'].items():
                    hydro_gen += np.array(gen)
            
            # 2. 火电出力（汇总所有火电机组）
            thermal_gen = np.zeros(24)
            if 'thermal_generation' in hourly:
                for unit_id, gen in hourly['thermal_generation'].items():
                    thermal_gen += np.array(gen)
            
            # 3. 外受电（Bus 11, 81, 86）和其他新能源
            external_power = np.zeros(24)  # 外受电
            renewable_gen = np.zeros(24)   # 其他新能源
            
            for bus_id, actual in hourly.get('renewable_actual', {}).items():
                bus_num = int(bus_id[1:])  # 提取节点号
                if bus_num in [11, 81, 86]:
                    # 外受电节点
                    external_power += np.array(actual)
                else:
                    # 其他新能源节点
                    renewable_gen += np.array(actual)
            
            # PSH放电（汇总）
            psh_discharge = np.zeros(24)
            if 'psh_discharge' in hourly:
                for psh_id, discharge in hourly['psh_discharge'].items():
                    psh_discharge += np.array(discharge)
            
            # PSH充电（汇总，作为负出力）
            psh_charge = np.zeros(24)
            if 'psh_charge' in hourly:
                for psh_id, charge in hourly['psh_charge'].items():
                    psh_charge += np.array(charge)
            
            # 计算PSH净注入功率（放电-充电，可以为负表示净充电）
            psh_net_injection = psh_discharge - psh_charge
            
            # 6. 总负荷（B3 + B6）
            total_load = np.zeros(24)
            if 'load' in hourly:
                for bus_id, load in hourly['load'].items():
                    total_load += np.array(load)
            
            # 7. 切负荷（汇总）
            load_shed = np.zeros(24)
            if 'load_shed' in hourly:
                for bus_id, shed in hourly['load_shed'].items():
                    load_shed += np.array(shed)
            
            # 8. 弃电（汇总所有节点）
            curtailment = np.zeros(24)
            if 'renewable_curtail' in hourly:
                for bus_id, curtail in hourly['renewable_curtail'].items():
                    curtailment += np.array(curtail)
            
            # 绘制堆叠柱状图
            width = 0.8
            
            # 底层：水电
            bottom = np.zeros(24)
            ax.bar(hours, hydro_gen, width=width, label='水电', 
                  color='#3498db', alpha=0.9, edgecolor='white', linewidth=0.5)
            bottom += hydro_gen
            
            # 第二层：火电
            ax.bar(hours, thermal_gen, width=width, bottom=bottom, label='火电',
                  color='#95a5a6', alpha=0.9, edgecolor='white', linewidth=0.5)
            bottom += thermal_gen
            
            # 第三层：外受电
            if external_power.sum() > 0:
                ax.bar(hours, external_power, width=width, bottom=bottom, label='外受电',
                      color='#e67e22', alpha=0.9, edgecolor='white', linewidth=0.5)
                bottom += external_power
            
            # 第四层：其他新能源
            if renewable_gen.sum() > 0:
                ax.bar(hours, renewable_gen, width=width, bottom=bottom, label='新能源',
                      color='#2ecc71', alpha=0.9, edgecolor='white', linewidth=0.5)
                bottom += renewable_gen
            
            # 第五层：PSH净注入（放电为正，充电为负）
            # 分离正值（放电）和负值（充电）
            psh_gen_pos = np.maximum(psh_net_injection, 0)  # 放电部分
            psh_load_neg = np.minimum(psh_net_injection, 0)  # 充电部分（负值）
            
            if np.sum(psh_gen_pos) > 0:
                ax.bar(hours, psh_gen_pos, width=width, bottom=bottom, label='储能放电',
                      color='#9b59b6', alpha=0.9, edgecolor='white', linewidth=0.5)
                bottom += psh_gen_pos
            
            # 第六层：切负荷（作为"虚拟发电"堆叠在发电上方）
            if load_shed.sum() > 0:
                ax.bar(hours, load_shed, width=width, bottom=bottom, label='切负荷',
                      color='#c0392b', alpha=0.9, edgecolor='white', linewidth=0.5,
                      hatch='xx')
                bottom += load_shed
            
            # PSH充电（向下堆叠，负出力）
            if np.sum(np.abs(psh_load_neg)) > 0:
                ax.bar(hours, psh_load_neg, width=width, label='储能充电',
                      color='#f1c40f', alpha=0.9, edgecolor='white', linewidth=0.5)
            
            # 弃电（在发电+切负荷堆叠上方，用半透明显示）
            if curtailment.sum() > 0:
                ax.bar(hours, curtailment, width=width, bottom=bottom, label='弃电',
                      color='#e74c3c', alpha=0.5, edgecolor='#c0392b', linewidth=1.5, 
                      linestyle='--', hatch='//')
            
            # 负荷曲线（叠在最上层）
            ax.plot(hours, total_load, color='#e74c3c', linewidth=3, 
                   marker='o', markersize=5, label='负荷需求', zorder=10)
            
            # 设置标签和标题
            ax.set_xlabel('小时', fontsize=11)
            ax.set_ylabel('功率 (MW)', fontsize=11)
            ax.set_title(f'典型日{day_idx} - 24小时发电调度 (权重={weight:.4f})', 
                        fontsize=12, fontweight='bold')
            ax.set_xticks(hours)
            ax.set_xticklabels([f'{h}' for h in hours], fontsize=9)
            ax.legend(loc='upper left', fontsize=9, ncol=2)
            ax.grid(axis='y', alpha=0.3, linestyle='--')
            ax.set_xlim(-0.5, 23.5)
            
            # 添加统计信息
            total_gen = hydro_gen.sum() + thermal_gen.sum() + external_power.sum() + renewable_gen.sum() + psh_discharge.sum() - psh_charge.sum()
            total_demand = total_load.sum()
            info_text = (
                f"日总发电: {total_gen:.0f} MWh\n"
                f"  水电: {hydro_gen.sum():.0f} MWh\n"
                f"  火电: {thermal_gen.sum():.0f} MWh\n"
                f"  外受电: {external_power.sum():.0f} MWh\n"
                f"储能调度:\n"
                f"  放电: {psh_discharge.sum():.0f} MWh\n"
                f"  充电: {psh_charge.sum():.0f} MWh\n"
                f"  净注入: {psh_net_injection.sum():.0f} MWh\n"
                f"日总负荷: {total_demand:.0f} MWh\n"
                f"切负荷: {load_shed.sum():.0f} MWh ({load_shed.sum()/total_demand*100:.1f}%)\n"
                f"弃电: {curtailment.sum():.0f} MWh"
            )
            ax.text(0.98, 0.97, info_text, transform=ax.transAxes,
                   fontsize=9, verticalalignment='top', horizontalalignment='right',
                   bbox=dict(boxstyle='round', facecolor='wheat', alpha=0.8))
            
            plt.tight_layout()
            output_file = self.output_dir / f"07_day{day_idx}_dispatch.png"
            plt.savefig(output_file, dpi=300, bbox_inches='tight')
            plt.close()
            print(f"  ✓ 保存: {output_file.name}")
    
    def plot_voltage_angles(self):
        """绘制各典型日的节点相角图（潮流验证可视化）"""
        print(f"[8/8] 绘制节点相角图（潮流验证）...")
        
        # 为每个典型日生成一张图
        for day_result in self.data['typical_day_results']:
            day_idx = day_result['day_index']
            weight = day_result['weight']
            hourly = day_result.get('hourly_dispatch', {})
            
            if 'voltage_angles' not in hourly:
                print(f"  [INFO] 典型日{day_idx}缺少相角数据，跳过")
                continue
            
            voltage_angles = hourly['voltage_angles']
            
            # 获取所有节点并排序
            bus_ids = sorted(voltage_angles.keys(), key=lambda x: int(x[1:]))  # 按节点编号排序
            bus_numbers = [int(bid[1:]) for bid in bus_ids]  # 提取节点编号数字
            num_buses = len(bus_ids)
            
            # 选择6个代表性时刻：0, 4, 8, 12, 16, 20
            time_snapshots = [0, 4, 8, 12, 16, 20]
            
            # 创建子图：6行1列，宽度较大以容纳所有节点
            fig, axes = plt.subplots(6, 1, figsize=(18, 24))
            
            for idx, hour in enumerate(time_snapshots):
                ax = axes[idx]
                
                # 提取该时刻所有节点的相角
                angles = [voltage_angles[bus_id][hour] for bus_id in bus_ids]
                
                # 转换为度数（从弧度）
                angles_deg = [a * 180 / np.pi for a in angles]
                
                # 绘制散点连线图
                ax.plot(bus_numbers, angles_deg, marker='o', markersize=3, 
                       color='#3498db', linewidth=1.2, alpha=0.8, 
                       markerfacecolor='#3498db', markeredgecolor='#2980b9', markeredgewidth=0.5)
                
                # 添加零度参考线（虚线）
                ax.axhline(y=0, color='red', linestyle='--', linewidth=1.8, 
                          alpha=0.7, label='基准 (0°)', zorder=5)
                
                # 设置坐标轴标签
                ax.set_xlabel('节点编号', fontsize=11, fontweight='bold')
                ax.set_ylabel('相角 (度)', fontsize=11, fontweight='bold')
                ax.set_title(f'{hour}:00 时刻节点相角分布', fontsize=12, fontweight='bold')
                
                # 设置x轴刻度（节点太多时适当稀疏显示）
                if num_buses > 30:
                    # 每隔5个节点显示一个刻度
                    tick_interval = max(5, num_buses // 20)
                    tick_positions = list(range(min(bus_numbers), max(bus_numbers) + 1, tick_interval))
                    ax.set_xticks(tick_positions)
                    ax.set_xticklabels(tick_positions, fontsize=9)
                else:
                    ax.set_xticks(bus_numbers)
                    ax.set_xticklabels(bus_numbers, fontsize=9, rotation=45)
                
                # 设置x轴范围
                ax.set_xlim(min(bus_numbers) - 2, max(bus_numbers) + 2)
                
                # 网格线
                ax.grid(True, alpha=0.3, linestyle='--', linewidth=0.8)
                ax.legend(loc='best', fontsize=10)
                
                # 添加统计信息
                max_angle = max(angles_deg)
                min_angle = min(angles_deg)
                range_angle = max_angle - min_angle
                
                info_text = (
                    f"最大: {max_angle:.2f}°\n"
                    f"最小: {min_angle:.2f}°\n"
                    f"范围: {range_angle:.2f}°"
                )
                ax.text(0.98, 0.98, info_text, transform=ax.transAxes,
                       fontsize=9, verticalalignment='top', horizontalalignment='right',
                       bbox=dict(boxstyle='round', facecolor='wheat', alpha=0.8, edgecolor='black'))
            
            # 总标题
            fig.suptitle(f'典型日{day_idx} - 节点相角分布（潮流验证）', 
                        fontsize=15, fontweight='bold', y=0.995)
            
            plt.tight_layout(rect=[0, 0, 1, 0.995])
            output_file = self.output_dir / f"08_day{day_idx}_voltage_angles.png"
            plt.savefig(output_file, dpi=300, bbox_inches='tight')
            plt.close()
            print(f"  ✓ 保存: {output_file.name}")


def main():
    """主函数"""
    print("\n" + "="*80)
    print(" "*20 + "Step 5a: 结果可视化")
    print("="*80 + "\n")
    
    # 自动选择最新的结果文件
    result_dir = Path("data/step5_multidim")
    if not result_dir.exists():
        print(f"[ERROR] 结果目录不存在: {result_dir}")
        return
    
    result_files = list(result_dir.glob("multiday_benders_result_*.json"))
    if not result_files:
        print(f"[ERROR] 未找到结果文件: {result_dir}/multiday_benders_result_*.json")
        return
    
    # 选择最新文件
    latest_file = max(result_files, key=lambda p: p.stat().st_mtime)
    print(f"使用结果文件: {latest_file.name}\n")
    
    # 创建可视化器并生成图表
    painter = Step5Painter(
        result_file=str(latest_file),
        style="sci_large_12px"  # 可选: sci_small_10px, sci_square_large_14px 等
    )
    
    painter.plot_all()
    
    print(f"\n所有图表已保存至: {painter.output_dir}")


if __name__ == "__main__":
    main()
