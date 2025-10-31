import sys
import os

# 在导入任何sklearn模块之前设置环境变量来屏蔽警告
os.environ['PYTHONWARNINGS'] = 'ignore::DeprecationWarning'

import pandas as pd
import numpy as np
from sklearn.cluster import AffinityPropagation
from sklearn.preprocessing import StandardScaler
import matplotlib.pyplot as plt
from datetime import datetime
import warnings


# 设置matplotlib使用非中文字体避免乱码
plt.rcParams['font.family'] = 'DejaVu Sans'
plt.rcParams['axes.unicode_minus'] = False

def load_data():
    """
    加载wind、pv、load三个CSV文件的数据
    """
    print("正在加载数据...")
    
    # 加载数据
    try:
        load_df = pd.read_csv('load.csv', sep=';')
        pv_df = pd.read_csv('pv.csv', sep=';') 
        wind_df = pd.read_csv('wind.csv', sep=';')
        
        print(f"load数据形状: {load_df.shape}")
        print(f"pv数据形状: {pv_df.shape}")
        print(f"wind数据形状: {wind_df.shape}")
        
        return load_df, pv_df, wind_df
    
    except Exception as e:
        print(f"数据加载出错: {str(e)}")
        return None, None, None

def preprocess_data(load_df, pv_df, wind_df):
    """
    数据预处理：将时间序列转换为datetime格式并对齐数据
    """
    print("\n正在进行数据预处理...")
    
    # 转换时间列为datetime格式
    load_df['Datetime'] = pd.to_datetime(load_df['Datetime'])
    pv_df['Datetime'] = pd.to_datetime(pv_df['Datetime'])
    wind_df['Datetime'] = pd.to_datetime(wind_df['Datetime'])
    
    # 按时间排序
    load_df = load_df.sort_values('Datetime').reset_index(drop=True)
    pv_df = pv_df.sort_values('Datetime').reset_index(drop=True)
    wind_df = wind_df.sort_values('Datetime').reset_index(drop=True)
    
    # 获取第二列数据（功率数据）
    load_power = load_df.iloc[:, 1].values
    pv_power = pv_df.iloc[:, 1].values
    wind_power = wind_df.iloc[:, 1].values
    
    # 确保数据长度一致
    min_length = min(len(load_power), len(pv_power), len(wind_power))
    load_power = load_power[:min_length]
    pv_power = pv_power[:min_length]
    wind_power = wind_power[:min_length]
    
    print(f"预处理后数据长度: {min_length}")
    print(f"预计可生成日样本数: {min_length // 24}")
    
    return load_power, pv_power, wind_power

def create_daily_samples(load_power, pv_power, wind_power):
    """
    创建日样本：每24小时为一个样本，每个时间点包含3维向量[load, pv, wind]
    """
    print("\n正在创建日样本...")
    
    # 计算完整天数
    n_days = len(load_power) // 24
    
    # 截取完整天数的数据
    load_power = load_power[:n_days * 24]
    pv_power = pv_power[:n_days * 24]
    wind_power = wind_power[:n_days * 24]
    
    # 重塑数据为 (n_days, 24, 3) 的形状
    samples = []
    
    for day in range(n_days):
        start_idx = day * 24
        end_idx = start_idx + 24
        
        # 获取一天的数据
        daily_load = load_power[start_idx:end_idx]
        daily_pv = pv_power[start_idx:end_idx]
        daily_wind = wind_power[start_idx:end_idx]
        
        # 组合成 (24, 3) 的矩阵
        daily_sample = np.column_stack([daily_load, daily_pv, daily_wind])
        
        # 展平为一维向量 (72,) = 24 * 3
        daily_sample_flat = daily_sample.flatten()
        
        samples.append(daily_sample_flat)
    
    # 转换为numpy数组
    samples = np.array(samples)
    
    print(f"成功创建 {n_days} 个日样本")
    print(f"每个样本维度: {samples.shape[1]} (24小时 × 3个变量)")
    
    return samples, n_days

def standardize_data(samples):
    """
    对样本进行Z-score标准化
    """
    print("\n正在进行Z-score标准化...")
    
    scaler = StandardScaler()
    samples_standardized = scaler.fit_transform(samples)
    
    print("标准化完成")
    print(f"标准化后数据形状: {samples_standardized.shape}")
    print(f"标准化后数据均值: {np.mean(samples_standardized):.6f}")
    print(f"标准化后数据标准差: {np.std(samples_standardized):.6f}")
    
    return samples_standardized, scaler

def perform_clustering(samples_standardized):
    """
    使用Affinity Propagation进行聚类
    """
    print("\n正在使用Affinity Propagation进行聚类...")
    
    # 创建Affinity Propagation聚类器
    # 调整preference参数来减少聚类数量，preference值越大，聚类数量越少
    af = AffinityPropagation(preference=-700)
    
    # 执行聚类
    cluster_labels = af.fit_predict(samples_standardized)
    
    # 获取聚类中心
    cluster_centers = af.cluster_centers_
    
    # 聚类结果统计
    n_clusters = len(set(cluster_labels))
    n_noise = list(cluster_labels).count(-1) if -1 in cluster_labels else 0
    
    print(f"聚类完成!")
    print(f"聚类数量: {n_clusters}")
    print(f"噪声点数量: {n_noise}")
    print(f"聚类中心数量: {len(cluster_centers)}")
    
    # 显示每个聚类的样本数量
    unique_labels, counts = np.unique(cluster_labels, return_counts=True)
    print("\n各聚类样本数量:")
    for label, count in zip(unique_labels, counts):
        print(f"  聚类 {label}: {count} 个样本")
    
    return cluster_labels, cluster_centers, af

def analyze_clustering_results(samples_standardized, cluster_labels, cluster_centers, n_days, samples_original):
    """
    分析聚类结果（使用原始数据进行分析）
    """
    print("\n" + "="*50)
    print("聚类结果分析")
    print("="*50)
    
    # 使用原始数据进行分析
    samples_reshaped = samples_original.reshape(n_days, 24, 3)
    
    # 分析每个聚类的特征
    unique_labels = np.unique(cluster_labels)
    
    for label in unique_labels:
        if label == -1:  # 跳过噪声点
            continue
            
        cluster_mask = cluster_labels == label
        cluster_samples = samples_reshaped[cluster_mask]
        
        print(f"\n聚类 {label} (共 {np.sum(cluster_mask)} 个样本):")
        
        # 计算该聚类的平均日负荷曲线
        avg_load = np.mean(cluster_samples[:, :, 0], axis=0)
        avg_pv = np.mean(cluster_samples[:, :, 1], axis=0)
        avg_wind = np.mean(cluster_samples[:, :, 2], axis=0)
        
        print(f"  平均负荷峰值: {np.max(avg_load):.2f}")
        print(f"  平均光伏峰值: {np.max(avg_pv):.2f}")
        print(f"  平均风电峰值: {np.max(avg_wind):.2f}")
        
        # 计算负荷峰谷差
        load_peak_valley = np.max(avg_load) - np.min(avg_load)
        print(f"  负荷峰谷差: {load_peak_valley:.2f}")

def save_clustering_results(cluster_labels, cluster_centers, samples_standardized, n_days):
    """
    保存聚类结果，包括中心样本和混合权重信息
    """
    print("\n正在保存聚类结果...")
    
    # 计算每个簇的混合权重（占所有样本的比例）
    unique_labels, counts = np.unique(cluster_labels, return_counts=True)
    total_samples = len(cluster_labels)
    
    # 找到每个簇的中心样本（距离簇中心最近的样本）
    center_samples = []
    for label in unique_labels:
        if label == -1:  # 跳过噪声点
            center_samples.append(-1)
            continue
        
        cluster_mask = cluster_labels == label
        cluster_data = samples_standardized[cluster_mask]
        cluster_center = cluster_centers[label]
        
        # 计算每个样本到簇中心的距离
        distances = np.linalg.norm(cluster_data - cluster_center, axis=1)
        closest_idx = np.argmin(distances)
        
        # 找到在原始数据中的索引
        cluster_indices = np.where(cluster_mask)[0]
        center_sample_idx = cluster_indices[closest_idx]
        center_samples.append(center_sample_idx)
    
    # 保存详细的聚类结果
    results_df = pd.DataFrame({
        'day_index': range(n_days),
        'cluster_label': cluster_labels
    })
    results_df.to_csv('out/clustering_results.csv', index=False)
    
    # 保存簇的统计信息，包括中心样本和混合权重
    cluster_stats = pd.DataFrame({
        'cluster_label': unique_labels,
        'sample_count': counts,
        'mixture_weight': counts / total_samples,
        'center_sample_index': center_samples
    })
    cluster_stats.to_csv('out/cluster_statistics.csv', index=False)
    
    print("聚类结果已保存为 'out/clustering_results.csv'")
    print("簇统计信息已保存为 'out/cluster_statistics.csv'")
    
    # 显示簇的统计信息
    print("\n簇统计信息:")
    print("="*50)
    for _, row in cluster_stats.iterrows():
        if row['cluster_label'] == -1:
            print(f"噪声点: {row['sample_count']} 个样本 ({row['mixture_weight']:.3f})")
        else:
            print(f"簇 {int(row['cluster_label'])}: {row['sample_count']} 个样本 ({row['mixture_weight']:.3f}), 中心样本: 第{int(row['center_sample_index'])}天")
    
    return cluster_stats

def visualize_results(samples_standardized, cluster_labels, n_days, samples_original, cluster_stats):
    """
    可视化聚类结果（使用原始数据进行可视化，显示混合权重信息）
    """
    print("\n正在生成可视化图表...")
    
    # 使用原始数据进行可视化
    samples_reshaped = samples_original.reshape(n_days, 24, 3)
    
    # 创建图表，调整大小以容纳更多信息
    fig, axes = plt.subplots(2, 2, figsize=(20, 12))
    fig.suptitle('Affinity Propagation Clustering Results (Original Data)', fontsize=16)
    
    # 1. 聚类数量分布（显示混合权重）
    unique_labels, counts = np.unique(cluster_labels, return_counts=True)
    
    # 创建包含权重信息的标签
    weight_labels = []
    for label, count in zip(unique_labels, counts):
        weight = count / len(cluster_labels)
        if label == -1:
            weight_labels.append(f'Noise\n({weight:.1%})')
        else:
            weight_labels.append(f'C{label}\n({weight:.1%})')
    
    bars = axes[0, 0].bar(range(len(unique_labels)), counts, alpha=0.7)
    axes[0, 0].set_title('Sample Distribution by Cluster (with Mixture Weights)')
    axes[0, 0].set_xlabel('Cluster')
    axes[0, 0].set_ylabel('Number of Samples')
    axes[0, 0].set_xticks(range(len(unique_labels)))
    axes[0, 0].set_xticklabels(weight_labels, fontsize=8)
    axes[0, 0].grid(True, alpha=0.3)
    
    # 在柱状图上显示数值
    for bar, count in zip(bars, counts):
        height = bar.get_height()
        axes[0, 0].text(bar.get_x() + bar.get_width()/2., height + 0.1,
                       f'{count}', ha='center', va='bottom', fontsize=8)
    
    # 2. 不同聚类的中心样本负荷曲线（显示混合权重）
    colors = plt.cm.tab20(np.linspace(0, 1, len(unique_labels)))
    hours = range(24)
    
    # 选择样本数量较多的聚类进行显示
    cluster_sizes = [(label, count) for label, count in zip(unique_labels, counts)]
    cluster_sizes.sort(key=lambda x: x[1], reverse=True)  # 按样本数量降序排列
    top_clusters = [label for label, _ in cluster_sizes[:12]]  # 显示前12个最大的聚类
    
    for i, label in enumerate(unique_labels):
        if label not in top_clusters or label == -1:  # 跳过噪声点
            continue
        
        # 获取混合权重
        cluster_mask = cluster_labels == label
        weight = np.sum(cluster_mask) / len(cluster_labels)
        
        # 获取中心样本的负荷曲线
        center_idx = cluster_stats[cluster_stats['cluster_label'] == label]['center_sample_index'].iloc[0]
        if center_idx != -1:
            center_sample_load = samples_reshaped[center_idx, :, 0]  # 负荷数据
            
            axes[0, 1].plot(hours, center_sample_load, 
                           label=f'C{label} ({weight:.1%}) ★', 
                           color=colors[i], linewidth=2)
    
    axes[0, 1].set_title('Center Sample Load Curves by Cluster (Top 12, ★=Center Sample)')
    axes[0, 1].set_xlabel('Hour')
    axes[0, 1].set_ylabel('Load Power (Original Scale)')
    axes[0, 1].legend(bbox_to_anchor=(1.05, 1), loc='upper left', fontsize=8)
    axes[0, 1].grid(True, alpha=0.3)
    
    # 3. 不同聚类的中心样本光伏曲线（显示权重，只显示有显著光伏出力的聚类）
    pv_clusters = []
    for label in unique_labels:
        if label == -1:  # 跳过噪声点
            continue
        
        cluster_mask = cluster_labels == label
        weight = np.sum(cluster_mask) / len(cluster_labels)
        
        # 获取中心样本的光伏曲线
        center_idx = cluster_stats[cluster_stats['cluster_label'] == label]['center_sample_index'].iloc[0]
        if center_idx != -1:
            center_sample_pv = samples_reshaped[center_idx, :, 1]  # 光伏数据
            max_pv = np.max(center_sample_pv)
            if max_pv > 100:  # 调整阈值，使用原始数据的合理范围
                pv_clusters.append((label, max_pv, np.sum(cluster_mask), weight, center_idx))
    
    pv_clusters.sort(key=lambda x: x[1], reverse=True)  # 按光伏峰值排序
    pv_clusters = pv_clusters[:10]  # 最多显示10个聚类
    
    for i, (label, _, count, weight, center_idx) in enumerate(pv_clusters):
        center_sample_pv = samples_reshaped[center_idx, :, 1]  # 光伏数据
        color_idx = np.where(unique_labels == label)[0][0]
        
        axes[1, 0].plot(hours, center_sample_pv, 
                       label=f'C{label} ({weight:.1%}) ★', 
                       color=colors[color_idx], linewidth=2)
    
    axes[1, 0].set_title('Center Sample PV Curves by Cluster (High PV Output, ★=Center)')
    axes[1, 0].set_xlabel('Hour')
    axes[1, 0].set_ylabel('PV Power (Original Scale)')
    axes[1, 0].legend(bbox_to_anchor=(1.05, 1), loc='upper left', fontsize=8)
    axes[1, 0].grid(True, alpha=0.3)
    
    # 4. 不同聚类的中心样本风电曲线（显示权重，只显示有显著风电出力的聚类）
    wind_clusters = []
    for label in unique_labels:
        if label == -1:  # 跳过噪声点
            continue
        
        cluster_mask = cluster_labels == label
        weight = np.sum(cluster_mask) / len(cluster_labels)
        
        # 获取中心样本的风电曲线
        center_idx = cluster_stats[cluster_stats['cluster_label'] == label]['center_sample_index'].iloc[0]
        if center_idx != -1:
            center_sample_wind = samples_reshaped[center_idx, :, 2]  # 风电数据
            max_wind = np.max(center_sample_wind)
            if max_wind > 100:  # 调整阈值，使用原始数据的合理范围
                wind_clusters.append((label, max_wind, np.sum(cluster_mask), weight, center_idx))
    
    wind_clusters.sort(key=lambda x: x[1], reverse=True)  # 按风电峰值排序
    wind_clusters = wind_clusters[:10]  # 最多显示10个聚类
    
    for i, (label, _, count, weight, center_idx) in enumerate(wind_clusters):
        center_sample_wind = samples_reshaped[center_idx, :, 2]  # 风电数据
        color_idx = np.where(unique_labels == label)[0][0]
        
        axes[1, 1].plot(hours, center_sample_wind, 
                       label=f'C{label} ({weight:.1%}) ★', 
                       color=colors[color_idx], linewidth=2)
    
    axes[1, 1].set_title('Center Sample Wind Curves by Cluster (High Wind Output, ★=Center)')
    axes[1, 1].set_xlabel('Hour')
    axes[1, 1].set_ylabel('Wind Power (Original Scale)')
    axes[1, 1].legend(bbox_to_anchor=(1.05, 1), loc='upper left', fontsize=8)
    axes[1, 1].grid(True, alpha=0.3)
    
    plt.tight_layout()
    plt.savefig('out/clustering_results.png', dpi=300, bbox_inches='tight')
    plt.show()

    print("可视化图表已保存为 'out/clustering_results.png'")

def main():
    """
    主函数
    """
    print("="*60)
    print("风电-光伏-负荷日样本聚类分析")
    print("使用Affinity Propagation聚类算法")
    print("="*60)
    
    # 1. 加载数据
    load_df, pv_df, wind_df = load_data()
    if load_df is None:
        return
    
    # 2. 数据预处理
    load_power, pv_power, wind_power = preprocess_data(load_df, pv_df, wind_df)
    
    # 3. 创建日样本
    samples, n_days = create_daily_samples(load_power, pv_power, wind_power)
    
    # 4. 数据标准化
    samples_standardized, scaler = standardize_data(samples)
    
    # 5. 执行聚类
    cluster_labels, cluster_centers, af_model = perform_clustering(samples_standardized)
    
    # 6. 分析结果（使用原始数据）
    analyze_clustering_results(samples_standardized, cluster_labels, cluster_centers, n_days, samples)
    
    # 7. 保存结果并获取统计信息
    cluster_stats = save_clustering_results(cluster_labels, cluster_centers, samples_standardized, n_days)
    
    # 8. 可视化（使用原始数据）
    visualize_results(samples_standardized, cluster_labels, n_days, samples, cluster_stats)
    
    print("\n" + "="*60)
    print("聚类分析完成!")
    print("="*60)

if __name__ == "__main__":
    main()
