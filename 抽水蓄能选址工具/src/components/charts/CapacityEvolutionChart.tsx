import { Card, CardContent, CardHeader, CardTitle } from '../ui/card';
import { LineChart, Line, XAxis, YAxis, CartesianGrid, Tooltip, Legend, ResponsiveContainer } from 'recharts';
import { OptimizeResult } from '../../types/api';

interface CapacityEvolutionChartProps {
  data: OptimizeResult;
}

const COLORS = ['#3498db', '#e74c3c', '#2ecc71', '#f39c12', '#9b59b6'];

export function CapacityEvolutionChart({ data }: CapacityEvolutionChartProps) {
  // 获取所有PSH站点ID
  const pshIds = Object.keys(data.psh_configuration);
  
  const chartData = data.capacity_evolution.map((item) => {
    const point: any = { 迭代次数: item.iteration };
    pshIds.forEach((id) => {
      const capacity = item[id];
      if (capacity && typeof capacity === 'object') {
        point[id] = capacity.energy_capacity_mwh;
      }
    });
    return point;
  });

  return (
    <Card>
      <CardHeader>
        <CardTitle>PSH容量演化曲线</CardTitle>
      </CardHeader>
      <CardContent>
        <ResponsiveContainer width="100%" height={300}>
          <LineChart data={chartData}>
            <CartesianGrid strokeDasharray="3 3" opacity={0.3} />
            <XAxis dataKey="迭代次数" label={{ value: '迭代次数', position: 'insideBottom', offset: -5 }} />
            <YAxis label={{ value: '储能容量 (MWh)', angle: -90, position: 'insideLeft' }} />
            <Tooltip formatter={(value: number) => `${value.toFixed(1)} MWh`} />
            <Legend />
            {pshIds.map((id, index) => (
              <Line
                key={id}
                type="monotone"
                dataKey={id}
                stroke={COLORS[index % COLORS.length]}
                strokeWidth={2}
                dot={{ r: 3 }}
              />
            ))}
          </LineChart>
        </ResponsiveContainer>
      </CardContent>
    </Card>
  );
}
