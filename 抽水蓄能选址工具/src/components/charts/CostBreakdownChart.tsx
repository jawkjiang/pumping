import { Card, CardContent, CardHeader, CardTitle } from '../ui/card';
import { PieChart, Pie, Cell, ResponsiveContainer, Legend, Tooltip } from 'recharts';
import { OptimizeResult } from '../../types/api';

interface CostBreakdownChartProps {
  data: OptimizeResult;
}

const COLORS = ['#3498db', '#e74c3c', '#f39c12', '#9b59b6'];

export function CostBreakdownChart({ data }: CostBreakdownChartProps) {
  // 计算加权成本分解
  const weightedCosts = data.typical_day_results.reduce(
    (acc, day) => {
      const weight = day.weight * 365;
      return {
        thermal: acc.thermal + day.cost_breakdown.thermal_cost * weight,
        curtailment: acc.curtailment + day.cost_breakdown.curtailment_penalty * weight,
        loadShed: acc.loadShed + day.cost_breakdown.load_shed_penalty * weight
      };
    },
    { thermal: 0, curtailment: 0, loadShed: 0 }
  );

  const chartData = [
    { name: '投资成本', value: data.investment_cost_yuan_per_year / 1e6 },
    { name: '火电成本', value: weightedCosts.thermal / 1e6 },
    { name: '弃电惩罚', value: weightedCosts.curtailment / 1e6 },
    { name: '切负荷惩罚', value: weightedCosts.loadShed / 1e6 }
  ];

  return (
    <Card>
      <CardHeader>
        <CardTitle>年化成本分解</CardTitle>
      </CardHeader>
      <CardContent>
        <ResponsiveContainer width="100%" height={300}>
          <PieChart>
            <Pie
              data={chartData}
              cx="50%"
              cy="50%"
              labelLine={false}
              label={({ name, percent }) => `${name}: ${(percent * 100).toFixed(1)}%`}
              outerRadius={100}
              fill="#8884d8"
              dataKey="value"
            >
              {chartData.map((entry, index) => (
                <Cell key={`cell-${index}`} fill={COLORS[index % COLORS.length]} />
              ))}
            </Pie>
            <Tooltip formatter={(value: number) => `${value.toFixed(2)} 百万元`} />
            <Legend />
          </PieChart>
        </ResponsiveContainer>
        <div className="mt-4 text-center text-muted-foreground">
          总成本: {(data.total_cost_yuan_per_year / 1e6).toFixed(2)} 百万元/年
        </div>
      </CardContent>
    </Card>
  );
}
