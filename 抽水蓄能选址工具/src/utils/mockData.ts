import { OptimizeResult } from '../types/api';

// 生成模拟数据
export function generateMockData(): OptimizeResult {
  const iterations = 15;
  const pshCount = 4;
  
  // 生成24小时调度数据
  const generateHourlyData = (dayIndex: number) => {
    const hours = 24;
    const thermal: number[] = [];
    const hydro: number[] = [];
    const renewable: number[] = [];
    const psh_gen: number[] = [];
    const psh_pump: number[] = [];
    const load: number[] = [];
    const curtailment: number[] = [];
    const load_shed: number[] = [];
    
    for (let h = 0; h < hours; h++) {
      // 负荷曲线：早晚高峰
      const baseLoad = 3000 + Math.sin((h - 6) * Math.PI / 12) * 1000 + Math.random() * 200;
      load.push(baseLoad);
      
      // 新能源：白天高，夜间低
      const renewableOutput = h >= 6 && h <= 18 
        ? 800 + Math.random() * 400 + Math.sin((h - 12) * Math.PI / 6) * 300
        : 200 + Math.random() * 100;
      renewable.push(renewableOutput);
      
      // 水电：相对稳定
      hydro.push(400 + Math.random() * 100);
      
      // PSH：高峰时段发电，低谷时段抽水
      if (h >= 8 && h <= 11 || h >= 18 && h <= 21) {
        psh_gen.push(300 + Math.random() * 100);
        psh_pump.push(0);
      } else if (h >= 1 && h <= 5) {
        psh_gen.push(0);
        psh_pump.push(250 + Math.random() * 100);
      } else {
        psh_gen.push(0);
        psh_pump.push(0);
      }
      
      // 火电：填补缺口
      const gap = baseLoad - renewable[h] - hydro[h] - psh_gen[h] + psh_pump[h];
      thermal.push(Math.max(1500, gap + Math.random() * 100));
      
      // 弃电和切负荷
      curtailment.push(Math.random() < 0.3 ? Math.random() * 50 : 0);
      load_shed.push(Math.random() < 0.1 ? Math.random() * 20 : 0);
    }
    
    return {
      thermal_generation: thermal,
      hydro_generation: hydro,
      renewable_generation: renewable,
      psh_generation: psh_gen,
      psh_pumping: psh_pump,
      load,
      curtailment,
      load_shed
    };
  };
  
  // 生成10个典型日
  const typical_day_results = Array.from({ length: 10 }, (_, i) => {
    const hourlyData = generateHourlyData(i);
    const totalCurtailment = hourlyData.curtailment.reduce((a, b) => a + b, 0);
    const totalLoadShed = hourlyData.load_shed.reduce((a, b) => a + b, 0);
    const thermalCost = hourlyData.thermal_generation.reduce((a, b) => a + b, 0) * 300;
    
    return {
      day_index: i,
      weight: 0.08 + Math.random() * 0.04,
      operation_cost_yuan_per_day: thermalCost + totalCurtailment * 2000 + totalLoadShed * 1500,
      cost_breakdown: {
        thermal_cost: thermalCost,
        curtailment_penalty: totalCurtailment * 2000,
        load_shed_penalty: totalLoadShed * 1500
      },
      physical_metrics: {
        load_shedding_mwh: totalLoadShed,
        curtailment_mwh: totalCurtailment
      },
      performance_indicators: {
        renewable_utilization: 92 + Math.random() * 6,
        supply_reliability: 98 + Math.random() * 1.5,
        line_margin: 15 + Math.random() * 10,
        max_line_loading: 75 + Math.random() * 15
      },
      hourly_dispatch: hourlyData
    };
  });
  
  // 生成迭代历史
  const iteration_history = Array.from({ length: iterations }, (_, i) => {
    const lowerBound = 2e8 + i * 5e6 + Math.random() * 1e6;
    const upperBound = i === 0 ? 3.5e8 : 2.5e8 - i * 8e6 + Math.random() * 1e6;
    const gap = upperBound > lowerBound ? ((upperBound - lowerBound) / upperBound) * 100 : 0;
    
    return {
      iteration: i + 1,
      lower_bound: lowerBound,
      upper_bound: upperBound > lowerBound ? upperBound : lowerBound + 1e6,
      gap_percent: gap
    };
  });
  
  // 生成容量演化
  const capacity_evolution = Array.from({ length: iterations }, (_, i) => {
    const evolution: any = { iteration: i + 1 };
    for (let p = 1; p <= pshCount; p++) {
      evolution[`PSH_${p}`] = {
        power_capacity_mw: 100 + i * 10 + Math.random() * 20,
        energy_capacity_mwh: 400 + i * 40 + Math.random() * 80
      };
    }
    return evolution;
  });
  
  // PSH配置
  const psh_configuration: any = {};
  for (let p = 1; p <= pshCount; p++) {
    psh_configuration[`PSH_${p}`] = {
      installed: true,
      power_capacity_mw: 200 + Math.random() * 100,
      energy_capacity_mwh: 800 + Math.random() * 400
    };
  }
  
  const totalOperationCost = typical_day_results.reduce(
    (sum, day) => sum + day.operation_cost_yuan_per_day * day.weight * 365,
    0
  );
  const investmentCost = 1.5e8;
  
  return {
    timestamp: new Date().toISOString(),
    converged: true,
    iterations,
    gap_percent: 0.45,
    total_cost_yuan_per_year: totalOperationCost + investmentCost,
    investment_cost_yuan_per_year: investmentCost,
    operation_cost_yuan_per_year: totalOperationCost,
    psh_configuration,
    typical_day_results,
    iteration_history,
    capacity_evolution
  };
}
