# Модель данных и запросы на сырых данных (этап 2)

## ER-модель

employers (employer_id PK, name, industry, region, size_category)
    │ 1:N
vacancies (vacancy_id PK, employer_id FK, title, category, region,
           salary_min, salary_max, salary_currency, work_format,
           status, published_at, closed_at, source_batch,
           is_future_published)
    │ 1:N
applications (application_id PK, vacancy_id FK, candidate_id FK,
              applied_at, stage, stage_history, source,
              has_stage_before_applied, last_stage_changed_at, is_stale)
    │ N:1
candidates (candidate_id PK, city, resume_text, registered_at)

Связи:
- vacancies.employer_id → employers.employer_id
- applications.vacancy_id → vacancies.vacancy_id (после объединения batch1 + batch2)
- applications.candidate_id → candidates.candidate_id

В аналитических витринах от candidates используется только технический
candidate_id; ПДн (full_name, phone, email) в витрины не попадают.
resume_text в candidates_clean вычищен от телефонов/email ([PHONE]/[EMAIL]).

## SQL-запросы на сырах данных (до очистки)

1. Среднее время до найма по категориям

SELECT v.category,
       AVG(DATE_DIFF('day',
                     CAST(a.applied_at AS DATE),
                     CAST(ev.changed_at AS DATE))) AS avg_days
FROM applications a
JOIN vacancies v ON a.vacancy_id = v.vacancy_id,
     unnest(a.stage_history) AS t(ev)
WHERE a.stage = 'hired'
  AND ev.stage = 'hired'
GROUP BY v.category;

На сырых JSONL stage_history — массив; unnest разворачивает его в строки.
В applications нет колонки stage_changed_at — дата найма берётся из
события hired в stage_history.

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
FROM vacancies
GROUP BY region
ORDER BY cnt DESC;

До объединения партий: vacancies_batch1 UNION ALL vacancies_batch2.
После нормализации регионов — 8 городов вместо 22 вариантов.

5. Дубли откликов по (candidate_id, vacancy_id)

SELECT candidate_id, vacancy_id, COUNT(*) AS cnt
FROM applications
GROUP BY candidate_id, vacancy_id
HAVING COUNT(*) > 1
ORDER BY cnt DESC;

## Сравнение «до / после очистки»

Проверки «дата в будущем» и «протухший отклик» считаются относительно даты
среза 2026-10-19 (config.yaml → pipeline.as_of_date).

Метрика                          | До очистки | После очистки | Причина расхождения
Откликов всего                   | 1539       | 1466          | 44 дубля + 29 битых ссылок
Уникальных (candidate_id, vacancy_id) | 1466  | 1466          | —
Вакансий                         | 504        | 500           | 4 пересечения vacancy_id (оставлен batch2)
Вариантов региона                | 22         | 8             | REGION_MAP в transform.py
Отрицательных зарплат            | 5          | 0             | заменены на NULL
Дат публикации в будущем         | 4          | 4 (помечены)  | is_future_published = true
stage_changed_at < applied_at    | 5          | 5 (помечены)  | has_stage_before_applied = true
is_stale (открытые > 30 дней)    | —          | 205           | флаг is_stale
rejected / hired / открытые      | —          | 969 / 249 / 248 | —
ПДн в resume_text                | 35         | 0             | заменены на [PHONE] / [EMAIL]
Закрытых вакансий (closed_at)    | —          | 444           | —
Медиана time_to_close (Разработка) | —        | 45 дней       | —

Вывод. Расхождение чисел в разных выгрузках объясняется 44 дублями откликов
(один кандидат откликался на одну вакансию дважды) и 29 откликами с битыми
ссылками. В группах-дублях по (candidate_id, vacancy_id) расхождений по
stage нет (0 групп с разным stage) — правило «оставить самый ранний
applied_at» безопасно. После дедупликации и удаления битых ссылок итоговые
цифры согласованы и им можно доверять.

Поимённые отчёты: reports/dedup_report.json (44 удалённых application_id),
reports/orphans_report.json (29 удалённых application_id),
reports/profile_report.json (блоки dedup и pii).