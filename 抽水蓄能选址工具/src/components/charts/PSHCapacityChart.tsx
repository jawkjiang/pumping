import { Card, CardContent, CardHeader, CardTitle } from '../ui/card';
import { BarChart, Bar, XAxis, YAxis, CartesianGrid, Tooltip, Legend, ResponsiveContainer } from 'recharts';
import { OptimizeResult } from '../../types/api';

interface PSHCapacityChartProps {
  data: OptimizeResult;
}

export function PSHCapacityChart({ data }: PSHCapacityChartProps) {
  const chartData = Object.entries(data.psh_configuration)
    .filter(([_, config]) => config.installed)
    .map(([id, config]) => ({
      name: id,
      功率容量: config.power_capacity_mw,
      储能容量: config.energy_capacity_mwh
    }));

  return (
    <Card>
      <CardHeader>
        <CardTitle>PSH容量配置</CardTitle>
      </CardHeader>
      <CardContent>
        <ResponsiveContainer width="100%" height={300}>
          <BarChart data={chartData}>
            <CartesianGrid strokeDasharray="3 3" opacity={0.3} />
            <XAxis dataKey="name" />
            <YAxis yAxisId="left" label={{ value: '功率 (MW)', angle: -90, position: 'insideLeft' }} />
            <YAxis yAxisId="right" orientation="right" label={{ value: '储能 (MWh)', angle: 90, position: 'insideRight' }} />
            <Tooltip />
            <Legend />
            <Bar yAxisId="left" dataKey="功率容量" fill="#e74c3c" />
            <Bar yAxisId="right" dataKey="储能容量" fill="#3498db" />
          </BarChart>
        </ResponsiveContainer>
      </CardContent>
    </Card>
  );
}
