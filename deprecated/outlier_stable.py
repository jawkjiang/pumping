import sys
import os

# 在导入任何sklearn模块之前设置环境变量来屏蔽警告
os.environ['PYTHONWARNINGS'] = 'ignore::DeprecationWarning'

import pandas as pd
import numpy as np
from sklearn.cluster import AffinityPropagation
from sklearn.ensemble import IsolationForest
from sklearn.neighbors import LocalOutlierFactor
from sklearn.preprocessing import StandardScaler
import matplotlib.pyplot as plt
from datetime import datetime
import warnings

# 设置matplotlib中文字体配置
config = {
    "font.family": "SimHei",  # 设置默认字体为黑体
    "axes.unicode_minus": False,  # 解决负号显示问题
    "font.size": 8,  # 六号字体基础大小
    "axes.titlesize": 9,  # 小五号字体（图题）
    "legend.fontsize": 7,  # 六号字体（图注）
    "xtick.labelsize": 7,  # 坐标轴标签
    "ytick.labelsize": 7,
    "axes.labelsize": 7,  # 坐标轴标题
    "xtick.direction": "in",  # 刻度线朝内
    "ytick.direction": "in",  # 刻度线朝内
    "xtick.major.size": 4,
    "ytick.major.size": 4,
    "xtick.minor.size": 2,
    "ytick.minor.size": 2,
}
plt.rcParams.update(config)

def calculate_font_sizes(n_clusters, base_size=8):
    """
    根据子图数量和基准字体大小计算各类文本的字体大小
    
    Parameters:
    n_clusters: int, 子图数量
    base_size: float, 基准字体大小
    
    Returns:
    dict: 包含各类文本字体大小的字典
    """
    # 根据子图数量确定缩放因子
    if n_clusters <= 2:
        scale_factor = 1.0
    elif n_clusters <= 4:
        scale_factor = 0.9
    elif n_clusters <= 6:
        scale_factor = 0.8
    else:
        scale_factor = 0.7
    
    # 计算各类文本的字体大小，保持相对差值
    scaled_base = base_size * scale_factor
    
    return {
        'title_fontsize': scaled_base + 2,      # 标题比基准大2
        'label_fontsize': scaled_base + 1,      # 轴标签比基准大1
        'legend_fontsize': scaled_base,         # 图例等于基准
        'tick_fontsize': scaled_base,           # 刻度等于基准
        'suptitle_fontsize': scaled_base + 3,   # 主标题比基准大3
        'info_fontsize': scaled_base - 1        # 信息文本比基准小1
    }

class OutlierDetector:
    """
    离群点检测类，支持多种检测方法和可调阈值
    """
    
    def __init__(self, method='isolation_forest', contamination=0.1):
        """
        初始化离群点检测器
        
        Parameters:
        method: str, 检测方法 ('isolation_forest', 'local_outlier_factor')
        contamination: float, 离群点比例阈值 (0.05-0.5)
        """
        self.method = method
        self.contamination = contamination
        self.detector = None
        
    def set_contamination(self, contamination):
        """设置离群点比例阈值"""
        self.contamination = contamination
        print(f"离群点阈值已设置为: {contamination:.3f}")
        
    def detect_outliers(self, data):
        """
        检测离群点
        
        Parameters:
        data: numpy array, 输入数据
        
        Returns:
        outlier_labels: array, -1表示离群点，1表示正常点
        outlier_scores: array, 离群分数
        """
        print(f"\n使用 {self.method} 方法检测离群点...")
        print(f"离群点阈值: {self.contamination}")
        
        if self.method == 'isolation_forest':
            self.detector = IsolationForest(
                contamination=self.contamination, 
                random_state=42,
                n_estimators=100
            )
            outlier_labels = self.detector.fit_predict(data)
            outlier_scores = self.detector.decision_function(data)
            
        elif self.method == 'local_outlier_factor':
            self.detector = LocalOutlierFactor(
                contamination=self.contamination,
                n_neighbors=20
            )
            outlier_labels = self.detector.fit_predict(data)
            outlier_scores = self.detector.negative_outlier_factor_
            
        else:
            raise ValueError(f"不支持的检测方法: {self.method}")
        
        n_outliers = np.sum(outlier_labels == -1)
        n_normal = np.sum(outlier_labels == 1)
        
        print(f"检测完成!")
        print(f"  正常点数量: {n_normal}")
        print(f"  离群点数量: {n_outliers}")
        print(f"  离群点比例: {n_outliers / len(data):.3f}")
        
        return outlier_labels, outlier_scores

def load_clustering_results():
    """
    加载聚类结果和原始数据
    """
    print("正在加载聚类结果...")
    
    try:
        # 加载聚类结果
        clustering_results = pd.read_csv('out/clustering_results.csv')
        cluster_stats = pd.read_csv('out/cluster_statistics.csv')
        
        # 加载原始数据
        load_df = pd.read_csv('load.csv', sep=';')
        pv_df = pd.read_csv('pv.csv', sep=';') 
        wind_df = pd.read_csv('wind.csv', sep=';')
        
        print(f"聚类结果数据形状: {clustering_results.shape}")
        print(f"聚类统计数据形状: {cluster_stats.shape}")
        print(f"发现 {len(cluster_stats)} 个聚类")
        
        return clustering_results, cluster_stats, load_df, pv_df, wind_df
    
    except Exception as e:
        print(f"数据加载出错: {str(e)}")
        print("请先运行 clusting.py 生成聚类结果!")
        return None, None, None, None, None

def prepare_original_data(load_df, pv_df, wind_df):
    """
    准备原始数据用于离群检测
    """
    print("\n正在准备原始数据...")
    
    # 转换时间列为datetime格式
    load_df['Datetime'] = pd.to_datetime(load_df['Datetime'], utc=True).dt.tz_convert(None)
    pv_df['Datetime'] = pd.to_datetime(pv_df['Datetime'], utc=True).dt.tz_convert(None)
    wind_df['Datetime'] = pd.to_datetime(wind_df['Datetime'], utc=True).dt.tz_convert(None)
    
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
    
    # 计算完整天数并创建日样本
    n_days = min_length // 24
    load_power = load_power[:n_days * 24]
    pv_power = pv_power[:n_days * 24]
    wind_power = wind_power[:n_days * 24]
    
    # 创建日样本
    samples = []
    for day in range(n_days):
        start_idx = day * 24
        end_idx = start_idx + 24
        
        daily_load = load_power[start_idx:end_idx]
        daily_pv = pv_power[start_idx:end_idx]
        daily_wind = wind_power[start_idx:end_idx]
        
        daily_sample = np.column_stack([daily_load, daily_pv, daily_wind])
        daily_sample_flat = daily_sample.flatten()
        samples.append(daily_sample_flat)
    
    samples = np.array(samples)
    
    print(f"准备完成，共 {n_days} 个日样本")
    return samples, n_days

def detect_outliers_by_cluster(samples, clustering_results, cluster_stats, contamination=0.1, method='isolation_forest'):
    """
    基于全局样本数设置离群点比例，然后在各聚类中检测离群点
    
    Parameters:
    samples: numpy array, 原始样本数据
    clustering_results: DataFrame, 聚类结果
    cluster_stats: DataFrame, 聚类统计信息
    contamination: float, 全局离群点比例阈值
    method: str, 检测方法
    
    Returns:
    cluster_outliers: dict, 每个聚类的离群检测结果
    """
    total_samples = len(samples)
    target_outliers = int(total_samples * contamination)
    
    print(f"\n{'='*60}")
    print("开始基于全局比例进行离群检测")
    print(f"{'='*60}")
    print(f"总样本数: {total_samples}")
    print(f"目标离群点数: {target_outliers} (比例: {contamination:.1%})")
    
    # 收集所有样本的离群得分
    all_scores = []
    sample_info = []
    
    # 标准化原始数据
    scaler = StandardScaler()
    samples_standardized = scaler.fit_transform(samples)
    
    for _, row in cluster_stats.iterrows():
        cluster_label = int(row['cluster_label'])
        
        if cluster_label == -1:  # 跳过噪声点
            continue
            
        print(f"\n计算聚类 {cluster_label} 的离群得分...")
        
        # 获取该聚类的样本
        cluster_mask = clustering_results['cluster_label'] == cluster_label
        cluster_samples = samples_standardized[cluster_mask]
        cluster_indices = clustering_results[cluster_mask]['day_index'].values
        
        # 如果样本数太少，设置默认得分
        if len(cluster_samples) < 3:
            print(f"  聚类 {cluster_label} 样本数太少 ({len(cluster_samples)})，设置默认正常得分")
            for sample_idx in cluster_indices:
                all_scores.append(-1.0)  # 默认正常得分
                sample_info.append({
                    'sample_index': sample_idx,
                    'cluster_label': cluster_label
                })
            continue
        
        # 计算离群得分
        if method == 'isolation_forest':
            detector = IsolationForest(contamination='auto', random_state=42)
            detector.fit(cluster_samples)
            outlier_scores = detector.score_samples(cluster_samples)
        else:  # local_outlier_factor
            detector = LocalOutlierFactor(contamination='auto', novelty=False)
            detector.fit_predict(cluster_samples)
            outlier_scores = detector.negative_outlier_factor_
        
        # 保存得分和样本信息
        for i, sample_idx in enumerate(cluster_indices):
            all_scores.append(outlier_scores[i])
            sample_info.append({
                'sample_index': sample_idx,
                'cluster_label': cluster_label
            })
        
        print(f"  完成，计算了 {len(cluster_samples)} 个样本的得分")
    
    # 根据全局得分排序，选择最异常的样本作为离群点
    all_scores = np.array(all_scores)
    sample_info = pd.DataFrame(sample_info)
    
    # 排序获取最异常的样本（得分最低的）
    sorted_indices = np.argsort(all_scores)
    outlier_indices = sorted_indices[:target_outliers]
    
    print(f"\n根据全局得分排序，选择前 {target_outliers} 个最异常样本作为离群点")
    print(f"离群点得分范围: {all_scores[outlier_indices].min():.4f} 到 {all_scores[outlier_indices].max():.4f}")
    print(f"正常点得分范围: {all_scores[sorted_indices[target_outliers:]].min():.4f} 到 {all_scores[sorted_indices[target_outliers:]].max():.4f}")
    
    # 按聚类组织结果
    cluster_outliers = {}
    
    for _, row in cluster_stats.iterrows():
        cluster_label = int(row['cluster_label'])
        
        if cluster_label == -1:  # 跳过噪声点
            continue
        
        # 获取该聚类的所有样本信息
        cluster_mask = sample_info['cluster_label'] == cluster_label
        cluster_sample_indices = sample_info[cluster_mask]['sample_index'].values
        cluster_score_indices = sample_info[cluster_mask].index.values
        
        if len(cluster_sample_indices) == 0:
            continue
        
        # 获取该聚类的样本和得分
        cluster_samples = samples_standardized[cluster_sample_indices]
        cluster_scores = all_scores[cluster_score_indices]
        
        # 确定哪些是离群点
        outlier_mask = np.isin(cluster_score_indices, outlier_indices)
        outlier_sample_indices = cluster_sample_indices[outlier_mask]
        normal_sample_indices = cluster_sample_indices[~outlier_mask]
        
        # 创建标签数组
        outlier_labels = np.ones(len(cluster_sample_indices))
        outlier_labels[outlier_mask] = -1
        
        cluster_outliers[cluster_label] = {
            'samples': cluster_samples,
            'indices': cluster_sample_indices,
            'outlier_labels': outlier_labels,
            'outlier_scores': cluster_scores,
            'outlier_indices': outlier_sample_indices,
            'normal_indices': normal_sample_indices
        }
        
        print(f"聚类 {cluster_label}: {len(cluster_sample_indices)} 个样本, {len(outlier_sample_indices)} 个离群点 ({len(outlier_sample_indices)/len(cluster_sample_indices):.1%})")
    
    return cluster_outliers

def cluster_outliers(cluster_outliers, preference=-50):
    """
    对所有检测到的离群点进行Affinity Propagation聚类
    
    Parameters:
    cluster_outliers: dict, 每个聚类的离群检测结果
    preference: float, AP聚类的preference参数
    
    Returns:
    outlier_clustering_results: dict, 离群点聚类结果
    """
    print(f"\n{'='*60}")
    print("对离群点进行Affinity Propagation聚类")
    print(f"{'='*60}")
    
    # 收集所有离群点
    all_outliers = []
    outlier_source_info = []  # 记录每个离群点来自哪个原始聚类
    
    for cluster_label, results in cluster_outliers.items():
        outlier_mask = results['outlier_labels'] == -1
        if np.any(outlier_mask):
            outlier_samples = results['samples'][outlier_mask]
            outlier_indices = results['outlier_indices']
            
            for i, sample in enumerate(outlier_samples):
                all_outliers.append(sample)
                outlier_source_info.append({
                    'original_cluster': cluster_label,
                    'day_index': outlier_indices[i],
                    'outlier_index': len(all_outliers) - 1
                })
    
    if len(all_outliers) == 0:
        print("未检测到任何离群点!")
        return None
    
    all_outliers = np.array(all_outliers)
    print(f"总共收集到 {len(all_outliers)} 个离群点")
    
    # 对离群点进行AP聚类
    if len(all_outliers) < 2:
        print("离群点数量太少，无法进行聚类")
        return None
    
    print(f"使用 preference={preference} 对离群点进行聚类...")
    af = AffinityPropagation(preference=preference)
    outlier_cluster_labels = af.fit_predict(all_outliers)
    
    # 聚类结果统计
    unique_labels, counts = np.unique(outlier_cluster_labels, return_counts=True)
    n_outlier_clusters = len(set(outlier_cluster_labels))
    
    print(f"离群点聚类完成!")
    print(f"  离群点聚类数量: {n_outlier_clusters}")
    
    print("\n各离群点聚类样本数量:")
    for label, count in zip(unique_labels, counts):
        print(f"  离群点聚类 {label}: {count} 个样本")
    
    # 组织结果
    outlier_clustering_results = {
        'outlier_samples': all_outliers,
        'outlier_labels': outlier_cluster_labels,
        'outlier_centers': af.cluster_centers_,
        'source_info': outlier_source_info,
        'n_clusters': n_outlier_clusters,
        'af_model': af
    }
    
    return outlier_clustering_results

def save_outlier_results(cluster_outliers, outlier_clustering_results, total_samples=366):
    """
    保存离群检测和聚类结果汇总，重新计算混合权重，并计算中心样本
    """
    print("\n正在保存离群检测结果汇总...")
    
    # 创建输出目录
    os.makedirs('out/outliers', exist_ok=True)
    
    # 1. 计算原始聚类剥离离群点后的混合权重和中心样本
    original_cluster_stats = []
    for cluster_label, results in cluster_outliers.items():
        normal_count = len(results['normal_indices'])
        
        # 计算剥离离群点后的聚类中心样本
        if normal_count > 0:
            normal_samples = results['samples'][results['outlier_labels'] == 1]
            normal_indices = results['normal_indices']
            
            # 找到距离中心最近的样本作为中心样本
            center = np.mean(normal_samples, axis=0)
            distances = np.linalg.norm(normal_samples - center, axis=1)
            center_sample_idx = np.argmin(distances)
            center_sample_day_index = normal_indices[center_sample_idx]
        else:
            center_sample_day_index = None
        
        original_cluster_stats.append({
            'cluster_label': cluster_label,
            'normal_sample_count': normal_count,
            'mixture_weight_after_outlier_removal': normal_count / total_samples,
            'center_sample_day_index': center_sample_day_index
        })
    
    original_cluster_df = pd.DataFrame(original_cluster_stats)
    original_cluster_df.to_csv('out/outliers/original_clusters_after_outlier_removal.csv', index=False)
    
    # 2. 保存离群点聚类结果和混合权重，并计算中心样本
    if outlier_clustering_results is not None:
        outlier_summary = []
        
        for i, info in enumerate(outlier_clustering_results['source_info']):
            outlier_summary.append({
                'day_index': info['day_index'],
                'original_cluster': info['original_cluster'],
                'outlier_cluster': outlier_clustering_results['outlier_labels'][i]
            })
        
        outlier_summary_df = pd.DataFrame(outlier_summary)
        outlier_summary_df.to_csv('out/outliers/outlier_summary.csv', index=False)
        
        # 计算离群点聚类的混合权重和中心样本（分母为总样本数366）
        unique_labels, counts = np.unique(outlier_clustering_results['outlier_labels'], return_counts=True)
        outlier_cluster_stats_list = []
        
        for label, count in zip(unique_labels, counts):
            # 获取该离群聚类的样本
            cluster_mask = outlier_clustering_results['outlier_labels'] == label
            cluster_samples = outlier_clustering_results['outlier_samples'][cluster_mask]
            cluster_day_indices = [outlier_clustering_results['source_info'][i]['day_index'] 
                                 for i in range(len(cluster_mask)) if cluster_mask[i]]
            
            # 计算中心样本
            center = np.mean(cluster_samples, axis=0)
            distances = np.linalg.norm(cluster_samples - center, axis=1)
            center_sample_idx = np.argmin(distances)
            center_sample_day_index = cluster_day_indices[center_sample_idx]
            
            outlier_cluster_stats_list.append({
                'outlier_cluster_label': label,
                'sample_count': count,
                'mixture_weight': count / total_samples,
                'center_sample_day_index': center_sample_day_index
            })
        
        outlier_cluster_stats = pd.DataFrame(outlier_cluster_stats_list)
        outlier_cluster_stats.to_csv('out/outliers/outlier_cluster_stats.csv', index=False)
        
        # 输出汇总信息
        print(f"\n{'='*60}")
        print("混合权重汇总 (分母为总样本数366)")
        print(f"{'='*60}")
        
        print("\n原始聚类剥离离群点后的混合权重:")
        for _, row in original_cluster_df.iterrows():
            center_info = f", 中心样本: 第{int(row['center_sample_day_index'])}天" if pd.notna(row['center_sample_day_index']) else ", 中心样本: 无"
            print(f"  聚类 {int(row['cluster_label'])}: {row['normal_sample_count']} 个样本, 权重: {row['mixture_weight_after_outlier_removal']:.4f}{center_info}")
        
        print(f"\n离群点聚类的混合权重:")
        for _, row in outlier_cluster_stats.iterrows():
            print(f"  离群聚类 {int(row['outlier_cluster_label'])}: {row['sample_count']} 个样本, 权重: {row['mixture_weight']:.4f}, 中心样本: 第{int(row['center_sample_day_index'])}天")
        
        # 验证权重之和
        total_normal_weight = original_cluster_df['mixture_weight_after_outlier_removal'].sum()
        total_outlier_weight = outlier_cluster_stats['mixture_weight'].sum()
        total_weight = total_normal_weight + total_outlier_weight
        print(f"\n权重验证:")
        print(f"  正常聚类权重之和: {total_normal_weight:.4f}")
        print(f"  离群聚类权重之和: {total_outlier_weight:.4f}")
        print(f"  总权重之和: {total_weight:.4f}")
    
    print("\n离群检测结果汇总已保存到 'out/outliers/' 目录")

def visualize_outlier_cluster_centers(outlier_clustering_results, load_df, pv_df, wind_df, font_base_size=8):
    """
    可视化离群样本簇中心样本的风光负荷曲线
    """
    if outlier_clustering_results is None:
        print("没有离群点聚类结果，跳过中心样本曲线可视化")
        return
    
    print("\n正在生成离群样本簇中心样本的风光负荷曲线...")
    
    # 创建输出目录
    os.makedirs('out/outliers', exist_ok=True)
    
    # 准备时间序列数据
    load_df['Datetime'] = pd.to_datetime(load_df['Datetime'], utc=True).dt.tz_convert(None)
    pv_df['Datetime'] = pd.to_datetime(pv_df['Datetime'], utc=True).dt.tz_convert(None)
    wind_df['Datetime'] = pd.to_datetime(wind_df['Datetime'], utc=True).dt.tz_convert(None)
    
    load_df = load_df.sort_values('Datetime').reset_index(drop=True)
    pv_df = pv_df.sort_values('Datetime').reset_index(drop=True)
    wind_df = wind_df.sort_values('Datetime').reset_index(drop=True)
    
    load_power = load_df.iloc[:, 1].values
    pv_power = pv_df.iloc[:, 1].values
    wind_power = wind_df.iloc[:, 1].values
    
    # 获取离群聚类的中心样本信息
    unique_labels, counts = np.unique(outlier_clustering_results['outlier_labels'], return_counts=True)
    
    outlier_center_info = []
    for label, count in zip(unique_labels, counts):
        # 获取该离群聚类的样本
        cluster_mask = outlier_clustering_results['outlier_labels'] == label
        cluster_samples = outlier_clustering_results['outlier_samples'][cluster_mask]
        cluster_day_indices = [outlier_clustering_results['source_info'][i]['day_index'] 
                             for i in range(len(cluster_mask)) if cluster_mask[i]]
        
        # 计算中心样本
        center = np.mean(cluster_samples, axis=0)
        distances = np.linalg.norm(cluster_samples - center, axis=1)
        center_sample_idx = np.argmin(distances)
        center_day_index = cluster_day_indices[center_sample_idx]
        
        outlier_center_info.append({
            'cluster_label': label,
            'center_day_index': center_day_index,
            'sample_count': count
        })
    
    # 创建图表 - 每个离群聚类一个子图，每个子图包含该聚类的风光负荷三条曲线
    n_clusters = len(outlier_center_info)
    
    # 根据聚类数量和基准字体大小计算字体尺寸
    font_sizes = calculate_font_sizes(n_clusters, font_base_size)
    
    # 根据聚类数量调整布局
    if n_clusters <= 2:
        fig, axes = plt.subplots(1, n_clusters, figsize=(6*n_clusters, 5))
        if n_clusters == 1:
            axes = [axes]  # 确保axes是列表
    elif n_clusters <= 4:
        fig, axes = plt.subplots(2, 2, figsize=(12, 10))
        axes = axes.flatten()
    elif n_clusters <= 6:
        fig, axes = plt.subplots(2, 3, figsize=(15, 10))
        axes = axes.flatten()
    else:
        fig, axes = plt.subplots(3, 3, figsize=(18, 15))
        axes = axes.flatten()
    
    fig.suptitle('离群聚类中心样本 - 负荷、光伏和风电功率曲线', y=0.95, fontsize=font_sizes['suptitle_fontsize'])
    
    hours = list(range(24))
    
    # 为每个离群聚类创建一个子图
    for i, info in enumerate(outlier_center_info):
        if i >= len(axes):
            break
            
        ax = axes[i]
        day_idx = info['center_day_index']
        cluster_label = info['cluster_label']
        sample_count = info['sample_count']
        
        start_idx = day_idx * 24
        end_idx = start_idx + 24
        
        # 获取该天的风光负荷数据
        daily_load = load_power[start_idx:end_idx]
        daily_pv = pv_power[start_idx:end_idx]
        daily_wind = wind_power[start_idx:end_idx]
        
        # 在同一个子图中绘制三条曲线
        ax.plot(hours, daily_load, color='#e74c3c', linewidth=2.5, marker='o', markersize=4,
                label=f'负荷功率', alpha=0.8)
        ax.plot(hours, daily_pv, color='#f39c12', linewidth=2.5, marker='s', markersize=4,
                label=f'光伏功率', alpha=0.8)
        ax.plot(hours, daily_wind, color='#3498db', linewidth=2.5, marker='^', markersize=4,
                label=f'风电功率', alpha=0.8)
        
        ax.set_title(f'离群聚类 {cluster_label} 中心样本\n(n={sample_count}, 第{day_idx}天)', fontsize=font_sizes['title_fontsize'])
        ax.set_xlabel('时间', fontsize=font_sizes['label_fontsize'])
        ax.set_ylabel('功率/MW', fontsize=font_sizes['label_fontsize'])
        ax.legend(loc='upper right', fontsize=font_sizes['legend_fontsize'])
        ax.grid(True, alpha=0.3)
        ax.set_xticks(range(0, 24, 3))
        ax.set_xticklabels([f'{h}:00' for h in range(0, 24, 3)])
        ax.set_xlim(0, 23)
        ax.tick_params(axis='both', labelsize=font_sizes['tick_fontsize'])
        
        # 添加数据范围信息
        load_range = f"负荷: {daily_load.min():.0f}-{daily_load.max():.0f} MW"
        pv_range = f"光伏: {daily_pv.min():.0f}-{daily_pv.max():.0f} MW"
        wind_range = f"风电: {daily_wind.min():.0f}-{daily_wind.max():.0f} MW"

        info_text = f"{load_range}\n{pv_range}\n{wind_range}"
        ax.text(0.02, 0.98, info_text, transform=ax.transAxes,
                verticalalignment='top', fontsize=font_sizes['info_fontsize'],
                bbox=dict(boxstyle='round', facecolor='white', alpha=0.7))
    
    # 隐藏多余的子图
    for j in range(len(outlier_center_info), len(axes)):
        axes[j].set_visible(False)
    
    plt.tight_layout(rect=[0, 0, 1, 0.93])  # 为标题留出空间
    plt.savefig('out/outliers/outlier_cluster_center_curves.png', dpi=300, bbox_inches='tight')
    
    print(f"离群样本簇中心样本曲线已保存为 'out/outliers/outlier_cluster_center_curves.png'")
    print(f"共可视化了 {len(outlier_center_info)} 个离群聚类的中心样本")
    
    # 输出中心样本详细信息
    print(f"\n离群聚类中心样本详细信息:")
    for info in outlier_center_info:
        print(f"  离群聚类 {info['cluster_label']}: 中心样本为第{info['center_day_index']}天 (该聚类共{info['sample_count']}个样本)")

def visualize_original_cluster_centers_after_outlier_removal(cluster_outliers_dict, load_df, pv_df, wind_df, font_base_size=8):
    """
    可视化剔除离群点后的原始聚类中心样本的风光负荷曲线
    """
    print("\n正在生成剔除离群点后的原始聚类中心样本的风光负荷曲线...")
    
    # 创建输出目录
    os.makedirs('out/outliers', exist_ok=True)
    
    # 准备时间序列数据
    load_df['Datetime'] = pd.to_datetime(load_df['Datetime'], utc=True).dt.tz_convert(None)
    pv_df['Datetime'] = pd.to_datetime(pv_df['Datetime'], utc=True).dt.tz_convert(None)
    wind_df['Datetime'] = pd.to_datetime(wind_df['Datetime'], utc=True).dt.tz_convert(None)
    
    load_df = load_df.sort_values('Datetime').reset_index(drop=True)
    pv_df = pv_df.sort_values('Datetime').reset_index(drop=True)
    wind_df = wind_df.sort_values('Datetime').reset_index(drop=True)
    
    load_power = load_df.iloc[:, 1].values
    pv_power = pv_df.iloc[:, 1].values
    wind_power = wind_df.iloc[:, 1].values
    
    # 获取原始聚类剔除离群点后的中心样本信息
    original_center_info = []
    for cluster_label, results in cluster_outliers_dict.items():
        normal_count = len(results['normal_indices'])
        
        # 只处理有正常样本的聚类
        if normal_count > 0:
            normal_samples = results['samples'][results['outlier_labels'] == 1]
            normal_indices = results['normal_indices']
            
            # 找到距离中心最近的样本作为中心样本
            center = np.mean(normal_samples, axis=0)
            distances = np.linalg.norm(normal_samples - center, axis=1)
            center_sample_idx = np.argmin(distances)
            center_day_index = normal_indices[center_sample_idx]
            
            original_center_info.append({
                'cluster_label': cluster_label,
                'center_day_index': center_day_index,
                'sample_count': normal_count
            })
    
    if len(original_center_info) == 0:
        print("没有正常样本的聚类，跳过原始聚类中心样本曲线可视化")
        return
    
    # 创建图表 - 每个原始聚类一个子图，每个子图包含该聚类的风光负荷三条曲线
    n_clusters = len(original_center_info)
    
    # 根据聚类数量和基准字体大小计算字体尺寸
    font_sizes = calculate_font_sizes(n_clusters, font_base_size)
    
    # 根据聚类数量调整布局
    if n_clusters <= 2:
        fig, axes = plt.subplots(1, n_clusters, figsize=(6*n_clusters, 5))
        if n_clusters == 1:
            axes = [axes]  # 确保axes是列表
    elif n_clusters <= 4:
        fig, axes = plt.subplots(2, 2, figsize=(12, 10))
        axes = axes.flatten()
    elif n_clusters <= 6:
        fig, axes = plt.subplots(2, 3, figsize=(15, 10))
        axes = axes.flatten()
    else:
        fig, axes = plt.subplots(3, 3, figsize=(18, 15))
        axes = axes.flatten()
    
    fig.suptitle('剔除离群点后的原始聚类中心样本 - 负荷、光伏和风电功率曲线', y=0.95, fontsize=font_sizes['suptitle_fontsize'])
    
    hours = list(range(24))
    
    # 为每个原始聚类创建一个子图
    for i, info in enumerate(original_center_info):
        if i >= len(axes):
            break
            
        ax = axes[i]
        day_idx = info['center_day_index']
        cluster_label = info['cluster_label']
        sample_count = info['sample_count']
        
        start_idx = day_idx * 24
        end_idx = start_idx + 24
        
        # 获取该天的风光负荷数据
        daily_load = load_power[start_idx:end_idx]
        daily_pv = pv_power[start_idx:end_idx]
        daily_wind = wind_power[start_idx:end_idx]
        
        # 在同一个子图中绘制三条曲线
        ax.plot(hours, daily_load, color='#e74c3c', linewidth=2.5, marker='o', markersize=4,
                label=f'负荷功率', alpha=0.8)
        ax.plot(hours, daily_pv, color='#f39c12', linewidth=2.5, marker='s', markersize=4,
                label=f'光伏功率', alpha=0.8)
        ax.plot(hours, daily_wind, color='#3498db', linewidth=2.5, marker='^', markersize=4,
                label=f'风电功率', alpha=0.8)
        
        ax.set_title(f'原始聚类 {cluster_label} 中心样本\n(n={sample_count}, 第{day_idx}天)', fontsize=font_sizes['title_fontsize'])
        ax.set_xlabel('时间', fontsize=font_sizes['label_fontsize'])
        ax.set_ylabel('功率/MW', fontsize=font_sizes['label_fontsize'])
        ax.legend(loc='upper right', fontsize=font_sizes['legend_fontsize'])
        ax.grid(True, alpha=0.3)
        ax.set_xticks(range(0, 24, 3))
        ax.set_xticklabels([f'{h}:00' for h in range(0, 24, 3)])
        ax.set_xlim(0, 23)
        ax.tick_params(axis='both', labelsize=font_sizes['tick_fontsize'])
        
        # 添加数据范围信息
        load_range = f"负荷: {daily_load.min():.0f}-{daily_load.max():.0f} MW"
        pv_range = f"光伏: {daily_pv.min():.0f}-{daily_pv.max():.0f} MW"
        wind_range = f"风电: {daily_wind.min():.0f}-{daily_wind.max():.0f} MW"
        
        info_text = f"{load_range}\n{pv_range}\n{wind_range}"
        ax.text(0.02, 0.98, info_text, transform=ax.transAxes,
                verticalalignment='top', fontsize=font_sizes['info_fontsize'],
                bbox=dict(boxstyle='round', facecolor='white', alpha=0.7))
    
    # 隐藏多余的子图
    for j in range(len(original_center_info), len(axes)):
        axes[j].set_visible(False)
    
    plt.tight_layout(rect=[0, 0, 1, 0.93])  # 为标题留出空间
    plt.savefig('out/outliers/original_after_center_curves.png', dpi=300, bbox_inches='tight')
    
    print(f"原始聚类中心样本曲线已保存为 'out/outliers/original_after_center_curves.png'")
    print(f"共可视化了 {len(original_center_info)} 个原始聚类的中心样本")
    
    # 输出中心样本详细信息
    print(f"\n原始聚类中心样本详细信息:")
    for info in original_center_info:
        print(f"  原始聚类 {info['cluster_label']}: 中心样本为第{info['center_day_index']}天 (剔除离群点后该聚类共{info['sample_count']}个样本)")

def visualize_outlier_results(data, cluster_outliers, outlier_clustering_results, total_samples=366):
    """
    可视化离群检测结果，重点展示混合权重
    """
    print("\n正在生成可视化图表...")
    
    # 创建输出目录
    os.makedirs('out/outliers', exist_ok=True)
    
    # 1. 计算原始聚类剥离离群点后的统计信息
    original_stats = []
    for cluster_label, results in cluster_outliers.items():
        normal_count = len(results['normal_indices'])
        outlier_count = len(results['outlier_indices'])
        original_stats.append({
            'cluster_label': cluster_label,
            'normal_count': normal_count,
            'outlier_count': outlier_count,
            'mixture_weight_after_removal': normal_count / total_samples
        })
    
    # 2. 计算离群点聚类统计信息
    outlier_stats = []
    if outlier_clustering_results is not None:
        unique_labels, counts = np.unique(outlier_clustering_results['outlier_labels'], return_counts=True)
        for label, count in zip(unique_labels, counts):
            outlier_stats.append({
                'outlier_cluster_label': label,
                'count': count,
                'mixture_weight': count / total_samples
            })
    
    # 创建可视化图表
    fig, ((ax1, ax2), (ax3, ax4)) = plt.subplots(2, 2, figsize=(8, 5))
    fig.suptitle('离群检测结果 - 混合权重分析')
    
    # 定义颜色方案
    colors_normal = ['#1f77b4', '#ff7f0e', '#2ca02c', '#d62728', '#9467bd', '#8c564b', '#e377c2', '#7f7f7f']
    colors_outlier = ['#ff6b6b', '#ff8e53', '#ff6b9d', '#c44569', '#f8b500', '#ff3838', '#ff9ff3', '#f368e0']
    
    # 图1: 原始聚类剥离离群点后的混合权重分布
    original_labels = [f'Cluster {int(stat["cluster_label"])}' for stat in original_stats]
    original_weights = [stat['mixture_weight_after_removal'] for stat in original_stats]
    
    bars1 = ax1.bar(original_labels, original_weights, 
                    color=[colors_normal[i % len(colors_normal)] for i in range(len(original_labels))], 
                    alpha=0.8, edgecolor='black', linewidth=0.5)
    ax1.set_title('正常聚类混合权重 (剔除离群点后)')
    ax1.set_xlabel('聚类标签')
    ax1.set_ylabel('混合权重')
    ax1.tick_params(axis='x', rotation=45)
    ax1.grid(True, alpha=0.3)
    
    # 在柱状图上添加数值标签
    for bar, weight in zip(bars1, original_weights):
        ax1.text(bar.get_x() + bar.get_width()/2, bar.get_height() + 0.002,
                f'{weight:.3f}', ha='center', va='bottom')
    
    # 图2: 离群点聚类的混合权重分布
    if outlier_stats:
        outlier_labels = [f'离群聚类 {int(stat["outlier_cluster_label"])}' for stat in outlier_stats]
        outlier_weights = [stat['mixture_weight'] for stat in outlier_stats]
        
        bars2 = ax2.bar(outlier_labels, outlier_weights, 
                        color=[colors_outlier[i % len(colors_outlier)] for i in range(len(outlier_labels))], 
                        alpha=0.8, edgecolor='black', linewidth=0.5)
        ax2.set_title('离群聚类混合权重')
        ax2.set_xlabel('离群聚类标签')
        ax2.set_ylabel('混合权重')
        ax2.tick_params(axis='x', rotation=45)
        ax2.grid(True, alpha=0.3)
        
        # 在柱状图上添加数值标签
        for bar, weight in zip(bars2, outlier_weights):
            ax2.text(bar.get_x() + bar.get_width()/2, bar.get_height() + 0.001,
                    f'{weight:.3f}', ha='center', va='bottom')
    else:
        ax2.text(0.5, 0.5, '未发现离群聚类', ha='center', va='center', 
                transform=ax2.transAxes, style='italic')
        ax2.set_title('离群聚类混合权重')
        ax2.grid(True, alpha=0.3)
    
    # 图3: 离群点分数分布可视化
    all_outlier_scores = []
    all_cluster_labels_for_scores = []
    
    for cluster_label, results in cluster_outliers.items():
        outlier_mask = results['outlier_labels'] == -1
        if np.any(outlier_mask):
            outlier_scores = results['outlier_scores'][outlier_mask]
            all_outlier_scores.extend(outlier_scores)
            all_cluster_labels_for_scores.extend([f'C{cluster_label}'] * len(outlier_scores))
    
    if len(all_outlier_scores) > 0:
        # 创建直方图显示离群点分数分布
        ax3.hist(all_outlier_scores, bins=15, alpha=0.7, color='#ff6b6b', 
                edgecolor='black', linewidth=0.5)
        ax3.axvline(np.mean(all_outlier_scores), color='#2c3e50', linestyle='--', 
                   linewidth=2, label=f'均值: {np.mean(all_outlier_scores):.3f}')
        ax3.axvline(np.median(all_outlier_scores), color='#e67e22', linestyle=':', 
                   linewidth=2, label=f'中位数: {np.median(all_outlier_scores):.3f}')
        ax3.set_title('离群点分数分布')
        ax3.set_xlabel('离群点分数')
        ax3.set_ylabel('频次')
        ax3.legend()
        ax3.grid(True, alpha=0.3)
        
        # 添加统计信息文本
        min_score = np.min(all_outlier_scores)
        max_score = np.max(all_outlier_scores)
        mean_score = np.mean(all_outlier_scores)
        std_score = np.std(all_outlier_scores)
        
        stats_text = f'计数: {len(all_outlier_scores)}\n均值: {mean_score:.3f}\n标准差: {std_score:.3f}\n最小值: {min_score:.3f}\n最大值: {max_score:.3f}'
        ax3.text(0.02, 0.98, stats_text, transform=ax3.transAxes,
                verticalalignment='top', bbox=dict(boxstyle='round', facecolor='wheat', alpha=0.5))
        
        # 添加解释文本
        if mean_score > -1.5:  # LOF分数接近-1表示相对正常
            interpretation = "分数接近-1:\n聚类质量良好\n(仅轻微离群值)"
            ax3.text(0.98, 0.98, interpretation, transform=ax3.transAxes,
                    verticalalignment='top', horizontalalignment='right',
                    bbox=dict(boxstyle='round', facecolor='lightgreen', alpha=0.7))
    else:
        ax3.text(0.5, 0.5, '未检测到离群点', ha='center', va='center', 
                transform=ax3.transAxes, style='italic')
        ax3.set_title('离群点分数分布')
        ax3.grid(True, alpha=0.3)
    
    # 图4: 各聚类离群点分数箱线图对比
    cluster_outlier_scores = []
    cluster_labels_for_box = []
    
    for cluster_label, results in cluster_outliers.items():
        outlier_mask = results['outlier_labels'] == -1
        if np.any(outlier_mask):
            outlier_scores = results['outlier_scores'][outlier_mask]
            cluster_outlier_scores.append(outlier_scores)
            cluster_labels_for_box.append(f'C{cluster_label}')
    
    if len(cluster_outlier_scores) > 0:
        # 创建箱线图 - 使用positions参数避免ragged array警告
        positions = list(range(1, len(cluster_outlier_scores) + 1))
        box_plot = ax4.boxplot(cluster_outlier_scores, positions=positions,
                              patch_artist=True, notch=True)
        
        # 为每个箱子设置不同的颜色
        for i, patch in enumerate(box_plot['boxes']):
            patch.set_facecolor(colors_outlier[i % len(colors_outlier)])
            patch.set_alpha(0.7)
        
        ax4.set_title('各原始聚类的离群点分数')
        ax4.set_xlabel('原始聚类')
        ax4.set_ylabel('离群点分数')
        ax4.set_xticks(positions)
        ax4.set_xticklabels(cluster_labels_for_box)
        ax4.grid(True, alpha=0.3)
        
        # 添加样本数量标注
        for i, scores in enumerate(cluster_outlier_scores):
            if len(scores) > 0:  # 确保有数据
                ax4.text(positions[i], np.max(scores), f'n={len(scores)}', 
                        ha='center', va='bottom')
    else:
        # 如果没有离群点，显示样本分布统计
        categories = ['正常样本', '离群样本']
        total_normal = sum([stat['normal_count'] for stat in original_stats])
        total_outlier = sum([stat['outlier_count'] for stat in original_stats])
        counts = [total_normal, total_outlier]
        bar_colors = ['#2ecc71', '#e74c3c']  # 绿色和红色
        
        bars4 = ax4.bar(categories, counts, color=bar_colors, alpha=0.8, 
                        edgecolor='black', linewidth=0.5)
        ax4.set_title('样本分布统计')
        ax4.set_ylabel('样本数量')
        ax4.grid(True, alpha=0.3)
        
        # 在柱状图上添加数值和百分比标签
        for bar, count in zip(bars4, counts):
            percentage = count / total_samples * 100
            ax4.text(bar.get_x() + bar.get_width()/2, bar.get_height() + 8,
                    f'{count}\n({percentage:.1f}%)', ha='center', va='bottom')
        
        # 设置y轴上限，为标签留出空间
        ax4.set_ylim(0, max(counts) * 1.25)
    
    plt.tight_layout()
    plt.savefig('out/outliers/outlier_analysis_visualization.png', dpi=300, bbox_inches='tight')
    
    # 计算总的正常和离群样本数
    total_normal = sum([stat['normal_count'] for stat in original_stats])
    total_outlier = sum([stat['outlier_count'] for stat in original_stats])
    
    # 输出统计摘要
    print(f"\n{'='*60}")
    print("可视化统计摘要")
    print(f"{'='*60}")
    print(f"总样本数: {total_samples}")
    print(f"正常样本: {total_normal} ({total_normal/total_samples*100:.1f}%)")
    print(f"离群样本: {total_outlier} ({total_outlier/total_samples*100:.1f}%)")
    print(f"原始聚类数: {len(original_stats)}")
    print(f"离群聚类数: {len(outlier_stats) if outlier_stats else 0}")
    
    # 分析离群点分数质量
    if len(all_outlier_scores) > 0:
        mean_outlier_score = np.mean(all_outlier_scores)
        print(f"\n{'='*60}")
        print("聚类质量分析")
        print(f"{'='*60}")
        print(f"平均离群点分数: {mean_outlier_score:.3f}")
        
        if mean_outlier_score > -1.5:
            print("✓ 离群点分数接近-1，表明:")
            print("  - 原始聚类质量很好")
            print("  - 聚类内样本同质性高") 
            print("  - 检测到的是轻微异常，非严重异常值")
            print("  - Affinity Propagation聚类效果优秀")
        elif mean_outlier_score > -2.0:
            print("△ 离群点分数适中，表明:")
            print("  - 聚类质量良好")
            print("  - 存在一些明显的异常样本")
        else:
            print("⚠ 离群点分数较低，表明:")
            print("  - 存在明显的异常值")
            print("  - 可能需要进一步调查异常原因")
    
    print("\n可视化图表已保存为 'out/outliers/outlier_analysis_visualization.png'")

def main():
    """
    主函数 - 用户交互界面
    """
    print("="*70)
    print("聚类结果离群检测分析")
    print("支持手动调整检测阈值和方法")
    print("="*70)
    
    # 1. 加载数据
    clustering_results, cluster_stats, load_df, pv_df, wind_df = load_clustering_results()
    if clustering_results is None:
        return
    
    # 2. 准备原始数据
    samples, n_days = prepare_original_data(load_df, pv_df, wind_df)
    
    # 3. 用户交互设置参数
    print(f"\n{'='*50}")
    print("参数设置")
    print(f"{'='*50}")
    
    # 选择检测方法
    print("可用的离群检测方法:")
    print("1. isolation_forest (隔离森林)")
    print("2. local_outlier_factor (局部离群因子)")
    
    method_choice = input("请选择检测方法 (1 或 2，默认1): ").strip()
    if method_choice == '2':
        method = 'local_outlier_factor'
    else:
        method = 'isolation_forest'
    
    # 设置离群点阈值
    contamination_input = input("请输入离群点比例阈值 (0.05-0.5，默认0.1): ").strip()
    try:
        contamination = float(contamination_input)
        if not (0.05 <= contamination <= 0.5):
            print("阈值超出范围，使用默认值 0.1")
            contamination = 0.1
    except:
        contamination = 0.1
    
    # 设置离群点聚类的preference参数
    preference_input = input("请输入离群点聚类的preference参数 (默认-50): ").strip()
    try:
        preference = float(preference_input)
    except:
        preference = -50
    
    # 设置图表字体基准大小
    font_base_input = input("请输入图表字体基准大小 (默认8): ").strip()
    try:
        font_base_size = float(font_base_input)
        if font_base_size < 4 or font_base_size > 20:
            print("字体大小超出合理范围(4-20)，使用默认值 8")
            font_base_size = 8
    except:
        font_base_size = 8
    
    print(f"\n使用设置:")
    print(f"  检测方法: {method}")
    print(f"  离群点阈值: {contamination}")
    print(f"  聚类preference: {preference}")
    print(f"  图表字体基准大小: {font_base_size}")
    
    # 4. 执行离群检测
    cluster_outliers_dict = detect_outliers_by_cluster(
        samples, clustering_results, cluster_stats, 
        contamination=contamination, method=method
    )
    
    # 5. 对离群点进行聚类
    outlier_clustering_results = cluster_outliers(cluster_outliers_dict, preference=preference)
    
    # 6. 保存结果
    save_outlier_results(cluster_outliers_dict, outlier_clustering_results, total_samples=n_days)
    
    # 7. 可视化结果
    visualize_outlier_results(samples, cluster_outliers_dict, outlier_clustering_results, total_samples=n_days)
    
    # 8. 可视化离群样本簇中心样本的风光负荷曲线
    visualize_outlier_cluster_centers(outlier_clustering_results, load_df, pv_df, wind_df, font_base_size)
    
    # 8.5. 可视化剔除离群点后的原始聚类中心样本的风光负荷曲线
    visualize_original_cluster_centers_after_outlier_removal(cluster_outliers_dict, load_df, pv_df, wind_df, font_base_size)
    
    # 9. 输出汇总信息
    print(f"\n{'='*70}")
    print("离群检测分析完成!")
    print(f"{'='*70}")
    
    total_outliers = sum(len(results['outlier_indices']) for results in cluster_outliers_dict.values())
    print(f"总样本数: {n_days}")
    print(f"总离群点数: {total_outliers}")
    print(f"总离群点比例: {total_outliers / n_days:.3f}")
    
    if outlier_clustering_results is not None:
        print(f"离群点聚类数: {outlier_clustering_results['n_clusters']}")
    
    print("\n结果文件保存在 'out/outliers/' 目录中")

if __name__ == "__main__":
    main()
