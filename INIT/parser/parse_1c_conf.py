#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""
Парсер выгруженной конфигурации 1С для подготовки данных к векторизации v2.0
Добавлено: извлечение всех процедур и функций с позициями в коде
"""

import os
import json
import csv
import re
import xml.etree.ElementTree as ET
from pathlib import Path
from typing import Dict, List, Optional, Tuple
from dataclasses import dataclass, asdict, field

from form_bin_reader import read_form_module, read_form_description
from config_extras import (
    DECL_START_RE, END_RE, parse_declaration, extract_sql_calls, build_type_id_map,
    ordinary_form_references, managed_form_attributes, template_type, parse_dcs, dcs_queries_module,
    parse_scheduled_job, parse_event_subscription, form_event_handlers, build_all_type_id_map
)
from form_bin_parser import parse_ordinary_form
from form_xml_parser import parse_managed_form
from form_codes import DEFAULT_FORM_PROPERTIES
from help_parser import collect_help, page_file_name

# Вложенные объекты внешнего источника данных: <Источник>/Tables/<T>, Cubes/<К>, Cubes/<К>/DimensionTables/<И>
NESTED_FOLDERS = ("Tables", "Cubes", "DimensionTables")


def nested_prefix(parts) -> str:
    """Имена вложенных объектов в пути: .../Tables/T/Ext/... -> "T", .../Cubes/К/DimensionTables/И/... -> "К.И"."""
    parts = list(parts)
    return ".".join(parts[i + 1] for i, p in enumerate(parts[:-1]) if p in NESTED_FOLDERS)


def form_module_name(form: str) -> str:
    """Имя модуля формы в индексе по имени формы из структуры: "ФормаЭлемента" -> "МодульФормы_ФормаЭлемента";
    форма таблицы внешнего источника "T.ФормаСписка" -> "T.МодульФормы_ФормаСписка" (как у модулей таблицы:
    префикс вложенного объекта). Та же функция - в mcp_server.py (form_module_name / form_of_module)."""
    nested, _, name = form.rpartition(".")
    return f"{nested}.МодульФормы_{name}" if nested else f"МодульФормы_{name}"


@dataclass
class ProcedureInfo:
    """Информация о процедуре/функции"""
    name: str
    is_export: bool
    is_function: bool  # True - функция, False - процедура
    params: List[str]
    start_line: int
    end_line: int = 0  # Заполняется при парсинге
    # Информация об аннотациях расширений
    annotation_type: str = ""  # "Перед", "После", "Вместо" или пустая строка
    annotation_target: str = ""  # Имя перехватываемой процедуры


@dataclass
class ModuleInfo:
    """Информация о модуле"""
    object_type: str
    object_name: str
    module_type: str  # ObjectModule, ManagerModule, FormModule, RecordSetModule, CommandModule, CommonModule
    file_path: str
    lines_count: int
    export_methods: List[str]
    has_server_code: bool
    has_client_code: bool
    procedures: List[Dict] = field(default_factory=list)
    functions: List[Dict] = field(default_factory=list)
    # Имя файла модуля в выгрузке парсера для «виртуальных» модулей (Макет_X, СКД_X, модули конфигурации)
    target_name: str = ""


@dataclass
class ObjectInfo:
    """Информация об объекте конфигурации"""
    object_type: str
    object_name: str
    friendly_name: str = ""
    comment: str = ""
    has_object_module: bool = False
    has_manager_module: bool = False
    forms_count: int = 0
    attributes: List[Dict] = field(default_factory=list) # Список реквизитов
    tabular_sections: List[Dict] = field(default_factory=list) # Список табличных частей
    modules: List[ModuleInfo] = field(default_factory=list)
    standard_attributes: List[str] = field(default_factory=list)
    register_records: List[str] = field(default_factory=list)
    based_on: List[str] = field(default_factory=list)
    owners: List[str] = field(default_factory=list)
    # Специфические поля для регистров сведений
    periodicity: str = ""  # Периодичность (Секунда, Минута, День и т.д.)
    write_mode: str = ""  # Режим записи (Подчиненная записи регистратора, Независимый)
    register_type: str = "" # Тип регистра накопления (Остатки / Обороты)
    resources: List[Dict] = field(default_factory=list)  # Ресурсы регистра
    dimensions: List[Dict] = field(default_factory=list)  # Измерения регистра
    enum_values: List[Dict] = field(default_factory=list)  # Значения перечисления
    properties: Dict[str, str] = field(default_factory=dict)
    # Этап D: реквизиты форм и поля СКД со ссылочными типами, обработчик регл. задания/подписки
    form_attributes: List[Dict] = field(default_factory=list)  # [{form, name, type}]
    dcs: List[Dict] = field(default_factory=list)  # [{template, fields:[{name,type}], parameters:[...]}]
    handler: str = ""  # ОбщийМодуль.X.Процедура
    sources: List[str] = field(default_factory=list)  # источники подписки на событие
    event: str = ""  # событие подписки
    # Этап 5: структура форм (события, элементы, команды, реквизиты) и формы по умолчанию
    form_structures: List[Dict] = field(default_factory=list)
    default_forms: Dict[str, str] = field(default_factory=dict)  # назначение -> форма

    

class Config1CParser:
    """Парсер конфигурации 1С"""

    # Типы объектов для обработки
    OBJECT_TYPES = {
        'Catalogs': 'Справочник',
        'Documents': 'Документ',
        'InformationRegisters': 'РегистрСведений',
        'AccumulationRegisters': 'РегистрНакопления',
        'Constants': 'Константа',
        'Enums': 'Перечисление',
        'CommonModules': 'ОбщийМодуль',
        'ChartsOfCharacteristicTypes': 'ПланВидовХарактеристик',
        'DataProcessors': 'Обработка',
        'Reports': 'Отчет',
        'CommonForms': 'ОбщаяФорма',
        'ScheduledJobs': 'РегламентноеЗадание',
        'EventSubscriptions': 'ПодпискаНаСобытие',
        'WebServices': 'WebСервис',
        # Остальные виды верхнего уровня (метаданные, модули и формы - где они есть)
        'ChartsOfAccounts': 'ПланСчетов',
        'ChartsOfCalculationTypes': 'ПланВидовРасчета',
        'ExchangePlans': 'ПланОбмена',
        'AccountingRegisters': 'РегистрБухгалтерии',
        'CalculationRegisters': 'РегистрРасчета',
        'BusinessProcesses': 'БизнесПроцесс',
        'Tasks': 'Задача',
        'DocumentJournals': 'ЖурналДокументов',
        'Sequences': 'Последовательность',
        'DocumentNumerators': 'НумераторДокументов',
        'FilterCriteria': 'КритерийОтбора',
        'SettingsStorages': 'ХранилищеНастроек',
        'HTTPServices': 'HTTPСервис',
        'IntegrationServices': 'СервисИнтеграции',
        'WSReferences': 'WSСсылка',
        'XDTOPackages': 'ПакетXDTO',
        'ExternalDataSources': 'ВнешнийИсточникДанных',
        'Bots': 'Бот',
        'WebSocketClients': 'WebSocketКлиент',
        'CommonCommands': 'ОбщаяКоманда',
        'CommandGroups': 'ГруппаКоманд',
        'CommonTemplates': 'ОбщийМакет',
        'CommonAttributes': 'ОбщийРеквизит',
        'SessionParameters': 'ПараметрСеанса',
        'FunctionalOptions': 'ФункциональнаяОпция',
        'FunctionalOptionsParameters': 'ПараметрФункциональныхОпций',
        'DefinedTypes': 'ОпределяемыйТип',
        'Subsystems': 'Подсистема',
        'Roles': 'Роль',
        'CommonPictures': 'ОбщаяКартинка',
        'Interfaces': 'Интерфейс',
        'Styles': 'Стиль',
        'StyleItems': 'ЭлементСтиля',
        'Languages': 'Язык',
        'PaletteColors': 'ЦветПалитры',
    }

    # Папки выгрузки, которые не являются видами метаданных (не попадают в предупреждение)
    SERVICE_DIRS = {'Ext', 'ConfigDumpInfo'}

    # Модули конфигурации (Ext/*.bsl в корне выгрузки) -> имя модуля в индексе
    CONFIG_MODULES = {
        'SessionModule.bsl': 'МодульСеанса',
        'OrdinaryApplicationModule.bsl': 'МодульОбычногоПриложения',
        'ManagedApplicationModule.bsl': 'МодульУправляемогоПриложения',
        'ExternalConnectionModule.bsl': 'МодульВнешнегоСоединения',
    }

    def __init__(self, config_dir: str, output_dir: str):
        self.config_dir = Path(config_dir)
        self.output_dir = Path(output_dir)
        self.output_dir.mkdir(parents=True, exist_ok=True)
        self.objects: List[ObjectInfo] = []
        # Индекс процедур и функций для проверки вызовов
        # Формат: {имя_объекта_или_модуля: {множество_имен_процедур_функций}}
        # Например: {"ПользователиОС": {"Добавить", "Очистить"}, "ОбщийМодуль.ИмяМодуля": {"Сохранить"}}
        self.procedures_index: Dict[str, set] = {}
        
        # Глобальный индекс всех процедур/функций (без привязки к модулям) для быстрой проверки прямых вызовов
        # Просто множество всех имен процедур и функций во всей конфигурации
        self.all_procedures_functions: set = set()

        # Модули обычных форм, извлечённые из Ext/Form.bin: {виртуальный путь Ext/Form/Module.bsl: код}
        self.form_bin_modules: Dict[str, str] = {}
        self.form_bin_stats = {'forms': 0, 'modules': 0, 'empty': 0, 'errors': 0}
        # Тексты «виртуальных» модулей (запросы СКД): {виртуальный путь: код}; разобранные СКД по пути макета
        self.virtual_modules: Dict[str, str] = {}
        self._dcs_cache: Dict[str, Dict] = {}
        self._type_id_map: Dict[str, str] = {}
        self._all_type_ids: Dict[str, str] = {}
        self.form_stats = {'managed': 0, 'ordinary': 0, 'errors': 0, 'unknown': {}}
        self.config_name = ""
        self.config_synonym = ""
        # Этап 5Б: встроенная справка (Ext/Help.xml + Ext/Help/<язык>.html) -> help.json и help/*.md
        self.help_pages: List[Dict] = []
        self.help_stats: Dict[str, int] = {}

    @staticmethod
    def _detect_module_type(file_name: str, file_path: Path, eng_type: str) -> str:
        """Тип модуля по имени файла и пути"""
        if "ObjectModule.bsl" in file_name:
            return "ObjectModule"
        if file_name == "ValueManagerModule.bsl":
            # Модуль менеджера значения константы (до ManagerModule: имя содержит "ManagerModule.bsl")
            return "ValueManagerModule"
        if "ManagerModule.bsl" in file_name:
            return "ManagerModule"
        if "CommandModule.bsl" in file_name:
            return "CommandModule"
        if eng_type == "CommonModules":
            return "CommonModule"
        if eng_type == "WebServices":
            return "WebServiceModule"
        if file_name == "Module.bsl" and eng_type in ("HTTPServices", "IntegrationServices", "Bots",
                                                      "WebSocketClients"):
            return {"HTTPServices": "HTTPServiceModule", "IntegrationServices": "IntegrationServiceModule",
                    "Bots": "BotModule", "WebSocketClients": "WebSocketClientModule"}[eng_type]
        if "RecordSetModule.bsl" in file_name:
            # Модуль набора записей для регистров (находится в папке Ext)
            return "RecordSetModule"
        # file_path, а не file_name: для Form.bin путь виртуальный (.../Ext/Form/Module.bsl)
        if file_path.parent.name == "Form" and file_path.name == "Module.bsl":
            return "FormModule.Ext"
        # Неизвестный модуль: тип по имени файла (а не «Unknown»), чтобы он не сливался с другими
        return Path(file_name).stem

    def _iter_module_files(self, obj_dir: Path, eng_type: str):
        """Модули объекта: файлы *.bsl и модули обычных форм из Ext/Form.bin.

        Для Form.bin (если рядом нет Ext/Form/Module.bsl) отдаётся виртуальный путь
        .../Ext/Form/Module.bsl — дальше он обрабатывается как модуль управляемой формы.
        Код такого модуля лежит в self.form_bin_modules.

        Yields:
            (file_path, module_type, form_xml_path)
        """
        for root, dirs, files in os.walk(obj_dir):
            root_path = Path(root)
            for file in files:
                if file.endswith(".bsl"):
                    file_path = root_path / file
                elif (file.lower() == "form.bin" and root_path.name.lower() == "ext"
                      and not (root_path / "Form" / "Module.bsl").exists()):
                    file_path = root_path / "Form" / "Module.bsl"
                    if str(file_path) not in self.form_bin_modules:
                        if not self._load_form_bin(root_path / file, file_path):
                            continue
                else:
                    continue

                if file == "Template.txt" or "Templates" in file_path.parts:
                    continue  # макеты обрабатываются ниже
                module_type = self._detect_module_type(file, file_path, eng_type)

                # Для модулей форм ищем XML файл с событиями: Forms/ИмяФормы/Ext/Form.xml
                # (file_path = .../Ext/Form/Module.bsl; у обычной формы Form.xml нет)
                form_xml_path = None
                if "Form" in str(file_path.parent):
                    form_xml = file_path.parent.parent / "Form.xml"
                    if form_xml.exists():
                        form_xml_path = form_xml

                yield file_path, module_type, form_xml_path

        # Макеты: текстовые (код через Выполнить()) - D6, схемы компоновки - тексты запросов, D3.
        # Имя модуля (Макет_X / СКД_X) - по папке над Ext: Templates/X/Ext или CommonTemplates/X/Ext
        for _name, kind, tmpl_dir in self._object_templates(obj_dir, eng_type):
            if kind == "TextDocument" and (tmpl_dir / "Template.txt").exists():
                yield tmpl_dir / "Template.txt", "TextTemplate", None
            elif kind == "DataCompositionSchema" and (tmpl_dir / "Template.xml").exists():
                dcs = self._get_dcs(tmpl_dir / "Template.xml")
                if dcs and dcs.get("queries"):
                    virtual = tmpl_dir / "Template.dcs.bsl"
                    self.virtual_modules[str(virtual)] = dcs_queries_module(dcs["queries"])
                    yield virtual, "DCSQuery", None

    @staticmethod
    def _object_templates(obj_dir: Path, eng_type: str):
        """(имя, TemplateType, папка Ext с телом) - макеты объекта (Templates/<X>.xml + Templates/<X>/Ext)
        или сам общий макет (CommonTemplates/<X>.xml + CommonTemplates/<X>/Ext)."""
        if eng_type == "CommonTemplates":
            yield obj_dir.name, template_type(obj_dir.parent / f"{obj_dir.name}.xml"), obj_dir / "Ext"
            return
        templates_dir = obj_dir / "Templates"
        if templates_dir.is_dir():
            for tmpl_xml in sorted(templates_dir.glob("*.xml")):
                yield tmpl_xml.stem, template_type(tmpl_xml), templates_dir / tmpl_xml.stem / "Ext"

    def _get_dcs(self, template_xml: Path) -> Dict:
        key = str(template_xml)
        if key not in self._dcs_cache:
            self._dcs_cache[key] = parse_dcs(template_xml, self.normalize_type) or {}
        return self._dcs_cache[key]

    def _load_form_bin(self, bin_path: Path, virtual_path: Path) -> bool:
        """Извлечь модуль обычной формы из Form.bin. False — модуля нет или ошибка."""
        self.form_bin_stats['forms'] += 1
        try:
            code = read_form_module(bin_path)
        except Exception as e:
            self.form_bin_stats['errors'] += 1
            print(f"  ⚠️ Не удалось прочитать {bin_path}: {e}")
            return False
        if not code or not code.strip():
            self.form_bin_stats['empty'] += 1
            return False
        # Переводы строк — как при чтении .bsl в текстовом режиме (\r\n и одиночный \r -> \n),
        # иначе при записи получится \r\r\n и сдвинутся номера строк
        code = code.replace('\r\n', '\n').replace('\r', '\n')
        self.form_bin_modules[str(virtual_path)] = code
        self.form_bin_stats['modules'] += 1
        return True

    def _read_module_code(self, module_file: Path) -> str:
        """Код модуля: из файла или из извлечённого Form.bin"""
        code = self.form_bin_modules.get(str(module_file))
        if code is None:
            code = self.virtual_modules.get(str(module_file))
        if code is not None:
            return code
        with open(module_file, 'r', encoding='utf-8-sig') as f:
            return f.read()

    def parse(self):
        """Основной метод парсинга — сначала код, потом метаданные"""
        print("🚀 Начало парсинга конфигурации 1С v2.1 (код + метаданные)...")

        # --- ПРОХОД 1: Собираем все процедуры/функции из всех модулей и заполняем индекс ---
        print("📋 Проход 1: Сбор всех процедур и функций...")
        # Кеш для кода модулей между проходами (оптимизация - не читать файлы дважды)
        modules_cache = {}  # {(file_path, obj_name, module_type): {'code': str, 'form_events': dict}}

        # Имя конфигурации и TypeId ссылочных типов (по ним обычные формы хранят типы реквизитов)
        self._read_configuration_props()
        self._type_id_map = build_type_id_map(self.config_dir, self.normalize_type)
        self._all_type_ids = build_all_type_id_map(self.config_dir, self.normalize_type)
        print(f"TypeId ссылочных типов: {len(self._type_id_map)}")

        # Модули конфигурации (модуль сеанса, приложения, внешнего соединения) - D5
        config_modules = self._config_module_files()
        for file_path, module_type in config_modules:
            code, form_events = self._collect_procedures_functions(file_path, 'Конфигурация', self.config_name,
                                                                   module_type)
            modules_cache[(str(file_path), self.config_name, module_type)] = {'code': code, 'form_events': form_events}
        
        for eng_type, rus_type in self.OBJECT_TYPES.items():
            type_dir = self.config_dir / eng_type
            if not type_dir.exists():
                continue

            for obj_dir in type_dir.iterdir():
                if not obj_dir.is_dir():
                    continue

                obj_name = obj_dir.name
                
                # Собираем информацию о всех модулях объекта (*.bsl + модули обычных форм из Form.bin)
                for file_path, module_type, form_xml_path in self._iter_module_files(obj_dir, eng_type):
                    # Парсим процедуры/функции БЕЗ вызовов и заполняем индекс
                    # Кешируем код модуля для второго прохода
                    code, form_events = self._collect_procedures_functions(file_path, rus_type, obj_name, module_type, form_xml_path)
                    modules_cache[(str(file_path), obj_name, module_type)] = {
                        'code': code,
                        'form_events': form_events,
                        'file_path': file_path,
                        'obj_type': rus_type,
                        'obj_name': obj_name,
                        'module_type': module_type,
                        'form_xml_path': form_xml_path
                    }

        print(f"✅ Собрано процедур/функций в индекс: {len(self.all_procedures_functions)}")
        s = self.form_bin_stats
        if s['forms']:
            print(f"📄 Обычные формы (Form.bin): {s['forms']}, модулей извлечено: {s['modules']}, "
                  f"пустых: {s['empty']}, ошибок: {s['errors']}")
        
        # --- ПРОХОД 2: Извлекаем вызовы для всех модулей (индекс уже заполнен) ---
        print("📋 Проход 2: Извлечение вызовов процедур/функций...")
        
        for eng_type, rus_type in self.OBJECT_TYPES.items():
            type_dir = self.config_dir / eng_type
            if not type_dir.exists():
                continue

            print(f"📂 Обработка типа: {rus_type} ({eng_type})")

            processed = {}
            # --- Собираем код (папки с .bsl) ---
            for obj_dir in type_dir.iterdir():
                if not obj_dir.is_dir():
                    continue

                obj_name = obj_dir.name
                obj_info = self.parse_object(obj_dir, eng_type, rus_type, modules_cache)
                if obj_info:
                    processed[obj_name] = obj_info
                    self.objects.append(obj_info)

            # --- 2. Теперь собираем XML метаданные ---
            for xml_file in type_dir.glob("*.xml"):
                obj_name = xml_file.stem
                if obj_name.startswith('.'):
                    continue

                try:
                    metadata = self.parse_xml_metadata(xml_file)
                except Exception as e:
                    print(f"  ⚠️ Ошибка парсинга XML {xml_file}: {e}")
                    continue

                if obj_name in processed:
                    # --- Объект уже есть: обновляем метаданные ---
                    obj_info = processed[obj_name]
                    obj_info.friendly_name = metadata.get('synonym', obj_name)
                    obj_info.comment = metadata.get('comment', '')
                    obj_info.standard_attributes = metadata.get('standard_attributes', [])
                    obj_info.register_records = metadata.get('register_records', [])
                    obj_info.based_on = metadata.get('based_on', [])
                    obj_info.owners = metadata.get('owners', [])
                    obj_info.attributes = metadata.get('attributes', [])
                    obj_info.tabular_sections = metadata.get('tabular_sections', [])
                    obj_info.periodicity = metadata.get('periodicity', '')
                    obj_info.write_mode = metadata.get('write_mode', '')
                    obj_info.register_type = metadata.get('register_type', '')
                    obj_info.resources = metadata.get('resources', [])
                    obj_info.dimensions = metadata.get('dimensions', [])
                    obj_info.enum_values = metadata.get('enum_values', [])
                    obj_info.properties = metadata.get('properties', {})
                    self._apply_extra_metadata(obj_info, metadata, type_dir / obj_name, eng_type)
                else:
                    # --- Объекта не было (нет папки) — создаём новый ---
                    obj_info = ObjectInfo(
                        object_type=rus_type,
                        object_name=obj_name,
                        friendly_name=metadata.get('synonym', obj_name),
                        comment=metadata.get('comment', ''),
                        has_object_module=False,
                        has_manager_module=False,
                        forms_count=0,
                        attributes=metadata.get('attributes', []),
                        tabular_sections=metadata.get('tabular_sections', []),
                        standard_attributes=metadata.get('standard_attributes', []),
                        register_records=metadata.get('register_records', []),
                        based_on=metadata.get('based_on', []),
                        owners=metadata.get('owners', []),
                        periodicity=metadata.get('periodicity', ''),
                        write_mode=metadata.get('write_mode', ''),
                        register_type=metadata.get('register_type', ''),
                        resources=metadata.get('resources', []),
                        dimensions=metadata.get('dimensions', []),
                        modules=[],
                        enum_values=metadata.get('enum_values', []),
                        properties=metadata.get('properties', {})        
                    )
                    self._apply_extra_metadata(obj_info, metadata, type_dir / obj_name, eng_type)
                    self.objects.append(obj_info)
                    processed[obj_name] = obj_info

            print(f"  ✓ Обработано объектов типа {rus_type}: {len(processed)}")

        # Объект «Конфигурация» с модулями конфигурации
        if config_modules:
            modules = []
            for file_path, module_type in config_modules:
                cached = modules_cache.get((str(file_path), self.config_name, module_type))
                module_info = self.parse_module(file_path, 'Конфигурация', self.config_name, module_type,
                                                cached_code=cached['code'] if cached else None,
                                                cached_form_events=cached['form_events'] if cached else None)
                module_info.target_name = f"{self.CONFIG_MODULES[file_path.name]}.bsl"
                modules.append(module_info)
            self.objects.append(ObjectInfo(object_type='Конфигурация', object_name=self.config_name,
                                           friendly_name=self.config_synonym or self.config_name,
                                           comment="Модули конфигурации: сеанса, приложения, внешнего соединения",
                                           modules=modules))
            print(f"  ✓ Модули конфигурации: {', '.join(self.CONFIG_MODULES[f.name] for f, _ in config_modules)}")

        unknown_dirs = sorted(d.name for d in self.config_dir.iterdir()
                              if d.is_dir() and d.name not in self.OBJECT_TYPES and d.name not in self.SERVICE_DIRS)
        if unknown_dirs:
            print(f"⚠️ Папки выгрузки неизвестного вида пропущены: {', '.join(unknown_dirs)}")

        fs = self.form_stats
        if fs['managed'] or fs['ordinary'] or fs['errors']:
            print(f"📋 Структура форм: управляемых {fs['managed']}, обычных {fs['ordinary']}, ошибок {fs['errors']}"
                  + (f"; нераспознано: {sorted(fs['unknown'].items(), key=lambda x: -x[1])[:10]}"
                     if fs['unknown'] else ""))
        # Встроенная справка: отдельный файл help.json, метаданные объектов не меняются
        # (справка не входит в хеш объекта и не пересчитывает его векторы при загрузке)
        self.help_pages = collect_help(self.config_dir, self.OBJECT_TYPES, self.REF_KIND_MAP,
                                       self.config_name, self.help_stats)
        hs = self.help_stats
        if hs.get('help_xml'):
            print(f"📖 Справка: Help.xml {hs['help_xml']}, страниц {hs['pages']}, без .html {hs['missing_html']}, пустых {hs['empty']}, "
                  f"ошибок {hs['errors']}")
        print(f"✅ Всего объектов: {len(self.objects)}")
        self.save_results()

    def _read_configuration_props(self):
        config_xml = self.config_dir / "Configuration.xml"
        self.config_name = "Конфигурация"
        if config_xml.exists():
            text = config_xml.read_text(encoding='utf-8-sig', errors='replace')
            props = text.split('<Properties>', 1)[1] if '<Properties>' in text else text
            m = re.search(r"<Name>([^<]+)</Name>", props)
            if m:
                self.config_name = m.group(1).strip()
            m = re.search(r"<Synonym>.*?<v8:content>([^<]*)</v8:content>", props, re.S)
            if m:
                self.config_synonym = m.group(1).strip()

    def _config_module_files(self):
        ext = self.config_dir / "Ext"
        return [(ext / name, name[:-4]) for name in self.CONFIG_MODULES if (ext / name).exists()]

    def _apply_extra_metadata(self, obj_info: ObjectInfo, metadata: Dict, obj_dir: Path, eng_type: str):
        """Этап D: обработчик/источники (регл. задания, подписки), реквизиты форм, поля и параметры СКД."""
        obj_info.handler = metadata.get('handler', '')
        obj_info.sources = metadata.get('sources', [])
        obj_info.event = metadata.get('event', '')
        if not obj_dir.is_dir():
            return
        # Формы по умолчанию (DefaultObjectForm, DefaultListForm, ...) из XML объекта
        obj_info.default_forms = self._default_forms(obj_dir.parent / f"{obj_dir.name}.xml")
        defaults_by_form: Dict[str, List[str]] = {}
        for purpose, form in obj_info.default_forms.items():
            defaults_by_form.setdefault(form, []).append(purpose)
        # Реквизиты форм (D2) и структура форм (этап 5): управляемые Form.xml, обычные - поток "form" из Form.bin
        form_dirs = [obj_dir] if eng_type == 'CommonForms' else sorted(
            d for d in (obj_dir / "Forms").glob("*") if d.is_dir())
        # Формы вложенных объектов внешнего источника данных: <Источник>/Tables/<Т>/Forms/<Форма> -> "<Т>.<Форма>",
        # Cubes/<К>/Forms/<Форма> -> "<К>.<Форма>", Cubes/<К>/DimensionTables/<И>/Forms/<Форма> -> "<К>.<И>.<Форма>"
        if eng_type == 'ExternalDataSources':
            for pattern in ("Tables/*/Forms/*", "Cubes/*/Forms/*", "Cubes/*/DimensionTables/*/Forms/*"):
                form_dirs += sorted(d for d in obj_dir.glob(pattern) if d.is_dir())
        form_attrs, structures = [], []
        for form_dir in form_dirs:
            form_name = form_dir.name
            nested = nested_prefix(form_dir.relative_to(obj_dir).parts) if form_dir != obj_dir else ""
            if nested:
                form_name = f"{nested}.{form_dir.name}"
            ext = form_dir / "Ext"
            items, structure = [], None
            try:
                if (ext / "Form.xml").exists():
                    items = managed_form_attributes(ext / "Form.xml", self.normalize_type)
                    structure = parse_managed_form(ext / "Form.xml", self.normalize_type)
                elif (ext / "Form.bin").exists():
                    text = read_form_description(ext / "Form.bin") or ""
                    items = ordinary_form_references(text, self._type_id_map)
                    structure = parse_ordinary_form(text, self._all_type_ids) if text else None
            except Exception as e:
                self.form_stats['errors'] += 1
                print(f"  ⚠️ Форма {form_dir}: {e}")
            form_attrs += [{"form": form_name, **it} for it in items]
            if structure:
                self.form_stats[structure["kind"]] += 1
                for u in structure.pop("unknown", []):
                    self.form_stats['unknown'][u] = self.form_stats['unknown'].get(u, 0) + 1
                structure = {"form": form_name, **structure}
                if defaults_by_form.get(form_name):
                    structure["default_for"] = defaults_by_form[form_name]
                missing = self._missing_handlers(obj_info, form_dir, structure)
                if missing:
                    structure["missing_handlers"] = missing
                structures.append(structure)
        obj_info.form_attributes = form_attrs
        obj_info.form_structures = structures
        # СКД (D3): макеты объекта и сам общий макет
        dcs_list = []
        for tmpl_name, kind, tmpl_dir in self._object_templates(obj_dir, eng_type):
            if kind != "DataCompositionSchema":
                continue
            dcs = self._get_dcs(tmpl_dir / "Template.xml")
            if dcs and (dcs.get("fields") or dcs.get("parameters")):
                dcs_list.append({"template": tmpl_name, "fields": dcs.get("fields", []),
                                 "parameters": dcs.get("parameters", [])})
        obj_info.dcs = dcs_list

    _DEFAULT_FORM_RE = re.compile(r"<((?:Default|Auxiliary)\w*Form)>([^<]+)</\1>")

    def _default_forms(self, xml_file: Path) -> Dict[str, str]:
        """{назначение: имя формы} из свойств объекта; общая форма - "ОбщаяФорма.X"."""
        if not xml_file.exists():
            return {}
        try:
            text = xml_file.read_text(encoding='utf-8-sig', errors='replace')
        except OSError:
            return {}
        props = text.split('<ChildObjects>', 1)[0]
        result = {}
        for prop, value in self._DEFAULT_FORM_RE.findall(props):
            value = value.strip()
            if not value:
                continue
            m = re.match(r'^CommonForm\.(.+)$', value)
            form = f"ОбщаяФорма.{m.group(1)}" if m else value.rsplit('.', 1)[-1]
            result[DEFAULT_FORM_PROPERTIES.get(prop, prop)] = form
        return result

    @staticmethod
    def _form_handlers(structure: Dict) -> List[str]:
        names = [e["handler"] for e in structure.get("events", [])]
        for el in structure.get("elements", []):
            names += [e["handler"] for e in el.get("events", [])]
        names += [c["handler"] for c in structure.get("commands", []) if c.get("handler")]
        return names

    def _missing_handlers(self, obj_info: ObjectInfo, form_dir: Path, structure: Dict) -> List[str]:
        """Процедуры, привязанные в форме, но отсутствующие в её модуле (обработчик удалён или переименован).
        Модуль - по папке формы: <Объект>/Forms/<Ф>/Ext/Form, общая форма - <Объект>/Ext/Form, форма таблицы
        внешнего источника - <Источник>/Tables/<Т>/Forms/<Ф>/Ext/Form."""
        marker = form_dir / "Ext" / "Form"
        try:  # file_path модуля - относительно корня выгрузки
            marker = marker.relative_to(self.config_dir)
        except ValueError:
            pass
        marker = marker.as_posix() + "/"
        module = next((m for m in obj_info.modules
                       if marker in str(m.file_path).replace("\\", "/") and m.module_type.startswith("FormModule")),
                      None)
        known = {p["name"].lower() for p in (module.procedures + module.functions)} if module else set()
        missing = []
        for name in self._form_handlers(structure):
            if name.lower() not in known and name not in missing:
                missing.append(name)
        return missing

    def parse_object(self, obj_dir: Path, eng_type: str, rus_type: str, modules_cache: dict = None) -> ObjectInfo:
        """Парсинг одного объекта конфигурации"""
        obj_name = obj_dir.name

        modules = []

        # Ищем все модули (*.bsl + модули обычных форм из Form.bin)
        for file_path, module_type, form_xml_path in self._iter_module_files(obj_dir, eng_type):
            cached = (modules_cache or {}).get((str(file_path), obj_name, module_type))
            module_info = self.parse_module(
                file_path, rus_type, obj_name, module_type, form_xml_path=form_xml_path,
                cached_code=cached['code'] if cached else None,
                cached_form_events=cached['form_events'] if cached else None
            )
            # Модуля из Form.bin нет на диске — код для save_module_files берём из памяти
            if module_info.modified_code is None and str(file_path) in self.form_bin_modules:
                module_info.modified_code = self.form_bin_modules[str(file_path)]
            modules.append(module_info)

        # Создаем описание объекта
        obj_info = ObjectInfo(
            object_type=rus_type,
            object_name=obj_name,
            has_object_module=any(m.module_type == "ObjectModule" for m in modules),
            has_manager_module=any(m.module_type == "ManagerModule" for m in modules),
            forms_count=len([m for m in modules if m.module_type.startswith("FormModule")]),
            modules=modules
        )

        return obj_info

    def parse_xml_metadata(self, xml_file: Path) -> Dict:
        """
        Dispatcher: разбирает xml и вызывает парсер по типу объекта.
        Возвращает словарь метаданных.
        """
        try:
            tree = ET.parse(xml_file)
            root = tree.getroot()

            ns = {
                'md': 'http://v8.1c.ru/8.3/MDClasses',
                'v8': 'http://v8.1c.ru/8.1/data/core',
                'cfg': 'http://v8.1c.ru/8.1/data/enterprise/current-config',
                'xr': 'http://v8.1c.ru/8.3/xcf/readable',
                'xs': 'http://www.w3.org/2001/XMLSchema',
                'xsi': 'http://www.w3.org/2001/XMLSchema-instance'
            }

            first_child = next(iter(root), None)
            if first_child is None:
                return {"name": "", "synonym": "", "comment": "",
                        "standard_attributes": [], "attributes": [], "tabular_sections": []}

            local_tag = first_child.tag.split('}', 1)[-1]  # Catalog, Document, Report, ...

            # Dispatch по типу — пока реализован Catalog, легко добавлять другие
            if local_tag == 'Catalog':
                return self._parse_catalog_xml(first_child, ns)
            elif local_tag == 'Document':
                return self._parse_document_xml(first_child, ns)
            elif local_tag == 'InformationRegister':
                return self._parse_information_register_xml(first_child, ns)
            elif local_tag == 'AccumulationRegister':
                return self._parse_accumulation_register_xml(first_child, ns)
            elif local_tag == 'Constant':
                return self._parse_constant_xml(first_child, ns)
            elif local_tag == 'Enum':
                return self._parse_enum_xml(first_child, ns)
            elif local_tag == 'CommonModule':
                return self._parse_common_module_xml(first_child, ns)
            elif local_tag in ('DataProcessor', 'Report'):
                # D1: реквизиты и табличные части - та же структура, что у документа; стандартных реквизитов нет
                return self._parse_document_xml(first_child, ns, local_tag)
            elif local_tag == 'ScheduledJob':
                return parse_scheduled_job(xml_file)
            elif local_tag == 'EventSubscription':
                return parse_event_subscription(xml_file, self.normalize_type)
            elif local_tag in ('ChartOfCharacteristicTypes', 'ChartOfAccounts', 'ChartOfCalculationTypes',
                               'ExchangePlan', 'BusinessProcess', 'Task'):
                # Реквизиты и табличные части - как у документа; плюс признаки учёта, реквизиты адресации
                result = self._parse_document_xml(first_child, ns, local_tag)
                result["attributes"] += self._child_fields(first_child, ns, self.EXTRA_FIELD_KINDS)
                result["properties"] = self._kind_properties(first_child, ns)
                if local_tag == 'ExchangePlan':
                    content = self._exchange_plan_content(xml_file)
                    if content:
                        result["properties"]["Состав"] = content
                return result
            elif local_tag in ('AccountingRegister', 'CalculationRegister'):
                result = self._parse_accumulation_register_xml(first_child, ns)
                result["properties"] = self._kind_properties(first_child, ns)
                return result

            elif local_tag == 'ExternalDataSource':
                # Таблицы источника - в ChildObjects только именем, описание в <Имя>/Tables/<Таблица>.xml
                # (поля - inline <Field>); выдаём их как табличные части (spec config-objects §26)
                result = self._parse_generic_xml(first_child, ns, local_tag)
                result["tabular_sections"] = self._external_data_source_tables(
                    xml_file.parent / xml_file.stem / "Tables", ns)
                return result

            # Остальные виды: имя, синоним, значимые свойства и подчинённые поля, если есть
            return self._parse_generic_xml(first_child, ns, local_tag)

        except Exception as e:
            print(f"⚠️ Ошибка парсинга XML {xml_file}: {e}")
            return {"name": "", "synonym": "", "comment": "",
                    "standard_attributes": [], "attributes": [], "tabular_sections": []}

    def _external_data_source_tables(self, tables_dir: Path, ns: Dict[str, str]) -> List[Dict]:
        """Таблицы внешнего источника данных: имя, синоним, имя в источнике (comment), поля с типами."""
        tables = []
        for table_xml in sorted(tables_dir.glob("*.xml")) if tables_dir.is_dir() else []:
            try:
                table = next(iter(ET.parse(table_xml).getroot()), None)
            except ET.ParseError as e:
                print(f"⚠️ Ошибка парсинга XML {table_xml}: {e}")
                continue
            if table is None:
                continue
            props = table.find('md:Properties', ns)
            if props is None:
                continue
            name = self._find_text(props, 'md:Name', ns)
            in_source = self._find_text(props, 'md:NameInDataSource', ns)
            fields = []
            for fld in table.findall('md:ChildObjects/md:Field', ns):
                fprops = fld.find('md:Properties', ns)
                if fprops is None:
                    continue
                fname = self._find_text(fprops, 'md:Name', ns)
                type_el = fprops.find('md:Type', ns)
                types = [self.normalize_type(t.text.strip())
                         for t in (self._type_nodes(type_el, ns) if type_el is not None else []) if t.text]
                fin = self._find_text(fprops, 'md:NameInDataSource', ns)
                fields.append({"name": fname, "synonym": self._find_v8_content(fprops, 'md:Synonym', ns) or fname,
                               "type": ", ".join(types) if types else "Неопределено",
                               "comment": f"в источнике: {fin}" if fin and fin != fname else ""})
            tables.append({"name": name, "synonym": self._find_v8_content(props, 'md:Synonym', ns) or name,
                           "comment": f"в источнике: {in_source}" if in_source else "",
                           "attributes": fields})
        return tables

    def _find_text(self, root_elem: ET.Element, xpath: str, ns: Dict[str, str]) -> str:
        node = root_elem.find(xpath, ns)
        return node.text.strip() if node is not None and node.text else ""

    def _find_v8_content(self, root_elem: ET.Element, xpath: str, ns: Dict[str, str]) -> str:
        node = root_elem.find(xpath, ns)
        if node is None:
            return ""
        # сначала ищем v8:item с lang=ru
        for item in node.findall('v8:item', ns):
            lang = item.find('v8:lang', ns)
            content = item.find('v8:content', ns)
            if lang is not None and lang.text == 'ru' and content is not None and content.text:
                return content.text
        # fallback: любой content
        content = node.find('.//v8:content', ns)
        return content.text if content is not None and content.text else ""

    # Значения свойств реквизитов/измерений/ресурсов (перевод на русский)
    FIELD_INDEXING_MAP = {
        "DontIndex": "Не индексировать",
        "Index": "Индексировать",
        "IndexWithAdditionalOrder": "Индексировать с доп. упорядочиванием",
    }
    FIELD_FILL_CHECKING_MAP = {
        "DontCheck": "Не проверять",
        "ShowError": "Выдавать ошибку",
    }

    def _field_props(self, props: ET.Element, ns: Dict[str, str]) -> Dict:
        """
        Дополнительные свойства реквизита/измерения/ресурса (только присутствующие в XML):
        indexing (Индексирование), fill_checking (ПроверкаЗаполнения),
        master (Ведущее), main_filter (ОсновнойОтбор), use_in_totals (ИспользованиеВИтогах)
        """
        result = {}
        if props is None:
            return result

        indexing = self._find_text(props, 'md:Indexing', ns)
        if indexing:
            result["indexing"] = self.FIELD_INDEXING_MAP.get(indexing, indexing)

        fill_checking = self._find_text(props, 'md:FillChecking', ns)
        if fill_checking:
            result["fill_checking"] = self.FIELD_FILL_CHECKING_MAP.get(fill_checking, fill_checking)

        for xml_name, key in (('md:Master', 'master'), ('md:MainFilter', 'main_filter'),
                              ('md:UseInTotals', 'use_in_totals')):
            value = self._find_text(props, xml_name, ns)
            if value:
                result[key] = value.lower() == 'true'

        return result

    def _parse_catalog_xml(self, catalog_elem: ET.Element, ns: Dict[str, str]) -> Dict:
        """
        Парсер для Catalog (справочника).
        Возвращает структуру:
        {
          name, synonym, comment,
          standard_attributes: [name,...],
          attributes: [{name,synonym,type,comment}, ...],
          tabular_sections: [{name,synonym,comment,attributes:[...]} , ...]
        }
        """
        # Properties
        props = catalog_elem.find('md:Properties', ns)
        name = self._find_text(props, 'md:Name', ns) if props is not None else ""
        synonym = self._find_v8_content(props, 'md:Synonym', ns) if props is not None else name
        comment = self._find_text(props, 'md:Comment', ns) if props is not None else ""

        # === Owners (владельцы справочника) ===
        owners = []
        if props is not None:
            owners_elem = props.find('md:Owners', ns)
            if owners_elem is not None:
                for item in owners_elem.findall('xr:Item', ns):
                    owner_ref = item.text or item.get('xsi:type', '')
                    if owner_ref:
                        owners.append(self.normalize_type(owner_ref))
                        
        # === BasedOn (основание - на основе какого справочника) ===
        based_on = []
        if props is not None:
            based_on_elem = props.find('md:BasedOn', ns)
            if based_on_elem is not None:
                for item in based_on_elem.findall('xr:Item', ns):
                    based_ref = item.text or item.get('xsi:type', '')
                    if based_ref:
                        based_on.append(self.normalize_type(based_ref))
                        
        standard_attrs = self._standard_attributes('Catalog', props, ns, has_owners=bool(owners))


        # Attributes (ChildObjects/Attribute)
        attributes = []
        for attr in catalog_elem.findall('md:ChildObjects/md:Attribute', ns):
            prop = attr.find('md:Properties', ns)
            if prop is None:
                continue
            attr_name = self._find_text(prop, 'md:Name', ns)
            attr_syn = self._find_v8_content(prop, 'md:Synonym', ns) or attr_name
            attr_comment = self._find_text(prop, 'md:Comment', ns)

            # Type: ищем v8:Type внутри md:Type
            types = []
            type_el = prop.find('md:Type', ns)
            if type_el is not None:
                # возможны несколько v8:Type
                for t in self._type_nodes(type_el, ns):
                    if t.text:
                        types.append(self.normalize_type(t.text.strip()))
                # если нет v8:Type, возможно текст прямо в md:Type
                if not types and type_el.text and type_el.text.strip():
                    types.append(self.normalize_type(type_el.text.strip()))

            attributes.append({
                "name": attr_name,
                "synonym": attr_syn,
                "type": ", ".join(types) if types else "Неопределено",
                "comment": attr_comment,
                **self._field_props(prop, ns)
            })

        # TabularSections
        tabular_sections = []
        for ts in catalog_elem.findall('md:ChildObjects/md:TabularSection', ns):
            ts_props = ts.find('md:Properties', ns)
            ts_name = self._find_text(ts_props, 'md:Name', ns) if ts_props is not None else ""
            ts_syn = self._find_v8_content(ts_props, 'md:Synonym', ns) if ts_props is not None else ts_name
            ts_comment = self._find_text(ts_props, 'md:Comment', ns) if ts_props is not None else ""

            ts_attributes = []
            for tsa in ts.findall('md:ChildObjects/md:Attribute', ns):
                tsa_props = tsa.find('md:Properties', ns)
                if tsa_props is None:
                    continue
                tsa_name = self._find_text(tsa_props, 'md:Name', ns)
                tsa_syn = self._find_v8_content(tsa_props, 'md:Synonym', ns) or tsa_name
                tsa_comment = self._find_text(tsa_props, 'md:Comment', ns)

                types = []
                type_el = tsa_props.find('md:Type', ns)
                if type_el is not None:
                    for t in self._type_nodes(type_el, ns):
                        if t.text:
                            types.append(self.normalize_type(t.text.strip()))
                    if not types and type_el.text and type_el.text.strip():
                        types.append(self.normalize_type(type_el.text.strip()))

                ts_attributes.append({
                    "name": tsa_name,
                    "synonym": tsa_syn,
                    "type": ", ".join(types) if types else "Неопределено",
                    "comment": tsa_comment,
                    **self._field_props(tsa_props, ns)
                })

            tabular_sections.append({
                "name": ts_name,
                "synonym": ts_syn,
                "comment": ts_comment,
                "attributes": ts_attributes
            })

        return {
            "name": name,
            "synonym": synonym,
            "comment": comment,
            "owners": owners,
            "based_on": based_on,
            # Родитель/Владелец в списке = иерархичность/владелец (loader: is_hierarchical, has_owner)
            "standard_attributes": standard_attrs,
            "attributes": attributes,
            "tabular_sections": tabular_sections
        }

    # Стандартные реквизиты по видам (spec: 1c-config-objects-spec §5.3). Блок md:StandardAttributes
    # выгружается не всегда, а если есть - полным набором (Parent/Owner/IsFolder даже у неиерархического
    # объекта без владельцев), поэтому применимые реквизиты считаются по свойствам.
    # Условные: "?Hier" - при Hierarchical, "?Folders" - иерархия групп, "?Owner" - задан Owners,
    # "?Code"/"?Descr"/"?Number"/"?Order" - длина не 0, "?ActionPeriod" - ActionPeriodUse=true.
    STANDARD_ATTRIBUTES_BY_KIND = {
        'Catalog': ["PredefinedDataName", "Predefined", "Ref", "DeletionMark", "IsFolder?Folders",
                    "Owner?Owner", "Parent?Hier", "Description?Descr", "Code?Code"],
        # Posted есть всегда, и при Posting=Deny (структура хранения WMS: _Posted у Счет, СчетВходящий)
        'Document': ["Posted", "Ref", "DeletionMark", "Date", "Number?Number"],
        # Иерархия ПВХ - только групп: IsFolder вместе с Parent
        'ChartOfCharacteristicTypes': ["PredefinedDataName", "Predefined", "Ref", "DeletionMark",
                                       "IsFolder?Hier", "Parent?Hier", "Description?Descr", "Code?Code",
                                       "ValueType"],
        # Иерархия счетов встроенная (свойства Hierarchical нет) - Parent всегда
        'ChartOfAccounts': ["PredefinedDataName", "Predefined", "Ref", "DeletionMark", "Parent",
                            "Description?Descr", "Code?Code", "Order?Order", "Type", "OffBalance"],
        # Спецификация даёт лишь ActionPeriodIsBasic (§12.3); остальное - набор платформы
        'ChartOfCalculationTypes': ["PredefinedDataName", "Predefined", "Ref", "DeletionMark",
                                    "Description?Descr", "Code?Code", "ActionPeriodIsBasic?ActionPeriod"],
        'ExchangePlan': ["Ref", "DeletionMark", "Description?Descr", "Code?Code", "ThisNode", "SentNo",
                         "ReceivedNo"],
        'BusinessProcess': ["Ref", "DeletionMark", "Date", "Number?Number", "Started", "Completed", "HeadTask"],
        'Task': ["Ref", "DeletionMark", "Date", "Number?Number", "Description?Descr", "Executed", "RoutePoint",
                 "BusinessProcess"],
    }

    def _standard_attributes(self, kind: str, props: Optional[ET.Element], ns: Dict[str, str],
                             has_owners: bool = False) -> List[str]:
        """Стандартные реквизиты объекта вида kind (рус. имена); DataProcessor/Report и прочие - []."""
        def prop(tag: str) -> str:
            return self._find_text(props, f'md:{tag}', ns) if props is not None else ""

        hierarchical = prop('Hierarchical').lower() == 'true'
        conditions = {
            "Hier": hierarchical,
            "Folders": hierarchical and prop('HierarchyType') != 'HierarchyOfItems',
            "Owner": has_owners,
            "Code": prop('CodeLength') != '0',
            "Descr": prop('DescriptionLength') != '0',
            "Number": prop('NumberLength') != '0',
            "Order": prop('OrderLength') != '0',
            "ActionPeriod": prop('ActionPeriodUse').lower() == 'true',
        }
        translate = self.get_standard_attribute_map()
        result = []
        for spec in self.STANDARD_ATTRIBUTES_BY_KIND.get(kind, []):
            name, _, condition = spec.partition('?')
            if not condition or conditions[condition]:
                result.append(translate.get(name, name))
        return result

    def _parse_document_xml(self, document_elem: ET.Element, ns: Dict[str, str], kind: str = 'Document') -> Dict:
        """
        Парсер для Document (Документ) из 1C конфигурации.
        Извлекает все реквизиты, табличные части и регистры.
        Тем же разбором - обработки, отчёты, ПВХ, планы и т.п. (kind - вид объекта для стандартных реквизитов).
        """
        
        # ===== Properties: Name, Synonym, Comment, RegisterRecords =====
        props = document_elem.find('md:Properties', ns)
        name = self._find_text(props, 'md:Name', ns) if props is not None else ""
        synonym = self._find_v8_content(props, 'md:Synonym', ns) if props is not None else name
        comment = self._find_text(props, 'md:Comment', ns) if props is not None else ""

        # === BasedOn (основание - на основе каких документов/справочников) ===
        based_on = []
        if props is not None:
            based_on_elem = props.find('md:BasedOn', ns)
            if based_on_elem is not None:
                for item in based_on_elem.findall('xr:Item', ns):
                    based_ref = item.text or item.get('xsi:type', '')
                    if based_ref:
                        based_on.append(self.normalize_type(based_ref))
                        
        # RegisterRecords - ссылки на регистры
        register_records = []
        if props is not None:
            registers_elem = props.find('md:RegisterRecords', ns)
            if registers_elem is not None:
                for item in registers_elem.findall('xr:Item', ns):
                    register_ref = item.text or item.get('xsi:type', '')
                    if register_ref:
                        register_records.append(self.normalize_type(register_ref))

        # ===== StandardAttributes - по виду объекта (обработка/отчёт - без стандартных реквизитов) =====
        standard_attrs = self._standard_attributes(kind, props, ns)

        # ===== ChildObjects/Attribute (реквизиты документа) =====
        attributes = []
        child_objects = document_elem.find('md:ChildObjects', ns)
        
        if child_objects is not None:
            for attr_elem in child_objects.findall('md:Attribute', ns):
                attr_props = attr_elem.find('md:Properties', ns)
                if attr_props is None:
                    continue
                
                attr_name = self._find_text(attr_props, 'md:Name', ns)
                attr_syn = self._find_v8_content(attr_props, 'md:Synonym', ns) or attr_name
                attr_comment = self._find_text(attr_props, 'md:Comment', ns)
                
                # Type: ищем v8:Type внутри md:Type (как в справочнике)
                types = []
                type_el = attr_props.find('md:Type', ns)
                if type_el is not None:
                    # возможны несколько v8:Type
                    for t in self._type_nodes(type_el, ns):
                        if t.text:
                            types.append(self.normalize_type(t.text.strip()))
                    # если нет v8:Type, возможно текст прямо в md:Type
                    if not types and type_el.text and type_el.text.strip():
                        types.append(self.normalize_type(type_el.text.strip()))
                
                attributes.append({
                    "name": attr_name,
                    "synonym": attr_syn,
                    "type": ", ".join(types) if types else "Неопределено",
                    "comment": attr_comment,
                    **self._field_props(attr_props, ns)
                })

        # ===== ChildObjects/TabularSection (табличные части) =====
        tabular_sections = []
        
        if child_objects is not None:
            for ts_elem in child_objects.findall('md:TabularSection', ns):
                ts_props = ts_elem.find('md:Properties', ns)
                if ts_props is None:
                    continue
                
                ts_name = self._find_text(ts_props, 'md:Name', ns)
                ts_syn = self._find_v8_content(ts_props, 'md:Synonym', ns) or ts_name
                ts_comment = self._find_text(ts_props, 'md:Comment', ns)
                
                # === StandardAttributes табличной части: всегда НомерСтроки (блок в XML может отсутствовать) ===
                ts_standard_attrs = [self.get_standard_attribute_map()["LineNumber"]]
                
                # === ChildObjects/Attribute (реквизиты табличной части) ===
                ts_attributes = []
                ts_child_objects = ts_elem.find('md:ChildObjects', ns)
                if ts_child_objects is not None:
                    for ts_attr_elem in ts_child_objects.findall('md:Attribute', ns):
                        tsa_props = ts_attr_elem.find('md:Properties', ns)
                        if tsa_props is None:
                            continue
                        
                        tsa_name = self._find_text(tsa_props, 'md:Name', ns)
                        tsa_syn = self._find_v8_content(tsa_props, 'md:Synonym', ns) or tsa_name
                        tsa_comment = self._find_text(tsa_props, 'md:Comment', ns)
                        
                        # Type для реквизита табличной части (как в справочнике)
                        types = []
                        type_el = tsa_props.find('md:Type', ns)
                        if type_el is not None:
                            for t in self._type_nodes(type_el, ns):
                                if t.text:
                                    types.append(self.normalize_type(t.text.strip()))
                            if not types and type_el.text and type_el.text.strip():
                                types.append(self.normalize_type(type_el.text.strip()))
                        
                        ts_attributes.append({
                            "name": tsa_name,
                            "synonym": tsa_syn,
                            "type": ", ".join(types) if types else "Неопределено",
                            "comment": tsa_comment,
                            **self._field_props(tsa_props, ns)
                        })
                
                tabular_sections.append({
                    "name": ts_name,
                    "synonym": ts_syn,
                    "comment": ts_comment,
                    "standard_attributes": ts_standard_attrs,
                    "attributes": ts_attributes
                })

        return {
            "name": name,
            "synonym": synonym,
            "comment": comment,
            "register_records": register_records,
            "based_on": based_on,
            "standard_attributes": standard_attrs,
            "attributes": attributes,
            "tabular_sections": tabular_sections
        }

    def _parse_information_register_xml(self, reg_elem: ET.Element, ns: Dict[str, str]) -> Dict:
        """
        Парсер для InformationRegister (Регистр сведений).
        Извлекает: Name, Synonym, Comment, периодичность, режим записи
        Ресурсы, Реквизиты (Attribute), Измерения (Dimension)
        """
        
        # ===== Properties =====
        props = reg_elem.find('md:Properties', ns)
        name = self._find_text(props, 'md:Name', ns) if props is not None else ""
        synonym = self._find_v8_content(props, 'md:Synonym', ns) if props is not None else name
        comment = self._find_text(props, 'md:Comment', ns) if props is not None else ""
        
        # Дополнительные свойства регистра
        periodicity = self._find_text(props, 'md:InformationRegisterPeriodicity', ns) if props is not None else ""
        write_mode = self._find_text(props, 'md:WriteMode', ns) if props is not None else ""
        
        # Словарь перевода периодичности
        periodicity_map = {
            'Millisecond': 'Миллисекунда',
            'Second': 'Секунда',
            'Minute': 'Минута',
            'Hour': 'Час',
            'Day': 'День',
            'Month': 'Месяц',
            'Quarter': 'Квартал',
            'Year': 'Год',
            'Nonperiodical': 'Непериодический',
            'nonperiodic': 'Непериодический',
            'RecorderPosition': 'ПозицияРегистратора'
        }
        periodicity = periodicity_map.get(periodicity, periodicity)
        
        # Словарь перевода режима записи
        write_mode_map = {
            'RecorderSubordinate': 'Подчиненная записи регистратора',
            'Independent': 'Независимый',
            'Separator': 'Разделитель'
        }
        write_mode = write_mode_map.get(write_mode, write_mode)
        
        # ===== Resources (Ресурсы) =====
        resources = []
        for resource_elem in reg_elem.findall('md:ChildObjects/md:Resource', ns):
            res_props = resource_elem.find('md:Properties', ns)
            if res_props is None:
                continue
            
            res_name = self._find_text(res_props, 'md:Name', ns)
            res_syn = self._find_v8_content(res_props, 'md:Synonym', ns) or res_name
            res_comment = self._find_text(res_props, 'md:Comment', ns)
            
            # Type
            types = []
            type_el = res_props.find('md:Type', ns)
            if type_el is not None:
                for t in self._type_nodes(type_el, ns):
                    if t.text:
                        types.append(self.normalize_type(t.text.strip()))
                if not types and type_el.text and type_el.text.strip():
                    types.append(self.normalize_type(type_el.text.strip()))
            
            resources.append({
                "name": res_name,
                "synonym": res_syn,
                "type": ", ".join(types) if types else "Неопределено",
                "comment": res_comment,
                **self._field_props(res_props, ns)
            })
        
        # ===== Attributes (Реквизиты) =====
        attributes = []
        for attr_elem in reg_elem.findall('md:ChildObjects/md:Attribute', ns):
            attr_props = attr_elem.find('md:Properties', ns)
            if attr_props is None:
                continue
            
            attr_name = self._find_text(attr_props, 'md:Name', ns)
            attr_syn = self._find_v8_content(attr_props, 'md:Synonym', ns) or attr_name
            attr_comment = self._find_text(attr_props, 'md:Comment', ns)
            
            # Type
            types = []
            type_el = attr_props.find('md:Type', ns)
            if type_el is not None:
                for t in self._type_nodes(type_el, ns):
                    if t.text:
                        types.append(self.normalize_type(t.text.strip()))
                if not types and type_el.text and type_el.text.strip():
                    types.append(self.normalize_type(type_el.text.strip()))
            
            attributes.append({
                "name": attr_name,
                "synonym": attr_syn,
                "type": ", ".join(types) if types else "Неопределено",
                "comment": attr_comment,
                **self._field_props(attr_props, ns)
            })
        
        # ===== Dimensions (Измерения) =====
        dimensions = []
        for dim_elem in reg_elem.findall('md:ChildObjects/md:Dimension', ns):
            dim_props = dim_elem.find('md:Properties', ns)
            if dim_props is None:
                continue
            
            dim_name = self._find_text(dim_props, 'md:Name', ns)
            dim_syn = self._find_v8_content(dim_props, 'md:Synonym', ns) or dim_name
            dim_comment = self._find_text(dim_props, 'md:Comment', ns)
            
            # Type
            types = []
            type_el = dim_props.find('md:Type', ns)
            if type_el is not None:
                for t in self._type_nodes(type_el, ns):
                    if t.text:
                        types.append(self.normalize_type(t.text.strip()))
                if not types and type_el.text and type_el.text.strip():
                    types.append(self.normalize_type(type_el.text.strip()))
            
            dimensions.append({
                "name": dim_name,
                "synonym": dim_syn,
                "type": ", ".join(types) if types else "Неопределено",
                "comment": dim_comment,
                **self._field_props(dim_props, ns)
            })
        
        return {
            "name": name,
            "synonym": synonym,
            "comment": comment,
            "periodicity": periodicity,
            "write_mode": write_mode,
            "resources": resources,
            "attributes": attributes,
            "dimensions": dimensions
        }

    def _parse_accumulation_register_xml(self, reg_elem: ET.Element, ns: Dict[str, str]) -> Dict:
        """
        Парсер для AccumulationRegister (Регистр накопления).
        Извлекает: Name, Synonym, Comment, RegisterType,
        а также ChildObjects: Resource, Attribute, Dimension
        """

        # ===== Properties =====
        props = reg_elem.find('md:Properties', ns)
        name = self._find_text(props, 'md:Name', ns) if props is not None else ""
        synonym = self._find_v8_content(props, 'md:Synonym', ns) if props is not None else name
        comment = self._find_text(props, 'md:Comment', ns) if props is not None else ""

        register_type = self._find_text(props, 'md:RegisterType', ns)
        register_type_map = {
            "Balance": "Остатки",
            "Turnovers": "Обороты"
        }
        register_type = register_type_map.get(register_type, register_type)

        # ===== Resources =====
        resources = []
        for res_elem in reg_elem.findall('md:ChildObjects/md:Resource', ns):
            res_props = res_elem.find('md:Properties', ns)
            if res_props is None:
                continue
            res_name = self._find_text(res_props, 'md:Name', ns)
            res_syn = self._find_v8_content(res_props, 'md:Synonym', ns) or res_name
            res_comment = self._find_text(res_props, 'md:Comment', ns)

            # Тип
            types = []
            type_el = res_props.find('md:Type', ns)
            if type_el is not None:
                for t in self._type_nodes(type_el, ns):
                    if t.text:
                        types.append(self.normalize_type(t.text.strip()))
                if not types and type_el.text and type_el.text.strip():
                    types.append(self.normalize_type(type_el.text.strip()))

            resources.append({
                "name": res_name,
                "synonym": res_syn,
                "comment": res_comment,
                "type": ", ".join(types) if types else "Неопределено",
                **self._field_props(res_props, ns)
            })

        # ===== Attributes =====
        attributes = []
        for attr_elem in reg_elem.findall('md:ChildObjects/md:Attribute', ns):
            attr_props = attr_elem.find('md:Properties', ns)
            if attr_props is None:
                continue
            attr_name = self._find_text(attr_props, 'md:Name', ns)
            attr_syn = self._find_v8_content(attr_props, 'md:Synonym', ns) or attr_name
            attr_comment = self._find_text(attr_props, 'md:Comment', ns)

            types = []
            type_el = attr_props.find('md:Type', ns)
            if type_el is not None:
                for t in self._type_nodes(type_el, ns):
                    if t.text:
                        types.append(self.normalize_type(t.text.strip()))
                if not types and type_el.text and type_el.text.strip():
                    types.append(self.normalize_type(type_el.text.strip()))

            attributes.append({
                "name": attr_name,
                "synonym": attr_syn,
                "comment": attr_comment,
                "type": ", ".join(types) if types else "Неопределено",
                **self._field_props(attr_props, ns)
            })

        # ===== Dimensions =====
        dimensions = []
        for dim_elem in reg_elem.findall('md:ChildObjects/md:Dimension', ns):
            dim_props = dim_elem.find('md:Properties', ns)
            if dim_props is None:
                continue
            dim_name = self._find_text(dim_props, 'md:Name', ns)
            dim_syn = self._find_v8_content(dim_props, 'md:Synonym', ns) or dim_name
            dim_comment = self._find_text(dim_props, 'md:Comment', ns)

            types = []
            type_el = dim_props.find('md:Type', ns)
            if type_el is not None:
                for t in self._type_nodes(type_el, ns):
                    if t.text:
                        types.append(self.normalize_type(t.text.strip()))
                if not types and type_el.text and type_el.text.strip():
                    types.append(self.normalize_type(type_el.text.strip()))

            dimensions.append({
                "name": dim_name,
                "synonym": dim_syn,
                "comment": dim_comment,
                "type": ", ".join(types) if types else "Неопределено",
                **self._field_props(dim_props, ns)
            })

        return {
            "name": name,
            "synonym": synonym,
            "comment": comment,
            "register_type": register_type,
            "resources": resources,
            "attributes": attributes,
            "dimensions": dimensions
        }

    def _parse_constant_xml(self, const_elem: ET.Element, ns: Dict[str, str]) -> Dict:
        """
        Парсер для Constant (Константа).
        Извлекает: Name, Synonym, Comment, Type.
        """

        # ===== Properties =====
        props = const_elem.find('md:Properties', ns)
        name = self._find_text(props, 'md:Name', ns) if props is not None else ""
        synonym = self._find_v8_content(props, 'md:Synonym', ns) if props is not None else name
        comment = self._find_text(props, 'md:Comment', ns) if props is not None else ""

        # ===== Type =====
        types = []
        if props is not None:
            type_el = props.find('md:Type', ns)
            if type_el is not None:
                for t in self._type_nodes(type_el, ns):
                    if t.text:
                        types.append(self.normalize_type(t.text.strip()))
                if not types and type_el.text and type_el.text.strip():
                    types.append(self.normalize_type(type_el.text.strip()))

        return {
            "name": name,
            "synonym": synonym,
            "comment": comment,
            "attributes": [{
                "name": name,
                "synonym": synonym,
                "type": ", ".join(types) if types else "Неопределено",
                "comment": comment
            }]
        }

    def _parse_enum_xml(self, enum_elem: ET.Element, ns: Dict[str, str]) -> Dict:
        """
        Парсер для Enum (Перечисление).
        Извлекает:
          - Из Properties: Name, Synonym, Comment
          - Из ChildObjects/EnumValue: Name, Synonym, Comment
        """

        # ===== Properties =====
        props = enum_elem.find('md:Properties', ns)
        name = self._find_text(props, 'md:Name', ns) if props is not None else ""
        synonym = self._find_v8_content(props, 'md:Synonym', ns) if props is not None else name
        comment = self._find_text(props, 'md:Comment', ns) if props is not None else ""

        # ===== Enum Values =====
        values = []
        for val_elem in enum_elem.findall('md:ChildObjects/md:EnumValue', ns):
            val_props = val_elem.find('md:Properties', ns)
            if val_props is None:
                continue

            val_name = self._find_text(val_props, 'md:Name', ns)
            val_synonym = self._find_v8_content(val_props, 'md:Synonym', ns) or val_name
            val_comment = self._find_text(val_props, 'md:Comment', ns)

            values.append({
                "name": val_name,
                "synonym": val_synonym,
                "comment": val_comment
            })

        return {
            "name": name,
            "synonym": synonym,
            "comment": comment,
            "enum_values": values  # <--- отдельное поле для значений
        }

    def _parse_common_module_xml(self, module_elem: ET.Element, ns: Dict[str, str]) -> Dict:
        """
        Парсер для CommonModule (Общий модуль).
        Извлекает все свойства из Properties с переводом на русский язык.
        """

        props = module_elem.find('md:Properties', ns)
        if props is None:
            return {}

        # Переводы имён свойств
        translate_map = {
            "Name": "Имя",
            "Synonym": "Синоним",
            "Comment": "Комментарий",
            "Global": "Глобальный",
            "Server": "Серверный",
            "ExternalConnection": "Внешнее соединение",
            "Client": "Клиент (тонкий)",
            "ClientManagedApplication": "Клиент (управляемое приложение)",
            "ClientOrdinaryApplication": "Клиент (обычное приложение)",
            "MobileAppClient": "Клиент (мобильное приложение)",
            "MobileAppServer": "Сервер мобильного приложения",
            "ExtensionManagedApplication": "Расширение управляемого приложения",
            "Privileged": "Привилегированный",
            "ServerCall": "Серверный вызов",
            "ReturnValuesReuse": "Повторное использование возвращаемых значений"
        }

        # Переводы значений ReturnValuesReuse
        reuse_map = {
            "DontUse": "Не использовать",
            "DuringRequest": "Во время запроса",
            "DuringSession": "В течение сессии"
        }

        properties = {}
        for child in props:
            tag = self._strip_ns(child.tag)
            text = child.text.strip() if child.text else ""

            # Особая обработка синонима
            if tag == "Synonym":
                text = self._find_v8_content(props, 'md:Synonym', ns)

            # Перевод ReturnValuesReuse
            if tag == "ReturnValuesReuse":
                text = reuse_map.get(text, text)

            rus_name = translate_map.get(tag, tag)
            properties[rus_name] = text

        name = properties.get("Имя", "")
        synonym = properties.get("Синоним", name)
        comment = properties.get("Комментарий", "")

        return {
            "name": name,
            "synonym": synonym,
            "comment": comment,
            "properties": properties
        }

    # Подчинённые поля прочих видов: ChildObjects/<тег> -> пометка в описании поля
    EXTRA_FIELD_KINDS = {
        "AccountingFlag": "признак учета",
        "ExtDimensionAccountingFlag": "признак учета субконто",
        "AddressingAttribute": "реквизит адресации",
    }

    # Значимые свойства видов метаданных без отдельного разборщика: тег -> имя в выгрузке
    KIND_PROPERTY_NAMES = {
        "ChartOfAccounts": "План счетов",
        "ChartOfCalculationTypes": "План видов расчета",
        "Correspondence": "Корреспонденция",
        "ExtDimensionTypes": "Виды субконто",
        "MaxExtDimensionCount": "Макс. количество субконто",
        "Periodicity": "Периодичность",
        "ActionPeriod": "Период действия",
        "BasePeriod": "Базовый период",
        "Schedule": "График",
        "DependenceOnCalculationTypes": "Зависимость от видов расчета",
        "BaseCalculationTypes": "Базовые виды расчета",
        "ActionPeriodUse": "Использует период действия",
        "Task": "Задача",
        "Addressing": "Адресация",
        "MainAddressingAttribute": "Основной реквизит адресации",
        "CurrentPerformer": "Текущий исполнитель",
        "DistributedInfoBase": "Распределенная информационная база",
        "RegisteredDocuments": "Регистрируемые документы",
        "Documents": "Документы",
        "RegisterRecords": "Движения",
        "MoveBoundaryOnPosting": "Перемещение границы при проведении",
        "Type": "Тип",
        "Content": "Состав",
        "Location": "Хранение",
        "Use": "Использование",
        "Group": "Группа",
        "CommandParameterType": "Тип параметра команды",
        "ParameterUseMode": "Режим использования параметра",
        "ModifiesData": "Изменяет данные",
        "TemplateType": "Тип макета",
        "RootURL": "Корневой URL",
        "Namespace": "Пространство имен",
        "XDTOPackages": "Пакеты XDTO",
        "AutoUse": "Автоиспользование",
        "DataSeparation": "Разделение данных",
        "Explanation": "Пояснение",
        "Category": "Категория",
        "IncludeInCommandInterface": "Включать в командный интерфейс",
        "ExternalIntegrationServiceAddress": "Адрес внешнего сервиса интеграции",
    }

    def _parse_field(self, elem: ET.Element, ns: Dict[str, str]) -> Dict:
        """Поле (реквизит/измерение/ресурс/графа): имя, синоним, тип, комментарий, свойства."""
        props = elem.find('md:Properties', ns)
        if props is None:
            return {}
        name = self._find_text(props, 'md:Name', ns)
        types = []
        type_el = props.find('md:Type', ns)
        if type_el is not None:
            types = [self.normalize_type(t.text.strip()) for t in self._type_nodes(type_el, ns) if t.text]
            if not types and type_el.text and type_el.text.strip():
                types.append(self.normalize_type(type_el.text.strip()))
        return {
            "name": name,
            "synonym": self._find_v8_content(props, 'md:Synonym', ns) or name,
            "type": ", ".join(types) if types else "Неопределено",
            "comment": self._find_text(props, 'md:Comment', ns),
            **self._field_props(props, ns),
        }

    def _child_fields(self, elem: ET.Element, ns: Dict[str, str], kinds: Dict[str, str]) -> List[Dict]:
        """Поля ChildObjects указанных тегов; к комментарию добавляется вид поля."""
        result = []
        for tag, label in kinds.items():
            for child in elem.findall(f'md:ChildObjects/md:{tag}', ns):
                field = self._parse_field(child, ns)
                if field:
                    field["comment"] = f"{label}; {field['comment']}" if field["comment"] else label
                    result.append(field)
        return result

    def _property_value(self, node: ET.Element, ns: Dict[str, str]):
        """Значение свойства: типы, список ссылок (xr:Item), локализованная строка или текст."""
        if node.find('v8:Type', ns) is not None or node.find('v8:TypeSet', ns) is not None:
            return ", ".join(self.normalize_type(t.text.strip()) for t in self._type_nodes(node, ns) if t.text)
        items = node.findall('xr:Item', ns)
        if items:
            return [self.normalize_type((i.text or "").strip()) for i in items if (i.text or "").strip()]
        if node.find('v8:item', ns) is not None:
            return self._find_v8_content(node, '.', ns)
        text = (node.text or "").strip()
        return self.normalize_type(text) if re.match(r'^[A-Za-z]+\.\S+$', text) else text

    def _kind_properties(self, elem: ET.Element, ns: Dict[str, str]) -> Dict:
        """Значимые свойства (KIND_PROPERTY_NAMES) с непустыми значениями."""
        props = elem.find('md:Properties', ns)
        result = {}
        if props is None:
            return result
        for child in props:
            tag = self._strip_ns(child.tag)
            if tag not in self.KIND_PROPERTY_NAMES:
                continue
            value = self._property_value(child, ns)
            if value not in ("", [], None):
                result[self.KIND_PROPERTY_NAMES[tag]] = value
        return result

    def _parse_generic_xml(self, elem: ET.Element, ns: Dict[str, str], kind: str) -> Dict:
        """Вид метаданных без отдельного разборщика: имя, синоним, значимые свойства,
        поля ChildObjects (реквизиты, измерения, ресурсы, графы журнала), операции web- и HTTP-сервисов."""
        props = elem.find('md:Properties', ns)
        name = self._find_text(props, 'md:Name', ns) if props is not None else ""
        result = {
            "name": name,
            "synonym": (self._find_v8_content(props, 'md:Synonym', ns) if props is not None else "") or name,
            "comment": self._find_text(props, 'md:Comment', ns) if props is not None else "",
            "standard_attributes": [],
            "attributes": [self._parse_field(a, ns) for a in elem.findall('md:ChildObjects/md:Attribute', ns)],
            "tabular_sections": [],
            "dimensions": [self._parse_field(d, ns) for d in elem.findall('md:ChildObjects/md:Dimension', ns)],
            "resources": [self._parse_field(r, ns) for r in elem.findall('md:ChildObjects/md:Resource', ns)],
            "properties": self._kind_properties(elem, ns),
        }
        # Графы журнала документов: тип - список ссылок на реквизиты документов
        for column in elem.findall('md:ChildObjects/md:Column', ns):
            cprops = column.find('md:Properties', ns)
            if cprops is None:
                continue
            cname = self._find_text(cprops, 'md:Name', ns)
            refs_el = cprops.find('md:References', ns)
            refs = self._property_value(refs_el, ns) if refs_el is not None else []
            result["attributes"].append({
                "name": cname,
                "synonym": self._find_v8_content(cprops, 'md:Synonym', ns) or cname,
                "type": "графа журнала",
                "comment": ", ".join(refs) if isinstance(refs, list) else str(refs or ""),
            })
        if kind == 'HTTPService':
            methods = []
            for tmpl in elem.findall('md:ChildObjects/md:URLTemplate', ns):
                template = self._find_text(tmpl, 'md:Properties/md:Template', ns)
                for method in tmpl.findall('md:ChildObjects/md:Method', ns):
                    http = self._find_text(method, 'md:Properties/md:HTTPMethod', ns)
                    handler = self._find_text(method, 'md:Properties/md:Handler', ns)
                    methods.append(f"{http} {template} -> {handler}")
            if methods:
                result["properties"]["Методы"] = methods
        elif kind == 'WebService':
            operations = []
            for op in elem.findall('md:ChildObjects/md:Operation', ns):
                op_name = self._find_text(op, 'md:Properties/md:Name', ns)
                proc = self._find_text(op, 'md:Properties/md:ProcedureName', ns)
                operations.append(f"{op_name} -> {proc}" if proc and proc != op_name else op_name)
            if operations:
                result["properties"]["Операции"] = operations
        result["attributes"] = [a for a in result["attributes"] if a]
        result["dimensions"] = [d for d in result["dimensions"] if d]
        result["resources"] = [r for r in result["resources"] if r]
        return result

    def _exchange_plan_content(self, xml_file: Path) -> List[str]:
        """Состав плана обмена (Ext/Content.xml): объекты, с пометкой «без авторегистрации»."""
        content_xml = xml_file.parent / xml_file.stem / "Ext" / "Content.xml"
        if not content_xml.exists():
            return []
        try:
            root = ET.parse(content_xml).getroot()
        except ET.ParseError:
            return []
        result = []
        for item in root.iter():
            if self._strip_ns(item.tag) != "Item":
                continue
            metadata, auto = "", ""
            for child in item:
                tag = self._strip_ns(child.tag)
                if tag == "Metadata":
                    metadata = (child.text or "").strip()
                elif tag == "AutoRecord":
                    auto = (child.text or "").strip()
            if metadata:
                result.append(self.normalize_type(metadata) + (" (без авторегистрации)" if auto == "Deny" else ""))
        return result

    def _strip_ns(self, tag: str) -> str:
        """Убирает namespace из тега XML"""
        if '}' in tag:
            return tag.split('}', 1)[1]
        return tag

    # Вид ссылочного типа в XML -> имя вида объекта метаданных (как object_type в выгрузке)
    REF_KIND_MAP = {
        "CatalogRef": "Справочник",
        "DocumentRef": "Документ",
        "EnumRef": "Перечисление",
        "ChartOfCharacteristicTypesRef": "ПланВидовХарактеристик",
        "ChartOfAccountsRef": "ПланСчетов",
        "ChartOfCalculationTypesRef": "ПланВидовРасчета",
        "ExchangePlanRef": "ПланОбмена",
        "BusinessProcessRef": "БизнесПроцесс",
        "BusinessProcessRoutePointRef": "ТочкаМаршрутаБизнесПроцесса",
        "TaskRef": "Задача",
        "DefinedType": "ОпределяемыйТип",
        "Characteristic": "Характеристика",
        # Виды метаданных без «Ref» (владельцы справочников, ввод на основании и т.п.)
        "Catalog": "Справочник",
        "Document": "Документ",
        "Enum": "Перечисление",
        "ChartOfCharacteristicTypes": "ПланВидовХарактеристик",
        "ChartOfAccounts": "ПланСчетов",
        "ChartOfCalculationTypes": "ПланВидовРасчета",
        "ExchangePlan": "ПланОбмена",
        "BusinessProcess": "БизнесПроцесс",
        "Task": "Задача",
        # Регистры (ссылки в движениях документов и т.п.)
        "AccumulationRegister": "РегистрНакопления",
        "InformationRegister": "РегистрСведений",
        "AccountingRegister": "РегистрБухгалтерии",
        "CalculationRegister": "РегистрРасчета",
        "InformationRegisterRecordKey": "РегистрСведенийКлючЗаписи",
        "AccumulationRegisterRecordKey": "РегистрНакопленияКлючЗаписи",
        # Прочие виды метаданных (состав подсистем и планов обмена, ссылки в свойствах)
        "Constant": "Константа",
        "CommonModule": "ОбщийМодуль",
        "DataProcessor": "Обработка",
        "Report": "Отчет",
        "CommonForm": "ОбщаяФорма",
        "CommonCommand": "ОбщаяКоманда",
        "CommandGroup": "ГруппаКоманд",
        "CommonTemplate": "ОбщийМакет",
        "CommonAttribute": "ОбщийРеквизит",
        "CommonPicture": "ОбщаяКартинка",
        "SessionParameter": "ПараметрСеанса",
        "FunctionalOption": "ФункциональнаяОпция",
        "FunctionalOptionsParameter": "ПараметрФункциональныхОпций",
        "Subsystem": "Подсистема",
        "Role": "Роль",
        "ScheduledJob": "РегламентноеЗадание",
        "EventSubscription": "ПодпискаНаСобытие",
        "WebService": "WebСервис",
        "HTTPService": "HTTPСервис",
        "IntegrationService": "СервисИнтеграции",
        "WSReference": "WSСсылка",
        "XDTOPackage": "ПакетXDTO",
        "ExternalDataSource": "ВнешнийИсточникДанных",
        "FilterCriterion": "КритерийОтбора",
        "SettingsStorage": "ХранилищеНастроек",
        "DocumentJournal": "ЖурналДокументов",
        "DocumentNumerator": "НумераторДокументов",
        "Sequence": "Последовательность",
        "Bot": "Бот",
        "Style": "Стиль",
        "StyleItem": "ЭлементСтиля",
        "Language": "Язык",
        "Interface": "Интерфейс",
    }

    # Платформенные типы
    PRIMITIVE_TYPE_MAP = {
        "xs:dateTime": "Дата/Время",
        "xs:date": "Дата",
        "xs:decimal": "Число",
        "xs:integer": "Целое",
        "xs:string": "Строка",
        "xs:boolean": "Логический",
        "xs:base64Binary": "ДвоичныеДанные",
        "v8:UUID": "УникальныйИдентификатор",
        "v8:ValueStorage": "ХранилищеЗначения",
        "v8:StandardPeriod": "СтандартныйПериод",
        "v8:StandardBeginningDate": "СтандартнаяДатаНачала",
        "v8:ValueListType": "СписокЗначений",
        "v8:ValueTable": "ТаблицаЗначений",
        "v8:TypeDescription": "ОписаниеТипов",
        "v8:FixedArray": "ФиксированныйМассив",
        "v8:FixedStructure": "ФиксированнаяСтруктура",
        "v8:Null": "Null",
        "v8:AccountType": "ВидСчета",
        "v8:AccumulationRecordType": "ВидДвиженияНакопления",
        "v8:AccountingRecordType": "ВидДвиженияБухгалтерии",
        "v8ui:Color": "Цвет",
        "v8ui:Font": "Шрифт",
        "v8ui:Picture": "Картинка",
    }

    def _type_nodes(self, type_el: ET.Element, ns: Dict[str, str]) -> List[ET.Element]:
        """
        Узлы типа реквизита: v8:Type (обычные типы) и v8:TypeSet
        (определяемые типы cfg:DefinedType.X, характеристики cfg:Characteristic.X).
        Без v8:TypeSet такие реквизиты получали тип «Неопределено».
        """
        return [node for node in type_el.iter()
                if node.tag in (f"{{{ns['v8']}}}Type", f"{{{ns['v8']}}}TypeSet")]

    def normalize_type(self, raw_type: str) -> str:
        """
        Преобразует строки типов из XML в читабельный вид (имена видов - как object_type объектов).
        Примеры:
          "cfg:CatalogRef.Пользователи"         -> "Справочник.Пользователи"
          "cfg:DefinedType.ФизическоеЛицо"      -> "ОпределяемыйТип.ФизическоеЛицо"
          "AccumulationRegister.ТоварыНаСкладах" -> "РегистрНакопления.ТоварыНаСкладах"
          "xs:dateTime"                          -> "Дата/Время"
          "v8:UUID"                              -> "УникальныйИдентификатор"
        """
        if not raw_type:
            return raw_type

        rt = raw_type.strip()

        if rt in self.PRIMITIVE_TYPE_MAP:
            return self.PRIMITIVE_TYPE_MAP[rt]

        # Локально объявленный префикс (xmlns:d5p1="..." прямо на v8:Type): d5p1:Chart, d4p1:CatalogRef.X.
        # Один и тот же dNpM означает разные пространства, поэтому префикс просто снимается (spec form §1)
        local = re.match(r'^d\d+p\d+:(.+)$', rt)
        if local:
            return self.normalize_type(local.group(1))

        # cfg:<Вид>.<Имя>, <Вид>.<Имя> или просто <Вид>
        m = re.match(r'^(?:cfg:)?([A-Za-z]+)(?:\.(.+))?$', rt)
        if m and m.group(1) in self.REF_KIND_MAP:
            kind = self.REF_KIND_MAP[m.group(1)]
            return f"{kind}.{m.group(2)}" if m.group(2) else kind

        # Если это cfg:... без известных шаблонов — просто убрать префикс cfg: и оставить как есть
        if rt.startswith('cfg:'):
            return rt.replace('cfg:', '')

        return rt

    def get_standard_attribute_map(self) -> Dict[str, str]:
        """
        Возвращает словарь перевода стандартных реквизитов 1С
        (используется для Catalog, Document и других объектов)
        """
        return {
            "PredefinedDataName": "ИмяПредопределённыхДанных",
            "Predefined": "Предопределённый",
            "Ref": "Ссылка",
            "DeletionMark": "ПометкаУдаления",
            "IsFolder": "ЭтоГруппа",
            "Owner": "Владелец",
            "Parent": "Родитель",
            "Description": "Наименование",
            "Code": "Код",
            "Posted": "Проведен",
            "Number": "Номер",
            "Date": "Дата",
            "ValueType": "ТипЗначения",
            "Order": "Порядок",
            "Type": "Вид",
            "OffBalance": "Забалансовый",
            "ThisNode": "ЭтотУзел",
            "SentNo": "НомерОтправленного",
            "ReceivedNo": "НомерПринятого",
            "Started": "Стартован",
            "Completed": "Завершен",
            "HeadTask": "ВедущаяЗадача",
            "Executed": "Выполнена",
            "RoutePoint": "ТочкаМаршрута",
            "BusinessProcess": "БизнесПроцесс",
            "ActionPeriodIsBasic": "ПериодДействияБазовый",
            "Recorder": "Регистратор",
            "Active": "Активный",
            "Comment": "Комментарий",
            "LineNumber": "НомерСтроки",
            "Period": "Период",
            "Resource": "Ресурс",
            "Dimension": "Измерение",
            "Attribute": "Реквизит"
        }

    def _collect_procedures_functions(self, module_file: Path, obj_type: str,
                                       obj_name: str, module_type: str, 
                                       form_xml_path: Path = None):
        """Собрать все процедуры/функции из модуля и заполнить индекс (без извлечения вызовов)
        
        Returns:
            tuple: (code, form_events) - для кеширования во втором проходе
        """
        code = self._read_module_code(module_file)

        # Парсим события из XML формы, если это модуль формы
        form_events = {}
        if form_xml_path and form_xml_path.exists():
            form_events = self.parse_form_events_from_xml(form_xml_path)

        # Собираем процедуры и функции БЕЗ вызовов
        procedures, functions = self.parse_all_procedures_functions(code, form_events, obj_name, obj_type, module_type, extract_calls=False)

        # Добавляем процедуры и функции в индекс
        index_key = obj_name
        if obj_type == 'ОбщийМодуль':
            index_key = f"{obj_type}.{obj_name}"
        
        if index_key not in self.procedures_index:
            self.procedures_index[index_key] = set()
        
        for proc in procedures:
            self.procedures_index[index_key].add(proc['name'])
            self.all_procedures_functions.add(proc['name'])
        for func in functions:
            self.procedures_index[index_key].add(func['name'])
            self.all_procedures_functions.add(func['name'])
        
        return code, form_events

    def parse_module(self, module_file: Path, obj_type: str,
                     obj_name: str, module_type: str, 
                     target_file_path: str = None, form_xml_path: Path = None,
                     cached_code: str = None, cached_form_events: dict = None) -> ModuleInfo:
        """Парсинг модуля BSL с учетом событий из XML формы
        
        Args:
            cached_code: Кешированный код модуля (из первого прохода)
            cached_form_events: Кешированные события формы (из первого прохода)
        """
        if cached_code is not None:
            # Используем кешированные данные
            code = cached_code
            form_events = cached_form_events if cached_form_events is not None else {}
        else:
            # Читаем файл заново (fallback, если кеша нет)
            code = self._read_module_code(module_file)

            # Парсим события из XML формы, если это модуль формы
            form_events = {}
            if form_xml_path and form_xml_path.exists():
                form_events = self.parse_form_events_from_xml(form_xml_path)

        lines = code.split('\n')
        lines_count = len(lines)

        # Индекс уже заполнен в первом проходе, теперь просто извлекаем вызовы
        # Сначала собираем имена процедур/функций для передачи в extract_procedure_calls
        procedures, functions = self.parse_all_procedures_functions(code, form_events, obj_name, obj_type, module_type, extract_calls=False)
        procedures_names = {p['name'] for p in procedures}
        functions_names = {f['name'] for f in functions}
        
        # Теперь извлекаем вызовы для всех процедур/функций (глобальный индекс уже заполнен)
        procedures, functions = self.parse_all_procedures_functions(code, form_events, obj_name, obj_type, module_type, extract_calls=True, procedures_names=procedures_names, functions_names=functions_names)

        export_methods = [p['name'] for p in procedures if p['is_export']]
        export_methods.extend([f['name'] for f in functions if f['is_export']])

        has_server = '&НаСервере' in code or '&AtServer' in code
        has_client = '&НаКлиенте' in code or '&AtClient' in code

        file_path = target_file_path if target_file_path else str(module_file.relative_to(self.config_dir))

        module_info = ModuleInfo(
            object_type=obj_type,
            object_name=obj_name,
            module_type=module_type,
            file_path=file_path,
            lines_count=lines_count,
            export_methods=export_methods,
            has_server_code=has_server,
            has_client_code=has_client,
            procedures=procedures,
            functions=functions
        )
        
        # Код модуля сохраняется без изменений (аннотации из Form.xml - в метаданных процедур)
        module_info.modified_code = None
        
        return module_info
    
    def parse_form_events_from_xml(self, form_xml_path: Path) -> Dict[str, Dict]:
        """Обработчики расширения с callType из Form.xml формы расширения (события формы, элементов, команд).

        Возвращает {имя_процедуры: {event_name, target_procedure, annotation_type}}; event_name - ключ события
        ("OnOpen", "Элемент Поле1: OnChange", "Команда Записать: Action"). Цель перехвата - обработчик того же
        события заимствованной формы: из секции BaseForm, если она выгружена; иначе для событий самой формы -
        стандартное имя обработчика (ПриОткрытии), для элементов и команд - пусто (уточняется при объединении
        по Form.xml основной конфигурации).
        """
        try:
            info = form_event_handlers(form_xml_path)
        except Exception as e:
            print(f"  ⚠️ События формы {form_xml_path}: {e}")
            return {}
        base = info["base"] or {}
        events = {}
        for it in info["intercepts"]:
            key = it["key"]
            target = base.get(key) or ("" if ":" in key else self._event_name_to_proc_name(key))
            events[it["handler"]] = {
                'event_name': key,
                'target_procedure': target,
                'annotation_type': it["annotation_type"],
            }
        return events

    # Стандартные имена обработчиков событий управляемой формы (когда заимствованная форма не выгружена)
    FORM_EVENT_HANDLER_NAMES = {
        'OnCreateAtServer': 'ПриСозданииНаСервере',
        'OnOpen': 'ПриОткрытии',
        'OnReopen': 'ПриПовторномОткрытии',
        'BeforeClose': 'ПередЗакрытием',
        'OnClose': 'ПриЗакрытии',
        'NotificationProcessing': 'ОбработкаОповещения',
        'ChoiceProcessing': 'ОбработкаВыбора',
        'NewWriteProcessing': 'ОбработкаЗаписиНового',
        'ExternalEvent': 'ВнешнееСобытие',
        'URLProcessing': 'ОбработкаНавигационнойСсылки',
        'OnReadAtServer': 'ПриЧтенииНаСервере',
        'BeforeWrite': 'ПередЗаписью',
        'BeforeWriteAtServer': 'ПередЗаписьюНаСервере',
        'OnWriteAtServer': 'ПриЗаписиНаСервере',
        'AfterWriteAtServer': 'ПослеЗаписиНаСервере',
        'AfterWrite': 'ПослеЗаписи',
        'FillCheckProcessingAtServer': 'ОбработкаПроверкиЗаполненияНаСервере',
        'OnLoadDataFromSettingsAtServer': 'ПриЗагрузкеДанныхИзНастроекНаСервере',
        'BeforeLoadDataFromSettingsAtServer': 'ПередЗагрузкойДанныхИзНастроекНаСервере',
        'OnSaveDataInSettingsAtServer': 'ПриСохраненииДанныхВНастройкахНаСервере',
        'ActivationProcessing': 'ОбработкаАктивизации',
        'OnChangeParameters': 'ПриИзмененииПараметров',
        # события объекта (модуль объекта / обычная форма)
        'OnWrite': 'ПриЗаписи',
        'BeforeDelete': 'ПередУдалением',
        'OnCopy': 'ПриКопировании',
        'Filling': 'ОбработкаЗаполнения',
        'FillCheckProcessing': 'ОбработкаПроверкиЗаполнения',
        'Posting': 'ОбработкаПроведения',
        'UndoPosting': 'ОбработкаУдаленияПроведения',
    }

    def _event_name_to_proc_name(self, event_name: str) -> str:
        """OnCreateAtServer -> ПриСозданииНаСервере; неизвестное событие - как есть."""
        return self.FORM_EVENT_HANDLER_NAMES.get(event_name, event_name)

    def find_procedure_start_line(self, lines: List[str], proc_line_num: int, max_lines: int = 20) -> int:
        """
        Найти реальное начало процедуры/функции с учетом директив компиляции и комментариев.
        
        Логика:
        1. Ищем строку с Процедура/Функция на proc_line_num
        2. Идем вверх, ищем директивы компиляции (&НаСервере, &НаКлиенте и т.д.)
        3. Продолжаем идти вверх, ищем комментарии (строки начинающиеся с //)
        4. Останавливаемся когда встречаем строку БЕЗ // или & в начале
        5. Возвращаем первую строку с директивой/комментарием (или саму строку с Процедура/Функция)
        
        Args:
            lines: Все строки кода
            proc_line_num: Номер строки с Процедура/Функция (1-based)
            max_lines: Максимум строк для поиска (по умолчанию 20)
        
        Returns:
            actual_start_line: Реальная начальная строка (с учетом комментариев/директив)
        """
        actual_start = proc_line_num  # По умолчанию начало = строка с Процедура/Функция
        
        # Ищем от proc_line_num - 1 вверх
        search_start = max(0, proc_line_num - max_lines - 1)
        for i in range(proc_line_num - 2, search_start - 1, -1):  # proc_line_num - 2 = строка ПЕРЕД Процедура/Функция
            if i < 0:
                break
            
            line = lines[i]
            line_stripped = line.strip()
            
            # Пустые строки пропускаем, но не прерываем поиск
            if not line_stripped:
                continue
            
            # Директива компиляции (&НаСервере, &НаКлиенте и т.д.) или комментарий (//)
            if line_stripped.startswith('&') or line_stripped.startswith('//'):
                actual_start = i + 1  # Обновляем реальное начало (1-based)
                continue
            
            # Встретили строку БЕЗ // или & в начале - прекращаем поиск
            break
        
        return actual_start

    _DECLARATION_RE = re.compile(r'^(?:Асинх\s+|Async\s+)?(?:Процедура|Функция|Procedure|Function)\s+\w+\s*\(',
                                 re.IGNORECASE)
    _STRING_LITERAL_RE = re.compile(r'"[^"\n]*"')

    def extract_procedure_calls(self, code: str, obj_name: str = None, obj_type: str = None, 
                                caller_name: str = None, current_module_procedures: set = None) -> List[str]:
        """
        Извлечь вызовы других процедур/функций из кода.
        Анализ на основе идентификаторов с круглыми скобками.
        
        Простая логика: если вызов есть в индексе процедур (procedures_index) - добавляем его в calls_to.
        Если нет - это глобальная функция или метод стандартного объекта, пропускаем.
        
        Args:
            code: Код процедуры/функции
            obj_name: Имя объекта (для проверки индекса)
            obj_type: Тип объекта (для проверки индекса)
            caller_name: Имя вызывающей процедуры/функции
            current_module_procedures: Множество имен процедур/функций текущего модуля (не используется)
        
        Returns:
            Список строк в формате "Объект.Метод" или "Метод" для прямых вызовов
        """
        calls = []

        # Убираем то, что не является вызовами: строку объявления процедуры/функции
        # (иначе процедура «вызывает сама себя»), комментарии и строковые литералы
        # (тексты запросов, сообщения), продолжения многострочных строк ("|...").
        code_lines = []
        for line in code.split('\n'):
            stripped = line.strip()
            if self._DECLARATION_RE.match(stripped) or stripped.startswith('|'):
                continue
            line = self._STRING_LITERAL_RE.sub('""', line)
            code_lines.append(line.split('//', 1)[0])
        code = '\n'.join(code_lines)

        # Паттерн 1: прямой вызов процедуры/функции (идентификатор + скобка, НЕ после точки:
        # Массив.Добавить() и Модуль.Метод() обрабатываются паттерном 2)
        # Примеры: Сохранить(), ПолучитьЗначение(), МассивСкладовНаСервере()
        direct_pattern = r'(?<![.\w])([А-Яа-яЁёA-Za-z_]\w*)\s*\('
        direct_calls = re.findall(direct_pattern, code)
        
        # Паттерн 2: вызов через точку (объект.метод или переменная.метод)
        # Примеры: Объект.Сохранить(), Модуль.ПолучитьЗначение(), ПользователиОС.Добавить()
        # Исключаем вложенные вызовы (Объект.Свойство.Метод) - это свойства объектов
        dot_pattern = r'\b([А-Яа-яA-Za-z_][А-Яа-яA-Za-z0-9_]*)\.([А-Яа-яA-Za-z_][А-Яа-яA-Za-z0-9_]*)\s*\('
        dot_matches = re.finditer(dot_pattern, code)
        
        # Фильтруем служебные слова языка 1С
        keywords = {
            'Если', 'If', 'Для', 'For', 'Пока', 'While', 
            'Процедура', 'Procedure', 'Функция', 'Function',
            'Новый', 'New', 'Тогда', 'Then', 'Иначе', 'Else',
            'КонецЕсли', 'EndIf', 'КонецЦикла', 'EndFor', 
            'КонецПопытки', 'EndTry', 'Попытка', 'Try',
            'ВызватьИсключение', 'Raise', 'И', 'And', 'Или', 'Or',
            'Не', 'Not', 'Возврат', 'Return'
        }
        
        # Обрабатываем прямые вызовы (например, МассивСкладовНаСервере())
        for call_name in direct_calls:
            # Пропускаем ключевые слова
            if call_name in keywords:
                continue
            
            # Проверяем, есть ли эта процедура/функция в глобальном индексе
            if call_name in self.all_procedures_functions:
                calls.append(call_name)
        
        # Обрабатываем вызовы через точку (например, ПользователиОС.Добавить())
        for match in dot_matches:
            object_name = match.group(1)
            method_name = match.group(2)
            
            # Пропускаем вложенные вызовы через свойства объектов
            # (Объект, ЭтаФорма, Элементы, Параметры - это стандартные объекты формы)
            if object_name in ['Объект', 'ЭтаФорма', 'Элементы', 'Параметры']:
                continue
            
            # Проверяем, есть ли эта процедура/функция в индексе
            found = False
            
            # Проверяем прямые имена объектов (например, "ПользователиОС")
            if object_name in self.procedures_index:
                if method_name in self.procedures_index[object_name]:
                    found = True
            
            # Проверяем формат "ОбщийМодуль.Имя" для общих модулей
            if not found:
                for key in self.procedures_index.keys():
                    if key.endswith(f".{object_name}") or key == f"ОбщийМодуль.{object_name}":
                        if method_name in self.procedures_index[key]:
                            found = True
                            break
            
            # Если найдена в индексе - это пользовательская процедура/функция
            if found:
                calls.append(f"{object_name}.{method_name}")
        
        # Убираем дубликаты и сортируем
        unique_calls = sorted(list(set(calls)))
        return unique_calls

    def parse_all_procedures_functions(self, code: str, form_events: Dict[str, Dict] = None,
                                       obj_name: str = None, obj_type: str = None, module_type: str = None,
                                       extract_calls: bool = True, procedures_names: set = None, functions_names: set = None) -> Tuple[List[Dict], List[Dict]]:
        """Парсинг всех процедур и функций с позициями в коде, аннотациями расширений и событиями из XML.

        Объявление может занимать несколько строк (параметры по строкам, «Экспорт» на следующей строке),
        начинаться с «Асинх»; конец - КонецПроцедуры/КонецФункции с комментарием или «;» после.
        Незакрытая процедура закрывается строкой перед следующим объявлением.
        """
        if form_events is None:
            form_events = {}

        procedures = []
        functions = []
        lines = code.split('\n')

        # Паттерн для аннотаций расширений: &Перед, &После, &Вместо, &ИзменениеИКонтроль и English варианты
        annotation_pattern = re.compile(
            r'^\s*&(?:Перед|После|Вместо|ИзменениеИКонтроль|Before|After|Instead|ChangeAndValidate)\s*\(\s*["\']?(\w+)["\']?\s*\)',
            re.IGNORECASE
        )

        # Предварительный проход: все объявления модуля (с многострочными сигнатурами)
        declarations = {}
        for i, line in enumerate(lines):
            if DECL_START_RE.match(line):
                decl = parse_declaration(lines, i)
                if decl:
                    declarations[i] = decl
        current_module_names = {d['name'] for d in declarations.values()}

        def close(item: Dict, end_line: int):
            item['end_line'] = end_line
            body = '\n'.join(lines[item['start_line'] - 1:end_line])
            item['calls_to'] = (self.extract_procedure_calls(body, obj_name, obj_type, item['name'],
                                                             current_module_names) if extract_calls else [])
            item['sql_calls'] = extract_sql_calls(body)
            (functions if item['is_function'] else procedures).append(item)

        current = None
        last_annotation = None
        skip_until = -1
        for idx, line in enumerate(lines):
            line_num = idx + 1
            if idx <= skip_until:
                continue  # продолжение многострочной сигнатуры

            if current and END_RE.match(line):
                if line_num > current['start_line']:
                    close(current, line_num)
                current = None
                continue

            annotation_match = annotation_pattern.match(line)
            if annotation_match:
                annotation_text = line.strip()
                annotation_type = ""
                if re.search(r'&(?:Перед|Before)', annotation_text, re.IGNORECASE):
                    annotation_type = "Перед"
                elif re.search(r'&(?:После|After)', annotation_text, re.IGNORECASE):
                    annotation_type = "После"
                elif re.search(r'&(?:Вместо|Instead|ИзменениеИКонтроль|ChangeAndValidate)', annotation_text, re.IGNORECASE):
                    annotation_type = "Вместо"  # ИзменениеИКонтроль ведёт себя как "Вместо"
                last_annotation = {'type': annotation_type, 'target': annotation_match.group(1)}
                continue

            decl = declarations.get(idx)
            if decl:
                if current:
                    # предыдущая процедура не закрыта - закрываем перед новым объявлением
                    close(current, line_num - 1)
                    current = None

                name = decl['name']
                annotation_type, annotation_target, annotation_event = "", "", ""
                if last_annotation:
                    annotation_type, annotation_target = last_annotation['type'], last_annotation['target']
                elif name in form_events:
                    annotation_type = form_events[name]['annotation_type']
                    annotation_target = form_events[name]['target_procedure']
                    annotation_event = form_events[name]['event_name']

                current = {
                    'name': name,
                    'is_export': decl['is_export'],
                    'is_function': decl['is_function'],
                    'params': decl['params'],
                    'params_decl': decl['params_decl'],
                    # Реальное начало: первая строка с директивой (&НаСервере) / комментарием над объявлением
                    'start_line': self.find_procedure_start_line(lines, line_num),
                    'end_line': 0,
                    'annotation_type': annotation_type,
                    'annotation_target': annotation_target
                }
                if annotation_event:
                    # Перехват события формы из Form.xml: ключ события - чтобы уточнить цель при объединении
                    current['annotation_event'] = annotation_event
                if obj_name:
                    index_key = f"{obj_type}.{obj_name}" if obj_type == 'ОбщийМодуль' else obj_name
                    self.procedures_index.setdefault(index_key, set()).add(name)
                last_annotation = None
                skip_until = decl['last']
                continue

            # Аннотация сохраняется через комментарии и директивы (&НаСервере после &Перед(...))
            stripped = line.strip()
            if last_annotation and stripped and not stripped.startswith(('//', '&')):
                last_annotation = None

        # Нет закрывающей строки (плохой код) - до конца файла
        if current and len(lines) > current['start_line']:
            close(current, len(lines))

        return procedures, functions

    def find_export_methods(self, code: str) -> List[str]:
        """Поиск экспортных процедур и функций (DEPRECATED, оставлено для совместимости)"""
        methods = []

        patterns = [
            r'(?:Процедура|Procedure)\s+(\w+)\s*\([^)]*\)\s*(?:Экспорт|Export)',
            r'(?:Функция|Function)\s+(\w+)\s*\([^)]*\)\s*(?:Экспорт|Export)'
        ]

        for pattern in patterns:
            matches = re.finditer(pattern, code, re.IGNORECASE | re.MULTILINE)
            for match in matches:
                method_name = match.group(1)
                if method_name not in methods:
                    methods.append(method_name)

        return methods

    def save_results(self):
        """Сохранение результатов парсинга"""
        print("\n💾 Сохранение результатов...")

        # 1. Сохраняем objects.csv для векторизации
        self.save_objects_csv()

        # 2. Создаем markdown файлы для RAG
        self.create_markdown_files()

        # 3. Сохраняем код модулей (и обновляем пути!)
        self.save_module_files()

        # 4. Сохраняем modules_metadata.json (ПОСЛЕ обновления путей!)
        self.save_modules_metadata()

        # 5. Сохраняем метаданные объектов
        self.save_metadata_files()

        # 5.1 Создаем markdown версии метаданных
        self.create_metadata_markdown()

        # 5.2 Версия конфигурации и отпечаток кода - loader запишет их в 1c_meta (diagnose_database)
        self.save_build_info()

        # 5.3 Встроенная справка (этап 5Б): help.json для loader и help/*.md для просмотра
        self.save_help_files()

        # 6. Создаем ZIP-архив с результатами
        # ОТКЛЮЧЕНО: архив создается в parser_ui.py с правильным именем
        # self.create_zip_archive()

        print("✅ Все результаты сохранены!")

    def save_build_info(self):
        """build_info.json: Name/Version из Configuration.xml, дата разбора, md5 кода модулей."""
        import hashlib
        from datetime import datetime, timezone
        info = {"parsed_at": datetime.now(timezone.utc).strftime("%Y-%m-%d %H:%M UTC")}
        config_xml = self.config_dir / "Configuration.xml"
        if config_xml.exists():
            text = config_xml.read_text(encoding='utf-8-sig', errors='replace')
            props = text.split('<Properties>', 1)[1] if '<Properties>' in text else text
            for tag, key in (("Name", "config_name"), ("Version", "config_version"), ("Vendor", "config_vendor")):
                m = re.search(rf"<{tag}>([^<]*)</{tag}>", props)
                if m:
                    info[key] = m.group(1).strip()
        # Отпечаток кода: те же тексты, что читает loader (utf-8-sig, универсальные переводы строк)
        modules_dir = self.output_dir / "modules"
        if modules_dir.exists():
            h = hashlib.md5()
            for f in sorted(modules_dir.rglob("*.bsl"), key=lambda p: p.relative_to(modules_dir).as_posix()):
                h.update(f.relative_to(modules_dir).as_posix().encode('utf-8'))
                h.update(b'\0')
                h.update(f.read_text(encoding='utf-8-sig').encode('utf-8'))
            info["modules_code_md5"] = h.hexdigest()
        with open(self.output_dir / "build_info.json", 'w', encoding='utf-8') as fh:
            json.dump(info, fh, ensure_ascii=False, indent=2)
        print(f"  ✓ build_info.json: {info.get('config_name')} {info.get('config_version', '')}")

    def save_help_files(self):
        """help.json - все страницы справки (loader -> коллекция 1c_help); help/<Вид>/<Объект>[.<Форма>].<язык>.md.
        Без справки файлы не создаются (loader тогда не создаёт 1c_help)."""
        if not self.help_pages:
            return
        with open(self.output_dir / "help.json", 'w', encoding='utf-8') as fh:
            json.dump({"format_version": 1, "default_language": self.default_language(),
                       "stats": self.help_stats, "pages": self.help_pages}, fh, ensure_ascii=False, indent=1)
        help_dir = self.output_dir / "help"
        for page in self.help_pages:
            target = help_dir / page_file_name(page)
            target.parent.mkdir(parents=True, exist_ok=True)
            target.write_text(page["text"], encoding='utf-8')
        print(f"  ✓ Справка: {len(self.help_pages)} страниц -> help.json, {help_dir}")

    def default_language(self) -> str:
        """Код основного языка конфигурации (DefaultLanguage -> Languages/<Имя>.xml, LanguageCode)."""
        config_xml = self.config_dir / "Configuration.xml"
        if not config_xml.exists():
            return ""
        text = config_xml.read_text(encoding='utf-8-sig', errors='replace')
        m = re.search(r"<DefaultLanguage>(?:Language\.)?([^<]+)</DefaultLanguage>", text)
        if not m:
            return ""
        lang_xml = self.config_dir / "Languages" / f"{m.group(1).strip()}.xml"
        if lang_xml.exists():
            code = re.search(r"<LanguageCode>([^<]+)</LanguageCode>",
                             lang_xml.read_text(encoding='utf-8-sig', errors='replace'))
            if code:
                return code.group(1).strip()
        return ""

    def create_zip_archive(self):
        """Создание ZIP-архива с результатами парсинга"""
        import zipfile
        from datetime import datetime
        
        # Имя архива с датой и временем
        timestamp = datetime.now().strftime("%Y%m%d_%H%M%S")
        archive_name = f"1c_parsed_{timestamp}.zip"
        archive_path = self.output_dir.parent / archive_name
        
        print(f"\n📦 Создание ZIP-архива...")
        
        try:
            with zipfile.ZipFile(archive_path, 'w', zipfile.ZIP_DEFLATED) as zipf:
                # Обходим все файлы в output_dir
                for root, dirs, files in os.walk(self.output_dir):
                    for file in files:
                        file_path = Path(root) / file
                        # Относительный путь внутри архива
                        arcname = file_path.relative_to(self.output_dir)
                        zipf.write(file_path, arcname)
                        
            # Получаем размер архива
            archive_size_mb = archive_path.stat().st_size / (1024 * 1024)
            
            print(f"  ✓ ZIP-архив создан: {archive_path}")
            print(f"  ✓ Размер: {archive_size_mb:.2f} MB")
            
        except Exception as e:
            print(f"  ⚠️ Ошибка создания архива: {e}")

    def save_objects_csv(self):
        """Сохранение CSV файла с объектами"""
        csv_file = self.output_dir / "objects.csv"

        with open(csv_file, 'w', newline='', encoding='utf-8-sig') as f:
            writer = csv.writer(f)
            writer.writerow([
                'object_type', 'object_name', 'friendly_name',
                'has_modules', 'modules_count', 'forms_count'
            ])

            for obj in self.objects:
                writer.writerow([
                    obj.object_type,
                    obj.object_name,
                    obj.friendly_name,
                    'true' if obj.modules else 'false',
                    len(obj.modules),
                    obj.forms_count
                ])

        print(f"  ✓ CSV: {csv_file}")

    def save_modules_metadata(self):
        """Сохранение метаданных о модулях (ПОСЛЕ обновления путей!)"""
        json_file = self.output_dir / "modules_metadata.json"

        modules_data = []
        for obj in self.objects:
            for module in obj.modules:
                # Конвертируем в dict (пути уже обновлены в save_module_files)
                module_dict = asdict(module)
                modules_data.append(module_dict)

        with open(json_file, 'w', encoding='utf-8') as f:
            json.dump(modules_data, f, ensure_ascii=False, indent=2)

        print(f"  ✓ JSON: {json_file} (с обновленными путями и процедурами/функциями)")
        
        # Проверка: показываем пример пути
        if modules_data:
            print(f"  ✓ Пример пути: {modules_data[0]['file_path']}")

    def create_markdown_files(self):
        """Создание markdown файлов для каждого объекта"""
        md_dir = self.output_dir / "markdown"
        md_dir.mkdir(exist_ok=True)

        for obj in self.objects:
            # Создаем каталог для типа объекта
            type_dir = md_dir / obj.object_type
            type_dir.mkdir(exist_ok=True)

            # Создаем markdown файл
            md_file = type_dir / f"{obj.object_name}.md"

            content = self.generate_object_markdown(obj)

            with open(md_file, 'w', encoding='utf-8') as f:
                f.write(content)

        print(f"  ✓ Markdown файлы: {md_dir}")

    def generate_object_markdown(self, obj: ObjectInfo) -> str:
        """Генерация markdown описания объекта"""
        lines = []

        # Заголовок
        lines.append(f"# {obj.object_type}.{obj.object_name}")
        lines.append("")
        lines.append(f"**Синоним:** {obj.friendly_name}")
        lines.append(f"**Полное имя:** {obj.object_type}.{obj.object_name}")
        lines.append("")

        # Описание
        if obj.comment:
            lines.append("## Описание")
            lines.append("")
            lines.append(obj.comment)
            lines.append("")

        # Модули
        lines.append("## Модули")
        lines.append("")

        if obj.has_object_module:
            lines.append("- ✅ Модуль объекта")
        if obj.has_manager_module:
            lines.append("- ✅ Модуль менеджера")
        if any(m.module_type == "RecordSetModule" for m in obj.modules):
            lines.append("- ✅ Модуль набора записей")
        if obj.forms_count > 0:
            lines.append(f"- ✅ Формы с модулями: {obj.forms_count}")

        if not obj.modules:
            lines.append("- ❌ Модули отсутствуют")

        lines.append("")

        # НОВОЕ: Процедуры и функции (не только экспортные)
        for module in obj.modules:
            if module.procedures or module.functions:
                lines.append(f"### {module.module_type}")
                lines.append("")
                
                if module.procedures:
                    lines.append("**Процедуры:**")
                    for proc in module.procedures:
                        export_mark = " [Экспорт]" if proc['is_export'] else ""
                        params = ", ".join(proc['params'])
                        lines.append(f"- `{proc['name']}({params}){export_mark}` — строки {proc['start_line']}-{proc.get('end_line', '?')}")
                    lines.append("")
                
                if module.functions:
                    lines.append("**Функции:**")
                    for func in module.functions:
                        export_mark = " [Экспорт]" if func['is_export'] else ""
                        params = ", ".join(func['params'])
                        lines.append(f"- `{func['name']}({params}){export_mark}` — строки {func['start_line']}-{func.get('end_line', '?')}")
                    lines.append("")

        # Реквизиты
        if obj.attributes:
            lines.append("## Реквизиты")
            lines.append("")

            for attr in obj.attributes:
                name = attr.get('name', '')
                synonym = attr.get('synonym', name)
                lines.append(f"- **{name}** - {synonym}")

            lines.append("")

        # Статистика по коду
        if obj.modules:
            lines.append("## Статистика")
            lines.append("")
            total_lines = sum(m.lines_count for m in obj.modules)
            total_procedures = sum(len(m.procedures) for m in obj.modules)
            total_functions = sum(len(m.functions) for m in obj.modules)
            
            lines.append(f"- Всего строк кода: {total_lines}")
            lines.append(f"- Количество модулей: {len(obj.modules)}")
            lines.append(f"- Всего процедур: {total_procedures}")
            lines.append(f"- Всего функций: {total_functions}")

            server_modules = sum(1 for m in obj.modules if m.has_server_code)
            client_modules = sum(1 for m in obj.modules if m.has_client_code)

            if server_modules:
                lines.append(f"- Серверные модули: {server_modules}")
            if client_modules:
                lines.append(f"- Клиентские модули: {client_modules}")

            lines.append("")

        return "\n".join(lines)

    def save_module_files(self) -> Dict[str, str]:
        """Копирование файлов модулей в структурированные каталоги
        
        Returns:
            Словарь соответствия старых путей к новым
        """
        modules_dir = self.output_dir / "modules"
        modules_dir.mkdir(exist_ok=True)
        
        # Словарь для хранения соответствий старый_путь -> новый_путь
        path_mapping = {}

        for obj in self.objects:
            if not obj.modules:
                continue

            # Создаем каталог для объекта
            obj_dir = modules_dir / obj.object_type / obj.object_name
            obj_dir.mkdir(parents=True, exist_ok=True)

            for module in obj.modules:
                # Старый путь
                old_path = module.file_path
                
                # Копируем файл модуля
                source = self.config_dir / old_path

                # Определяем имя целевого файла
                if module.target_name:
                    target_name = module.target_name
                elif module.module_type == "TextTemplate":
                    target_name = f"Макет_{Path(old_path).parent.parent.name}.bsl"
                elif module.module_type == "DCSQuery":
                    target_name = f"СКД_{Path(old_path).parent.parent.name}.bsl"
                elif module.module_type == "ObjectModule":
                    target_name = "МодульОбъекта.bsl"
                elif module.module_type == "ManagerModule":
                    target_name = "МодульМенеджера.bsl"
                elif module.module_type == "ValueManagerModule":
                    target_name = "МодульМенеджераЗначения.bsl"
                elif module.module_type in ("CommonModule", "WebServiceModule", "HTTPServiceModule",
                                            "IntegrationServiceModule", "BotModule", "WebSocketClientModule"):
                    target_name = "Модуль.bsl"
                elif module.module_type == "CommandModule" and obj.object_type == "ОбщаяКоманда":
                    target_name = "МодульКоманды.bsl"
                elif module.module_type.startswith("FormModule") and obj.object_type == "ОбщаяФорма":
                    # Общая форма: объект и есть форма (CommonForms/<Имя>/Ext/Form/Module.bsl)
                    target_name = "МодульФормы.bsl"
                elif module.module_type.startswith("FormModule"):
                    # Извлекаем имя формы из пути
                    form_path = Path(old_path)
                    form_name = "Форма"
                    for part in form_path.parts:
                        if part == "Forms" or part == "Формы":
                            idx = form_path.parts.index(part)
                            if idx + 1 < len(form_path.parts):
                                form_name = form_path.parts[idx + 1]
                            break
                    target_name = f"МодульФормы_{form_name}.bsl"
                elif module.module_type == "CommandModule":
                    # Извлекаем имя команды из пути
                    command_path = Path(old_path)
                    command_name = "Команда"
                    for part in command_path.parts:
                        if part == "Commands" or part == "Команды":
                            idx = command_path.parts.index(part)
                            if idx + 1 < len(command_path.parts):
                                command_name = command_path.parts[idx + 1]
                            break
                    target_name = f"МодульКоманды_{command_name}.bsl"
                elif module.module_type == "RecordSetModule":
                    # Модуль набора записей для регистров
                    target_name = "МодульНабораЗаписей.bsl"
                else:
                    target_name = f"{module.module_type}.bsl"

                # Модули вложенных объектов (таблицы, кубы и таблицы измерений внешнего источника данных):
                # префикс с именами вложенных объектов ("T.", "К.И."), иначе модули разных таблиц совпадут по имени
                nested = nested_prefix(Path(old_path).parts)
                if nested:
                    target_name = f"{nested}.{target_name}"

                target = obj_dir / target_name

                # Используем модифицированный код (с аннотациями из XML) если есть
                if hasattr(module, 'modified_code') and module.modified_code:
                    code = module.modified_code
                elif str(source) in self.virtual_modules:
                    code = self.virtual_modules[str(source)]
                else:
                    # Иначе читаем из исходного файла
                    with open(source, 'r', encoding='utf-8-sig') as f:
                        code = f.read()

                # Сохраняем код БЕЗ заголовочного комментария (чтобы не сдвигать нумерацию строк)
                with open(target, 'w', encoding='utf-8') as f:
                    f.write(code)
                
                # Новый путь (относительно output_dir)
                relative_path = target.relative_to(self.output_dir)
                new_path = str(relative_path).replace('\\', '/')
                
                # Сохраняем соответствие
                path_mapping[old_path] = new_path
                
                # ВАЖНО: Обновляем путь в объекте модуля
                module.file_path = new_path

        print(f"  ✓ Модули: {modules_dir}")
        print(f"  ✓ Обновлено путей: {len(path_mapping)}")
        
        return path_mapping
    
    def save_metadata_files(self):
        """Сохраняет метаданные объектов (только непустые поля, с русскими ключами)"""
        metadata_dir = self.output_dir / "metadata"
        metadata_dir.mkdir(exist_ok=True)

        # Безопасная проверка наличия и непустоты поля
        def has_value(obj, attr_name):
            if not hasattr(obj, attr_name):
                return False
            value = getattr(obj, attr_name)
            if value is None:
                return False
            if isinstance(value, (list, dict, str)):
                return bool(value)
            return True

        # Сопоставление английских имён с русскими
        FIELD_MAP = {
            "object_type": "ТипОбъекта",
            "object_name": "ИмяОбъекта",
            "friendly_name": "Синоним",
            "comment": "Комментарий",
            "standard_attributes": "СтандартныеРеквизиты",
            "owners": "Владельцы",
            "based_on": "ОснованНа",
            "register_records": "Регистры",
            "attributes": "Реквизиты",
            "tabular_sections": "ТабличныеЧасти",
            "periodicity": "Периодичность",
            "write_mode": "РежимЗаписи",
            "resources": "Ресурсы",
            "dimensions": "Измерения",
            "register_type": "ТипРегистра",
            "enum_values": "Значения",
            "properties": "Свойства",
            "form_attributes": "РеквизитыФорм",
            "dcs": "СКД",
            "handler": "Обработчик",
            "sources": "Источники",
            "event": "Событие",
            "form_structures": "СтруктураФорм",
            "default_forms": "ФормыПоУмолчанию"
        }
        # Значения этих полей сохраняются как есть (вложенные ключи не переводятся)
        RAW_FIELDS = {"form_structures", "default_forms"}

        # Перевод вложенных ключей
        INNER_MAP = {
            "name": "Имя",
            "synonym": "Синоним",
            "type": "Тип",
            "comment": "Комментарий",
            "indexing": "Индексирование",
            "fill_checking": "ПроверкаЗаполнения",
            "master": "Ведущее",
            "main_filter": "ОсновнойОтбор",
            "use_in_totals": "ИспользованиеВИтогах",
            "standard_attributes": "СтандартныеРеквизиты",
            "attributes": "Реквизиты",
            "tabular_sections": "ТабличныеЧасти",
            "resources": "Ресурсы",
            "dimensions": "Измерения",
            "form": "Форма",
            "template": "Макет",
            "fields": "Поля",
            "parameters": "Параметры"
        }

        def translate_keys(value):
            """Рекурсивно переводит ключи словарей внутри списков"""
            if isinstance(value, dict):
                new_dict = {}
                for k, v in value.items():
                    new_key = INNER_MAP.get(k, k)
                    new_dict[new_key] = translate_keys(v)
                return new_dict
            elif isinstance(value, list):
                return [translate_keys(v) for v in value]
            else:
                return value

        for obj in self.objects:
            obj_dir = metadata_dir / obj.object_type
            obj_dir.mkdir(exist_ok=True)

            metadata_file = obj_dir / f"{obj.object_name}.json"

            # Базовые поля всегда присутствуют
            metadata_dict = {
                FIELD_MAP["object_type"]: obj.object_type,
                FIELD_MAP["object_name"]: obj.object_name,
                FIELD_MAP["friendly_name"]: obj.friendly_name
            }

            # Добавляем только непустые значения
            for field_name in [
                "comment", "properties", "standard_attributes", "owners", "based_on", 
                "periodicity", "write_mode", "register_type", "register_records", 
                "attributes", "tabular_sections", "resources", "dimensions", "enum_values",
                "form_attributes", "dcs", "handler", "sources", "event", "form_structures", "default_forms"
            ]:
                value = getattr(obj, field_name, None)
                if not value:
                    continue

                json_key = FIELD_MAP.get(field_name, field_name)
                # применяем перевод вложенных ключей
                metadata_dict[json_key] = value if field_name in RAW_FIELDS else translate_keys(value)

            # Сохраняем JSON с русскими ключами
            with open(metadata_file, "w", encoding="utf-8") as f:
                json.dump(metadata_dict, f, ensure_ascii=False, indent=2)

        print(f"  ✓ Метаданные сохранены: {metadata_dir}")

    def create_metadata_markdown(self):
        """Создает Markdown-версии метаданных объектов"""
        md_dir = self.output_dir / "metadata_markdown"
        md_dir.mkdir(exist_ok=True)

        def has_value(obj, attr_name):
            """Безопасно проверяет наличие непустого значения"""
            if not hasattr(obj, attr_name):
                return False
            value = getattr(obj, attr_name)
            if value is None:
                return False
            if isinstance(value, (list, dict, str)):
                return bool(value)
            return True

        FIELD_MAP = {
            "object_type": "Тип объекта",
            "object_name": "Имя объекта",
            "friendly_name": "Синоним",
            "comment": "Комментарий",
            "standard_attributes": "Стандартные реквизиты",
            "owners": "Владельцы",
            "based_on": "Основан на",
            "register_records": "Заполняемые регистры",
            "attributes": "Реквизиты",
            "tabular_sections": "Табличные части",
            "periodicity": "Периодичность",
            "write_mode": "Режим записи",
            "resources": "Ресурсы",
            "dimensions": "Измерения",
            "register_type": "Тип регистра",
            "enum_values": "Значения",
            "properties": "Свойства",
            "form_attributes": "РеквизитыФорм",
            "dcs": "СКД",
            "handler": "Обработчик",
            "sources": "Источники",
            "event": "Событие"
        }

        for obj in self.objects:
            obj_dir = md_dir / obj.object_type
            obj_dir.mkdir(exist_ok=True)
            md_file = obj_dir / f"{obj.object_name}.md"

            lines = [
                f"# {obj.object_type}.{obj.object_name}",
                "",
                f"**Синоним:** {obj.friendly_name or obj.object_name}",
                ""
            ]

            for field_name in [
                "comment", "properties", "owners", "based_on", "register_records",
                "periodicity", "write_mode", "register_type",
                "standard_attributes", "resources", "dimensions",
                "attributes", "tabular_sections", "enum_values"
            ]:
                if not has_value(obj, field_name):
                    continue

                title = FIELD_MAP.get(field_name, field_name)
                lines.append(f"## {title}")
                lines.append("")
                value = getattr(obj, field_name)

                # --- 1. Если просто текст ---
                if isinstance(value, str):
                    lines.append(value)

                # --- 2. Если список ---
                elif isinstance(value, list):
                    # список строк (обычные значения)
                    if all(isinstance(v, str) for v in value):
                        for item in value:
                            lines.append(f"- {item}")

                    # список словарей (реквизиты, ресурсы, табличные части и т.д.)
                    elif all(isinstance(v, dict) for v in value):
                        for item in value:
                            # Табличная часть (определяется по наличию "attributes")
                            if "attributes" in item:
                                name = item.get("name", "")
                                syn = item.get("synonym", "")
                                lines.append(f"### Табличная часть: {name} — {syn}")
                                lines.append("")
                                for tsa in item.get("attributes", []):
                                    tsa_name = tsa.get("name", "")
                                    tsa_syn = tsa.get("synonym", tsa_name)
                                    tsa_type = tsa.get("type", "")
                                    tsa_comment = tsa.get("comment", "")
                                    desc = f"({tsa_type})" if tsa_type else ""
                                    if tsa_comment:
                                        desc += f" — {tsa_comment}"
                                    lines.append(f"- **{tsa_name}** — {tsa_syn} {desc}")
                                lines.append("")

                            # Обычный реквизит / ресурс / измерение
                            else:
                                name = item.get("name", "")
                                syn = item.get("synonym", name)
                                type_ = item.get("type", "")
                                comment = item.get("comment", "")
                                suffix = f" ({type_})" if type_ else ""
                                if comment:
                                    suffix += f" — {comment}"
                                lines.append(f"- **{name}** — {syn}{suffix}")
                        lines.append("")

                    # неизвестная структура (fallback)
                    else:
                        for item in value:
                            lines.append(f"- {item}")

                lines.append("")

            if len(lines) <= 3:
                lines.append("_Нет доступных метаданных_")

            with open(md_file, "w", encoding="utf-8") as f:
                f.write("\n".join(lines))

        print(f"  ✓ Markdown метаданные сохранены: {md_dir}")





def main():
    """Точка входа"""
    import argparse

    parser = argparse.ArgumentParser(
        description='Парсер выгруженной конфигурации 1С для RAG v2.0'
    )
    parser.add_argument(
        'config_dir',
        help='Путь к каталогу с выгруженной конфигурацией (результат DumpConfigToFiles)'
    )
    parser.add_argument(
        'output_dir',
        help='Путь к каталогу для сохранения обработанных данных'
    )

    args = parser.parse_args()

    # Проверяем существование входного каталога
    if not os.path.exists(args.config_dir):
        print(f"❌ Ошибка: каталог {args.config_dir} не существует")
        return 1

    # Создаем парсер и запускаем
    parser_obj = Config1CParser(args.config_dir, args.output_dir)
    parser_obj.parse()

    print("\n" + "=" * 50)
    print("🎉 Обработка завершена успешно!")
    print("=" * 50)
    print(f"\nРезультаты сохранены в: {args.output_dir}")
    print("\nСтруктура:")
    print("  ├── objects.csv            - Список объектов для индексации")
    print("  ├── modules_metadata.json  - Метаданные всех модулей + процедуры/функции")
    print("  ├── markdown/              - Описания объектов в Markdown")
    print("  └── modules/               - Код модулей с метаинформацией")
    print("\n✨ НОВОЕ в v2.0:")
    print("  - Извлечение ВСЕХ процедур и функций (не только экспортных)")
    print("  - Позиции процедур/функций в коде (start_line, end_line)")
    print("  - Параметры процедур/функций")
    print("\n📦 ZIP-архив для loader создаёт веб-интерфейс парсера (parser_ui.py); после CLI - заархивируйте "
          "папку результата")
    
    # Показываем путь к архиву
    from datetime import datetime
    timestamp = datetime.now().strftime("%Y%m%d_%H%M%S")
    archive_name = f"1c_parsed_{timestamp}.zip"
    archive_path = Path(args.output_dir).parent / archive_name
    if archive_path.exists():
        print(f"   {archive_path}")

    return 0


if __name__ == '__main__':
    exit(main())