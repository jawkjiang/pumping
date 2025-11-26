"""
Detailed diagnosis script that reproduces step7 subproblem setup
to identify where infeasibility is coming from
"""

import json
import sys
from pathlib import Path

# Load system data
system_data = json.load(open('data/step1_preprocess_hunan/system_constants_hunan_20251109_112638.json', encoding='utf-8'))
typical_day = json.load(open('data/step1_preprocess_hunan/typical_days/typical_day_month01.json', encoding='utf-8'))

buses = system_data['buses']
thermal_units = system_data['thermal_units']
hydro_units = system_data['hydro_units']
transmission_lines = system_data['transmission_lines']
existing_psh = system_data['existing_psh']

print("=" * 80)
print("DATA STRUCTURE ANALYSIS")
print("=" * 80)

print(f"\n1. BUSES: {len(buses)} total")
print(f"   Bus IDs (sample): {list(buses.keys())[:10]}")

print(f"\n2. THERMAL UNITS: {len(thermal_units)}")
total_thermal_pmax = sum(u['pmax_mw'] for u in thermal_units.values())
print(f"   Total capacity: {total_thermal_pmax:.0f} MW")

print(f"\n3. HYDRO UNITS: {len(hydro_units)}")
total_hydro_pmax = sum(u['pmax_mw'] for u in hydro_units.values())
print(f"   Total capacity: {total_hydro_pmax:.0f} MW")

print(f"\n4. EXISTING PSH: {len(existing_psh)}")
total_existing_psh_pmax = sum(u['power_capacity_mw'] for u in existing_psh.values())
print(f"   Total capacity: {total_existing_psh_pmax:.0f} MW")

print(f"\n5. TRANSMISSION LINES: {len(transmission_lines)}")

print(f"\n6. TYPICAL DAY (Month 01) STRUCTURE:")
print(f"   - Hours in day: {len(typical_day)}")
print(f"   - Renewable buses: {len(typical_day[0]['renewable'])} (buses: {list(typical_day[0]['renewable'].keys())})")
print(f"   - Load buses: {len(typical_day[0]['loads'])}")

print("\n" + "=" * 80)
print("LOAD AND RENEWABLE ANALYSIS")
print("=" * 80)

# Calculate total renewable availability
total_renewable_per_hour = [sum(typical_day[t]['renewable'].values()) for t in range(24)]
avg_renewable = sum(total_renewable_per_hour) / 24
print(f"\nRenewable generation (hour average): {avg_renewable:.2f} MW")
print(f"  - Peak hour: {max(total_renewable_per_hour):.2f} MW (hour {total_renewable_per_hour.index(max(total_renewable_per_hour))})")
print(f"  - Min hour: {min(total_renewable_per_hour):.2f} MW (hour {total_renewable_per_hour.index(min(total_renewable_per_hour))})")

# Calculate total load
total_load_per_hour = [sum(typical_day[t]['loads'].values()) for t in range(24)]
avg_load = sum(total_load_per_hour) / 24
print(f"\nLoad (hour average): {avg_load:.2f} MWh")
print(f"  - Peak hour: {max(total_load_per_hour):.2f} MWh (hour {total_load_per_hour.index(max(total_load_per_hour))})")
print(f"  - Min hour: {min(total_load_per_hour):.2f} MWh (hour {total_load_per_hour.index(min(total_load_per_hour))})")

print("\n" + "=" * 80)
print("SUPPLY VS DEMAND CHECK")
print("=" * 80)

total_thermal_available = total_thermal_pmax
total_hydro_available = total_hydro_pmax  # Max daily limit is 8640 MWh typically
total_existing_psh_available = total_existing_psh_pmax
peak_load = max(total_load_per_hour)
avg_renewable_available = avg_renewable

print(f"\nPeak hour load: {peak_load:.2f} MW")
print(f"\nSupply capacity:")
print(f"  - Thermal: {total_thermal_available:.0f} MW")
print(f"  - Hydro: {total_hydro_available:.0f} MW (limited by daily energy)")
print(f"  - Existing PSH: {total_existing_psh_available:.0f} MW (limited by stored energy)")
print(f"  - Renewable (avg): {avg_renewable_available:.0f} MW")
print(f"  - Total available: {total_thermal_available + total_hydro_available + total_existing_psh_available + avg_renewable_available:.0f} MW")

print(f"\nCan system supply peak load?")
print(f"  Thermal + Hydro + PSH + Renewable = {total_thermal_available + total_hydro_available + total_existing_psh_available + avg_renewable_available:.0f} > Peak Load {peak_load:.0f}?")
if total_thermal_available + total_hydro_available + total_existing_psh_available + avg_renewable_available > peak_load:
    print(f"  YES - System has sufficient capacity")
else:
    print(f"  NO - System CANNOT meet peak load")

print("\n" + "=" * 80)
print("ENERGY BALANCE CHECK")
print("=" * 80)

# Total daily energy needed
total_daily_energy_need = sum(total_load_per_hour)
print(f"\nTotal daily energy need: {total_daily_energy_need:.0f} MWh")

# Total renewable energy available per day
total_renewable_daily = sum(total_renewable_per_hour)
print(f"Total renewable daily: {total_renewable_daily:.0f} MWh")

# Remaining need to be met by thermal + hydro
remaining_need = total_daily_energy_need - total_renewable_daily
print(f"Energy need after renewable: {remaining_need:.0f} MWh")

# Check if thermal can meet
total_thermal_daily = total_thermal_available * 24  # Max if running at full capacity
print(f"\nThermal daily capacity: {total_thermal_daily:.0f} MWh (if running 24h at full power)")
if total_thermal_daily > remaining_need:
    print(f"  YES - Thermal alone can cover")
else:
    print(f"  NO - Thermal cannot cover")

print("\n" + "=" * 80)
print("HYPOTHESIS: WHY STEP7 SAYS INFEASIBLE")
print("=" * 80)

print("""
Possible reasons:

1. Pmin constraints too high?
   - Each thermal unit has a minimum power requirement
   - If Pmin_total > available demand in off-peak hours, system is infeasible

2. Ramp-rate constraints?
   - If generation must ramp between hours and ramp rates are too strict

3. Hydro daily energy limits?
   - If hydro daily_limit_mwh is too low for the assigned load

4. PSH state-of-charge constraints?
   - If PSH starts empty and can't charge fast enough to help

5. Transmission line congestion?
   - If lines can't carry power to where it's needed

6. Power balance indexing mismatch?
   - Step7 tries to access loads[bus_num] but bus_num is int
   - Yet typical_day JSON has string keys like '3', '4', '5'
   - Lines 735-736 do .get(bus_num, 0.0) for int key
   - But dictionary has string keys!

CRITICAL BUG FOUND:
Line 735-736 in step7:
    total_load = sum(
        month_data[t]['loads'].get(bus_num, 0.0)
        for t in T for bus_num in month_data[t]['loads'].keys()
    )

This iterates over string keys in month_data[t]['loads'].keys()
But passes bus_num (string) to .get()
So this should work...

BUT line 697:
    load_mw = hour_data['loads'].get(str(bus_num), 0.0)
    
Here bus_num is converted from bus_id 'B3' -> int(bus_id[1:]) = 3
Then converted back to string: str(bus_num) = '3'
This should match keys like '3', '4', '5'...

Let me check if power_balance constraint is correct...
""")

print("\n" + "=" * 80)
print("CHECKING BUS INDEXING")
print("=" * 80)

# Simulate what step7 does for the first time step
t = 0
hour_data = typical_day[t]
bus_list = list(buses.keys())
print(f"\nBuses in system: {len(bus_list)}")
print(f"Bus IDs (sample): {bus_list[:10]}")

# Convert bus numbers to bus_ids like step7 does
bus_ids_like_step7 = {f"B{b}": b for b in bus_list}
print(f"Bus IDs converted (sample): {[f'B{b}' for b in bus_list[:10]]}")

load_coverage = 0
for bus_num in bus_list:
    load_mw = hour_data['loads'].get(str(bus_num), 0.0)
    if load_mw > 0:
        load_coverage += 1

print(f"\nLoads covered in hour 0: {load_coverage} / {len(bus_list)} buses")
print(f"Load coverage ratio: {100*load_coverage/len(bus_list):.1f}%")

# Check which buses have no load
buses_with_load = set(k for k in hour_data['loads'].keys())
buses_in_system = set(str(b) for b in bus_list)
buses_without_load = buses_in_system - buses_with_load
print(f"\nBuses WITHOUT load: {len(buses_without_load)}")
print(f"  Sample: {sorted(list(buses_without_load))[:10]}")

print("\n" + "=" * 80)
print("GENERATION BUS CHECK")
print("=" * 80)

gen_buses = set()
thermal_bus_list = []
for unit in thermal_units.values():
    gen_buses.add(unit['bus_id'])
    thermal_bus_list.append(unit['bus_id'])
    
hydro_bus_list = []
for unit in hydro_units.values():
    gen_buses.add(unit['bus_id'])
    hydro_bus_list.append(unit['bus_id'])
    
psh_bus_list = []
for unit in existing_psh.values():
    gen_buses.add(unit['bus_id'])
    psh_bus_list.append(unit['bus_id'])

print(f"\nBuses with generation: {len(gen_buses)}")
print(f"  Thermal buses: {thermal_bus_list}")
print(f"  Hydro buses: {hydro_bus_list}")
print(f"  PSH buses: {psh_bus_list}")
print(f"  Renewable buses: {list(hour_data['renewable'].keys())}")

# Check if there are isolated buses
print(f"\nBuses requiring external supply for feasibility:")
for bus_num in sorted(bus_list, key=lambda x: int(x)):
    has_local_generation = str(bus_num) in gen_buses or str(bus_num) in hour_data['renewable'].keys()
    has_load = str(bus_num) in hour_data['loads']
    if has_load and not has_local_generation:
        print(f"  Bus {bus_num}: has load {hour_data['loads'].get(str(bus_num), 0):.1f} MW but NO local generation")
