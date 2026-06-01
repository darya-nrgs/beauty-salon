# convert_fixture.py
import json
import os

# ایجاد پوشه fixtures اگر وجود ندارد
os.makedirs('Salons/fixtures', exist_ok=True)

# خواندن فایل JSON اصلی
with open('initial_data.json', 'r', encoding='utf-8') as f:
    data = json.load(f)

fixture_data = []

# ============================================
# اضافه کردن استان‌ها (با id از فایل)
# ============================================
if 'provinces' in data:
    for province in data['provinces']:
        fixture_data.append({
            "model": "Salons.province",
            "pk": int(province['id']),
            "fields": {
                "name": province['name'],
                "code": province['postal_code']
            }
        })
    print(f"✅ {len(data['provinces'])} استان آماده شد")

# ============================================
# اضافه کردن شهرها (با شماره ترتیبی به جای id)
# ============================================
if 'cities' in data:
    for idx, city in enumerate(data['cities'], start=1):
        fixture_data.append({
            "model": "Salons.city",
            "pk": idx,
            "fields": {
                "name": city['name'],
                "province": int(city['province_id']),
                "code": city['postal_code']
            }
        })
    print(f"✅ {len(data['cities'])} شهر آماده شد")

# ذخیره فایل
with open('Salons/fixtures/initial_data.json', 'w', encoding='utf-8') as f:
    json.dump(fixture_data, f, ensure_ascii=False, indent=2)

print(f"\n✅ فایل فیکسچر با {len(fixture_data)} رکورد در Salons/fixtures/initial_data.json ذخیره شد!")