import os
import random
import json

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
        # Рекурсивно создаем каталоги для каждого сплита данных, если они отсутствуют
        os.makedirs(os.path.join(base_input_dir, split), exist_ok=True)
        os.makedirs(os.path.join(base_ref_dir, split), exist_ok=True)
        os.makedirs(os.path.join(base_output_dir, split), exist_ok=True)
    
    # Пулы синтетических метаданных для формирования «шапки» документов
    companies = ["СНТ 'ПОБЕДА'", "ООО 'ТехноПром'", "АО 'Вектор-ИТ'", "ГК 'Альфа-Логистик'"]
    periods = ["за 2022 г.", "за 2026 г.", "за 1 Квартал 2026 г."]
    
    # Ресурсы аналитики для ОСВ (субконто третьего уровня вложенности)
    partners = ["ПАО 'КрасноярскЭнерго'", "ООО 'Водоканал'", "ИП Сидоров П.П.", "Участок №12 (Фролов)", "Участок №45 (Зимин)"]
    contracts = ["Договор №104-Э", "Основной договор", "Целевой взнос на дороги", "Членские взносы 2026"]

    # Иерархическая структура для ОСВ (Файлы 1-25). Задается тип счета: Активный (А), Пассивный (П) или Активно-Пассивный (АП)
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

    # Иерархическая структура для Бухгалтерского баланса (Файлы 26-50). Коды соответствуют статьям формы №1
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

    # Список объектов аналитики для Формы №1 (Баланс)
    balance_analytics = ["Основной склад", "Торговый зал", "Центральный офис", "Валютный счет", "Расчетный счет"]

    # Формируем списки индексов и перемешиваем их для случайного, но воспроизводимого сплита ОСВ
    osv_indices = list(range(1, 26))
    random.shuffle(osv_indices)
    # Нарезка по пропорции (10 для обучения / 5 для валидации / 10 для теста)
    osv_train, osv_val, osv_test = osv_indices[:10], osv_indices[10:15], osv_indices[15:]

    # Аналогичное перемешивание и нарезка индексов для документов Баланса
    bal_indices = list(range(26, 51))
    random.shuffle(bal_indices)
    bal_train, bal_val, bal_test = bal_indices[:10], bal_indices[10:15], bal_indices[15:]

    # Основной цикл генерации документов (всего count итераций)
    for i in range(1, count + 1):
        company = random.choice(companies)
        period = random.choice(periods)
        
        # Первая половина выборки (1-25) генерируется как ОСВ, вторая (26-50) — как Баланс
        is_osv = i <= (count // 2)
        
        # Определение целевого сплита (папки назначения) для текущего документа
        if is_osv:
            if i in osv_train: current_split = "train"
            elif i in osv_val: current_split = "val"
            else: current_split = "test"
            
            report_type = "Оборотно-сальдовая ведомость"
            current_structure = osv_structure
            # Текстовые заголовки колонок для ОСВ
            col3, col4, col5, col6, col7, col8 = "    Дебет   ", "   Кредит    ", "    Дебет   ", "   Кредит    ", "    Дебет   ", "   Кредит    "
        else:
            if i in bal_train: current_split = "train"
            elif i in bal_val: current_split = "val"
            else: current_split = "test"
            
            report_type = "Бухгалтерский баланс (Форма №1)"
            current_structure = balance_structure
            # Текстовые заголовки колонок для Баланса
            col3, col4, col5, col6, col7, col8 = " Нач. Сальдо", "      -      ", " Изм. Плюс  ", " Изм. Минус  ", " Кон. Сальдо", "      -      "

        # Конструируем текстовый массив заголовка (шапки) таблицы 1С
        text_lines = [
            f"{company}",
            f"{report_type} {period}",
            f"Выводимые данные: БУ (Данные бухгалтерского учета)",
            "-------------------------------------------------------------------------------------------------------------------------",
            "Счет   | Наименование счета                       | Сальдо на начало периода |     Обороты за период     |  Сальдо на конец периода |",
            f"       |                                          |{col3}|{col4}|{col5}|{col6}|{col7}|{col8}|",
            "-------------------------------------------------------------------------------------------------------------------------",
        ]
        
        # Буфер для накопления плоского списка валидационных данных (Ground Truth) текущего файла
        flat_json_metrics = []

        # Обход верхнеуровневой структуры счетов
        for parent in current_structure:
            p_b_dt, p_b_kt, p_o_dt, p_o_kt = 0.0, 0.0, 0.0, 0.0
            parent_sub_list = []

            # Обход дочерних субсчетов/подстатей
            for sub in parent["sub"]:
                s_b_dt, s_b_kt, s_o_dt, s_o_kt = 0.0, 0.0, 0.0, 0.0
                sub_leaves = []

                # Имитируем от 2 до 3 строк конечной аналитики (субконто) для каждого субсчета
                for _ in range(random.randint(2, 3)):
                    if is_osv:
                        # Комбинируем случайного контрагента и договор
                        leaf_name = f"{random.choice(partners)} ({random.choice(contracts)})"
                    else:
                        leaf_name = f"Субконто: {random.choice(balance_analytics)}"
                    
                    # Генерация начального сальдо с учетом типа счета (у Активных дебет, у Пассивных кредит)
                    l_b_dt = round(random.uniform(2000, 80000), 2) if sub["type"] in ["А", "АП"] and random.random() > 0.3 else 0.0
                    l_b_kt = round(random.uniform(2000, 80000), 2) if sub["type"] in ["П", "АП"] and l_b_dt == 0.0 else 0.0
                    # Генерируем обороты (присутствуют в 90% случаев)
                    l_o_dt = round(random.uniform(5000, 150000), 2) if random.random() > 0.1 else 0.0
                    l_o_kt = round(random.uniform(5000, 150000), 2) if random.random() > 0.1 else 0.0
                    
                    # Рассчитываем итоговое сальдо по классической бухгалтерской формуле
                    l_balance = l_b_dt - l_b_kt + l_o_dt - l_o_kt
                    l_e_dt = round(max(0.0, l_balance), 2) if sub["type"] == "А" else (round(l_balance, 2) if l_balance > 0 else 0.0)
                    l_e_kt = round(max(0.0, -l_balance), 2) if sub["type"] == "П" else (round(abs(l_balance), 2) if l_balance < 0 else 0.0)

                    # Аккумулируем значения листьев на уровень субсчета
                    s_b_dt += l_b_dt
                    s_b_kt += l_b_kt
                    s_o_dt += l_o_dt
                    s_o_kt += l_o_kt

                    # Сохраняем сгенерированные показатели строки аналитики (уровень 2) в структуру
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
                # Рассчитываем итоговое сальдо для субсчета (уровень 1) на основе агрегированных данных его листьев
                s_balance = s_b_dt - s_b_kt + s_o_dt - s_o_kt
                s_e_dt = round(max(0.0, s_balance), 2) if sub["type"] == "А" else (round(s_balance, 2) if s_balance > 0 else 0.0)
                s_e_kt = round(max(0.0, -s_balance), 2) if sub["type"] == "П" else (round(abs(s_balance), 2) if s_balance < 0 else 0.0)

                # Добавляем агрегированные показатели субсчета в общую сумму баланса счета верхнего уровня (parent)
                p_b_dt += s_b_dt
                p_b_kt += s_b_kt
                p_o_dt += s_o_dt
                p_o_kt += s_o_kt

                # Добавляем сформированный субсчет в список дочерних элементов родительского счета
                parent_sub_list.append({
                    "code": sub["code"],
                    "item_name": sub["name"],
                    "hierarchy_level": 1,
                    "values": {
                        "b_debit": round(s_b_dt, 2) if s_b_dt > 0 else None, "b_credit": round(s_b_kt, 2) if s_b_kt > 0 else None,
                        "o_debit": round(s_o_dt, 2) if s_o_dt > 0 else None, "o_credit": round(s_o_kt, 2) if s_o_kt > 0 else None,
                        "e_debit": round(s_e_dt, 2) if s_e_dt > 0 else None, "e_credit": round(s_e_kt, 2) if s_e_kt > 0 else None
                    },
                    "leaves": sub_leaves # Временное хранение листьев для последующего выравнивания в плоский список
                })

            # Финальный расчет сальдо для родительского счета верхнего уровня (уровень 0)
            p_balance = p_b_dt - p_b_kt + p_o_dt - p_o_kt
            p_e_dt = round(max(0.0, p_balance), 2) if parent["type"] == "А" else (round(p_balance, 2) if p_balance > 0 else 0.0)
            p_e_kt = round(max(0.0, -p_balance), 2) if parent["type"] == "П" else (round(abs(p_balance), 2) if p_balance < 0 else 0.0)

            # Добавляем родительский счет в плоский массив метрик Ground Truth
            flat_json_metrics.append({
                "code": parent["code"], "item_name": parent["name"], "hierarchy_level": 0,
                "values": {
                    "b_debit": round(p_b_dt, 2) if p_b_dt > 0 else None, "b_credit": round(p_b_kt, 2) if p_b_kt > 0 else None,
                    "o_debit": round(p_o_dt, 2) if p_o_dt > 0 else None, "o_credit": round(p_o_kt, 2) if p_o_kt > 0 else None,
                    "e_debit": round(p_e_dt, 2) if p_e_dt > 0 else None, "e_credit": round(p_e_kt, 2) if p_e_kt > 0 else None
                }
            })
            # Разворачиваем древовидную структуру в плоский упорядоченный список (сначала субсчет, затем его аналитика)
            for sub_metric in parent_sub_list:
                leaves = sub_metric.pop("leaves") # Извлекаем листья, очищая модель от вложенности
                flat_json_metrics.append(sub_metric) # Добавляем субсчет (уровень 1)
                flat_json_metrics.extend(leaves) # Добавляем связанные строки аналитики (уровень 2)

        def fmt(val):
            """ Внутренняя функция форматирования чисел под стандарт 1С (ширина 11 символов, разделитель тысяч — пробел) """
            return f"{val:>11,.2f}".replace(",", " ") if val is not None and val > 0 else " " * 11

        # Переводим накопленный плоский JSON-список показателей в строки текстовой таблицы 1С
        for m in flat_json_metrics:
            code_str = m["code"] if m["code"] is not None else ""
            # Добавляем отступы (ведущие пробелы) перед наименованием статьи в зависимости от уровня иерархии
            indent = " " * (m["hierarchy_level"] * 2)
            vals = m["values"]
            
            # Формируем итоговую строку таблицы с пайп-разделителями колонок
            line_text = (
                f"{code_str:<6} | {indent}{m['item_name']:<40} | "
                f"{fmt(vals['b_debit'])} | {fmt(vals['b_credit'])} | "
                f"{fmt(vals['o_debit'])} | {fmt(vals['o_credit'])} | "
                f"{fmt(vals['e_debit'])} | {fmt(vals['e_credit'])} |"
            )
            text_lines.append(line_text)

        # Добавляем финальную нижнюю черту таблицы
        text_lines.append("-------------------------------------------------------------------------------------------------------------------------")
        
        # Динамически выстраиваем пути к файлам с учетом текущего изолированного сплита данных
        input_filename = os.path.join(base_input_dir, current_split, f"report_{i:02d}.txt")
        ref_filename = os.path.join(base_ref_dir, current_split, f"report_{i:02d}.json")
        
        # Сохраняем "грязный" текстовый отчет 1С для инференса моделей
        with open(input_filename, "w", encoding="utf-8") as f:
            f.write("\n".join(text_lines))
            
        # Сохраняем эталонный структурированный JSON (Ground Truth) для работы валидатора метрик
        with open(ref_filename, "w", encoding="utf-8") as f:
            json.dump({"report_type": report_type, "period": period, "metrics": flat_json_metrics}, f, indent=2, ensure_ascii=False)

    # Логирование успешного завершения генерации синтетического набора данных
    print(f"[УСПЕШНО] Сгенерировано {count} отчетов (25 ОСВ и 25 Балансов).")
    print("Данные жестко разбиты на train (20), val (10), test (20) согласно паспорту датасета в ПЗ.")

if __name__ == "__main__":
    # Запуск генератора при прямом вызове python-скрипта
    generate_real_1c_osv()
