"""
诊断脚本：检查renewable_buses的数据类型和键匹配问题
"""
import json
from pathlib import Path

# 加载典型日数据
typical_days_dir = Path("data/step1_preprocess_hunan/typical_days")

month_data = []
for month in range(1, 13):
    file_path = typical_days_dir / f"typical_day_month{month:02d}.json"
    with open(file_path, 'r', encoding='utf-8') as f:
        day_data = json.load(f)
    month_data.append(day_data)

# 检查第一个月份的第一小时
hour_data = month_data[0][0]

print("=" * 80)
print("第1月第1小时数据诊断")
print("=" * 80)

print("\n[负荷数据]")
print(f"类型: {type(hour_data['loads'])}")
print(f"键类型: {type(list(hour_data['loads'].keys())[0]) if hour_data['loads'] else 'empty'}")
print(f"示例键值: {list(hour_data['loads'].keys())[:5]}")
print(f"数据样本: {dict(list(hour_data['loads'].items())[:3])}")

print("\n[新能源数据]")
print(f"类型: {type(hour_data['renewable'])}")
if isinstance(hour_data['renewable'], dict):
    print(f"键类型: {type(list(hour_data['renewable'].keys())[0]) if hour_data['renewable'] else 'empty'}")
    print(f"示例键值: {list(hour_data['renewable'].keys())[:5]}")
    print(f"数据样本: {dict(list(hour_data['renewable'].items())[:3])}")
elif isinstance(hour_data['renewable'], list):
    print(f"是LIST，元素类型: {type(hour_data['renewable'][0]) if hour_data['renewable'] else 'empty'}")
    print(f"内容样本: {hour_data['renewable'][:3]}")
else:
    print(f"其他类型")

# 检查renewable_buses集合
print("\n[renewable_buses集合构建]")
renewable_buses = set()
for hour_data in month_data:
    renewable_buses.update(hour_data['renewable'].keys())

print(f"renewable_buses类型: {type(renewable_buses)}")
print(f"renewable_buses中元素类型: {type(list(renewable_buses)[0]) if renewable_buses else 'empty'}")
print(f"renewable_buses内容: {sorted(renewable_buses)[:10]}")

# 检查bus_id生成
print("\n[bus_id生成问题]")
for bus_num in sorted(renewable_buses)[:3]:
    bus_id = f"B{bus_num}"
    print(f"  renewable.keys中的: {repr(bus_num)} → bus_id: {repr(bus_id)}")
    print(f"    在power_balance中会使用: int(bus_id[1:]) = {int(bus_id[1:])}")

# 检查可能的类型不匹配
print("\n[关键问题检查]")
print(f"renewable_buses中的keys是字符串: {isinstance(list(renewable_buses)[0], str)}")
print(f"在for bus_num in renewable_buses中，bus_num应该是: {type(list(renewable_buses)[0])}")
print(f"然后bus_id = f'B{{bus_num}}'会产生: {repr(f'B{list(renewable_buses)[0]}')}")

# 对比loads中的键
load_buses = set()
for hour_data in month_data:
    load_buses.update(hour_data['loads'].keys())

print(f"\nload_buses (from loads): {sorted(load_buses)[:10]}")
print(f"renewable_buses (from renewable): {sorted(renewable_buses)[:10]}")
print(f"是否完全相同: {load_buses == renewable_buses}")

# 检查在power_balance中的使用
print("\n[power_balance中的使用模式]")
print("步骤1: for bus_id, bus in self.buses.items()")
print("       bus_id为: 'B1', 'B2', ..., 'B91' (字符串)")
print("步骤2: bus_num = int(bus_id[1:]) → 1, 2, ..., 91 (整数)")
print("步骤3: load_mw = hour_data['loads'].get(str(bus_num), 0.0)")
print("       将整数转换回字符串，查询JSON中的键")
print("\n步骤4: if bus_id in renewable_actual")
print("       renewable_actual的键由renewable_buses生成")
print("       renewable_buses来自JSON的renewable.keys() → 字符串")

# 检查可能的不匹配
print("\n" + "=" * 80)
print("[关键发现]")
print("=" * 80)
renewable_list = sorted(renewable_buses)[:5]
for ren_bus in renewable_list:
    bus_id_from_ren = f"B{ren_bus}"
    print(f"\n从renewable得到的keys: {repr(ren_bus)}")
    print(f"  → bus_id = f'B{{ren_bus}}' = {repr(bus_id_from_ren)}")
    
    # 在power_balance中对应的bus_id应该是
    bus_num_int = int(ren_bus) if isinstance(ren_bus, str) and ren_bus.isdigit() else ren_bus
    print(f"  在power_balance中的bus_id应该是: 'B{bus_num_int}'")
    
    print(f"  是否匹配: {bus_id_from_ren == f'B{bus_num_int}'}")
