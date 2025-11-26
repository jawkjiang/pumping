"""
Minimal reproduction of step7 subproblem with detailed Gurobi output
to identify why it's infeasible
"""

import json
import sys
import gurobipy as gp
from gurobipy import GRB
sys.path.append('.')

from psh_unit import PSHUnit, PSHUnitParameters
from power_components import (
    ThermalUnit, ThermalUnitParameters,
    HydroUnit, HydroUnitParameters,
    TransmissionLine, TransmissionLineParameters,
    PowerBus, PowerBusParameters
)

# Load system data
system_data = json.load(open('data/step1_preprocess_hunan/system_constants_hunan_20251109_112638.json', encoding='utf-8'))
typical_day = json.load(open('data/step1_preprocess_hunan/typical_days/typical_day_month01.json', encoding='utf-8'))

buses_data = system_data['buses']
thermal_data = system_data['thermal_units']
hydro_data = system_data['hydro_units']
transmission_data = system_data['transmission_lines']
existing_psh_data = system_data['existing_psh']

# Build components
buses = {}
for bus_num in buses_data.keys():
    bus_id = f"B{bus_num}"
    bus_params = PowerBusParameters(
        bus_id=bus_id,
        bus_type="slack" if int(bus_num) == 1 else "PQ",
        base_voltage_kv=525.0,
        is_reference=(int(bus_num) == 1)
    )
    buses[bus_id] = PowerBus(bus_params)

thermal_units = {}
for unit_id, params in thermal_data.items():
    thermal_params = ThermalUnitParameters(
        unit_id=unit_id,
        bus_id=params.get('bus_id'),
        pmin_mw=params.get('pmin_mw', 0.0),
        pmax_mw=params.get('pmax_mw', 3000.0),
        cost_coef=params.get('cost_coef', 40.0),
        ramp_up_mw=params.get('ramp_up_mw', 2000.0),
        ramp_down_mw=params.get('ramp_down_mw', 2000.0),
    )
    thermal_units[unit_id] = ThermalUnit(thermal_params)

hydro_units = {}
for unit_id, params in hydro_data.items():
    hydro_params = HydroUnitParameters(
        unit_id=unit_id,
        bus_id=params.get('bus_id'),
        pmin_mw=params.get('pmin_mw', 0.0),
        pmax_mw=params.get('pmax_mw', 1800.0),
        daily_limit_mwh=params.get('daily_limit_mwh', 8640.0),
    )
    hydro_units[unit_id] = HydroUnit(hydro_params)

transmission_lines = {}
for line_id, params in transmission_data.items():
    line_params = TransmissionLineParameters(
        line_id=line_id,
        from_bus=f"B{params['from_bus']}",
        to_bus=f"B{params['to_bus']}",
        reactance_pu=params.get('reactance_pu', 0.01),
        capacity_mw=params.get('capacity_mw', 5000.0)
    )
    transmission_lines[line_id] = TransmissionLine(line_params)

existing_psh = {}
for unit_id, params in existing_psh_data.items():
    bus_id = f"B{params['bus_id']}"
    psh_params = PSHUnitParameters(
        unit_id=unit_id,
        bus_id=bus_id,
        psh_type='fixed_speed',
        min_power_capacity=params.get('power_capacity_mw', 2400.0),
        max_power_capacity=params.get('power_capacity_mw', 2400.0),
        min_energy_capacity=params.get('energy_capacity_mwh', 4800.0),
        max_energy_capacity=params.get('energy_capacity_mwh', 4800.0),
        charge_efficiency=params.get('efficiency', 0.75),
        discharge_efficiency=params.get('discharge_efficiency', 0.90)
    )
    existing_psh[unit_id] = PSHUnit(psh_params)

print(f"Built {len(thermal_units)} thermal, {len(hydro_units)} hydro, {len(existing_psh)} existing PSH units")

# Create subproblem model
month_data = typical_day
T = range(24)

model = gp.Model("Subproblem_Month1")
model.Params.OutputFlag = 1  # Enable Gurobi output
model.Params.LogToConsole = 1

# Add variables
for thermal in thermal_units.values():
    thermal.add_variables(model, 24)

for hydro in hydro_units.values():
    hydro.add_variables(model, 24)

# No candidate PSH in this test, only existing
for psh in existing_psh.values():
    psh.add_variables(
        model,
        time_horizon=24,
        is_master_problem=False,
        fixed_power_capacity=psh.params.max_power_capacity,
        fixed_energy_capacity=psh.params.max_energy_capacity,
        fixed_psh_type='fixed_speed'
    )

for line in transmission_lines.values():
    line.add_variables(model, 24)

for bus in buses.values():
    bus.add_variables(model, 24)

# Renewable variables
renewable_buses = set()
for hour_data in month_data:
    renewable_buses.update(hour_data['renewable'].keys())

renewable_actual = {}
renewable_curtail = {}
for bus_num in renewable_buses:
    bus_id = f"B{bus_num}"
    renewable_actual[bus_id] = model.addVars(T, lb=0.0, vtype=GRB.CONTINUOUS, name=f"renewable_actual_{bus_id}")
    renewable_curtail[bus_id] = model.addVars(T, lb=0.0, vtype=GRB.CONTINUOUS, name=f"renewable_curtail_{bus_id}")

load_shed = model.addVars(buses.keys(), T, lb=0.0, name="load_shed")

print(f"Created variables: renewable_buses={len(renewable_buses)}")

# Add constraints
print("\nAdding thermal constraints...")
for thermal in thermal_units.values():
    thermal.add_constraints(model, 24)

print("Adding hydro constraints...")
for hydro in hydro_units.values():
    hydro.add_constraints(model, 24)

print("Adding existing PSH constraints...")
for psh in existing_psh.values():
    print(f"  PSH {psh.params.unit_id} @ bus {psh.params.bus_id}")
    psh.add_constraints(model, 24, is_master_problem=False)

print("Adding transmission constraints...")
base_power = 100
for line in transmission_lines.values():
    for t in T:
        theta_from = buses[line.params.from_bus].get_theta(t)
        theta_to = buses[line.params.to_bus].get_theta(t)
        line.add_flow_constraint(model, t, theta_from, theta_to, base_power)

print("Adding renewable balance constraints...")
for t in T:
    for bus_num in renewable_buses:
        bus_id = f"B{bus_num}"
        renewable_gen = month_data[t]['renewable'].get(str(bus_num), 0.0)
        model.addConstr(
            renewable_actual[bus_id][t] + renewable_curtail[bus_id][t] == renewable_gen,
            name=f"renewable_balance_{bus_id}_t{t}"
        )

print("Adding power balance constraints...")
num_pb = 0
for t in T:
    hour_data = month_data[t]
    for bus_id, bus in buses.items():
        bus_num = int(bus_id[1:])
        
        generation = gp.LinExpr()
        
        for thermal in thermal_units.values():
            if thermal.params.bus_id == bus_id:
                generation += thermal.get_power(t)
        
        for hydro in hydro_units.values():
            if hydro.params.bus_id == bus_id:
                generation += hydro.get_power(t)
        
        for psh in existing_psh.values():
            if psh.params.bus_id == bus_id:
                generation += psh.get_net_injection(t)
        
        if bus_id in renewable_actual:
            generation += renewable_actual[bus_id][t]
        
        load_mw = hour_data['loads'].get(str(bus_num), 0.0)
        actual_load = load_mw - load_shed[bus_id, t]
        
        net_flow = gp.LinExpr()
        for line in transmission_lines.values():
            if line.params.from_bus == bus_id:
                net_flow += line.get_flow(t)
            elif line.params.to_bus == bus_id:
                net_flow -= line.get_flow(t)
        
        model.addConstr(
            generation == actual_load + net_flow,
            name=f"power_balance_{bus_id}_t{t}"
        )
        num_pb += 1

print(f"  Added {num_pb} power balance constraints")

# Add simple objective (just minimize load shedding for now)
load_shed_total = gp.quicksum(load_shed[bus_id, t] for bus_id in buses.keys() for t in T)
PENALTY_LOAD_SHED = 10000.0
objective = load_shed_total * PENALTY_LOAD_SHED

model.setObjective(objective, GRB.MINIMIZE)
model.update()

print(f"\nModel: {model.numVars} variables, {model.numConstrs} constraints")

# Solve
print("\n" + "="*80)
print("SOLVING...")
print("="*80 + "\n")

model.optimize()

print("\n" + "="*80)
print(f"Status: {model.status} ({gp.GurobiStatusCode[model.status]})")
print("="*80)

if model.status == GRB.OPTIMAL:
    print(f"\nOptimal objective: {model.objVal:,.2f}")
    load_shed_val = sum(load_shed[b, t].X for b in buses.keys() for t in T)
    print(f"Total load shedding: {load_shed_val:,.2f} MWh")
elif model.status == GRB.INFEASIBLE:
    print("\nModel is INFEASIBLE")
    print("\nComputing Irreducible Infeasible Subset (IIS)...")
    model.computeIIS()
    print(f"IIS: {model.IISConstr.size()} constraints, {model.IISVar.size()} variables")
    
    print("\nInfeasible constraints:")
    for c in model.getConstrs():
        if c.IISConstr:
            print(f"  {c.ConstrName}")
elif model.status == GRB.UNBOUNDED:
    print("\nModel is UNBOUNDED")
else:
    print(f"\nModel status: {gp.GurobiStatusCode[model.status]}")
