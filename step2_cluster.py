"""
步骤 2 —— 典型日聚类。

基于步骤 1 输出的规范化时序数据，使用 Affinity Propagation 聚类来提取代表性的
日负荷／光伏／风电典型曲线。聚类流程沿用了旧版 ``deprecated/clusting.py`` 的思路，
但在数据接口、输出结构以及可视化展示方面进行了全面改进。

所有聚类成果写入 ``data/step2_cluster/{timestamp}``，包括：

* ``cluster_assignments.csv`` —— 每个日样本对应的簇标签及类别（典型日/离群日）。
* ``cluster_summary.csv`` —— 聚类摘要：样本数量、混合权重、峰值指标、中心日等。
* ``cluster_profiles.csv`` —— 每个簇的平均 24 小时出力曲线。
* ``cluster_center_day_{label}.csv`` —— 该簇中心日的原始 24 小时数据。
* ``cluster_average_day_{label}.csv`` —— 该簇平均 24 小时曲线。
* ``cluster_visualization.png`` —— 聚类概览可视化（中文标签、中文字体）。

代码内部的打印、注释、图表文案均使用中文，方便团队阅读与复现。
"""

from __future__ import annotations

from dataclasses import dataclass
from datetime import datetime
from pathlib import Path
from typing import Dict, Iterable, List, Tuple

import matplotlib.pyplot as plt
import numpy as np
import pandas as pd
from sklearn.cluster import AffinityPropagation
from sklearn.preprocessing import StandardScaler


# --- 全局配置 ----------------------------------------------------------------------

PROJECT_ROOT = Path(__file__).parent
STEP1_DATA_DIR = PROJECT_ROOT / "data" / "step1_preprocess"
STEP2_OUTPUT_ROOT = PROJECT_ROOT / "data" / "step2_cluster"
MATPLOTLIB_STYLE = PROJECT_ROOT / "matplotlib_styles" / "sci_large_12px.mplstyle"

# Affinity Propagation 的 preference 参数，绝对值越大簇数量越多
DEFAULT_PREFERENCE = -700
RANDOM_STATE = 0

# 极端日识别参数
NUM_EXTREME_DAYS = 2  # 要识别的极端日数量（最高峰、最低谷等）


# --- 数据结构定义 ------------------------------------------------------------------

@dataclass
class DailySample:
	day_index: int
	date: pd.Timestamp
	profile_matrix: np.ndarray  # 24 小时 × 3 列（负荷 / 光伏 / 风电）

	@property
	def flattened(self) -> np.ndarray:
		return self.profile_matrix.reshape(-1)


# --- 工具函数 ----------------------------------------------------------------------

def _find_latest_file(directory: Path, pattern: str) -> Path:
	candidates = sorted(directory.glob(pattern))
	if not candidates:
		raise FileNotFoundError(f"在目录 {directory} 中未找到匹配 '{pattern}' 的文件")
	return max(candidates, key=lambda path: path.stat().st_mtime)


def _load_preprocessed_timeseries() -> pd.DataFrame:
	csv_path = _find_latest_file(STEP1_DATA_DIR, "step1_timeseriesData_*.csv")
	print(f"使用时序数据文件：{csv_path}")
	df = pd.read_csv(csv_path, parse_dates=["Datetime"])
	expected_columns = {"day_index", "hour", "load_mw", "pv_mw", "wind_mw"}
	missing = expected_columns - set(df.columns)
	if missing:
		raise ValueError(f"时序数据缺少必要列：{sorted(missing)}")
	df.sort_values(["day_index", "hour"], inplace=True)
	return df


def _group_daily_samples(df: pd.DataFrame) -> List[DailySample]:
	samples: List[DailySample] = []
	grouped = df.groupby(["day_index", df["Datetime"].dt.date], sort=True)
	for (day_index, date), group in grouped:
		if len(group) != 24:
			print(f"警告：day_index={day_index} 只有 {len(group)} 个小时数据，跳过该日")
			continue
		matrix = group[["load_mw", "pv_mw", "wind_mw"]].to_numpy()
		samples.append(
			DailySample(
				day_index=int(day_index),
				date=pd.to_datetime(date),
				profile_matrix=matrix,
			)
		)
	if not samples:
		raise ValueError("未找到完整的 24 小时日样本")
	print(f"成功构建 {len(samples)} 个完整日样本")
	return samples


def _standardize_samples(samples: Iterable[DailySample]) -> Tuple[np.ndarray, StandardScaler]:
	mat = np.vstack([sample.flattened for sample in samples])
	scaler = StandardScaler()
	mat_std = scaler.fit_transform(mat)
	print("已完成 Z-score 标准化")
	return mat_std, scaler


def _run_affinity_propagation(samples_std: np.ndarray) -> Tuple[np.ndarray, np.ndarray, np.ndarray]:
	model = AffinityPropagation(preference=DEFAULT_PREFERENCE, random_state=RANDOM_STATE)
	cluster_labels = model.fit_predict(samples_std)
	centers = model.cluster_centers_
	center_indices = model.cluster_centers_indices_
	print("Affinity Propagation 聚类完成")
	print(f"聚类数量：{len(center_indices)}")
	noise = np.count_nonzero(cluster_labels == -1)
	if noise:
		print(f"噪声样本数量：{noise}")
	return cluster_labels, centers, center_indices


def _identify_extreme_days(samples: List[DailySample]) -> List[int]:
	"""
	识别极端日样本索引。
	
	识别策略：
	1. 最高峰荷日（max load）
	2. 最低负荷日（min load）
	3. 最高可再生能源出力日（max pv + wind）
	4. 最低可再生能源出力日（min pv + wind）
	
	返回：
		极端日样本索引列表
	"""
	n = len(samples)
	metrics = []
	
	for i, sample in enumerate(samples):
		load = sample.profile_matrix[:, 0]
		pv = sample.profile_matrix[:, 1]
		wind = sample.profile_matrix[:, 2]
		
		metrics.append({
			'index': i,
			'day_index': sample.day_index,
			'peak_load': load.max(),
			'min_load': load.min(),
			'total_renewable': (pv + wind).sum(),
			'peak_renewable': (pv + wind).max(),
		})
	
	df_metrics = pd.DataFrame(metrics)
	
	extreme_indices = set()
	
	# 1. 最高峰荷日
	idx_max_peak = df_metrics['peak_load'].idxmax()
	extreme_indices.add(df_metrics.loc[idx_max_peak, 'index'])
	print(f"极端日 1：最高峰荷日 - Day {df_metrics.loc[idx_max_peak, 'day_index']} "
	      f"(峰荷 {df_metrics.loc[idx_max_peak, 'peak_load']:.0f} MW)")
	
	# 2. 最低负荷日
	idx_min_load = df_metrics['min_load'].idxmin()
	extreme_indices.add(df_metrics.loc[idx_min_load, 'index'])
	print(f"极端日 2：最低负荷日 - Day {df_metrics.loc[idx_min_load, 'day_index']} "
	      f"(最低负荷 {df_metrics.loc[idx_min_load, 'min_load']:.0f} MW)")
	
	# 3. 最高可再生能源总量日
	idx_max_renewable = df_metrics['total_renewable'].idxmax()
	if df_metrics.loc[idx_max_renewable, 'index'] not in extreme_indices:
		extreme_indices.add(df_metrics.loc[idx_max_renewable, 'index'])
		print(f"极端日 3：最高可再生能源日 - Day {df_metrics.loc[idx_max_renewable, 'day_index']} "
		      f"(总量 {df_metrics.loc[idx_max_renewable, 'total_renewable']:.0f} MWh)")
	
	# 4. 最低可再生能源总量日
	idx_min_renewable = df_metrics['total_renewable'].idxmin()
	if df_metrics.loc[idx_min_renewable, 'index'] not in extreme_indices:
		extreme_indices.add(df_metrics.loc[idx_min_renewable, 'index'])
		print(f"极端日 4：最低可再生能源日 - Day {df_metrics.loc[idx_min_renewable, 'day_index']} "
		      f"(总量 {df_metrics.loc[idx_min_renewable, 'total_renewable']:.0f} MWh)")
	
	return sorted(extreme_indices)


def _cluster_with_extreme_days(
	samples: List[DailySample],
	samples_std: np.ndarray,
) -> Tuple[np.ndarray, List[int]]:
	"""
	分层聚类：先识别极端日作为强制中心，再对剩余样本聚类。
	
	返回：
		cluster_labels: 每个样本的簇标签
		center_indices: 所有簇中心的样本索引
	"""
	print("\n" + "=" * 60)
	print("Step 2.1: 识别极端日")
	print("=" * 60)
	
	extreme_indices = _identify_extreme_days(samples)
	n_extreme = len(extreme_indices)
	print(f"\n共识别 {n_extreme} 个极端日，它们将被强制作为簇中心")
	
	# 初始化标签：-1 表示未分配
	n_samples = len(samples)
	cluster_labels = np.full(n_samples, -1, dtype=int)
	
	# 极端日各自成为一个簇
	for cluster_id, extreme_idx in enumerate(extreme_indices):
		cluster_labels[extreme_idx] = cluster_id
	
	print("\n" + "=" * 60)
	print("Step 2.2: 对剩余样本进行 Affinity Propagation 聚类")
	print("=" * 60)
	
	# 找出非极端日样本
	all_indices = set(range(n_samples))
	extreme_set = set(extreme_indices)
	remaining_indices = sorted(all_indices - extreme_set)
	
	if len(remaining_indices) > 0:
		remaining_std = samples_std[remaining_indices]
		
		# 对剩余样本聚类
		model = AffinityPropagation(preference=DEFAULT_PREFERENCE, random_state=RANDOM_STATE)
		remaining_labels = model.fit_predict(remaining_std)
		remaining_center_indices_local = model.cluster_centers_indices_
		
		# 将剩余样本的簇标签偏移，避免与极端日簇标签冲突
		remaining_labels_offset = remaining_labels + n_extreme
		
		# 更新标签
		for i, original_idx in enumerate(remaining_indices):
			cluster_labels[original_idx] = remaining_labels_offset[i]
		
		# 获取剩余样本中的簇中心（全局索引）
		remaining_center_indices_global = [
			remaining_indices[local_idx] for local_idx in remaining_center_indices_local
		]
		
		print(f"剩余 {len(remaining_indices)} 个样本聚类完成")
		print(f"生成 {len(remaining_center_indices_local)} 个新簇")
		
		# 合并所有中心索引
		all_center_indices = extreme_indices + remaining_center_indices_global
	else:
		all_center_indices = extreme_indices
	
	print(f"\n总簇数：{len(all_center_indices)} (极端日 {n_extreme} + 常规簇 {len(all_center_indices) - n_extreme})")
	
	return cluster_labels, all_center_indices


def _create_output_directory() -> Path:
	STEP2_OUTPUT_ROOT.mkdir(parents=True, exist_ok=True)
	timestamp = datetime.now().strftime("%Y%m%d_%H%M%S")
	out_dir = STEP2_OUTPUT_ROOT / f"step2_cluster_{timestamp}"
	out_dir.mkdir(parents=True, exist_ok=True)
	return out_dir


def _build_cluster_summary(
	samples: List[DailySample],
	labels: np.ndarray,
	center_indices: np.ndarray,
) -> pd.DataFrame:
	df_summary_rows: List[Dict[str, object]] = []
	unique_labels, counts = np.unique(labels, return_counts=True)
	total = counts.sum()

	positive_labels = np.array(sorted(l for l in unique_labels if l >= 0))
	center_lookup = {label: int(center_indices[i]) for i, label in enumerate(positive_labels)}

	for label, count in zip(unique_labels, counts):
		is_noise = label == -1
		mixture = count / total
		if is_noise:
			center_sample = None
		else:
			center_idx = center_lookup.get(label, -1)
			center_sample = samples[center_idx] if center_idx >= 0 else None

		is_outlier = bool(is_noise or count == 1)
		category = "离群日" if is_outlier else "典型日"

		df_summary_rows.append(
			{
				"cluster_label": int(label),
				"sample_count": int(count),
				"mixture_weight": float(mixture),
				"is_outlier": is_outlier,
				"category": category,
				"center_sample_index": center_lookup.get(label, -1) if not is_noise else -1,
				"center_day_index": center_sample.day_index if center_sample else None,
				"center_date": center_sample.date.date() if center_sample else None,
			}
		)

	df_summary = pd.DataFrame(df_summary_rows).sort_values("cluster_label").reset_index(drop=True)
	return df_summary


def _build_cluster_profiles(
	samples: List[DailySample],
	labels: np.ndarray,
	summary: pd.DataFrame,
) -> pd.DataFrame:
	hours = np.arange(24)
	records: List[Dict[str, object]] = []
	for _, row in summary.iterrows():
		label = row["cluster_label"]
		mask = labels == label
		if not mask.any():
			continue
		matrices = np.stack([samples[i].profile_matrix for i in np.where(mask)[0]])
		avg_matrix = matrices.mean(axis=0)
		peak_load = avg_matrix[:, 0].max()
		peak_pv = avg_matrix[:, 1].max()
		peak_wind = avg_matrix[:, 2].max()
		load_range = avg_matrix[:, 0].max() - avg_matrix[:, 0].min()
		for hour in hours:
			records.append(
				{
					"cluster_label": label,
					"hour": int(hour),
					"avg_load_mw": avg_matrix[hour, 0],
					"avg_pv_mw": avg_matrix[hour, 1],
					"avg_wind_mw": avg_matrix[hour, 2],
				}
			)
		summary.loc[summary["cluster_label"] == label, "peak_load_mw"] = peak_load
		summary.loc[summary["cluster_label"] == label, "peak_pv_mw"] = peak_pv
		summary.loc[summary["cluster_label"] == label, "peak_wind_mw"] = peak_wind
		summary.loc[summary["cluster_label"] == label, "load_peak_to_valley"] = load_range
	return pd.DataFrame(records), summary


def _save_cluster_days(
	samples: List[DailySample],
	labels: np.ndarray,
	summary: pd.DataFrame,
	output_dir: Path,
) -> None:
	for _, row in summary.iterrows():
		label = int(row["cluster_label"])
		mask = labels == label
		if not mask.any():
			continue
		matrices = np.stack([samples[i].profile_matrix for i in np.where(mask)[0]])
		avg_matrix = matrices.mean(axis=0)
		hours = np.arange(24)
		avg_df = pd.DataFrame(
			{
				"hour": hours,
				"avg_load_mw": avg_matrix[:, 0],
				"avg_pv_mw": avg_matrix[:, 1],
				"avg_wind_mw": avg_matrix[:, 2],
			}
		)
		avg_df.to_csv(output_dir / f"cluster_average_day_{label:02d}.csv", index=False)

		center_idx = int(row["center_sample_index"])
		if center_idx >= 0:
			center_sample = samples[center_idx]
			center_df = pd.DataFrame(
				{
					"hour": hours,
					"load_mw": center_sample.profile_matrix[:, 0],
					"pv_mw": center_sample.profile_matrix[:, 1],
					"wind_mw": center_sample.profile_matrix[:, 2],
				}
			)
			center_df.to_csv(output_dir / f"cluster_center_day_{label:02d}.csv", index=False)


def _save_core_outputs(
	samples: List[DailySample],
	labels: np.ndarray,
	summary: pd.DataFrame,
	profiles: pd.DataFrame,
	output_dir: Path,
) -> None:
	outlier_labels = set(summary.loc[summary["is_outlier"], "cluster_label"].tolist())
	assignments_df = pd.DataFrame(
		{
			"day_index": [sample.day_index for sample in samples],
			"date": [sample.date.date() for sample in samples],
			"cluster_label": labels,
			"is_outlier": [label in outlier_labels for label in labels],
		}
	)
	assignments_df["category"] = assignments_df["is_outlier"].map({True: "离群日", False: "典型日"})
	assignments_df.sort_values(["date"], inplace=True)
	assignments_df.to_csv(output_dir / "cluster_assignments.csv", index=False)

	summary.to_csv(output_dir / "cluster_summary.csv", index=False)
	profiles.to_csv(output_dir / "cluster_profiles.csv", index=False)


def _plot_cluster_overview(
	summary: pd.DataFrame,
	profiles: pd.DataFrame,
	output_dir: Path,
) -> None:
	if MATPLOTLIB_STYLE.exists():
		plt.style.use(str(MATPLOTLIB_STYLE))

	fig, axes = plt.subplots(2, 2, figsize=(12, 8))
	fig.suptitle("Affinity Propagation 典型日聚类概览", fontsize=12)

	# 样本数量柱状图
	ax = axes[0, 0]
	ax.bar(summary["cluster_label"], summary["sample_count"], color="#4C72B0")
	ax.set_title("各簇样本数量与权重")
	ax.set_xlabel("簇标签")
	ax.set_ylabel("样本数量")
	for x, count, weight in zip(summary["cluster_label"], summary["sample_count"], summary["mixture_weight"]):
		ax.text(x, count + 0.5, f"{count} ({weight:.1%})", ha="center", va="bottom", fontsize=8)

	# 峰值指标表格
	ax = axes[0, 1]
	table_data = summary[[
		"cluster_label",
		"sample_count",
		"mixture_weight",
		"peak_load_mw",
		"peak_pv_mw",
		"peak_wind_mw",
		"load_peak_to_valley",
	]].copy()
	table_data["mixture_weight"] = table_data["mixture_weight"].apply(lambda x: f"{x:.1%}")
	table_data["peak_load_mw"] = table_data["peak_load_mw"].apply(lambda x: f"{x:.0f}" if pd.notna(x) else "-")
	table_data["peak_pv_mw"] = table_data["peak_pv_mw"].apply(lambda x: f"{x:.0f}" if pd.notna(x) else "-")
	table_data["peak_wind_mw"] = table_data["peak_wind_mw"].apply(lambda x: f"{x:.0f}" if pd.notna(x) else "-")
	table_data["load_peak_to_valley"] = table_data["load_peak_to_valley"].apply(
		lambda x: f"{x:.0f}" if pd.notna(x) else "-"
	)
	ax.axis("off")
	table = ax.table(
		cellText=table_data.values,
		colLabels=[
			"簇标签",
			"样本数",
			"混合权重",
			"负荷峰值",
			"光伏峰值",
			"风电峰值",
			"负荷峰谷差",
		],
		loc="center",
	)
	table.auto_set_font_size(False)
	table.set_fontsize(8)
	table.scale(1, 1.4)

	# 平均负荷曲线
	ax = axes[1, 0]
	for label in summary["cluster_label"]:
		avg_curve = profiles.loc[profiles["cluster_label"] == label, ["hour", "avg_load_mw"]]
		ax.plot(
			avg_curve["hour"],
			avg_curve["avg_load_mw"],
			label=f"簇 {label}（{summary.loc[summary['cluster_label'] == label, 'mixture_weight'].iloc[0]:.1%}）",
		)
	ax.set_title("各簇平均负荷曲线")
	ax.set_xlabel("小时")
	ax.set_ylabel("负荷功率 (MW)")
	ax.legend(fontsize=8)

	# 光伏-风电峰值散点图
	ax = axes[1, 1]
	ax.scatter(
		summary["peak_pv_mw"],
		summary["peak_wind_mw"],
		s=summary["mixture_weight"] * 800 + 20,
		c=summary["cluster_label"],
		cmap="tab20",
	)
	for _, row in summary.iterrows():
		ax.text(
			row["peak_pv_mw"],
			row["peak_wind_mw"],
			f"簇 {int(row['cluster_label'])}",
			fontsize=8,
			ha="center",
			va="bottom",
		)
	ax.set_title("各簇光伏峰值 vs 风电峰值")
	ax.set_xlabel("光伏峰值 (MW)")
	ax.set_ylabel("风电峰值 (MW)")

	fig.tight_layout(rect=[0, 0, 1, 0.96])
	fig.savefig(output_dir / "cluster_visualization.png", dpi=300)
	plt.close(fig)


def main() -> None:
	print("=" * 60)
	print("典型日聚类分析 (Step 2)")
	print("使用 Affinity Propagation + 极端日强制识别")
	print("=" * 60)

	df = _load_preprocessed_timeseries()
	samples = _group_daily_samples(df)
	samples_std, _ = _standardize_samples(samples)
	
	# 使用新的分层聚类方法（极端日 + AP）
	labels, center_indices = _cluster_with_extreme_days(samples, samples_std)

	output_dir = _create_output_directory()
	print(f"\n输出目录：{output_dir}")

	summary = _build_cluster_summary(samples, labels, np.array(center_indices))
	profiles, summary = _build_cluster_profiles(samples, labels, summary)

	_save_core_outputs(samples, labels, summary, profiles, output_dir)
	_save_cluster_days(samples, labels, summary, output_dir)
	_plot_cluster_overview(summary, profiles, output_dir)

	print("\n聚类完成，主要结果包括：")
	print(f"  - {output_dir / 'cluster_assignments.csv'}")
	print(f"  - {output_dir / 'cluster_summary.csv'}")
	print(f"  - {output_dir / 'cluster_profiles.csv'}")
	print(f"  - 可视化图：{output_dir / 'cluster_visualization.png'}")
	print("\n注意：前几个簇（cluster_label 0, 1, ...）为识别的极端日，")
	print("      它们被强制作为簇中心以确保极端工况被典型日覆盖。")
	print("可在下一步的调度或投资分析中引用上述典型日曲线。")


if __name__ == "__main__":
	main()
