// API类型定义

export interface OptimizeRequest {
  curtailment_penalty_factor: number;
  load_shed_penalty_factor: number;
  max_iterations: number;
  optimality_gap: number;
}

export interface PSHConfiguration {
  installed: boolean;
  power_capacity_mw: number;
  energy_capacity_mwh: number;
}

export interface CostBreakdown {
  thermal_cost: number;
  curtailment_penalty: number;
  load_shed_penalty: number;
}

export interface PhysicalMetrics {
  load_shedding_mwh: number;
  curtailment_mwh: number;
}

export interface PerformanceIndicators {
  renewable_utilization: number;
  supply_reliability: number;
  line_margin: number;
  max_line_loading: number;
}

export interface HourlyDispatch {
  thermal_generation: number[];
  hydro_generation: number[];
  renewable_generation: number[];
  psh_generation: number[];
  psh_pumping: number[];
  load: number[];
  curtailment: number[];
  load_shed: number[];
}

export interface TypicalDayResult {
  day_index: number;
  weight: number;
  operation_cost_yuan_per_day: number;
  cost_breakdown: CostBreakdown;
  physical_metrics: PhysicalMetrics;
  performance_indicators: PerformanceIndicators;
  hourly_dispatch: HourlyDispatch;
}

export interface IterationHistory {
  iteration: number;
  lower_bound: number;
  upper_bound: number | null;
  gap_percent: number | null;
}

export interface CapacityEvolution {
  iteration: number;
  [psh_id: string]: number | { power_capacity_mw: number; energy_capacity_mwh: number };
}

export interface OptimizeResult {
  timestamp: string;
  converged: boolean;
  iterations: number;
  gap_percent: number;
  total_cost_yuan_per_year: number;
  investment_cost_yuan_per_year: number;
  operation_cost_yuan_per_year: number;
  psh_configuration: {
    [psh_id: string]: PSHConfiguration;
  };
  typical_day_results: TypicalDayResult[];
  iteration_history: IterationHistory[];
  capacity_evolution: CapacityEvolution[];
}

export interface OptimizeResponse {
  success: boolean;
  message: string;
  result: OptimizeResult;
}
