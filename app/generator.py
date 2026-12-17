import os
import random
import json
import matplotlib.pyplot as plt
import numpy as np


def plot_dataset_stats(stats: dict, output_path: str = "data/dataset_stats.png"):
    """Строит и сохраняет составную диаграмму распределения записей по сплитам и уровням иерархии."""
    categories = [
        "Train\n(ОСВ, 10)", "Train\n(Баланс, 10)",
        "Val\n(ОСВ, 5)", "Val\n(Баланс, 5)",
        "Test\n(ОСВ, 10)", "Test\n(Баланс, 10)"
    ]
    keys = [
        ("train", "osv"), ("train", "bal"),
        ("val", "osv"), ("val", "bal"),
        ("test", "osv"), ("test", "bal")
    ]

    lvl0 = np.array([stats[k][0] for k in keys])
    lvl1 = np.array([stats[k][1] for k in keys])
    lvl2 = np.array([stats[k][2] for k in keys])
    totals = lvl0 + lvl1 + lvl2

    x = np.arange(len(categories))
    width = 0.55

    fig, ax = plt.subplots(figsize=(11, 6.5), dpi=150)

    # Отрисовка составных столбцов
    p0 = ax.bar(x, lvl0, width, label="Уровень 0 (Счета / Разделы)", color="#2b5c8f")
    p1 = ax.bar(x, lvl1, width, bottom=lvl0, label="Уровень 1 (Субсчета / Статьи)", color="#4a90e2")
    p2 = ax.bar(x, lvl2, width, bottom=lvl0 + lvl1, label="Уровень 2 (Субконто / Аналитика)", color="#8cc0f5")

    # Подписи значений внутри сегментов
    for i in range(len(x)):
        ax.text(x[i], lvl0[i] / 2, str(lvl0[i]), ha="center", va="center", color="white", fontweight="bold", fontsize=9)
        ax.text(x[i], lvl0[i] + lvl1[i] / 2, str(lvl1[i]), ha="center", va="center", color="white", fontweight="bold", fontsize=9)
        ax.text(x[i], lvl0[i] + lvl1[i] + lvl2[i] / 2, str(lvl2[i]), ha="center", va="center", color="#1a2a3a", fontweight="bold", fontsize=9)
        # Итоговое число над столбцом
        ax.text(x[i], totals[i] + 6, f"Всего: {totals[i]}", ha="center", va="bottom", color="black", fontweight="bold", fontsize=10)

    ax.set_ylabel("Количество табличных записей (строк)", fontsize=11)
    ax.set_title(
        f"Структура синтетического датасета 1С по выборкам и уровням иерархии\n(Всего документов: 50 | Всего записей: {totals.sum()})",
        fontsize=13, fontweight="bold", pad=15
    )
    ax.set_xticks(x)
    ax.set_xticklabels(categories, fontsize=10)
    ax.set_ylim(0, max(totals) * 1.15)
    ax.grid(axis="y", linestyle="--", alpha=0.5)
    ax.set_axisbelow(True)

    # Убираем лишние рамки сверху и справа
    ax.spines["top"].set_visible(False)
    ax.spines["right"].set_visible(False)

    ax.legend(loc="upper right", frameon=True, fontsize=10)
    plt.tight_layout()

    # Сохраняем график в файл и отображаем окно
    plt.savefig(output_path, dpi=300)
    print(f"[ГРАФИК] Диаграмма сохранена в файл: {output_path}")
    plt.show()


def generate_real_1c_osv(count: int = 50):
    # Фиксируем seed для воспроизводимости генерации и разбиения выборки (Data Splitting)
    random.seed(42)

    # Задаем базовые директории для сырых документов, эталонных JSON и выходов парсинга
    base_input_dir = "data/input"
    base_ref_dir = "data/reference"
    base_output_dir = "data/output"
    
    # Создание структуры изолированных папок
    splits = ["train", "val", "test"]
    for split in splits:
        os.makedirs(os.path.join(base_input_dir, split), exist_ok=True)
        os.makedirs(os.path.join(base_ref_dir, split), exist_ok=True)
        os.makedirs(os.path.join(base_output_dir, split), exist_ok=True)

    # Словарь для накопления статистики по сплитам, типам отчетов и уровням иерархии (0, 1, 2)
    stats = {
        (s, t): {0: 0, 1: 0, 2: 0}
        for s in splits
        for t in ["osv", "bal"]
    }
    
    # Пулы синтетических метаданных для формирования «шапки» документов
    companies = ["СНТ 'ПОБЕДА'", "ООО 'ТехноПром'", "АО 'Вектор-ИТ'", "ГК 'Альфа-Логистик'"]
    periods = ["за 2022 г.", "за 2026 г.", "за 1 Квартал 2026 г."]
    
    # Ресурсы аналитики для ОСВ (субконто третьего уровня вложенности)
    partners = ["ПАО 'КрасноярскЭнерго'", "ООО 'Водоканал'", "ИП Сидоров П.П.", "Участок №12 (Фролов)", "Участок №45 (Зимин)"]
    contracts = ["Договор №104-Э", "Основной договор", "Целевой взнос на дороги", "Членские взносы 2026"]

    # Иерархическая структура для ОСВ (Файлы 1-25)
    osv_structure = [
        {
            "code": "10", "name": "Материалы", "type": "А", 
            "sub": [{"code": "10.01", "name": "Сырье и материалы", "type": "А"}]
        },
        {
            "code": "50", "name": "Касса", "type": "А", 
            "sub": [{"code": "50.01", "name": "Касса организации", "type": "А"}]
        },
        {
            "code": "60", "name": "Расчеты с поставщиками и подрядчиками", "type": "АП", 
            "sub": [
                {"code": "60.01", "name": "Расчеты с поставщиками (в руб.)", "type": "П"},
                {"code": "60.02", "name": "Расчеты по авансам выданным", "type": "А"}
            ]
        },
        {
            "code": "86", "name": "Целевое финансирование", "type": "П", 
            "sub": [
                {"code": "86.01", "name": "Целевые взносы", "type": "П"},
                {"code": "86.02", "name": "Членские взносы", "type": "П"}
            ]
        }
    ]

    # Иерархическая структура для Бухгалтерского баланса (Файлы 26-50)
    balance_structure = [
        {
            "code": "1100", "name": "ВНЕОБОРОТНЫЕ АКТИВЫ", "type": "А",
            "sub": [
                {"code": "1110", "name": "Нематериальные активы", "type": "А"},
                {"code": "1150", "name": "Основные средства", "type": "А"}
            ]
        },
        {
            "code": "1200", "name": "ОБОРОТНЫЕ АКТИВЫ", "type": "А",
            "sub": [
                {"code": "1210", "name": "Запасы", "type": "А"},
                {"code": "1230", "name": "Дебиторская задолженность", "type": "А"},
                {"code": "1250", "name": "Денежные средства и эквиваленты", "type": "А"}
            ]
        },
        {
            "code": "1300", "name": "КАПИТАЛ И РЕЗЕРВЫ", "type": "П",
            "sub": [
                {"code": "1310", "name": "Уставный капитал", "type": "П"},
                {"code": "1370", "name": "Нераспределенная прибыль", "type": "П"}
            ]
        },
        {
            "code": "1500", "name": "КРАТКОСРОЧНЫЕ ОБЯЗАТЕЛЬСТВА", "type": "П",
            "sub": [
                {"code": "1520", "name": "Кредиторская задолженность", "type": "П"}
            ]
        }
    ]

    balance_analytics = ["Основной склад", "Торговый зал", "Центральный офис", "Валютный счет", "Расчетный счет"]

    osv_indices = list(range(1, 26))
    random.shuffle(osv_indices)
    osv_train, osv_val, osv_test = osv_indices[:10], osv_indices[10:15], osv_indices[15:]

    bal_indices = list(range(26, 51))
    random.shuffle(bal_indices)
    bal_train, bal_val, bal_test = bal_indices[:10], bal_indices[10:15], bal_indices[15:]

    for i in range(1, count + 1):
        company = random.choice(companies)
        period = random.choice(periods)
        is_osv = i <= (count // 2)
        
        if is_osv:
            if i in osv_train: current_split = "train"
            elif i in osv_val: current_split = "val"
            else: current_split = "test"
            
            doc_type_key = "osv"
            report_type = "Оборотно-сальдовая ведомость"
            current_structure = osv_structure
            col3, col4, col5, col6, col7, col8 = "    Дебет   ", "   Кредит    ", "    Дебет   ", "   Кредит    ", "    Дебет   ", "   Кредит    "
        else:
            if i in bal_train: current_split = "train"
            elif i in bal_val: current_split = "val"
            else: current_split = "test"
            
            doc_type_key = "bal"
            report_type = "Бухгалтерский баланс (Форма №1)"
            current_structure = balance_structure
            col3, col4, col5, col6, col7, col8 = " Нач. Сальдо", "      -      ", " Изм. Плюс  ", " Изм. Минус  ", " Кон. Сальдо", "      -      "

        text_lines = [
            f"{company}",
            f"{report_type} {period}",
            f"Выводимые данные: БУ (Данные бухгалтерского учета)",
            "-------------------------------------------------------------------------------------------------------------------------",
            "Счет   | Наименование счета                       | Сальдо на начало периода |     Обороты за период     |  Сальдо на конец периода |",
            f"       |                                          |{col3}|{col4}|{col5}|{col6}|{col7}|{col8}|",
            "-------------------------------------------------------------------------------------------------------------------------",
        ]
        
        flat_json_metrics = []

        for parent in current_structure:
            p_b_dt, p_b_kt, p_o_dt, p_o_kt = 0.0, 0.0, 0.0, 0.0
            parent_sub_list = []

            for sub in parent["sub"]:
                s_b_dt, s_b_kt, s_o_dt, s_o_kt = 0.0, 0.0, 0.0, 0.0
                sub_leaves = []

                for _ in range(random.randint(2, 3)):
                    if is_osv:
                        leaf_name = f"{random.choice(partners)} ({random.choice(contracts)})"
                    else:
                        leaf_name = f"Субконто: {random.choice(balance_analytics)}"
                    
                    l_b_dt = round(random.uniform(2000, 80000), 2) if sub["type"] in ["А", "АП"] and random.random() > 0.3 else 0.0
                    l_b_kt = round(random.uniform(2000, 80000), 2) if sub["type"] in ["П", "АП"] and l_b_dt == 0.0 else 0.0
                    l_o_dt = round(random.uniform(5000, 150000), 2) if random.random() > 0.1 else 0.0
                    l_o_kt = round(random.uniform(5000, 150000), 2) if random.random() > 0.1 else 0.0
                    
                    l_balance = l_b_dt - l_b_kt + l_o_dt - l_o_kt
                    l_e_dt = round(max(0.0, l_balance), 2) if sub["type"] == "А" else (round(l_balance, 2) if l_balance > 0 else 0.0)
                    l_e_kt = round(max(0.0, -l_balance), 2) if sub["type"] == "П" else (round(abs(l_balance), 2) if l_balance < 0 else 0.0)

                    s_b_dt += l_b_dt
                    s_b_kt += l_b_kt
                    s_o_dt += l_o_dt
                    s_o_kt += l_o_kt

                    sub_leaves.append({
                        "code": None,
                        "item_name": leaf_name,
                        "hierarchy_level": 2,
                        "values": {
                            "b_debit": l_b_dt if l_b_dt > 0 else None, "b_credit": l_b_kt if l_b_kt > 0 else None,
                            "o_debit": l_o_dt if l_o_dt > 0 else None, "o_credit": l_o_kt if l_o_kt > 0 else None,
                            "e_debit": l_e_dt if l_e_dt > 0 else None, "e_credit": l_e_kt if l_e_kt > 0 else None
                        }
                    })

                s_balance = s_b_dt - s_b_kt + s_o_dt - s_o_kt
                s_e_dt = round(max(0.0, s_balance), 2) if sub["type"] == "А" else (round(s_balance, 2) if s_balance > 0 else 0.0)
                s_e_kt = round(max(0.0, -s_balance), 2) if sub["type"] == "П" else (round(abs(s_balance), 2) if s_balance < 0 else 0.0)

                p_b_dt += s_b_dt
                p_b_kt += s_b_kt
                p_o_dt += s_o_dt
                p_o_kt += s_o_kt

                parent_sub_list.append({
                    "code": sub["code"],
                    "item_name": sub["name"],
                    "hierarchy_level": 1,
                    "values": {
                        "b_debit": round(s_b_dt, 2) if s_b_dt > 0 else None, "b_credit": round(s_b_kt, 2) if s_b_kt > 0 else None,
                        "o_debit": round(s_o_dt, 2) if s_o_dt > 0 else None, "o_credit": round(s_o_kt, 2) if s_o_kt > 0 else None,
                        "e_debit": round(s_e_dt, 2) if s_e_dt > 0 else None, "e_credit": round(s_e_kt, 2) if s_e_kt > 0 else None
                    },
                    "leaves": sub_leaves
                })

            p_balance = p_b_dt - p_b_kt + p_o_dt - p_o_kt
            p_e_dt = round(max(0.0, p_balance), 2) if parent["type"] == "А" else (round(p_balance, 2) if p_balance > 0 else 0.0)
            p_e_kt = round(max(0.0, -p_balance), 2) if parent["type"] == "П" else (round(abs(p_balance), 2) if p_balance < 0 else 0.0)

            flat_json_metrics.append({
                "code": parent["code"], "item_name": parent["name"], "hierarchy_level": 0,
                "values": {
                    "b_debit": round(p_b_dt, 2) if p_b_dt > 0 else None, "b_credit": round(p_b_kt, 2) if p_b_kt > 0 else None,
                    "o_debit": round(p_o_dt, 2) if p_o_dt > 0 else None, "o_credit": round(p_o_kt, 2) if p_o_kt > 0 else None,
                    "e_debit": round(p_e_dt, 2) if p_e_dt > 0 else None, "e_credit": round(p_e_kt, 2) if p_e_kt > 0 else None
                }
            })

            for sub_metric in parent_sub_list:
                leaves = sub_metric.pop("leaves")
                flat_json_metrics.append(sub_metric)
                flat_json_metrics.extend(leaves)

        def fmt(val):
            return f"{val:>11,.2f}".replace(",", " ") if val is not None and val > 0 else " " * 11

        for m in flat_json_metrics:
            # Учитываем каждую сгенерированную запись в статистике
            stats[(current_split, doc_type_key)][m["hierarchy_level"]] += 1

            code_str = m["code"] if m["code"] is not None else ""
            indent = " " * (m["hierarchy_level"] * 2)
            vals = m["values"]

            line_text = (
                f"{code_str:<6} | {indent}{m['item_name']:<40} | "
                f"{fmt(vals['b_debit'])} | {fmt(vals['b_credit'])} | "
                f"{fmt(vals['o_debit'])} | {fmt(vals['o_credit'])} | "
                f"{fmt(vals['e_debit'])} | {fmt(vals['e_credit'])} |"
            )
            text_lines.append(line_text)

        text_lines.append("-------------------------------------------------------------------------------------------------------------------------")

        input_filename = os.path.join(base_input_dir, current_split, f"report_{i:02d}.txt")
        ref_filename = os.path.join(base_ref_dir, current_split, f"report_{i:02d}.json")

        with open(input_filename, "w", encoding="utf-8") as f:
            f.write("\n".join(text_lines))

        with open(ref_filename, "w", encoding="utf-8") as f:
            json.dump({"report_type": report_type, "period": period, "metrics": flat_json_metrics}, f, indent=2, ensure_ascii=False)

    print(f"[УСПЕШНО] Сгенерировано {count} отчетов (25 ОСВ и 25 Балансов).")
    print("Данные жестко разбиты на train (20), val (10), test (20) согласно паспорту датасета в ПЗ.")

    # Отрисовка и сохранение итогового графика
    plot_dataset_stats(stats, output_path="data/dataset_stats.png")


if __name__ == "__main__":
    generate_real_1c_osv()
