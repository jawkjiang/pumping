"""
Detailed comparison of step5b vs step7 subproblem setup
to identify root cause of infeasibility in step7
"""

import json
import sys

# Load system data
with open('data/step1_preprocess_hunan/system_constants_hunan_20251109_112638.json', encoding='utf-8') as f:
    system_data = json.load(f)

# Extract key data structures
buses = system_data['buses']
thermal_units = system_data['thermal_units']
hydro_units = system_data['hydro_units']
transmission_lines = system_data['transmission_lines']
existing_psh = system_data['existing_psh']
renewable = system_data['renewable']
loads = system_data['loads']

print("=" * 80)
print("SYSTEM DATA STRUCTURE VERIFICATION")
print("=" * 80)

print(f"\n1. BUSES: {len(buses)} total")
print(f"   Sample bus IDs: {list(buses.keys())[:5]}")

print(f"\n2. THERMAL UNITS: {len(thermal_units)}")
print(f"   Sample: {list(thermal_units.keys())[:3]}")
for uid, unit in list(thermal_units.items())[:2]:
    print(f"     {uid}: bus_id={unit['bus_id']}, p_max={unit['p_max']}, p_min={unit['p_min']}")

print(f"\n3. HYDRO UNITS: {len(hydro_units)}")
for uid, unit in hydro_units.items():
    print(f"   {uid}: bus_id={unit['bus_id']}, p_max={unit['p_max']}, e_max={unit['e_max']}")

print(f"\n4. TRANSMISSION LINES: {len(transmission_lines)}")
print(f"   Sample: {list(transmission_lines.keys())[:3]}")

print(f"\n5. EXISTING PSH: {len(existing_psh)}")
for pid, psh in existing_psh.items():
    print(f"   {pid}: bus_id={psh['bus_id']}, p={psh['power_capacity_mw']}, e={psh['energy_capacity_mwh']}")

print(f"\n6. RENEWABLE BUSES: {len(renewable)}")
for bid in renewable.keys():
    print(f"   Bus {bid}: {renewable[bid]} MW")

print(f"\n7. TOTAL LOAD BUSES: {len(loads)}")
total_load = sum(loads.values()) if isinstance(loads, dict) else sum([l for l in loads.values()])
print(f"   Type: {type(loads)}")
print(f"   Total load: {total_load} MWh")
if isinstance(loads, dict):
    print(f"   Non-zero load buses: {len([b for b in loads if loads[b] > 0])}")

print("\n" + "=" * 80)
print("CONSTRAINT COUNTING COMPARISON")
print("=" * 80)

# Calculate approximate constraint counts
num_buses = len(buses)
num_thermal = len(thermal_units)
num_hydro = len(hydro_units)
num_existing_psh = len(existing_psh)
num_transmission = len(transmission_lines)
num_renewable = len(renewable)
num_hours = 24

print(f"\nAssuming 24-hour subproblem:")
print(f"  - Thermal units: {num_thermal} × 24 hours")
print(f"  - Hydro units: {num_hydro} × 24 hours")
print(f"  - Existing PSH: {num_existing_psh} × 24 hours")
print(f"  - Renewable buses: {num_renewable} × 24 hours")
print(f"  - Transmission lines: {num_transmission}")
print(f"  - Power balance constraints: {num_buses} × 24 hours = {num_buses * 24}")

# Key differences between step5b and step7
print("\n" + "=" * 80)
print("KEY DIFFERENCES: STEP5B vs STEP7")
print("=" * 80)

print("""
STEP5B (step5_multiObjectiveBenders.py):
- add_existing_psh_variables() includes renewable generation
- add_existing_psh_operation_constraints() adds renewable balance constraint
- Power balance: P_thermal + P_hydro + P_existing_psh + P_renewable = Demand + P_load_shed

STEP7 (step7_dfi_fixed_speed_comparison.py):
- add_existing_psh_variables() at lines 619-623
  * Creates renewable_actual[b,h] and renewable_curtail[b,h] variables
  * But only for buses in renewable_buses set (which is {'11', '81', '86'})
- add_existing_psh_operation_constraints() at lines 656-710
  * Line 683-698: Renewable balance constraint
    - renewable_actual[b,h] + renewable_curtail[b,h] = renewable[b] * u_t[h]
  * BUT: This only iterates over renewable_buses = {'11', '81', '86'}
  
CRITICAL QUESTION:
If renewable_buses = {11, 81, 86}, but loads exist on ALL 91 buses,
how is power balance satisfied on buses WITHOUT renewable?
""")

print("\n" + "=" * 80)
print("POWER BALANCE EQUATION COMPARISON")
print("=" * 80)

print("""
STEP7 Power balance (lines 704-710):

for b in power_buses:
    for h in range(24):
        expr = (
            thermal_gen[b][h] + hydro_gen[b][h] + 
            psh_pump[b][h] + psh_gen[b][h] + 
            renewable_actual[b][h] - renewable_curtail[b][h] - 
            transmission_flow_in[b][h] + transmission_flow_out[b][h]
            == loads[b] - load_shed[b][h]
        )

PROBLEM: For buses b NOT in renewable_buses (80 out of 91 buses):
- renewable_actual[b][h] is NOT created (only if b in renewable_buses)
- renewable_curtail[b][h] is NOT created (only if b in renewable_buses)
- So gurobi substitutes 0 for these variables automatically

But line 683-698 ONLY sets renewable balance for buses in renewable_buses.
This means buses 11, 81, 86 WILL satisfy renewable balance.
Other 88 buses will have renewable_actual=0, renewable_curtail=0 implicitly.

Is this CORRECT? YES, because other buses don't HAVE renewable generation.

THEN WHY IS STEP7 INFEASIBLE?
""")

# Try to identify the actual constraint that's causing infeasibility
print("\n" + "=" * 80)
print("HYPOTHESIS: MISSING CONSTRAINTS OR DATA")
print("=" * 80)

print("""
Possibilities:
1. Existing PSH constraints not being added correctly?
   - Lines 695-709 add PSH constraints
   - But are they checking the right keys?

2. Transmission line constraints missing?
   - Lines 663-668 add transmission constraints
   - Are PTDFs correct?

3. Renewable data mismatch?
   - Diagnostic uses same renewable data, but works
   - So probably not the issue

4. Load balance equation incorrect?
   - Power balance uses "loads[b]" but loads might be dict or array
   - Type mismatch could cause issues

5. Pmin/Pmax constraints blocking all generation?
   - Thermal or hydro Pmin constraints too high?
""")

# Let's check if loads is dict or array
print("\n" + "=" * 80)
print("DATA TYPE VERIFICATION")
print("=" * 80)

print(f"\nloads type: {type(loads)}")
print(f"loads keys (sample): {list(loads.keys())[:5] if isinstance(loads, dict) else 'N/A - is array'}")

if isinstance(loads, dict):
    print(f"loads[str(0)]: {loads.get('0', 'KEY NOT FOUND')}")
    print(f"loads['0']: {loads.get('0', 'KEY NOT FOUND')}")
    print(f"loads[0]: {loads.get(0, 'KEY NOT FOUND')}")
    print(f"\nAll load keys (string version):")
    for b_id in ['0', '1', '19', '30', '88', '11', '81', '86']:
        print(f"  loads['{b_id}']: {loads.get(b_id, 'NOT FOUND')}")

print("\n" + "=" * 80)
print("CONCLUSION")
print("=" * 80)
print("""
Next steps to debug:
1. Verify loads indexing (string vs int) in power_balance constraint
2. Add debug output to step7 subproblem to print psh_capacity values
3. Check if PSH constraints are actually being added
4. Compare line-by-line constraint generation with step5b
""")
