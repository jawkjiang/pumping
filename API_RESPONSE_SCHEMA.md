# API响应JSON结构说明

## POST /api/optimize 响应格式

### 顶层结构
```typescript
{
  success: boolean,           // 是否成功
  message: string,            // 状态信息
  result: {                   // 优化结果（详见下方）
    // ... 见下文
  }
}
```

### result 字段详细结构

```typescript
{
  // ========== 基本信息 ==========
  timestamp: string,                      // 时间戳，格式: "20241102_143025"
  converged: boolean,                     // 是否收敛
  iterations: number,                     // 迭代次数 (例: 10)
  gap_percent: number,                    // 收敛间隙百分比 (例: 0.45)
  
  // ========== 成本汇总 ==========
  total_cost_yuan_per_year: number,       // 总成本 (元/年)
  investment_cost_yuan_per_year: number,  // 投资成本 (元/年)
  operation_cost_yuan_per_year: number,   // 运行成本 (元/年)
  
  // ========== PSH配置 ==========
  psh_configuration: {
    [psh_id: string]: {                   // 例: "PSH_1", "PSH_2", ...
      installed: boolean,                 // 是否安装
      power_capacity_mw: number,          // 功率容量 (MW)
      energy_capacity_mwh: number         // 储能容量 (MWh)
    }
  },
  
  // ========== 典型日结果 (10天) ==========
  typical_day_results: [                  // 数组长度: 10
    {
      day_index: number,                  // 典型日索引 (0-9)
      weight: number,                     // 权重 (0-1之间)
      operation_cost_yuan_per_day: number,
      
      // 成本分解
      cost_breakdown: {
        thermal_cost: number,             // 火电成本 (元/日)
        curtailment_penalty: number,      // 弃电惩罚 (元/日)
        load_shed_penalty: number         // 切负荷惩罚 (元/日)
      },
      
      // 物理指标
      physical_metrics: {
        load_shedding_mwh: number,        // 切负荷总量 (MWh)
        curtailment_mwh: number           // 弃电总量 (MWh)
      },
      
      // 性能指标
      performance_indicators: {
        renewable_utilization: number,    // 新能源消纳率 (%)
        supply_reliability: number,       // 供电可靠性 (%)
        line_margin: number,              // 线路安全裕度 (%)
        max_line_loading: number          // 最大负载率 (%)
      },
      
      // 24小时时序数据
      hourly_dispatch: {
        thermal_generation: number[],     // 火电出力 [24小时]
        hydro_generation: number[],       // 水电出力 [24小时]
        renewable_generation: number[],   // 新能源出力 [24小时]
        psh_generation: number[],         // PSH发电 [24小时]
        psh_pumping: number[],            // PSH抽水 [24小时]
        load: number[],                   // 负荷 [24小时]
        curtailment: number[],            // 弃电 [24小时]
        load_shed: number[]               // 切负荷 [24小时]
      }
    }
    // ... 共10个典型日
  ],
  
  // ========== Benders迭代历史 ==========
  iteration_history: [                    // 数组长度: iterations
    {
      iteration: number,                  // 迭代序号 (1-N)
      lower_bound: number,                // 下界 (元/年)
      upper_bound: number | null,         // 上界 (元/年)，不可行时为null
      gap_percent: number | null          // 间隙 (%)，不可行时为null
    }
    // ... 共iterations个
  ],
  
  // ========== PSH容量演化历史 ==========
  capacity_evolution: [                   // 数组长度: iterations
    {
      iteration: number,                  // 迭代序号 (1-N)
      [psh_id: string]: {                 // 例: "PSH_1", "PSH_2", ...
        power_capacity_mw: number,
        energy_capacity_mwh: number
      }
    }
    // ... 共iterations个
  ]
}
```

## 数据维度说明

- **PSH站点数**: 通常 3-5 个
- **典型日数**: 固定 10 天
- **小时数**: 每天 24 小时
- **迭代次数**: 5-100 次（可调）

## 数组大小估算

假设：
- PSH站点: 4个
- 典型日: 10天
- 迭代次数: 50次

则：
- `psh_configuration`: 4 个对象
- `typical_day_results`: 10 个对象
  - 每个 `hourly_dispatch`: 8个数组 × 24小时 = 192个数值
- `iteration_history`: 50 个对象
- `capacity_evolution`: 50 个对象 × 4个PSH = 200个容量记录

**总数据点**: 约 10×192 + 50 + 200 = **2,170 个数值** + 元数据

## 前端可视化建议

### 核心图表（6张汇总图）
1. **成本分解饼图**: 使用 `total_cost_yuan_per_year`, `investment_cost`, `operation_cost`
2. **性能指标雷达图**: 使用 `typical_day_results[*].performance_indicators`
3. **PSH配置柱状图**: 使用 `psh_configuration`
4. **典型日成本对比**: 使用 `typical_day_results[*].cost_breakdown`
5. **Benders收敛曲线**: 使用 `iteration_history`
6. **容量演化曲线**: 使用 `capacity_evolution`

### 详细图表（10张时序图）
7-16. **各典型日24小时调度**: 使用 `typical_day_results[i].hourly_dispatch`
   - 堆叠柱状图: thermal + hydro + renewable + PSH发电 + 切负荷
   - 折线图: 负荷
   - 负柱子: PSH抽水

## Token节省技巧

当向其他LLM传递此JSON时，可使用以下简化说明：

```
API返回结构：
- 顶层: {success, message, result}
- result包含:
  * 成本汇总(3个字段)
  * PSH配置(4个站点×3字段)
  * 10个典型日结果(每个含24h×8种数据)
  * 迭代历史(50条×4字段)
  * 容量演化(50条×4站点×2字段)
```

或者只发送需要的部分数据，例如：
```json
{
  "成本": result.total_cost_yuan_per_year,
  "PSH": result.psh_configuration,
  "典型日0": result.typical_day_results[0].hourly_dispatch
}
```
