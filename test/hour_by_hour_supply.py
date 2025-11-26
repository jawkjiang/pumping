"""
Detailed hour-by-hour supply check
"""

import json

system_data = json.load(open('data/step1_preprocess_hunan/system_constants_hunan_20251109_112638.json', encoding='utf-8'))
typical_day = json.load(open('data/step1_preprocess_hunan/typical_days/typical_day_month01.json', encoding='utf-8'))

thermal_data = system_data['thermal_units']
hydro_data = system_data['hydro_units']

thermal_pmax = sum(u.get('pmax_mw', 3000) for u in thermal_data.values())
thermal_pmin = sum(u.get('pmin_mw', 0) for u in thermal_data.values())
hydro_pmax = sum(u.get('pmax_mw', 1800) for u in hydro_data.values())
psh_pmax = 5000

print("=" * 80)
print("HOUR-BY-HOUR SUPPLY ANALYSIS")
print("=" * 80)

print(f"\nAvailable generation capacities:")
print(f"  Thermal Pmin: {thermal_pmin:,.0f} MW (must run minimum)")
print(f"  Thermal Pmax: {thermal_pmax:,.0f} MW (can produce up to)")
print(f"  Hydro Pmax: {hydro_pmax:,.0f} MW")
print(f"  PSH Pmax: {psh_pmax:,.0f} MW")
print(f"  Renewable: Variable")

print(f"\n{'Hour':>5s} {'Load':>10s} {'Renewable':>10s} {'Gap_to_Renew':>15s} {'Thermal+Hydro':>15s} {'PSH_needed':>15s} {'Feasible?':>12s}")
print("=" * 95)

psh_energy = 5000  # 50% initial SOC with 10,000 MWh total
hydro_energy_used = 0
hydro_energy_limit = sum(u.get('daily_limit_mwh', 8640) for u in hydro_data.values())

for t in range(24):
    renewable = sum(typical_day[t]['renewable'].values())
    load = sum(typical_day[t]['loads'].values())
    gap_to_renewable = load - renewable
    
    # What thermal+hydro can provide
    # In best case: thermal at Pmax + hydro at Pmax (if energy allows)
    thermal_available = thermal_pmax
    hydro_available = min(hydro_pmax, (hydro_energy_limit - hydro_energy_used))
    
    thermal_hydro_total = thermal_available + hydro_available
    
    psh_needed = max(0, gap_to_renewable - thermal_hydro_total)
    
    # Update PSH energy (simplified)
    if psh_needed > 0:
        psh_energy -= psh_needed / 0.9  # discharge with efficiency loss
        hydro_energy_used += min(hydro_available, gap_to_renewable)
    else:
        # Might be able to charge PSH
        pass
    
    feasible = "✓" if psh_energy >= 0 else "✗ INFEAS"
    
    print(f"{t:5d} {load:10,.0f} {renewable:10,.0f} {gap_to_renewable:15,.0f} {thermal_hydro_total:15,.0f} {psh_needed:15,.0f} {feasible:>12s}")
    
    if psh_energy < 0:
        print(f"\n❌ PSH DEPLETED at Hour {t}")
        print(f"   PSH energy: {psh_energy:,.0f} MWh (deficit!)")
        break

print("\n" + "=" * 80)
print("KEY INSIGHT")
print("=" * 80)

total_renewable = sum(sum(typical_day[t]['renewable'].values()) for t in range(24))
total_load = sum(sum(typical_day[t]['loads'].values()) for t in range(24))
total_gap = total_load - total_renewable

thermal_daily = thermal_pmax * 24
hydro_daily = hydro_energy_limit

print(f"\nDaily totals:")
print(f"  Total load: {total_load:,.0f} MWh")
print(f"  Total renewable: {total_renewable:,.0f} MWh")
print(f"  Daily gap: {total_gap:,.0f} MWh")
print(f"\nDaily generation available:")
print(f"  Thermal (@ Pmax): {thermal_daily:,.0f} MWh")
print(f"  Hydro (daily limit): {hydro_daily:,.0f} MWh")
print(f"  Total thermal+hydro: {thermal_daily + hydro_daily:,.0f} MWh")
print(f"\nDaily feasibility: {thermal_daily + hydro_daily:,.0f} MWh ≥ {total_gap:,.0f} MWh gap? {'YES' if thermal_daily + hydro_daily >= total_gap else 'NO!'}")

if thermal_daily + hydro_daily >= total_gap:
    print(f"\n✓ System is theoretically feasible daily")
    print(f"\nPROBLEM: The issue is TIMING - not enough thermal/hydro during PEAK HOURS")
    print(f"Solution: Need storage (PSH) to shift energy from low-demand to high-demand hours")
    print(f"But current PSH capacity (5,000 MWh) may not be enough!")
