"""
Trace through step7's loading and verify all PSH parameters are correct
"""

import json

system_data = json.load(open('data/step1_preprocess_hunan/system_constants_hunan_20251109_112638.json', encoding='utf-8'))
existing_psh_data = system_data.get('existing_psh', {})

print("=" * 80)
print("EXISTING PSH PARAMETERS FROM SYSTEM_CONSTANTS")
print("=" * 80)

for unit_id, params in existing_psh_data.items():
    print(f"\n{unit_id}:")
    for k, v in params.items():
        print(f"  {k}: {v}")

print("\n" + "=" * 80)
print("PSH UNIT BUILD CHECK (simulating step7)")
print("=" * 80)

psh_params_list = []
for unit_id, params in existing_psh_data.items():
    bus_id = f"B{params['bus_id']}"
    power_mw = params.get('power_capacity_mw', 2400.0)
    energy_mwh = params.get('energy_capacity_mwh', power_mw * 6.0)
    
    print(f"\n{unit_id} @ {bus_id}:")
    print(f"  Power: {power_mw} MW")
    print(f"  Energy: {energy_mwh} MWh")
    print(f"  Efficiency: {params.get('efficiency', 0.75)}")
    
    psh_params_list.append({
        'unit_id': unit_id,
        'bus_id': bus_id,
        'power': power_mw,
        'energy': energy_mwh,
    })

print("\n" + "=" * 80)
print("TOTAL PSH CAPACITY")
print("=" * 80)

total_power = sum(p['power'] for p in psh_params_list)
total_energy = sum(p['energy'] for p in psh_params_list)

print(f"Total power capacity: {total_power} MW")
print(f"Total energy capacity: {total_energy} MWh")
print(f"Initial SOC at 0.5: {total_energy * 0.5} MWh available")

print("\n" + "=" * 80)
print("QUESTION: Is this enough to help during peak demand?")
print("=" * 80)

typical_day = json.load(open('data/step1_preprocess_hunan/typical_days/typical_day_month01.json', encoding='utf-8'))

# Simulate energy balance with PSH at 50% initial SOC
psh_energy = total_energy * 0.5
for t in range(24):
    renewable = sum(typical_day[t]['renewable'].values())
    load = sum(typical_day[t]['loads'].values())
    gap = load - renewable
    
    print(f"Hour {t:2d}: Gap={gap:7,.0f} MW, PSH_energy={psh_energy:7,.0f} MWh", end="")
    
    # Assume PSH discharge for 1 hour at full capacity
    psh_discharge = min(total_power, gap)  # discharge at most the gap
    psh_energy -= psh_discharge / 0.9  # accounting for efficiency loss
    
    if psh_energy < 0:
        print(f" → PSH DEPLETED! (need {-psh_energy:.0f} MWh more)")
        break
    else:
        print(f" → OK")
