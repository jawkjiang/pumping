"""
FastAPI服务器 - 多维度Benders分解RESTful接口

提供可调参数的优化服务，支持前端动态参数调整
"""

from fastapi import FastAPI, HTTPException
from fastapi.middleware.cors import CORSMiddleware
from pydantic import BaseModel, Field
from typing import Optional
import uvicorn
from step5_multiObjectiveBenders import run_multi_dimensional_benders

# 创建FastAPI应用
app = FastAPI(
    title="多维度Benders分解优化API",
    description="抽水蓄能选址-容量-运行协同优化RESTful服务",
    version="1.0.0"
)

# 配置CORS（允许React前端跨域访问）
app.add_middleware(
    CORSMiddleware,
    allow_origins=["*"],  # 生产环境应指定具体域名
    allow_credentials=True,
    allow_methods=["*"],
    allow_headers=["*"],
)


class OptimizationRequest(BaseModel):
    """优化请求参数"""
    curtailment_penalty_factor: float = Field(
        default=1.0, 
        ge=0.1, 
        le=10.0,
        description="弃电惩罚缩放系数（0.1-10.0），默认1.0。增大后更重视新能源消纳"
    )
    load_shed_penalty_factor: float = Field(
        default=1.0, 
        ge=0.1, 
        le=10.0,
        description="切负荷惩罚缩放系数（0.1-10.0），默认1.0。增大后更重视供电可靠性"
    )
    max_iterations: int = Field(
        default=50, 
        ge=5, 
        le=100,
        description="最大迭代次数（5-100），默认50"
    )
    optimality_gap: float = Field(
        default=0.005, 
        ge=0.0001, 
        le=0.1,
        description="收敛容差（0.01%-10%），默认0.5%"
    )
    cluster_dir: Optional[str] = Field(
        default=None,
        description="聚类结果目录，None则自动选择最新"
    )


class OptimizationResponse(BaseModel):
    """优化响应结果"""
    success: bool
    message: str
    result: Optional[dict] = None


@app.get("/")
async def root():
    """健康检查"""
    return {
        "status": "healthy",
        "service": "多维度Benders分解优化API",
        "version": "1.0.0"
    }


def sanitize_json_data(obj):
    """
    递归清理数据中的inf/nan值，使其符合JSON标准
    
    Args:
        obj: 任意Python对象
        
    Returns:
        清理后的对象（inf -> None, nan -> None）
    """
    import math
    
    if isinstance(obj, dict):
        return {k: sanitize_json_data(v) for k, v in obj.items()}
    elif isinstance(obj, list):
        return [sanitize_json_data(item) for item in obj]
    elif isinstance(obj, float):
        if math.isinf(obj) or math.isnan(obj):
            return None  # 或者返回字符串 "inf"/"nan"
        return obj
    else:
        return obj


@app.post("/api/optimize", response_model=OptimizationResponse)
async def optimize(request: OptimizationRequest):
    """
    执行多维度Benders分解优化
    
    Args:
        request: 优化参数（包含惩罚系数、迭代参数等）
    
    Returns:
        完整优化结果（包含所有可视化数据）
    """
    try:
        print("\n" + "="*80)
        print("API请求参数:")
        print(f"  弃电惩罚因子: {request.curtailment_penalty_factor}")
        print(f"  切负荷惩罚因子: {request.load_shed_penalty_factor}")
        print(f"  最大迭代次数: {request.max_iterations}")
        print(f"  收敛容差: {request.optimality_gap*100:.2f}%")
        print("="*80 + "\n")
        
        # 调用优化函数（不写入文件）
        result = run_multi_dimensional_benders(
            cluster_dir=request.cluster_dir,
            output_dir=None,  # API模式不写文件
            max_iterations=request.max_iterations,
            optimality_gap=request.optimality_gap,
            curtailment_penalty_factor=request.curtailment_penalty_factor,
            load_shed_penalty_factor=request.load_shed_penalty_factor
        )
        
        # 清理结果中的inf/nan值
        result = sanitize_json_data(result)
        
        if result.get('feasible', False):
            return OptimizationResponse(
                success=True,
                message="优化成功完成",
                result=result
            )
        else:
            return OptimizationResponse(
                success=False,
                message=f"优化失败: {result.get('message', '未知错误')}",
                result=result
            )
            
    except Exception as e:
        import traceback
        error_detail = traceback.format_exc()
        print(f"\n[ERROR] 优化过程异常:\n{error_detail}")
        
        raise HTTPException(
            status_code=500,
            detail=f"服务器内部错误: {str(e)}"
        )


@app.get("/api/health")
async def health_check():
    """详细健康检查"""
    import sys
    import gurobipy as gp
    
    return {
        "status": "healthy",
        "python_version": sys.version,
        "gurobi_version": f"{gp.gurobi.version()[0]}.{gp.gurobi.version()[1]}.{gp.gurobi.version()[2]}",
        "endpoints": {
            "optimize": "/api/optimize (POST)",
            "health": "/api/health (GET)"
        }
    }


if __name__ == "__main__":
    # 启动服务器
    print("\n" + "="*80)
    print(" "*20 + "多维度Benders分解优化API")
    print("="*80)
    print("\nAPI文档: http://localhost:8000/docs")
    print("健康检查: http://localhost:8000/api/health")
    print("\n启动服务器...\n")
    
    uvicorn.run(
        app, 
        host="0.0.0.0", 
        port=8000,
        log_level="info"
    )
