"""
诊断网络瓶颈：检查如果火电必须完全补足，会违背哪些约束

策略：从已有的最优解出发，改变目标函数的惩罚系数，
使得火电必须尽可能满足，看系统会在哪里出现不可行。
"""

import json
import numpy as np
import gurobipy as gp
from gurobipy import GRB
from pathlib import Path
import warnings
warnings.filterwarnings('ignore')

# 读取最近的优化结果
result_file = 'data/step7_dfi_comparison/result_20251120_200236.json'

print(f"正在加载结果文件: {result_file}")

with open(result_file, 'r', encoding='utf-8') as f:
    result = json.load(f)

print(json.dumps(result, indent=2, ensure_ascii=False))
