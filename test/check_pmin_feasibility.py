"""
Check if Pmin constraints could be causing infeasibility
"""

import json

system_data = json.load(open('data/step1_preprocess_hunan/system_constants_hunan_20251109_112638.json', encoding='utf-8'))
thermal_data = system_data['thermal_units']
hydro_data = system_data['hydro_units']
typical_day = json.load(open('data/step1_preprocess_hunan/typical_days/typical_day_month01.json', encoding='utf-8'))

print("=" * 80)
print("THERMAL UNIT ANALYSIS")
print("=" * 80)

total_pmax = 0
total_pmin = 0
for unit_id, params in thermal_data.items():
    pmax = params.get('pmax_mw', 3000.0)
    pmin = params.get('pmin_mw', 0.0)
    cost = params.get('cost_coef', 40.0)
    total_pmax += pmax
    total_pmin += pmin
    print(f"{unit_id:6s}: Pmax={pmax:7.0f} MW, Pmin={pmin:7.0f} MW ({100*pmin/pmax:5.1f}% ratio), Cost={cost:6.2f}")

print(f"\nTOTAL: Pmax={total_pmax:7.0f} MW, Pmin={total_pmin:7.0f} MW ({100*total_pmin/total_pmax:5.1f}% ratio)")

print("\n" + "=" * 80)
print("MINIMUM LOAD CHECK")
print("=" * 80)

min_load = min(sum(typical_day[t]['loads'].values()) for t in range(24))
max_load = max(sum(typical_day[t]['loads'].values()) for t in range(24))

print(f"Peak load: {max_load:,.0f} MW")
print(f"Min load: {min_load:,.0f} MW")
print(f"Total thermal Pmin: {total_pmin:,.0f} MW")

if total_pmin > min_load:
    print(f"\n❌ PROBLEM: Total Pmin ({total_pmin:,.0f}) > Min Load ({min_load:,.0f})")
    print("This means system CANNOT reduce thermal generation enough in off-peak hours!")
    print("This would make the system INFEASIBLE")
else:
    print(f"\n✓ OK: Total Pmin ({total_pmin:,.0f}) ≤ Min Load ({min_load:,.0f})")

print("\n" + "=" * 80)
print("HYDRO UNIT ANALYSIS")
print("=" * 80)

hydro_pmax = 0
hydro_daily_limit = 0
for unit_id, params in hydro_data.items():
    pmax = params.get('pmax_mw', 1800.0)
    daily = params.get('daily_limit_mwh', 8640.0)
    hydro_pmax += pmax
    hydro_daily_limit += daily
    print(f"{unit_id:6s}: Pmax={pmax:7.0f} MW, Daily_limit={daily:7.0f} MWh ({daily/pmax:5.1f}h avg)")

print(f"\nTOTAL: Pmax={hydro_pmax:7.0f} MW, Daily_limit={hydro_daily_limit:7.0f} MWh")

# Calculate if hydro can meet part of peak demand
print(f"\nHydro can contribute up to {hydro_pmax} MW to peak (20% of {max_load:,.0f} MW peak)")

print("\n" + "=" * 80)
print("RENEWABLE ANALYSIS")
print("=" * 80)

for t in range(24):
    renewable = sum(typical_day[t]['renewable'].values())
    load = sum(typical_day[t]['loads'].values())
    print(f"Hour {t:2d}: Renewable={renewable:7,.0f} MW, Load={load:7,.0f} MW, Gap={load-renewable:7,.0f} MW")
