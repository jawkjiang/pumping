import { Card, CardContent, CardHeader, CardTitle } from '../ui/card';
import { LineChart, Line, XAxis, YAxis, CartesianGrid, Tooltip, Legend, ResponsiveContainer } from 'recharts';
import { OptimizeResult } from '../../types/api';

interface ConvergenceChartProps {
  data: OptimizeResult;
}

export function ConvergenceChart({ data }: ConvergenceChartProps) {
  const chartData = data.iteration_history.map((item) => ({
    迭代次数: item.iteration,
    下界: item.lower_bound / 1e8,
    上界: item.upper_bound ? item.upper_bound / 1e8 : null
  }));

  return (
    <Card>
      <CardHeader>
        <CardTitle>Benders收敛曲线</CardTitle>
      </CardHeader>
      <CardContent>
        <ResponsiveContainer width="100%" height={300}>
          <LineChart data={chartData}>
            <CartesianGrid strokeDasharray="3 3" opacity={0.3} />
            <XAxis dataKey="迭代次数" label={{ value: '迭代次数', position: 'insideBottom', offset: -5 }} />
            <YAxis label={{ value: '目标值 (亿元/年)', angle: -90, position: 'insideLeft' }} />
            <Tooltip formatter={(value: number) => `${value.toFixed(3)} 亿元`} />
            <Legend />
            <Line type="monotone" dataKey="下界" stroke="#3498db" strokeWidth={2} dot={{ r: 4 }} />
            <Line type="monotone" dataKey="上界" stroke="#e74c3c" strokeWidth={2} dot={{ r: 4, shape: 'square' }} />
          </LineChart>
        </ResponsiveContainer>
        <div className="mt-4 grid grid-cols-3 gap-4 text-center">
          <div>
            <div className="text-muted-foreground">收敛状态</div>
            <div className={data.converged ? 'text-green-600' : 'text-red-600'}>
              {data.converged ? '已收敛' : '未收敛'}
            </div>
          </div>
          <div>
            <div className="text-muted-foreground">迭代次数</div>
            <div>{data.iterations}</div>
          </div>
          <div>
            <div className="text-muted-foreground">收敛间隙</div>
            <div>{data.gap_percent.toFixed(2)}%</div>
          </div>
        </div>
      </CardContent>
    </Card>
  );
}
