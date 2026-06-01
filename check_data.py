# check_data.py
import json

with open('initial_data.json', 'r', encoding='utf-8') as f:
    data = json.load(f)

print("کلیدهای اصلی:", data.keys())

if 'provinces' in data:
    print(f"تعداد استان‌ها: {len(data['provinces'])}")
    print("نمونه استان:", data['provinces'][0])

if 'cities' in data:
    print(f"تعداد شهرها: {len(data['cities'])}")
    first_city = data['cities'][0]
    print("کلیدهای شهر:", first_city.keys())
    print("نمونه شهر:", first_city)