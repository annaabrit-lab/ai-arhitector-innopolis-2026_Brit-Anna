# Аттестация 2. Классификация кредитного дефолта и нейросетевая задача

**Автор:** Брит Анна  
**Тема:** «Прогнозирование вероятности просрочки по кредитам физических лиц на основе данных банковской транзакционной базы»

---

## 1. Основная ML-задача: бинарная классификация `is_default`

**Задача:** предсказать вероятность просрочки платежа (`is_default`: 1 — просрочка есть, 0 — нет) по признакам клиента из очищенной витрины `v_credit_risk_features_clean` (после Аттестации 1).

**Данные:** 9 906 клиентов, 20 колонок; доля дефолта ≈ 4.95% (дисбаланс ~1:19).

**Схема разбиения:** 60% train / 20% val (оценка качества) / 20% test (прогноз без таргета), стратифицированно.

**Модели:** LogisticRegression, DecisionTreeClassifier, RandomForestClassifier, GradientBoostingClassifier (все — классификаторы; `class_weight='balanced'` для LogReg/Tree/RF).

**Метрики:** ROC-AUC, F1, precision, recall, матрица ошибок, ROC/PR-кривые.

### Результаты на val (порог 0.5, полный набор признаков)
| Модель | ROC-AUC | F1 | Precision | Recall |
|---|---|---|---|---|
| RF | 0.932 | 0.315 | 0.313 | 0.316 |
| LogReg | 0.931 | 0.389 | 0.243 | 0.969 |
| GB | 0.928 | 0.145 | 0.346 | 0.092 |
| Tree | 0.895 | 0.410 | 0.266 | 0.898 |

### Отбор признаков (permutation importance)
- Исключены `is_minor`, `income_was_zero` (нулевая важность) и `num_active_loans`, `avg_interest_rate` (коллинеарные дубли).
- Отобранный набор: `has_active_loan`, `dti_missing`, `tenure_months`, `monthly_income`, `total_principal`, `debt_to_income_ratio`, `cash_withdrawal_share`, `mobile_app_share`, `age`, `employment_status` (one-hot).
- После отбора: RF ROC-AUC 0.934, LogReg 0.931; LogReg — recall 0.969.

### Финальная модель и прогноз
- Выбрана **RandomForest** (отобранный набор, порог 0.353 по F1): ROC-AUC 0.934, F1 0.417, precision 0.306, recall 0.653.
- Альтернатива при приоритете полноты — LogReg (порог 0.781, recall 0.745).
- Прогноз на `X_test` (20%, без таргета): `attestation2_predictions.csv` (customer_id, proba_default, pred_default, risk_group, recommendation).
- Риск-группы: low (83.4%), medium (5.2%), high (10.2%), critical (1.2%).
- Рекомендации: critical — реструктуризация/снижение лимита/персональный менеджер; high — усиленный мониторинг; medium — напоминания и проверка DTI; low — стандартное обслуживание/предодобренные предложения.

---

## 2. Нейросетевая задача: классификация текстовых описаний транзакций

**Задача:** по тексту `transactions.description` и контексту (сумма, канал, время, `merchant_id`) предсказать категорию расходов `merchant_category` (11 классов: Grocery, Transport, Pharmacy, Marketplace, Restaurant, Fuel, Services, Entertainment, Clothing, Travel, Electronics).

**Данные:** витрина `transactions_text_context.csv` — 220 000 транзакций (по 20 000 на класс), 8 колонок: `transaction_id`, `description`, `transaction_amount`, `channel_id`, `channel_name`, `transaction_timestamp`, `merchant_id`, `merchant_category`. Пропусков нет.

**Признаки:**
- текст: `description` → TF-IDF (word n-grams 1–2, max_features=5000);
- контекст: `log1p(transaction_amount)`, `hour`, `dow`, `month` (из `transaction_timestamp`), `channel_name` (one-hot), `merchant_id` (one-hot);
- целевая переменная: `merchant_category`.

**Модель:** `TfidfVectorizer` + `ColumnTransformer` + `MLPClassifier(hidden_layer_sizes=(128, 64), activation='relu', alpha=1e-4, early_stopping=True)`.

### Результаты
| Конфигурация | Macro-F1 |
|---|---|
| TF-IDF + контекст (без `merchant_id`) | 0.975 |
| TF-IDF + контекст + `merchant_id` | **1.000** |
| Group split по `merchant_id` (новые мерчанты) | 0.003 |

**Выводы:**
- Без `merchant_id` ошибки сосредоточены в Transport (F1 0.871), Travel (0.909), Grocery (0.947) — из-за неоднозначных описаний `Metro` (Grocery/Transport) и `Russian Railways` (Transport/Travel).
- С `merchant_id` неоднозначность полностью разделяется (у `Metro` и `Russian Railways` по два `merchant_id`), Macro-F1 = 1.000.
- Group split по новым мерчантам даёт ≈0: при 59 уникальных `description` и 61 `merchant_id` задача близка к таблице соответствий; модель не обобщает на незнакомые названия/ID. Для продакшена нужны fallback-правила (MCC, ручная разметка, дообучение).
- ruBERT в рамках данной синтетической задачи избыточен; упомянут как «продвинутый вариант» для реальных разнообразных текстов.

---

## 3. Файлы в репозитории

| Файл | Описание |
|---|---|
assesment_2_banking_analize_BritAnna.ipynb — ноутбук Аттестации 2.

README.md — описание.

requirements.txt — версии библиотек.

transactions_text_context.csv — витрина без merchant_id (220 000 × 7).

transactions_text_context_merchant_id_2.csv — витрина с merchant_id (220 000 × 8).

v_credit_risk_features_clean.csv — очищенная витрина Аттестации 1 (9 906 × 20).

