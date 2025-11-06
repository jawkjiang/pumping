import { Card, CardContent, CardHeader, CardTitle } from '../ui/card';
import { ComposedChart, Bar, Line, XAxis, YAxis, CartesianGrid, Tooltip, Legend, ResponsiveContainer } from 'recharts';
import { TypicalDayResult } from '../../types/api';

interface HourlyDispatchChartProps {
  dayData: TypicalDayResult;
}

export function HourlyDispatchChart({ dayData }: HourlyDispatchChartProps) {
  const chartData = Array.from({ length: 24 }, (_, hour) => {
    const dispatch = dayData.hourly_dispatch;
    return {
      小时: hour,
      水电: dispatch.hydro_generation[hour],
      火电: dispatch.thermal_generation[hour],
      新能源: dispatch.renewable_generation[hour],
      'PSH发电': dispatch.psh_generation[hour],
      切负荷: dispatch.load_shed[hour],
      'PSH抽水': -dispatch.psh_pumping[hour],
      负荷: dispatch.load[hour],
      弃电: dispatch.curtailment[hour]
    };
  });

  const totalGeneration = dayData.hourly_dispatch.thermal_generation.reduce((a, b) => a + b, 0) +
    dayData.hourly_dispatch.hydro_generation.reduce((a, b) => a + b, 0) +
    dayData.hourly_dispatch.renewable_generation.reduce((a, b) => a + b, 0) +
    dayData.hourly_dispatch.psh_generation.reduce((a, b) => a + b, 0);
  
  const totalLoad = dayData.hourly_dispatch.load.reduce((a, b) => a + b, 0);
  const totalLoadShed = dayData.hourly_dispatch.load_shed.reduce((a, b) => a + b, 0);
  const totalCurtailment = dayData.hourly_dispatch.curtailment.reduce((a, b) => a + b, 0);

  return (
    <Card>
      <CardHeader>
        <CardTitle>典型日{dayData.day_index} - 24小时调度 (权重: {(dayData.weight * 100).toFixed(1)}%)</CardTitle>
      </CardHeader>
      <CardContent>
        <ResponsiveContainer width="100%" height={400}>
          <ComposedChart data={chartData}>
            <CartesianGrid strokeDasharray="3 3" opacity={0.3} />
            <XAxis dataKey="小时" label={{ value: '小时', position: 'insideBottom', offset: -5 }} />
            <YAxis label={{ value: '功率 (MW)', angle: -90, position: 'insideLeft' }} />
            <Tooltip />
            <Legend />
            
            {/* 堆叠发电 */}
            <Bar dataKey="水电" stackId="generation" fill="#3498db" />
            <Bar dataKey="火电" stackId="generation" fill="#95a5a6" />
            <Bar dataKey="新能源" stackId="generation" fill="#2ecc71" />
            <Bar dataKey="PSH发电" stackId="generation" fill="#9b59b6" />
            <Bar dataKey="切负荷" stackId="generation" fill="#c0392b" fillOpacity={0.7} />
            
            {/* PSH抽水（负值） */}
            <Bar dataKey="PSH抽水" fill="#e67e22" />
            
            {/* 负荷曲线 */}
            <Line type="monotone" dataKey="负荷" stroke="#e74c3c" strokeWidth={3} dot={false} />
          </ComposedChart>
        </ResponsiveContainer>
        
        <div className="mt-4 grid grid-cols-2 md:grid-cols-4 gap-4 text-sm">
          <div className="border rounded p-2">
            <div className="text-muted-foreground">日总发电量</div>
            <div>{(totalGeneration / 1000).toFixed(2)} GWh</div>
          </div>
          <div className="border rounded p-2">
            <div className="text-muted-foreground">日总负荷</div>
            <div>{(totalLoad / 1000).toFixed(2)} GWh</div>
          </div>
          <div className="border rounded p-2">
            <div className="text-muted-foreground">切负荷</div>
            <div className="text-red-600">
              {totalLoadShed.toFixed(1)} MWh ({((totalLoadShed / totalLoad) * 100).toFixed(2)}%)
            </div>
          </div>
          <div className="border rounded p-2">
            <div className="text-muted-foreground">弃电量</div>
            <div className="text-orange-600">{totalCurtailment.toFixed(1)} MWh</div>
          </div>
        </div>
      </CardContent>
    </Card>
  );
}
