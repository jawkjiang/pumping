import { useState } from 'react';
import { ParameterPanel } from './components/ParameterPanel';
import { ResultDashboard } from './components/ResultDashboard';
import { OptimizeRequest, OptimizeResponse, OptimizeResult } from './types/api';
import { generateMockData } from './utils/mockData';
import { Toaster } from './components/ui/sonner';
import { toast } from 'sonner@2.0.3';
import { Activity } from 'lucide-react';

export default function App() {
  const [result, setResult] = useState<OptimizeResult | null>(null);
  const [isLoading, setIsLoading] = useState(false);

  const handleOptimize = async (params: OptimizeRequest) => {
    setIsLoading(true);
    
    try {
      // 尝试调用真实API
      const response = await fetch('http://localhost:8000/api/optimize', {
        method: 'POST',
        headers: {
          'Content-Type': 'application/json',
        },
        body: JSON.stringify(params),
      });

      if (!response.ok) {
        throw new Error('API调用失败');
      }

      const data: OptimizeResponse = await response.json();
      
      if (data.success) {
        setResult(data.result);
        toast.success('求解成功！', {
          description: `收敛状态: ${data.result.converged ? '已收敛' : '未收敛'}, 迭代次数: ${data.result.iterations}`
        });
      } else {
        throw new Error(data.message);
      }
    } catch (error) {
      // 如果API调用失败，使用模拟数据
      console.warn('使用模拟数据:', error);
      
      // 模拟计算延迟
      await new Promise(resolve => setTimeout(resolve, 2000));
      
      const mockResult = generateMockData();
      setResult(mockResult);
      
      toast.info('使用模拟数据', {
        description: '无法连接到后端API，已生成模拟数据用于演示'
      });
    } finally {
      setIsLoading(false);
    }
  };

  return (
    <div className="min-h-screen bg-gradient-to-br from-slate-50 to-slate-100">
      <Toaster />
      
      {/* Header */}
      <header className="bg-white border-b shadow-sm">
        <div className="container mx-auto px-4 py-6">
          <div className="flex items-center gap-3">
            <Activity className="w-8 h-8 text-blue-600" />
            <div>
              <h1 className="text-blue-900">抽水蓄能选址定容算法可视化工具</h1>
              <p className="text-sm text-muted-foreground">基于Benders分解算法的优化求解与结果展示</p>
            </div>
          </div>
        </div>
      </header>

      {/* Main Content */}
      <main className="container mx-auto px-4 py-8">
        <div className="grid grid-cols-1 lg:grid-cols-3 gap-6">
          {/* Left Panel - Parameters */}
          <div className="lg:col-span-1">
            <ParameterPanel onOptimize={handleOptimize} isLoading={isLoading} />
          </div>

          {/* Right Panel - Results */}
          <div className="lg:col-span-2">
            <ResultDashboard result={result} />
          </div>
        </div>
      </main>

      {/* Footer */}
      <footer className="bg-white border-t mt-12">
        <div className="container mx-auto px-4 py-6 text-center text-sm text-muted-foreground">
          <p>抽水蓄能优化系统 © 2025 - Powered by Benders Decomposition Algorithm</p>
        </div>
      </footer>
    </div>
  );
}
