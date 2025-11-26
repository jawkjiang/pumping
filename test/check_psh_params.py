import json

with open('data/step1_preprocess_hunan/system_constants_hunan_20251109_112638.json', 'r', encoding='utf-8') as f:
    const = json.load(f)

print("Existing PSH parameters:")
for pid, psh in const['existing_psh'].items():
    print(f"\n{pid}:")
    for key, val in psh.items():
        print(f"  {key}: {val}")
