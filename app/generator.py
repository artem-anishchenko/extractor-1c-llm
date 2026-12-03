import os
import random
import json

def generate_real_1c_osv(count: int = 50):
    input_dir = "data/input"
    ref_dir = "data/reference"
    os.makedirs(input_dir, exist_ok=True)
    os.makedirs(ref_dir, exist_ok=True)
    
    companies = ["СНТ 'ПОБЕДА'", "ООО 'ТехноПром'", "АО 'Вектор-ИТ'", "ГК 'Альфа-Логистик'"]
    periods = ["за 2022 г.", "за 2026 г.", "за 1 Квартал 2026 г."]
    
    # Списки объектов аналитики для формирования 3-го уровня (субконто)
    partners = ["ПАО 'КрасноярскЭнерго'", "ООО 'Водоканал'", "ИП Сидоров П.П.", "Участок №12 (Фролов)", "Участок №45 (Зимин)"]
    contracts = ["Договор №104-Э", "Основной договор", "Целевой взнос на дороги", "Членские взносы 2026"]

    # Описание древовидной структуры счетов (0 уровень - Счет, 1 уровень - Субсчет)
    accounts_structure = [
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

    for i in range(1, count + 1):
        company = random.choice(companies)
        period = random.choice(periods)
        
        text_lines = [
            f"{company}",
            f"Оборотно-сальдовая ведомость {period}",
            f"Выводимые данные: БУ (Данные бухгалтерского учета)",
            "-------------------------------------------------------------------------------------------------------------------------",
            "Счет   | Наименование счета                       | Сальдо на начало периода |     Обороты за период     |  Сальдо на конец периода |",
            "       |                                          |    Дебет   |   Кредит    |    Дебет   |   Кредит    |    Дебет   |   Кредит    |",
            "-------------------------------------------------------------------------------------------------------------------------",
        ]
        
        flat_json_metrics = []

        for parent in accounts_structure:
            # Инициализируем сумматоры для счета верхнего уровня (уровень 0)
            p_b_dt, p_b_kt, p_o_dt, p_o_kt = 0.0, 0.0, 0.0, 0.0
            parent_sub_list = []

            for sub in parent["sub"]:
                # Инициализируем сумматоры для субсчета (уровень 1)
                s_b_dt, s_b_kt, s_o_dt, s_o_kt = 0.0, 0.0, 0.0, 0.0
                sub_leaves = []

                # Генерируем от 2 до 3 строк субконто (уровень 2, аналитика)
                for _ in range(random.randint(2, 3)):
                    leaf_name = f"{random.choice(partners)} ({random.choice(contracts)})"
                    
                    # Случайные показатели для листьев иерархии
                    l_b_dt = round(random.uniform(2000, 80000), 2) if sub["type"] in ["А", "АП"] and random.random() > 0.3 else 0.0
                    l_b_kt = round(random.uniform(2000, 80000), 2) if sub["type"] in ["П", "АП"] and l_b_dt == 0.0 else 0.0
                    l_o_dt = round(random.uniform(5000, 150000), 2) if random.random() > 0.1 else 0.0
                    l_o_kt = round(random.uniform(5000, 150000), 2) if random.random() > 0.1 else 0.0
                    
                    # Расчет конечного баланса листа
                    l_balance = l_b_dt - l_b_kt + l_o_dt - l_o_kt
                    l_e_dt = round(max(0.0, l_balance), 2) if sub["type"] == "А" else (round(l_balance, 2) if l_balance > 0 else 0.0)
                    l_e_kt = round(max(0.0, -l_balance), 2) if sub["type"] == "П" else (round(abs(l_balance), 2) if l_balance < 0 else 0.0)

                    # Суммируем в субсчет
                    s_b_dt += l_b_dt
                    s_b_kt += l_b_kt
                    s_o_dt += l_o_dt
                    s_o_kt += l_o_kt

                    sub_leaves.append({
                        "code": None, # Кода счета на уровне субконто в 1С нет
                        "item_name": leaf_name,
                        "hierarchy_level": 2,
                        "values": {
                            "b_debit": l_b_dt if l_b_dt > 0 else None, "b_credit": l_b_kt if l_b_kt > 0 else None,
                            "o_debit": l_o_dt if l_o_dt > 0 else None, "o_credit": l_o_kt if l_o_kt > 0 else None,
                            "e_debit": l_e_dt if l_e_dt > 0 else None, "e_credit": l_e_kt if l_e_kt > 0 else None
                        }
                    })

                # Финальный расчет конечного баланса для субсчета (уровень 1)
                s_balance = s_b_dt - s_b_kt + s_o_dt - s_o_kt
                s_e_dt = round(max(0.0, s_balance), 2) if sub["type"] == "А" else (round(s_balance, 2) if s_balance > 0 else 0.0)
                s_e_kt = round(max(0.0, -s_balance), 2) if sub["type"] == "П" else (round(abs(s_balance), 2) if s_balance < 0 else 0.0)

                # Добавляем показатели субсчета в родительский сумматор счетов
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

            # Финальный расчет конечного баланса для основного счета (уровень 0)
            p_balance = p_b_dt - p_b_kt + p_o_dt - p_o_kt
            p_e_dt = round(max(0.0, p_balance), 2) if parent["type"] == "А" else (round(p_balance, 2) if p_balance > 0 else 0.0)
            p_e_kt = round(max(0.0, -p_balance), 2) if parent["type"] == "П" else (round(abs(p_balance), 2) if p_balance < 0 else 0.0)

            # Формируем плоскую упорядоченную структуру иерархии для текущего дерева счетов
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

        # Выравнивание и генерация текстового представления 1С
        def fmt(val):
            return f"{val:>11,.2f}".replace(",", " ") if val is not None and val > 0 else " " * 11

        for m in flat_json_metrics:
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
        
        # Запись сгенерированных артефактов Спринта 1
        with open(os.path.join(input_dir, f"report_{i:02d}.txt"), "w", encoding="utf-8") as f:
            f.write("\n".join(text_lines))
            
        with open(os.path.join(ref_dir, f"report_{i:02d}.json"), "w", encoding="utf-8") as f:
            json.dump({"report_type": "Оборотно-сальдовая ведомость", "period": period, "metrics": flat_json_metrics}, f, indent=2, ensure_ascii=False)

    print(f"[УСПЕШНО] Сгенерировано {count} глубоко иерархических (3 уровня) 6-колоночных отчетов ОСВ.")

if __name__ == "__main__":
    generate_real_1c_osv()
