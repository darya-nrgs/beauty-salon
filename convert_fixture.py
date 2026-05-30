import json

# خواندن فایل JSON اصلی
with open('initial_data.json', 'r', encoding='utf-8') as f:
    data = json.load(f)

# ایجاد لیست جدید برای فیکسچر جنگو
fixture_data = []

# اضافه کردن استان‌ها
for province in data['provinces']:
    fixture_data.append({
        "model": "salons.province",
        "pk": int(province['id']),
        "fields": {
            "name": province['name'],
            "code": province['postal_code']
        }
    })

# اضافه کردن شهرها (اگر در فایل دارید)
# for city in data['cities']:
#     fixture_data.append({
#         "model": "salons.city",
#         "pk": int(city['id']),
#         "fields": {
#             "name": city['name'],
#             "province_id": int(city['province_id'])
#         }
#     })

# ذخیره فایل در فرمت استاندارد جنگو
with open('salons/fixtures/initial_standard.json', 'w', encoding='utf-8') as f:
    json.dump(fixture_data, f, ensure_ascii=False, indent=2)

print("فایل فیکسچر با موفقیت تبدیل شد!")