# 可视化图表绘制摘要

## 概述
基于API返回的JSON数据，需要绘制 **16张图表**：
- **6张汇总图**：展示整体优化结果
- **10张时序图**：展示各典型日的24小时调度详情

---

## 📊 汇总图表（6张）

### 1️⃣ 年化成本分解饼图
**数据来源**: 
- `result.total_cost_yuan_per_year`
- `result.investment_cost_yuan_per_year`
- `result.operation_cost_yuan_per_year`
- `result.typical_day_results[*].cost_breakdown` (加权求和)

**图表类型**: 饼图 (Pie Chart)

**展示内容**:
- 投资成本占比
- 火电成本占比
- 弃电惩罚占比
- 切负荷惩罚占比

**配色建议**: 
- 投资: `#3498db` (蓝色)
- 火电: `#e74c3c` (红色)
- 弃电: `#f39c12` (橙色)
- 切负荷: `#9b59b6` (紫色)

---

### 2️⃣ 性能指标对比图
**数据来源**: 
- `result.typical_day_results[*].performance_indicators`
  - `supply_reliability` (供电可靠性, %)
  - `renewable_utilization` (消纳率, %)

**图表类型**: 双轴柱状图 (Dual-Axis Bar Chart)

**展示内容**:
- X轴: 典型日编号 (0-9)
- 左Y轴: 供电可靠性 (绿色柱子)
- 右Y轴: 新能源消纳率 (蓝色柱子)

**配色**: 绿色 `#2ecc71` + 蓝色 `#3498db`

---

### 3️⃣ PSH容量配置图
**数据来源**: 
- `result.psh_configuration`
  - `power_capacity_mw` (功率容量)
  - `energy_capacity_mwh` (储能容量)

**图表类型**: 双轴柱状图 (Dual-Axis Bar Chart)

**展示内容**:
- X轴: PSH站点ID (PSH_1, PSH_2, ...)
- 左Y轴: 功率容量 (MW, 红色柱子)
- 右Y轴: 储能容量 (MWh, 蓝色柱子)
- 仅显示 `installed=true` 的站点

**配色**: 红色 `#e74c3c` + 蓝色 `#3498db`

---

### 4️⃣ 典型日成本分布图
**数据来源**: 
- `result.typical_day_results[*]`
  - `operation_cost_yuan_per_day`
  - `weight`

**图表类型**: 柱状图 + 水平参考线

**展示内容**:
- X轴: 典型日编号
- Y轴: 运行成本 (百万元/日)
- 柱子顶部标注权重百分比
- 红色虚线标注加权平均成本

**配色**: 蓝色柱子 `#3498db` + 红色参考线

---

### 5️⃣ Benders收敛曲线
**数据来源**: 
- `result.iteration_history[*]`
  - `iteration` (迭代序号)
  - `lower_bound` (下界)
  - `upper_bound` (上界)
  - `gap_percent` (间隙百分比)

**图表类型**: 双线折线图 (Line Chart)

**展示内容**:
- X轴: 迭代次数
- Y轴: 目标值 (亿元/年)
- 蓝色实线+圆点: 下界 (Lower Bound)
- 红色实线+方块: 上界 (Upper Bound)
- 显示上下界逐步收敛过程

**配色**: 蓝色 `#3498db` + 红色 `#e74c3c`

---

### 6️⃣ PSH容量演化曲线
**数据来源**: 
- `result.capacity_evolution[*]`
  - `iteration` (迭代序号)
  - `[psh_id]` (各站点容量)

**图表类型**: 多线折线图 (Multi-Line Chart)

**展示内容**:
- X轴: 迭代次数
- Y轴: 储能容量 (MWh)
- 每个PSH站点一条曲线（不同颜色）
- 显示容量如何在迭代中调整

**配色**: 使用 `matplotlib.cm.tab10` 调色板

---

## 📈 时序图表（10张）

### 7️⃣-1️⃣6️⃣ 各典型日24小时调度图
**数据来源**: 
- `result.typical_day_results[i].hourly_dispatch` (i=0到9)
  - `thermal_generation` (火电, 按机组汇总)
  - `hydro_generation` (水电, 按机组汇总)
  - `renewable_actual` (新能源实际出力, B3+B6)
  - `psh_discharge` (PSH放电, 按站点汇总)
  - `psh_charge` (PSH充电, 按站点汇总)
  - `load` (负荷需求, B3+B6)
  - `load_shed` (切负荷, 按节点汇总)
  - `renewable_curtail` (弃电, B3+B6)

**图表类型**: 堆叠柱状图 + 折线图

**展示内容**:
- X轴: 小时 (0-23)
- Y轴: 功率 (MW)
- **堆叠柱子（从下往上）**:
  1. 水电 (蓝色 `#3498db`)
  2. 火电 (灰色 `#95a5a6`)
  3. 可再生能源 (绿色 `#2ecc71`)
  4. PSH放电 (紫色 `#9b59b6`)
  5. **切负荷** (红色 `#c0392b`, 带斜纹填充)
  6. 弃电（半透明橙色 `#f39c12`, 虚线边框）
- **负向柱子**: PSH充电 (橙色 `#e67e22`)
- **折线**: 负荷需求曲线 (红色粗线 `#e74c3c`)

**右上角文本框**: 
- 日总发电量
- 日总负荷
- 切负荷量及占比
- 弃电量

---

## 🎨 绘图要点

### 数据处理
1. **汇总操作**: 
   - 火电/水电: 遍历所有机组求和
   - PSH: 遍历所有站点求和
   - 节点: B3+B6求和

2. **加权平均**: 
   - 使用 `weight` 字段对典型日数据加权
   - 年化公式: `daily_value × weight × 365`

3. **特殊值处理**:
   - `upper_bound=null` (不可行迭代): 跳过或显示为断点
   - `installed=false`: 不显示该PSH

### 样式建议
- **字体**: SimHei (中文), Arial (英文)
- **图表尺寸**: 10×6英寸 (汇总图), 12×6英寸 (时序图)
- **DPI**: 300 (高清输出)
- **网格**: 半透明横向网格 (alpha=0.3)
- **图例**: 左上角或右上角，双列排布

### 交互增强建议（前端实现）
- **工具提示 (Tooltip)**: 悬停显示精确数值
- **可切换图层**: 点击图例显示/隐藏特定数据系列
- **缩放功能**: 放大查看某段时间细节
- **数据表格**: 点击图表下方显示原始数据

---

## 📦 导出格式

### Python (Matplotlib)
- 格式: PNG
- 文件名: 
  - `01_cost_breakdown.png`
  - `02_performance_indicators.png`
  - ...
  - `07_day0_dispatch.png` 到 `16_day9_dispatch.png`

### React/前端
- 推荐库: 
  - **Chart.js**: 简单易用，适合基础图表
  - **ECharts**: 功能强大，中文文档友好
  - **Recharts**: React原生，组件化设计
  - **D3.js**: 高度定制，学习曲线陡峭

---

## 🔧 快速上手代码模板（React + ECharts）

```javascript
// 典型日调度图示例
const option = {
  xAxis: { type: 'category', data: Array.from({length: 24}, (_, i) => i) },
  yAxis: { type: 'value', name: '功率 (MW)' },
  series: [
    { name: '水电', type: 'bar', stack: 'total', data: hydro_gen, color: '#3498db' },
    { name: '火电', type: 'bar', stack: 'total', data: thermal_gen, color: '#95a5a6' },
    { name: '新能源', type: 'bar', stack: 'total', data: renewable_gen, color: '#2ecc71' },
    { name: 'PSH放电', type: 'bar', stack: 'total', data: psh_discharge, color: '#9b59b6' },
    { name: '切负荷', type: 'bar', stack: 'total', data: load_shed, color: '#c0392b' },
    { name: '负荷', type: 'line', data: total_load, color: '#e74c3c', lineWidth: 3 }
  ]
};
```

---

## 📝 注意事项

1. **切负荷可视化**: 
   - 堆叠在发电上方（作为"虚拟发电"）
   - 使用斜纹填充 (hatch pattern) 以区分真实发电

2. **PSH充电**: 
   - 显示为负值（向下的柱子）
   - 表示从电网吸收功率

3. **弃电显示**: 
   - 半透明显示在堆叠柱顶部
   - 虚线边框 + 斜纹填充

4. **数据完整性检查**:
   - 检查 `hourly_dispatch` 是否存在
   - 某些典型日可能没有PSH运行（数组全零）
   - 某些迭代可能不可行（upper_bound=null）

---

**总计**: 16张图表，全面展示优化结果的经济性、可靠性和时序特征。
