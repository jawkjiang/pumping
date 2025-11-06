import { OptimizeResult } from '../types/api';
import { CostBreakdownChart } from './charts/CostBreakdownChart';
import { PerformanceChart } from './charts/PerformanceChart';
import { PSHCapacityChart } from './charts/PSHCapacityChart';
import { DailyCostChart } from './charts/DailyCostChart';
import { ConvergenceChart } from './charts/ConvergenceChart';
import { CapacityEvolutionChart } from './charts/CapacityEvolutionChart';
import { HourlyDispatchChart } from './charts/HourlyDispatchChart';
import { Tabs, TabsContent, TabsList, TabsTrigger } from './ui/tabs';

interface ResultDashboardProps {
  result: OptimizeResult | null;
}

export function ResultDashboard({ result }: ResultDashboardProps) {
  if (!result) {
    return (
      <div className="flex items-center justify-center h-96 text-muted-foreground border-2 border-dashed rounded-lg">
        请设置参数并开始求解以查看结果
      </div>
    );
  }

  return (
    <div className="space-y-6">
      <Tabs defaultValue="summary" className="w-full">
        <TabsList className="grid w-full grid-cols-2">
          <TabsTrigger value="summary">汇总图表</TabsTrigger>
          <TabsTrigger value="hourly">典型日调度</TabsTrigger>
        </TabsList>

        <TabsContent value="summary" className="space-y-6 mt-6">
          <div className="grid grid-cols-1 lg:grid-cols-2 gap-6">
            <CostBreakdownChart data={result} />
            <PerformanceChart data={result} />
            <PSHCapacityChart data={result} />
            <DailyCostChart data={result} />
            <ConvergenceChart data={result} />
            <CapacityEvolutionChart data={result} />
          </div>
        </TabsContent>

        <TabsContent value="hourly" className="space-y-6 mt-6">
          {result.typical_day_results.map((dayData) => (
            <HourlyDispatchChart key={dayData.day_index} dayData={dayData} />
          ))}
        </TabsContent>
      </Tabs>
    </div>
  );
}
