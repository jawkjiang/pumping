import json

f = json.load(open('data/step1_preprocess_hunan/typical_days/typical_day_month01.json', encoding='utf-8'))
print(f'Length: {len(f)}')
print(f'Keys in f[0]: {list(f[0].keys())}')
print(f'Keys in renewable (sample): {list(f[0]["renewable"].keys())[:5]}')
print(f'Keys in loads (sample): {list(f[0]["loads"].keys())[:10]}')
print(f'\nTotal load buses: {len(f[0]["loads"])}')
print(f'Total renewable buses: {len(f[0]["renewable"])}')
print(f'\nRenewable data type: {type(f[0]["renewable"])}')
print(f'Loads data type: {type(f[0]["loads"])}')
print(f'\nSample renewable values:')
for k in list(f[0]["renewable"].keys())[:3]:
    print(f'  {k}: {f[0]["renewable"][k]}')
print(f'\nSample load values:')
for k in list(f[0]["loads"].keys())[:3]:
    print(f'  {k}: {f[0]["loads"][k]}')
