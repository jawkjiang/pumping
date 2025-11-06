import { useState } from 'react';
import { Card, CardContent, CardDescription, CardHeader, CardTitle } from './ui/card';
import { Label } from './ui/label';
import { Input } from './ui/input';
import { Button } from './ui/button';
import { OptimizeRequest } from '../types/api';
import { PlayCircle, Settings } from 'lucide-react';

interface ParameterPanelProps {
  onOptimize: (params: OptimizeRequest) => void;
  isLoading: boolean;
}

export function ParameterPanel({ onOptimize, isLoading }: ParameterPanelProps) {
  const [params, setParams] = useState<OptimizeRequest>({
    curtailment_penalty_factor: 2.0,
    load_shed_penalty_factor: 1.5,
    max_iterations: 30,
    optimality_gap: 0.01
  });

  const handleSubmit = (e: React.FormEvent) => {
    e.preventDefault();
    onOptimize(params);
  };

  return (
    <Card>
      <CardHeader>
        <CardTitle className="flex items-center gap-2">
          <Settings className="w-5 h-5" />
          算法参数设置
        </CardTitle>
        <CardDescription>Benders分解算法 - 参数配置</CardDescription>
      </CardHeader>
      <CardContent>
        <form onSubmit={handleSubmit} className="space-y-4">
          <div className="grid grid-cols-1 md:grid-cols-2 gap-4">
            <div className="space-y-2">
              <Label htmlFor="curtailment">弃电惩罚因子</Label>
              <Input
                id="curtailment"
                type="number"
                step="0.1"
                value={params.curtailment_penalty_factor}
                onChange={(e) => setParams({ ...params, curtailment_penalty_factor: parseFloat(e.target.value) })}
                disabled={isLoading}
              />
            </div>

            <div className="space-y-2">
              <Label htmlFor="load_shed">切负荷惩罚因子</Label>
              <Input
                id="load_shed"
                type="number"
                step="0.1"
                value={params.load_shed_penalty_factor}
                onChange={(e) => setParams({ ...params, load_shed_penalty_factor: parseFloat(e.target.value) })}
                disabled={isLoading}
              />
            </div>

            <div className="space-y-2">
              <Label htmlFor="iterations">最大迭代次数</Label>
              <Input
                id="iterations"
                type="number"
                value={params.max_iterations}
                onChange={(e) => setParams({ ...params, max_iterations: parseInt(e.target.value) })}
                disabled={isLoading}
              />
            </div>

            <div className="space-y-2">
              <Label htmlFor="gap">最优性间隙</Label>
              <Input
                id="gap"
                type="number"
                step="0.001"
                value={params.optimality_gap}
                onChange={(e) => setParams({ ...params, optimality_gap: parseFloat(e.target.value) })}
                disabled={isLoading}
              />
            </div>
          </div>

          <Button type="submit" className="w-full" disabled={isLoading}>
            <PlayCircle className="w-4 h-4 mr-2" />
            {isLoading ? '求解中...' : '开始求解'}
          </Button>
        </form>
      </CardContent>
    </Card>
  );
}
