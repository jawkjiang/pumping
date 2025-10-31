"""
数据预处理脚本
解决索引对齐问题，建立规范的数据结构

功能：
1. 合并load、pv、wind三个CSV文件为统一的时序数据表
2. 将异构的系统参数数据（火电、水电、输电线路）导出为JSON常量文件
3. 创建从0开始的day_index（0-based）对齐索引
4. 生成规范的输出文件供后续使用
"""

import pandas as pd
import json
from pathlib import Path
from datetime import datetime

# 配置路径
SRC_DIR = Path(__file__).parent / 'data' / 'src'
OUTPUT_DIR = Path(__file__).parent / 'data' / 'step1_preprocess'
OUTPUT_DIR.mkdir(exist_ok=True)

def load_timeseries_data():
    """加载并合并时序数据（load、pv、wind）"""
    print("=" * 60)
    print("步骤 1: 加载时序数据")
    print("=" * 60)
    
    # 读取三个CSV文件
    load_df = pd.read_csv(SRC_DIR / 'load.csv', sep=';')
    pv_df = pd.read_csv(SRC_DIR / 'pv.csv', sep=';')
    wind_df = pd.read_csv(SRC_DIR / 'wind.csv', sep=';')
    
    print(f"✓ 加载 load.csv: {len(load_df)} 条记录")
    print(f"✓ 加载 pv.csv: {len(pv_df)} 条记录")
    print(f"✓ 加载 wind.csv: {len(wind_df)} 条记录")
    
    # 解析时间戳（统一为UTC时区避免警告）
    load_df['Datetime'] = pd.to_datetime(load_df['Datetime'], utc=True)
    pv_df['Datetime'] = pd.to_datetime(pv_df['Datetime'], utc=True)
    wind_df['Datetime'] = pd.to_datetime(wind_df['Datetime'], utc=True)
    
    # 合并数据
    merged_df = load_df.merge(pv_df, on='Datetime', suffixes=('', '_pv'))
    merged_df = merged_df.merge(wind_df, on='Datetime', suffixes=('', '_wind'))
    
    # 重命名列为规范名称
    merged_df.rename(columns={
        'Elia Grid Load': 'load_mw',
        'Measured & Upscaled': 'pv_mw',
        'Measured & Upscaled_wind': 'wind_mw'
    }, inplace=True)
    
    # 确保Datetime列为datetime类型
    merged_df = merged_df.copy()
    merged_df['Datetime'] = pd.to_datetime(merged_df['Datetime'])
    
    print(f"✓ 合并完成: {len(merged_df)} 条记录")
    
    return merged_df


def add_index_columns(df):
    """添加规范的索引列"""
    print("\n" + "=" * 60)
    print("步骤 2: 创建索引列")
    print("=" * 60)
    
    # 提取日期和小时
    df['date'] = df['Datetime'].dt.date
    df['hour'] = df['Datetime'].dt.hour
    
    # 创建0-based的day_index（核心修复：从0开始）
    unique_dates = df['date'].unique()
    date_to_index = {date: idx for idx, date in enumerate(unique_dates)}
    df['day_index'] = df['date'].map(date_to_index)
    
    # 创建hour_of_year（全年小时序号，从0开始）
    df['hour_of_year'] = range(len(df))
    
    # 创建时段标签（T1-T24）
    df['time_label'] = df['hour'].apply(lambda h: f'T{h+1}')
    
    print(f"✓ 总天数: {len(unique_dates)} 天")
    print(f"✓ day_index 范围: 0 到 {len(unique_dates)-1}")
    print(f"✓ 示例映射:")
    for i in [0, 1, 186, 187]:
        if i < len(unique_dates):
            print(f"  - day_index={i} → {unique_dates[i]}")
    
    return df


def extract_system_constants():
    """提取系统常量参数（火电、水电、输电线路）"""
    print("\n" + "=" * 60)
    print("步骤 3: 提取系统常量参数")
    print("=" * 60)
    
    # 读取Excel文件
    excel_path = SRC_DIR / 'PSP_Input.xlsx'
    df_gen = pd.read_excel(excel_path, sheet_name='GENDATA')
    df_hyd = pd.read_excel(excel_path, sheet_name='HYDDATA')
    df_line = pd.read_excel(excel_path, sheet_name='LineData')
    
    # 构建常量字典
    constants = {
        "metadata": {
            "description": "电力系统常量参数（火电、水电、输电线路）",
            "source": "PSP_Input.xlsx",
            "generated_at": datetime.now().isoformat(),
            "note": "储能电站容量（B1, B2等）是优化决策变量，不在此常量表中"
        },
        "thermal_units": {},
        "hydro_units": {},
        "transmission_lines": {}
    }
    
    # 1. 提取火电机组参数
    for _, row in df_gen.iterrows():
        unit_name = row['Unnamed: 0']
        constants["thermal_units"][unit_name] = {
            "pmin_mw": float(row['PMIN']),          # 最小出力 (MW)
            "pmax_mw": float(row['PMAX']),          # 最大出力 (MW)
            "cost_coef": float(row['B']),           # 成本系数 (元/MWh)
            "ramp_up_mw": float(row['RU']),         # 爬坡上限 (MW/h)
            "ramp_down_mw": float(row['RD'])        # 爬坡下限 (MW/h)
        }
    
    # 2. 提取水电机组参数
    for _, row in df_hyd.iterrows():
        unit_name = row['Unnamed: 0']
        constants["hydro_units"][unit_name] = {
            "pmin_mw": float(row['PMIN']),          # 最小出力 (MW)
            "pmax_mw": float(row['PMAX']),          # 最大出力 (MW)
            "daily_limit_mwh": float(row['B']),     # 日发电量上限 (MWh)
            "ramp_up_mw": float(row['RU']),         # 爬坡上限 (MW/h)
            "ramp_down_mw": float(row['RD'])        # 爬坡下限 (MW/h)
        }
    
    # 3. 提取输电线路参数
    for _, row in df_line.iterrows():
        line_name = row['Unnamed: 0']
        constants["transmission_lines"][line_name] = {
            "from_bus": int(row['From']),           # 起始节点
            "to_bus": int(row['To']),               # 终止节点
            "reactance": float(row['X']),           # 电抗 (p.u.)
            "capacity_mw": float(row['LIMIT'])      # 传输容量上限 (MW)
        }
    
    # 打印摘要
    print(f"✓ 提取 {len(constants['thermal_units'])} 个火电机组参数:")
    for unit, params in constants['thermal_units'].items():
        print(f"  - {unit}: Pmax={params['pmax_mw']} MW, Cost={params['cost_coef']} 元/MWh")
    
    print(f"\n✓ 提取 {len(constants['hydro_units'])} 个水电机组参数:")
    for unit, params in constants['hydro_units'].items():
        print(f"  - {unit}: Pmax={params['pmax_mw']} MW, Daily={params['daily_limit_mwh']} MWh")
    
    print(f"\n✓ 提取 {len(constants['transmission_lines'])} 条输电线路参数:")
    for line, params in constants['transmission_lines'].items():
        print(f"  - {line}: Bus{params['from_bus']}→Bus{params['to_bus']}, "
              f"Capacity={params['capacity_mw']} MW")
    
    return constants


def save_outputs(df, constants):
    """保存处理后的数据"""
    print("\n" + "=" * 60)
    print("步骤 4: 保存输出文件")
    print("=" * 60)
    
    # 保存总输入表
    
    timestamp = datetime.now().strftime('%Y%m%d_%H%M%S')

    timeseries_path = OUTPUT_DIR / f'step1_timeseriesData_{timestamp}.csv'
    df.to_csv(timeseries_path, index=False, encoding='utf-8-sig')
    print(f"✓ 保存时序数据: {timeseries_path}")
    print(f"  列: {list(df.columns)}")
    
    # 保存JSON常量
    constants_path = Path(__file__).parent / f'step1_systemConstants_{timestamp}.json'
    with open(constants_path, 'w', encoding='utf-8') as f:
        json.dump(constants, f, indent=2, ensure_ascii=False)
    print(f"✓ 保存系统常量: {constants_path}")
    
    return timeseries_path, constants_path


def generate_summary(df, timeseries_path, constants_path):
    """生成数据摘要"""
    print("\n" + "=" * 60)
    print("数据预处理完成 - 摘要信息")
    print("=" * 60)
    
    print(f"\n📊 时序数据统计:")
    print(f"  - 总记录数: {len(df):,}")
    print(f"  - 时间范围: {df['Datetime'].min()} 至 {df['Datetime'].max()}")
    print(f"  - 总天数: {df['day_index'].max() + 1}")
    print(f"  - 负荷范围: {df['load_mw'].min():.1f} - {df['load_mw'].max():.1f} MW")
    print(f"  - 光伏范围: {df['pv_mw'].min():.1f} - {df['pv_mw'].max():.1f} MW")
    print(f"  - 风电范围: {df['wind_mw'].min():.1f} - {df['wind_mw'].max():.1f} MW")
    
    print(f"\n📁 输出文件:")
    print(f"  1. 时序数据表: {timeseries_path}")
    print(f"  2. 系统常量: {constants_path}")
    
    print(f"\n✅ 关键改进:")
    print(f"  ✓ day_index 从 0 开始（0-based），解决原索引bug")
    print(f"  ✓ 统一时序数据格式（load/pv/wind合并）")
    print(f"  ✓ 异构参数独立为JSON常量")
    print(f"  ✓ 清晰的列名和索引结构")
    
    # 验证关键索引
    print(f"\n🔍 索引验证:")
    day_186 = df[df['day_index'] == 186]['date'].iloc[0]
    day_187 = df[df['day_index'] == 187]['date'].iloc[0]
    print(f"  - day_index=186 (原Day 187) → {day_186}")
    print(f"  - day_index=187 (原Day 188) → {day_187}")


def main():
    """主流程"""
    print("\n" + "🚀 " * 20)
    print("数据预处理 - 建立规范化数据结构")
    print("🚀 " * 20 + "\n")
    
    # 1. 加载和合并时序数据
    df = load_timeseries_data()
    
    # 2. 添加索引列
    df = add_index_columns(df)
    
    # 3. 提取系统常量
    constants = extract_system_constants()
    
    # 4. 保存输出
    timeseries_path, constants_path = save_outputs(df, constants)
    
    # 5. 生成摘要
    generate_summary(df, timeseries_path, constants_path)
    
    print("\n" + "=" * 60)
    print("✨ 预处理完成！可以开始使用规范化数据进行开发")
    print("=" * 60 + "\n")


if __name__ == '__main__':
    main()
