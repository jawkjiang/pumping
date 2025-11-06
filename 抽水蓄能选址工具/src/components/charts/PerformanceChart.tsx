import { Card, CardContent, CardHeader, CardTitle } from '../ui/card';
import { BarChart, Bar, XAxis, YAxis, CartesianGrid, Tooltip, Legend, ResponsiveContainer } from 'recharts';
import { OptimizeResult } from '../../types/api';

interface PerformanceChartProps {
  data: OptimizeResult;
}

export function PerformanceChart({ data }: PerformanceChartProps) {
  const chartData = data.typical_day_results.map((day) => ({
    name: `典型日${day.day_index}`,
    供电可靠性: day.performance_indicators.supply_reliability,
    新能源消纳率: day.performance_indicators.renewable_utilization
  }));

  return (
    <Card>
      <CardHeader>
        <CardTitle>性能指标对比</CardTitle>
      </CardHeader>
      <CardContent>
        <ResponsiveContainer width="100%" height={300}>
          <BarChart data={chartData}>
            <CartesianGrid strokeDasharray="3 3" opacity={0.3} />
            <XAxis dataKey="name" />
            <YAxis domain={[85, 100]} label={{ value: '百分比 (%)', angle: -90, position: 'insideLeft' }} />
            <Tooltip formatter={(value: number) => `${value.toFixed(2)}%`} />
            <Legend />
            <Bar dataKey="供电可靠性" fill="#2ecc71" />
            <Bar dataKey="新能源消纳率" fill="#3498db" />
          </BarChart>
        </ResponsiveContainer>
      </CardContent>
    </Card>
  );
}
