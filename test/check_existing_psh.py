import json

f = json.load(open('data/step1_preprocess_hunan/system_constants_hunan_20251109_112638.json', encoding='utf-8'))
print("Existing PSH Parameters:")
for k, v in f.get('existing_psh', {}).items():
    print(f"  {k}:")
    print(f"    power_capacity_mw: {v.get('power_capacity_mw')}")
    print(f"    energy_capacity_mwh: {v.get('energy_capacity_mwh')}")
    print(f"    efficiency: {v.get('efficiency')}")
    print(f"    bus_id: {v.get('bus_id')}")
