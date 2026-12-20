import logging
from src.config import load_config
from src.extract import extract_all
from src.transform import transform_vacancies

logging.basicConfig(level=logging.INFO,
                    format="%(asctime)s %(levelname)s %(name)s: %(message)s")

cfg = load_config()
raw = extract_all(cfg)
vac = transform_vacancies(raw)

print("Вакансий после трансформации:", len(vac))
print("Колонки:", vac.columns.tolist())
print("Пересечение source_batch:")
print(vac["source_batch"].value_counts())
print("Отрицательная зарплата (должно быть 0):",
      ((vac["salary_min"] < 0) | (vac["salary_max"] < 0)).sum())
print("Будущие published_at:", vac["is_future_published"].sum())
print(vac.head(3).to_string())