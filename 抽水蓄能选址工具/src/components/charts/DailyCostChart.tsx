import { Card, CardContent, CardHeader, CardTitle } from '../ui/card';
import { BarChart, Bar, XAxis, YAxis, CartesianGrid, Tooltip, Legend, ResponsiveContainer, ReferenceLine } from 'recharts';
import { OptimizeResult } from '../../types/api';

interface DailyCostChartProps {
  data: OptimizeResult;
}

export function DailyCostChart({ data }: DailyCostChartProps) {
  const chartData = data.typical_day_results.map((day) => ({
    name: `典型日${day.day_index}`,
    运行成本: day.operation_cost_yuan_per_day / 1e6,
    权重: (day.weight * 100).toFixed(1)
  }));

  // 计算加权平均成本
  const avgCost = data.typical_day_results.reduce(
    (sum, day) => sum + (day.operation_cost_yuan_per_day / 1e6) * day.weight,
    0
  );

  return (
    <Card>
      <CardHeader>
        <CardTitle>典型日成本分布</CardTitle>
      </CardHeader>
      <CardContent>
        <ResponsiveContainer width="100%" height={300}>
          <BarChart data={chartData}>
            <CartesianGrid strokeDasharray="3 3" opacity={0.3} />
            <XAxis dataKey="name" />
            <YAxis label={{ value: '成本 (百万元/日)', angle: -90, position: 'insideLeft' }} />
            <Tooltip 
              formatter={(value: number, name: string) => {
                if (name === '运行成本') return [`${value.toFixed(2)} 百万元`, name];
                return value;
              }}
            />
            <Legend />
            <ReferenceLine y={avgCost} stroke="#e74c3c" strokeDasharray="3 3" label="加权平均" />
            <Bar dataKey="运行成本" fill="#3498db" label={{ position: 'top', formatter: (value: any, entry: any) => `${entry.权重}%` }} />
          </BarChart>
        </ResponsiveContainer>
        <div className="mt-4 text-center text-muted-foreground">
          加权平均成本: {avgCost.toFixed(2)} 百万元/日
        </div>
      </CardContent>
    </Card>
  );
}
