"""
Line-by-line comparison of step5b._solve_subproblem vs step7._solve_subproblem
to find the ROOT CAUSE of infeasibility
"""

print("=" * 100)
print("STEP5B SUBPROBLEM STRUCTURE (from step5_multiObjectiveBenders.py)")
print("=" * 100)

step5b_structure = """
Lines 685-730: Add variables
  - thermal.add_variables(model, 24)
  - hydro.add_variables(model, 24)
  - psh.add_variables(model, 24, is_master_problem=False, fixed_power_capacity, fixed_energy_capacity)
  - line.add_variables(model, 24)
  - bus.add_variables(model, 24)
  - renewable_actual_b3, renewable_actual_b6, renewable_curtail_b3, renewable_curtail_b6
  - load_shed[bus_id, t]

Lines 731-741: Add constraints (BEFORE setObjective!)
  - thermal.add_constraints(model, 24)
  - hydro.add_constraints(model, 24)
  - psh.add_constraints(model, 24, is_master_problem=False)
  - line.add_flow_constraint(model, t, theta_from, theta_to, base_power)
  - renewable balance (hardcoded for B3, B6)
  - power balance (hardcoded for B3, B6)
  - renewable utilization constraint (0.3 * total)
  - load shed constraint (0.15 * total)
  - line capacity constraint (0.98 ratio)

Lines 778-858: Set objective function
  - thermal_cost
  - curtailment_penalty
  - load_shed_penalty
  
Lines 862-864: model.update() + model.optimize()
"""

print(step5b_structure)

print("\n" + "=" * 100)
print("STEP7 SUBPROBLEM STRUCTURE (from step7_dfi_fixed_speed_comparison.py)")
print("=" * 100)

step7_structure = """
Lines 573-627: Add variables
  - thermal.add_variables(model, 24)
  - hydro.add_variables(model, 24)
  - psh.add_variables() for candidate PSH (if installed)
  - psh.add_variables() for existing PSH
  - line.add_variables(model, 24)
  - bus.add_variables(model, 24)
  - renewable_actual[bus_id], renewable_curtail[bus_id] (dynamic, from month_data)
  - load_shed[bus_id, t]

Lines 628-661: Add constraints (BEFORE setObjective!)
  - thermal.add_constraints(model, 24)
  - hydro.add_constraints(model, 24)
  - psh.add_constraints() for candidate PSH (if installed)
  - psh.add_constraints() for existing PSH ← WAIT, WHERE IS THIS???
  - line.add_flow_constraint()
  - renewable balance (dynamic for all renewable_buses)
  - power balance (dynamic for all 91 buses)
  - renewable utilization (1.0 * total, not 0.3!)
  - load shed (0 * total, strict constraint!)
  - line capacity (1.1 ratio, not 0.98!)

Lines 715-775: Set objective + optimize
  - thermal_cost
  - curtailment_penalty
  - load_shed_penalty
  - model.update() at line 772
  - model.optimize()
"""

print(step7_structure)

print("\n" + "=" * 100)
print("KEY DIFFERENCES FOUND!")
print("=" * 100)

differences = """
1. RENEWABLE UTILIZATION CONSTRAINT:
   step5b: curtailment_total <= 0.3 * renewable_total  (allows 30% curtailment)
   step7:  curtailment_total <= 1.0 * renewable_total  (allows 100% curtailment)
   → SAME (relaxed in both for debugging)

2. LOAD SHED CONSTRAINT:
   step5b: load_shed_total <= 0.15 * total_load  (up to 15% shedding allowed)
   step7:  load_shed_total <= 0 * total_load     (ZERO shedding allowed!)
   → ❌ CRITICAL DIFFERENCE! Step7 禁止切负荷!

3. LINE CAPACITY CONSTRAINT:
   step5b: flow <= capacity * 0.98
   step7:  flow <= capacity * 1.1
   → DIFFERENT but both should work

4. EXISTING PSH CONSTRAINTS:
   step5b: Line 732-735: for psh in self.existing_psh.values(): psh.add_constraints()
   step7:  Line 640-641: for psh in self.existing_psh.values(): psh.add_constraints()
   → Should be same, but let me verify step7 actually has this!

5. RENEWABLE DATA FORMAT:
   step5b: Hardcoded B3, B6 with day_data['pv_b3'], day_data['wind_b3'], etc.
   step7:  Dynamic from month_data[t]['renewable'] dict
   → Different data structure but both should work

6. POWER BALANCE EQUATIONS:
   step5b: gen_thermal + gen_hydro + psh_discharge - psh_charge + renewable + load_shed
           == load + flow_out - flow_in
   
   step7:  generation == actual_load + net_flow
           where generation includes all sources
           where actual_load = load - load_shed
   → WAIT! These are DIFFERENT!
   
   Let me check this more carefully...
"""

print(differences)

print("\n" + "=" * 100)
print("CRITICAL ISSUE #1: LOAD SHED = 0 CONSTRAINT")
print("=" * 100)

print("""
In step7, line 744:
    model.addConstr(
        load_shed_total <= 0 * total_load,
        name="load_shed_limit_30pct"
    )

This is equivalent to: load_shed_total <= 0

This means NO load shedding is allowed AT ALL!

But in the system without enough DSM/flexibility, this could make the model infeasible!

In step5b, line 784:
    model.addConstr(
        load_shed_total <= 0.15 * total_load,
        name="load_shed_limit_20pct"
    )

This allows UP TO 15% load shedding!

❌ THIS IS THE CULPRIT!
""")

print("\n" + "=" * 100)
print("ACTION PLAN")
print("=" * 100)

print("""
FIX: Change line 744 in step7 from:
    load_shed_total <= 0 * total_load
    
TO:
    load_shed_total <= 0.15 * total_load
    
This will allow the subproblem to be feasible!
""")
