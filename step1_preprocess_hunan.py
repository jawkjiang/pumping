"""
湖南电网数据预处理脚本
Hunan Power Grid Data Preprocessing

功能：
1. 读取91节点湖南电网拓扑（Hunan_PSP_Input1107.xlsx）
2. 读取12个月典型日负荷数据（{i}月_所有城市典型日负荷.csv）
3. 读取外受电数据（{i}月_外受电典型日发电.csv）
4. 生成系统常量JSON（机组参数、线路参数）
5. 生成12个典型日数据文件
"""

import pandas as pd
import json
import numpy as np
from pathlib import Path
from datetime import datetime
from typing import Dict, List


class HunanGridPreprocessor:
    """湖南电网数据预处理器"""
    
    def __init__(self, excel_path: str, load_dir: str, renewable_dir: str):
        """
        初始化预处理器
        
        Args:
            excel_path: Hunan_PSP_Input1107.xlsx路径
            load_dir: 负荷数据目录（包含12个月的负荷CSV）
            renewable_dir: 新能源数据目录（包含12个月的外受电CSV）
        """
        self.excel_path = Path(excel_path)
        self.load_dir = Path(load_dir)
        self.renewable_dir = Path(renewable_dir)
        
        # 数据容器
        self.bus_data = None
        self.line_data = None
        self.monthly_loads = {}  # {month: DataFrame}
        self.monthly_renewable = {}  # {month: DataFrame}
        
        print("=" * 80)
        print("湖南电网数据预处理器初始化")
        print("=" * 80)
        
    def load_excel_data(self):
        """加载Excel中的网架数据"""
        print("\n步骤1: 加载电网拓扑数据")
        print("-" * 60)
        
        # 读取节点数据，并过滤掉注释行
        self.bus_data = pd.read_excel(self.excel_path, sheet_name='BusData')
        
        # 过滤掉Bus列不是数字的行（注释行）
        self.bus_data = self.bus_data[pd.to_numeric(self.bus_data['Bus'], errors='coerce').notna()]
        self.bus_data['Bus'] = self.bus_data['Bus'].astype(int)
        
        print(f"✓ 加载 {len(self.bus_data)} 个节点")
        
        # 读取线路数据，并过滤掉注释行
        self.line_data = pd.read_excel(self.excel_path, sheet_name='LineData')
        
        # 过滤掉From列不是数字的行（注释行）
        self.line_data = self.line_data[pd.to_numeric(self.line_data['From'], errors='coerce').notna()]
        self.line_data['From'] = self.line_data['From'].astype(int)
        self.line_data['To'] = self.line_data['To'].astype(int)
        
        print(f"✓ 加载 {len(self.line_data)} 条线路")
        
        # 统计机组情况
        thermal_count = (self.bus_data['Gen'] > 0).sum()
        hydro_count = (self.bus_data['Hyd'] > 0).sum()
        psh_existing = (self.bus_data['Pump'] > 0).sum()
        
        print(f"✓ 火电机组: {thermal_count} 台")
        print(f"✓ 水电机组: {hydro_count} 台")
        print(f"✓ 已建抽蓄: {psh_existing} 座")
        
        return self.bus_data, self.line_data
    
    def load_monthly_data(self):
        """加载12个月的负荷和新能源数据"""
        print("\n步骤2: 加载12个月典型日数据")
        print("-" * 60)
        
        for month in range(1, 13):
            # 加载负荷数据
            load_file = self.load_dir / f"{month}月_所有城市典型日负荷.csv"
            if load_file.exists():
                load_df = pd.read_csv(load_file, index_col=0)
                self.monthly_loads[month] = load_df
                print(f"✓ 月份 {month:2d}: 负荷数据 ({load_df.shape[1]} 节点, {load_df.shape[0]} 小时)")
            else:
                print(f"✗ 月份 {month:2d}: 负荷文件不存在 - {load_file}")
            
            # 加载新能源数据
            renewable_file = self.renewable_dir / f"{month}月_外受电典型日发电.csv"
            if renewable_file.exists():
                renewable_df = pd.read_csv(renewable_file, index_col=0)
                self.monthly_renewable[month] = renewable_df
                print(f"  外受电: {renewable_df.shape[1]} 个节点")
            else:
                print(f"  外受电文件不存在 - {renewable_file}")
        
        print(f"\n✓ 成功加载 {len(self.monthly_loads)} 个月的数据")
        
    def build_system_constants(self) -> Dict:
        """构建系统常量JSON"""
        print("\n步骤3: 构建系统常量参数")
        print("-" * 60)
        
        constants = {
            "metadata": {
                "description": "湖南电网系统常量参数（91节点）",
                "source": str(self.excel_path),
                "generated_at": datetime.now().isoformat(),
                "num_buses": len(self.bus_data),
                "num_lines": len(self.line_data)
            },
            "thermal_units": {},
            "hydro_units": {},
            "existing_psh": {},
            "transmission_lines": {},
            "buses": {}
        }
        
        # 1. 提取火电机组
        thermal_buses = self.bus_data[self.bus_data['Gen'] > 0]
        for _, row in thermal_buses.iterrows():
            unit_id = f"G{row['Bus']}"
            constants["thermal_units"][unit_id] = {
                "bus_id": int(row['Bus']),
                "bus_name": row['Name'],
                "station": row['Station'],
                "pmax_mw": float(row['Gen']),
                "pmin_mw": float(row['Gen']) * 0,  # 假设最小出力30%
                "cost_coef": 300.0,  # 默认成本系数（元/MWh）
                "ramp_up_mw": float(row['Gen']) * 1,  # 假设爬坡50%/h
                "ramp_down_mw": float(row['Gen']) * 1
            }
        print(f"✓ 提取 {len(constants['thermal_units'])} 个火电机组")
        
        # 2. 提取水电机组
        hydro_buses = self.bus_data[self.bus_data['Hyd'] > 0]
        for _, row in hydro_buses.iterrows():
            unit_id = f"H{row['Bus']}"
            constants["hydro_units"][unit_id] = {
                "bus_id": int(row['Bus']),
                "bus_name": row['Name'],
                "station": row['Station'],
                "pmax_mw": float(row['Hyd']),
                "pmin_mw": 0.0,
                "daily_limit_mwh": float(row['Hyd']) * 24 * 0.4,  # 假设40%容量因子
                "ramp_up_mw": float(row['Hyd']),  # 水电爬坡快
                "ramp_down_mw": float(row['Hyd']),
                "generation_cost": 0.0
            }
        print(f"✓ 提取 {len(constants['hydro_units'])} 个水电机组")
        
        # 3. 提取已建抽蓄
        psh_buses = self.bus_data[self.bus_data['Pump'] > 0]
        for _, row in psh_buses.iterrows():
            unit_id = f"PSH{row['Bus']}"
            power_mw = float(row['Pump'])
            energy_mwh = power_mw * 2  # 1:2配比
            constants["existing_psh"][unit_id] = {
                "bus_id": int(row['Bus']),
                "bus_name": row['Name'],
                "station": row['Station'],
                "power_capacity_mw": power_mw,
                "energy_capacity_mwh": energy_mwh,
                "efficiency": 0.75,
                "note": "已建抽蓄，按1:2功率容量配比"
            }
        print(f"✓ 提取 {len(constants['existing_psh'])} 座已建抽蓄")
        
        # 4. 提取输电线路
        for idx, row in self.line_data.iterrows():
            line_id = f"L{idx+1}"
            constants["transmission_lines"][line_id] = {
                "from_bus": int(row['From']),
                "to_bus": int(row['To']),
                "reactance_pu": float(row['X']),
                "capacity_mw": float(row['LIMIT'])
            }
        print(f"✓ 提取 {len(constants['transmission_lines'])} 条输电线路")
        
        # 5. 提取所有节点信息
        for _, row in self.bus_data.iterrows():
            bus_id = int(row['Bus'])
            constants["buses"][bus_id] = {
                "bus_name": row['Name'],
                "station": row['Station'],
                "has_thermal": row['Gen'] > 0,
                "has_hydro": row['Hyd'] > 0,
                "has_psh": row['Pump'] > 0
            }
        print(f"✓ 提取 {len(constants['buses'])} 个节点信息")
        
        return constants
    
    def generate_typical_day_files(self, output_dir: Path):
        """生成12个典型日数据文件"""
        print("\n步骤4: 生成典型日数据文件")
        print("-" * 60)
        
        typical_days_dir = output_dir / "typical_days"
        typical_days_dir.mkdir(parents=True, exist_ok=True)
        
        typical_days_summary = []
        
        for month in range(1, 13):
            if month not in self.monthly_loads:
                print(f"✗ 月份 {month} 无负荷数据，跳过")
                continue
            
            # 获取该月数据
            load_df = self.monthly_loads[month]
            renewable_df = self.monthly_renewable.get(month, None)
            
            # 构建典型日数据
            typical_day_data = []
            
            for hour_idx in range(24):
                hour_label = f"Hour {hour_idx + 1}"
                
                hour_data = {
                    "hour": hour_idx,
                    "loads": {},  # {bus_id: load_mw}
                    "renewable": {}  # {bus_id: generation_mw}
                }
                
                # 负荷数据
                if hour_label in load_df.index:
                    for bus_id in load_df.columns:
                        load_mw = load_df.loc[hour_label, bus_id]
                        if not pd.isna(load_mw):
                            hour_data["loads"][int(bus_id)] = float(load_mw)
                
                # 新能源数据
                if renewable_df is not None and hour_label in renewable_df.index:
                    for bus_id in renewable_df.columns:
                        gen_mw = renewable_df.loc[hour_label, bus_id]
                        if not pd.isna(gen_mw):
                            hour_data["renewable"][int(bus_id)] = float(gen_mw)
                
                typical_day_data.append(hour_data)
            
            # 保存JSON文件
            output_file = typical_days_dir / f"typical_day_month{month:02d}.json"
            with open(output_file, 'w', encoding='utf-8') as f:
                json.dump(typical_day_data, f, indent=2, ensure_ascii=False)
            
            typical_days_summary.append({
                "month": month,
                "file": str(output_file.name),
                "num_load_buses": len(load_df.columns),
                "num_renewable_buses": len(renewable_df.columns) if renewable_df is not None else 0,
                "total_load_mwh": sum(sum(h["loads"].values()) for h in typical_day_data),
                "total_renewable_mwh": sum(sum(h["renewable"].values()) for h in typical_day_data)
            })
            
            print(f"✓ 月份 {month:2d}: {output_file.name} "
                  f"({len(load_df.columns)} 负荷节点, "
                  f"{len(renewable_df.columns) if renewable_df is not None else 0} 新能源节点)")
        
        # 保存汇总信息
        summary_df = pd.DataFrame(typical_days_summary)
        summary_file = output_dir / "typical_days_summary.csv"
        summary_df.to_csv(summary_file, index=False, encoding='utf-8-sig')
        print(f"\n✓ 保存汇总信息: {summary_file}")
        
        return typical_days_summary
    
    def run(self, output_dir: str = "data/step1_preprocess_hunan"):
        """运行完整预处理流程"""
        output_path = Path(output_dir)
        output_path.mkdir(parents=True, exist_ok=True)
        timestamp = datetime.now().strftime("%Y%m%d_%H%M%S")
        
        # 1. 加载Excel数据
        self.load_excel_data()
        
        # 2. 加载月度数据
        self.load_monthly_data()
        
        # 3. 构建系统常量
        constants = self.build_system_constants()
        
        # 保存系统常量
        constants_file = output_path / f"system_constants_hunan_{timestamp}.json"
        with open(constants_file, 'w', encoding='utf-8') as f:
            json.dump(constants, f, indent=2, ensure_ascii=False)
        print(f"\n✓ 保存系统常量: {constants_file}")
        
        # 4. 生成典型日文件
        typical_days_summary = self.generate_typical_day_files(output_path)
        
        # 5. 生成总结报告
        self._print_summary(constants, typical_days_summary, constants_file)
        
        return constants_file, output_path / "typical_days"
    
    def _print_summary(self, constants, typical_days_summary, constants_file):
        """打印预处理总结"""
        print("\n" + "=" * 80)
        print("湖南电网数据预处理完成")
        print("=" * 80)
        
        print("\n📊 系统规模:")
        print(f"  节点数: {constants['metadata']['num_buses']}")
        print(f"  线路数: {constants['metadata']['num_lines']}")
        print(f"  火电机组: {len(constants['thermal_units'])} 台")
        print(f"  水电机组: {len(constants['hydro_units'])} 台")
        print(f"  已建抽蓄: {len(constants['existing_psh'])} 座")
        
        print("\n📅 典型日数据:")
        print(f"  月份数: {len(typical_days_summary)} 个")
        for info in typical_days_summary:
            print(f"  月份 {info['month']:2d}: {info['num_load_buses']} 负荷节点, "
                  f"{info['num_renewable_buses']} 新能源节点")
        
        print("\n📁 输出文件:")
        print(f"  系统常量: {constants_file}")
        print(f"  典型日数据: {constants_file.parent / 'typical_days'}/")
        
        print("\n✅ 数据已准备就绪，可以开始优化计算！")


def main():
    """主函数"""
    print("\n" + "🚀 " * 20)
    print("湖南电网数据预处理")
    print("🚀 " * 20 + "\n")
    
    # 配置路径
    excel_path = "data/src/Hunan_PSP_Input1107.xlsx"
    load_dir = "data/src"
    renewable_dir = "data/src"
    output_dir = "data/step1_preprocess_hunan"
    
    # 创建预处理器并运行
    preprocessor = HunanGridPreprocessor(
        excel_path=excel_path,
        load_dir=load_dir,
        renewable_dir=renewable_dir
    )
    
    constants_file, typical_days_dir = preprocessor.run(output_dir)
    
    print("\n" + "=" * 80)
    print("✨ 预处理完成！")
    print("=" * 80 + "\n")


if __name__ == '__main__':
    main()
