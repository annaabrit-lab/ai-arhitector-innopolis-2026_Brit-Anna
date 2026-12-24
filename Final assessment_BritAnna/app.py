import streamlit as st
import pandas as pd
import numpy as np
import matplotlib.pyplot as plt
import seaborn as sns
from pathlib import Path
import joblib

st.set_page_config(
    page_title="Кредитный риск: прогноз дефолта",
    page_icon="",
    layout="wide",
    initial_sidebar_state="expanded"
)

# ---------- общий стиль ----------
st.markdown("""
<style>
    .block-container {padding-top: 2rem;}
    h1 {font-size: 2.0rem;}
    .stMetric {background: #f7f9fc; padding: 12px; border-radius: 8px;}
</style>
""", unsafe_allow_html=True)

# ---------- данные ----------
@st.cache_data
def load_data():
    base = Path(".")
    clean_file = next(base.rglob("v_credit_risk_features_clean.csv"))
    pred_file = next(base.rglob("attestation2_predictions.csv"))
    return pd.read_csv(clean_file), pd.read_csv(pred_file)

df_clean, df_pred = load_data()

# ---------- меню ----------
st.sidebar.title("Кредитный риск")
st.sidebar.caption("Прогноз вероятности просрочки")
page = st.sidebar.radio(
    "Раздел",
    ["Главная", "Витрина данных", "Результаты моделей", "Скоринг клиента"]
)

# ---------- ГЛАВНАЯ ----------
if page == "Главная":
    st.title("Прогнозирование вероятности просрочки по кредитам")
    st.caption("Бинарная классификация is_default на данных банковской транзакционной базы")

    col1, col2, col3, col4 = st.columns(4)
    col1.metric("ROC-AUC (RF)", "0.934")
    col2.metric("F1 (RF)", "0.417")
    col3.metric("Recall (RF)", "0.653")
    col4.metric("Доля дефолта", "4.95%")

    st.divider()

    st.subheader("Бизнес-задача")
    st.write("""
    Банк выдаёт кредиты и сталкивается с просрочкой платежей. Меры применяются после её наступления.
    Нужно заранее выявлять клиентов с риском просрочки по данным о занятости, кредитной нагрузке
    и операциях, чтобы до наступления просрочки изменить условия кредита, лимит или установить контроль.
    Цель — сократить просроченную задолженность и затраты на взыскание.
    """)

    st.subheader("Данные и модели")
    st.write("""
    - База: синтетическая `banking` (PostgreSQL), витрина `v_credit_risk_features_clean`.
    - Объём: 9 906 клиентов, 20 признаков, доля дефолта ≈ 4.95%.
    - Модели: LogisticRegression, DecisionTree, RandomForest, GradientBoosting.
    - Отбор признаков: permutation importance; финальная модель — RandomForest, порог 0.353.
    - Нейросетевая задача: классификация описаний транзакций (`description` + контекст + `merchant_id`)
      по категориям расходов `merchant_category` (TF-IDF + MLP, Macro-F1 0.975 → 1.000).
    """)
    st.info("Выберите раздел в боковом меню: витрина, результаты моделей или скоринг клиента.")

# ---------- ВИТРИНА ДАННЫХ ----------
elif page == "Витрина данных":
    st.title("Витрина данных")
    st.caption(f"{df_clean.shape[0]} строк × {df_clean.shape[1]} колонок")

    st.subheader("Первые 10 строк")
    st.dataframe(df_clean.head(10), use_container_width=True)

    st.divider()

    col1, col2 = st.columns(2)
    with col1:
        st.subheader("Распределение целевой переменной")
        st.caption("Дисбаланс классов: ~95% — без дефолта, ~5% — с дефолтом")
        fig, ax = plt.subplots(figsize=(5, 3))
        df_clean["is_default"].value_counts().plot(kind="bar", ax=ax, color=["#4C72B0", "#C44E52"])
        ax.set_xticklabels(["0 — нет", "1 — дефолт"], rotation=0)
        st.pyplot(fig)

    with col2:
        st.subheader("Доля дефолта по статусу занятости")
        st.caption("Employed/Self-employed — выше, Retired/Student — минимальна")
        ct = pd.crosstab(df_clean["employment_status"], df_clean["is_default"], normalize="index")
        fig, ax = plt.subplots(figsize=(5, 3))
        ct[1].plot(kind="bar", ax=ax, color="#C44E52")
        ax.set_ylabel("доля дефолта")
        st.pyplot(fig)

    st.divider()

    st.subheader("Распределения ключевых признаков")
    st.caption("Скошенность, нули, выбросы — основание для очистки и преобразований")
    key_cols = [
        "age", "monthly_income", "tenure_months", "num_active_loans",
        "total_principal", "avg_interest_rate", "debt_to_income_ratio",
        "cash_withdrawal_share", "mobile_app_share"
    ]
    fig, axes = plt.subplots(3, 3, figsize=(15, 11))
    for ax, col in zip(axes.ravel(), key_cols):
        sns.histplot(df_clean[col].dropna(), bins=30, ax=ax, kde=True)
        ax.set_title(col)
    plt.tight_layout()
    st.pyplot(fig)

    st.divider()

    st.subheader("Корреляции (Spearman)")
    st.caption("Сильные связи: кредитный блок; слабые: поведенческие признаки")

    # только числовые колонки, без идентификаторов и кода статуса
    num_cols = [
        c for c in df_clean.columns
        if pd.api.types.is_numeric_dtype(df_clean[c])
        and c not in ("customer_id", "employment_status_id")
    ]
    corr = df_clean[num_cols].corr(method="spearman")

    fig, ax = plt.subplots(figsize=(12, 8))
    sns.heatmap(corr, annot=True, fmt=".2f", cmap="coolwarm", center=0, ax=ax)
    st.pyplot(fig)

# ---------- РЕЗУЛЬТАТЫ МОДЕЛЕЙ ----------
elif page == "Результаты моделей":
    st.title("Результаты моделей")

    st.subheader("Сравнение на валидационной выборке (20%)")
    st.caption("Финальная модель — RandomForest (ROC-AUC 0.934, F1 0.417, recall 0.653)")
    metrics = pd.DataFrame({
        "Модель": ["RF", "LogReg", "GB", "Tree"],
        "ROC-AUC": [0.934, 0.931, 0.925, 0.871],
        "F1": [0.313, 0.389, 0.049, 0.384],
        "Precision": [0.286, 0.243, 0.125, 0.250],
        "Recall": [0.347, 0.969, 0.031, 0.827],
    })
    st.dataframe(metrics, use_container_width=True)

    st.divider()

    col1, col2 = st.columns(2)
    with col1:
        st.subheader("Распределение по риск-группам")
        st.caption("low 83.4%, medium 5.2%, high 10.2%, critical 1.2%")
        fig, ax = plt.subplots(figsize=(6, 4))
        df_pred["risk_group"].value_counts().plot(kind="bar", ax=ax, color="#4C72B0")
        ax.set_title("risk_group")
        st.pyplot(fig)

    with col2:
        st.subheader("Распределение вероятности дефолта")
        st.caption("Порог 0.353 — граница medium/high; правый хвост — critical")
        fig, ax = plt.subplots(figsize=(7, 4))
        sns.histplot(df_pred["proba_default"], bins=50, kde=True, ax=ax)
        ax.axvline(0.353, color="red", linestyle="--", label="порог 0.353")
        ax.legend()
        st.pyplot(fig)

    st.divider()

    st.subheader("Прогноз на X_test (первые 20 строк)")
    st.caption("customer_id, вероятность дефолта, предсказанный класс, риск-группа, рекомендация")
    st.dataframe(df_pred.head(20), use_container_width=True)

# ---------- СКОРИНГ КЛИЕНТА ----------
elif page == "Скоринг клиента":
    st.title("Скоринг клиента")
    st.caption("Введите признаки — модель оценит вероятность дефолта и даст рекомендацию")

    @st.cache_resource
    def load_model():
        return joblib.load("credit_risk_model.pkl"), joblib.load("model_features.pkl")

    model, model_features = load_model()

    col1, col2 = st.columns(2)
    with col1:
        age = st.number_input("Возраст (age)", min_value=18, max_value=90, value=35)
        monthly_income = st.number_input("Месячный доход (monthly_income)", min_value=0.0, value=100000.0, step=5000.0)
        tenure_months = st.number_input("Стаж, мес. (tenure_months)", min_value=0, max_value=60, value=6)
        num_active_loans = st.number_input("Число активных кредитов (num_active_loans)", min_value=0, max_value=5, value=1)
    with col2:
        total_principal = st.number_input("Сумма основного долга (total_principal)", min_value=0.0, value=500000.0, step=10000.0)
        avg_interest_rate = st.number_input("Средняя ставка, % (avg_interest_rate)", min_value=0.0, max_value=30.0, value=15.0)
        debt_to_income_ratio = st.number_input("Долговая нагрузка (DTI)", min_value=0.0, max_value=5.0, value=0.3, step=0.05)
        cash_withdrawal_share = st.number_input("Доля снятия наличных", min_value=0.0, max_value=1.0, value=0.02, step=0.01)
        mobile_app_share = st.number_input("Доля мобильного банка", min_value=0.0, max_value=1.0, value=0.8, step=0.05)

    employment_status = st.selectbox("Статус занятости", ["Employed", "Self-employed", "Student", "Retired"])

    if st.button("Оценить риск"):
        with st.spinner("Считаем вероятность..."):
            input_df = pd.DataFrame([{
                "age": age, "monthly_income": monthly_income, "tenure_months": tenure_months,
                "num_active_loans": num_active_loans, "total_principal": total_principal,
                "avg_interest_rate": avg_interest_rate, "debt_to_income_ratio": debt_to_income_ratio,
                "cash_withdrawal_share": cash_withdrawal_share, "mobile_app_share": mobile_app_share,
                "has_active_loan": int(num_active_loans > 0), "dti_missing": 0,
                "employment_status": employment_status,
            }])
            input_df = input_df[model_features]
            proba = model.predict_proba(input_df)[:, 1][0]

        st.metric("Вероятность дефолта", f"{proba:.2%}")
        if proba >= 0.7:
            st.error("Критический риск: реструктуризация / снижение лимита / персональный менеджер.")
        elif proba >= 0.353:
            st.warning("Высокий риск: усиленный мониторинг / предупреждающая коммуникация / пересмотр условий.")
        elif proba >= 0.2:
            st.info("Средний риск: напоминания о платежах / проверка DTI / профилактический контакт.")
        else:
            st.success("Низкий риск: стандартное обслуживание / предодобренные предложения.")