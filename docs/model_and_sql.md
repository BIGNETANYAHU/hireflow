# Модель данных и запросы на сырых данных (этап 2)

## ER-модель

employers (employer_id PK, name, industry, region, size_category)
    │ 1:N
vacancies (vacancy_id PK, employer_id FK, title, category, region,
           salary_min, salary_max, salary_currency, work_format,
           status, published_at, closed_at, source_batch)
    │ 1:N
applications (application_id PK, vacancy_id FK, candidate_id FK,
              applied_at, stage, stage_history, source)
    │ N:1
candidates (candidate_id PK, city, resume_text, registered_at)

Связи:
- vacancies.employer_id → employers.employer_id
- applications.vacancy_id → vacancies.vacancy_id (после объединения batch1 + batch2)
- applications.candidate_id → candidates.candidate_id

В аналитических витринах от candidates используется только технический
candidate_id; ПДн (full_name, phone, email) в витрины не попадают.

## SQL-запросы на сырых данных (до очистки)

1. Среднее время до найма по категориям

SELECT v.category,
       AVG(julianday(a.stage_changed_at) - julianday(a.applied_at)) AS avg_days
FROM applications a
JOIN vacancies v ON a.vacancy_id = v.vacancy_id
WHERE a.stage = 'hired'
GROUP BY v.category;

2. Воронка по категориям

SELECT v.category, a.stage, COUNT(*) AS cnt
FROM applications a
JOIN vacancies v ON a.vacancy_id = v.vacancy_id
GROUP BY v.category, a.stage
ORDER BY v.category, a.stage;

3. Число откликов на вакансию (вопрос поддержки)

SELECT vacancy_id, COUNT(*) AS cnt
FROM applications
GROUP BY vacancy_id
ORDER BY cnt DESC
LIMIT 20;

4. Распределение вакансий по регионам

SELECT region, COUNT(*) AS cnt
FROM vacancies_batch1
GROUP BY region
ORDER BY cnt DESC;

5. Дубли откликов по (candidate_id, vacancy_id)

SELECT candidate_id, vacancy_id, COUNT(*) AS cnt
FROM applications
GROUP BY candidate_id, vacancy_id
HAVING COUNT(*) > 1
ORDER BY cnt DESC;

## Сравнение «до / после очистки»

Метрика                          | До очистки | После очистки | Причина расхождения
Откликов всего                   | 1539       | 1466          | 44 дубля + 29 битых ссылок
Уникальных (candidate_id, vacancy_id) | 1466  | 1466          | —
Вакансий                         | 504        | 500           | 4 пересечения vacancy_id (оставлен batch2)
Отрицательных зарплат            | 5          | 0             | заменены на NULL
Дат публикации в будущем         | 4          | 4 (помечены)  | is_future_published = true
stage_changed_at < applied_at    | 5          | 5 (помечены)  | has_stage_before_applied = true
ПДн в resume_text                | 35         | 0             | заменены на [PHONE] / [EMAIL]

Вывод. Расхождение чисел в разных выгрузках объясняется 44 дублями откликов
(один кандидат откликался на одну вакансию дважды) и 29 откликами с битыми
ссылками. После дедупликации и удаления битых ссылок итоговые цифры
согласованы и им можно доверять.