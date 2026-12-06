"""Віддача файлів вивантаження конфігурації 1С по HTTP (маршрути /config/... у mcp_server.py).

Файли не проходять через MCP-інструменти, тобто не потрапляють у контекст моделі: скрипти скілів
(config-fetch.ps1) забирають їх у локальний кеш і далі працюють з диском.

Вивантаження лежить у CONFIG_FILES_ROOT/<CONFIG_NAME> (розпакована папка з Configuration.xml) -
та сама папка, яку веб-інтерфейс парсера бачить як in_conf.
"""
import hashlib
import io
import logging
import os
import re
import threading
import time
import zipfile
from pathlib import Path
from typing import Any, Dict, List, Optional, Tuple

from config import CONFIG_FILES_ROOT, CONFIG_NAME, CONFIG_ZIP_CACHE_DIR, CONFIG_MANIFEST_TTL

logger = logging.getLogger(__name__)

# Тип метаданих (як в 1c-rag) -> папка у вивантаженні
TYPE_FOLDERS: Dict[str, str] = {
    "Справочник": "Catalogs",
    "Документ": "Documents",
    "ЖурналДокументов": "DocumentJournals",
    "Последовательность": "Sequences",
    "РегистрСведений": "InformationRegisters",
    "РегистрНакопления": "AccumulationRegisters",
    "РегистрБухгалтерии": "AccountingRegisters",
    "РегистрРасчета": "CalculationRegisters",
    "Константа": "Constants",
    "Перечисление": "Enums",
    "ОбщийМодуль": "CommonModules",
    "ПланВидовХарактеристик": "ChartsOfCharacteristicTypes",
    "ПланСчетов": "ChartsOfAccounts",
    "ПланВидовРасчета": "ChartsOfCalculationTypes",
    "ПланОбмена": "ExchangePlans",
    "БизнесПроцесс": "BusinessProcesses",
    "Задача": "Tasks",
    "Обработка": "DataProcessors",
    "Отчет": "Reports",
    "ОбщаяФорма": "CommonForms",
    "ОбщийМакет": "CommonTemplates",
    "ОбщаяКартинка": "CommonPictures",
    "ОбщийРеквизит": "CommonAttributes",
    "ОбщаяКоманда": "CommonCommands",
    "ГруппаКоманд": "CommandGroups",
    "ОпределяемыйТип": "DefinedTypes",
    "РегламентноеЗадание": "ScheduledJobs",
    "ПодпискаНаСобытие": "EventSubscriptions",
    "ФункциональнаяОпция": "FunctionalOptions",
    "ПараметрФункциональныхОпций": "FunctionalOptionsParameters",
    "ПараметрСеанса": "SessionParameters",
    "Роль": "Roles",
    "Подсистема": "Subsystems",
    "Интерфейс": "Interfaces",
    "Стиль": "Styles",
    "ЭлементСтиля": "StyleItems",
    "Язык": "Languages",
    "WebСервис": "WebServices",
    "HTTPСервис": "HTTPServices",
    "WSСсылка": "WSReferences",
    "ПакетXDTO": "XDTOPackages",
    "КритерийОтбора": "FilterCriteria",
    "НумераторДокументов": "DocumentNumerators",
    "ХранилищеНастроек": "SettingsStorages",
    "ВнешнийИсточникДанных": "ExternalDataSources",
}
_FOLDER_NAMES = {v.lower(): v for v in TYPE_FOLDERS.values()}
_TYPE_NAMES = {k.lower(): v for k, v in TYPE_FOLDERS.items()}


class ConfigFilesError(Exception):
    """message - для HTTP-ендпоінта /config; ru - те саме російською для відповідей MCP-інструментів."""
    def __init__(self, status: int, message: str, ru: str | None = None):
        super().__init__(message)
        self.status = status
        self.message = message
        self.ru = ru or message


def config_dir() -> Path:
    """Папка вивантаження: CONFIG_FILES_ROOT/CONFIG_NAME, сама CONFIG_FILES_ROOT або перша папка з Configuration.xml."""
    root = Path(CONFIG_FILES_ROOT)
    if CONFIG_NAME:
        d = root / CONFIG_NAME
        if not (d / "Configuration.xml").exists():
            raise ConfigFilesError(404, f"У {d} немає Configuration.xml (перевірте CONFIG_NAME і CONFIG_ROOT)",
                                   f"В {d} нет Configuration.xml (проверьте CONFIG_NAME и CONFIG_ROOT)")
        return d
    if (root / "Configuration.xml").exists():
        return root
    if root.exists():
        for d in sorted(p for p in root.iterdir() if p.is_dir()):
            if (d / "Configuration.xml").exists():
                return d
    raise ConfigFilesError(404, f"Вивантаження не знайдено: у {root} немає папки з Configuration.xml "
                                f"(розпакуйте конфігурацію в CONFIG_ROOT/<Ім'я>)",
                           f"Выгрузка не найдена: в {root} нет папки с Configuration.xml "
                           f"(распакуйте конфигурацию в CONFIG_ROOT/<Имя>)")


def safe_path(rel: str) -> Path:
    """Шлях усередині папки вивантаження; вихід за її межі - помилка."""
    base = config_dir().resolve()
    rel = (rel or "").replace("\\", "/").lstrip("/")
    p = (base / rel).resolve()
    if p != base and base not in p.parents:
        raise ConfigFilesError(400, "Шлях виходить за межі вивантаження", "Путь выходит за пределы выгрузки")
    return p


_IDENTIFIER = re.compile(r"[^\W\d]\w*")


def object_paths(obj: str) -> Tuple[str, List[str]]:
    """'Справочник.Номенклатура' (або 'Catalogs.Номенклатура', 'Конфигурация') -> (назва, [відносні шляхи])."""
    obj = (obj or "").strip()
    if obj.lower() in ("конфигурация", "configuration"):
        return "Конфигурация", ["Configuration.xml", "Ext"]
    if "." not in obj:
        raise ConfigFilesError(400, "object: очікується <Тип>.<Ім'я>, наприклад Справочник.Номенклатура",
                               "object: ожидается <Тип>.<Имя>, например Справочник.Номенклатура")
    type_name, name = obj.split(".", 1)
    folder = _TYPE_NAMES.get(type_name.lower()) or _FOLDER_NAMES.get(type_name.lower())
    if not folder:
        raise ConfigFilesError(400, f"Невідомий тип метаданих: {type_name}", f"Неизвестный тип метаданных: {type_name}")
    # Ім'я об'єкта 1С - ідентифікатор: порожнє («Справочник.») дало б усю теку типу, а «/», «..» - інший об'єкт
    if not _IDENTIFIER.fullmatch(name):
        raise ConfigFilesError(400, f"object: ім'я об'єкта має бути ідентифікатором 1С, отримано «{name}»",
                               f"object: имя объекта должно быть идентификатором 1С, получено «{name}»")
    # Ім'я в папці може відрізнятися регістром - беремо фактичне
    type_dir = safe_path(folder)
    actual = name
    if type_dir.exists():
        for p in type_dir.iterdir():
            if p.name.lower() in (name.lower(), f"{name.lower()}.xml"):
                actual = p.stem if p.suffix.lower() == ".xml" else p.name
                break
    paths = [f"{folder}/{actual}.xml", f"{folder}/{actual}"]
    if not any(safe_path(p).exists() for p in paths):
        raise ConfigFilesError(404, f"Об'єкт {obj} не знайдено у вивантаженні ({folder}/{name})",
                               f"Объект {obj} не найден в выгрузке ({folder}/{name})")
    return f"{type_name}.{actual}", paths


# ---------------------------------------------------------------- модуль індексу -> файл вивантаження
# Парсер перейменовує модулі (МодульФормы_X.bsl тощо) і не зберігає вихідний шлях - відновлюємо за module_name.
_MODULE_FILES = {
    "МодульОбъекта": "Ext/ObjectModule.bsl",
    "МодульМенеджера": "Ext/ManagerModule.bsl",
    "МодульМенеджераЗначения": "Ext/ValueManagerModule.bsl",
    "МодульНабораЗаписей": "Ext/RecordSetModule.bsl",
    "Модуль": "Ext/Module.bsl",
}
_CONFIG_MODULE_FILES = {
    "МодульСеанса": "Ext/SessionModule.bsl",
    "МодульОбычногоПриложения": "Ext/OrdinaryApplicationModule.bsl",
    "МодульУправляемогоПриложения": "Ext/ManagedApplicationModule.bsl",
    "МодульВнешнегоСоединения": "Ext/ExternalConnectionModule.bsl",
}
_module_file_cache: Dict[str, Any] = {}


def _module_candidates(object_type: str, object_name: str, module_name: str) -> List[Tuple[str, str]]:
    """[(відносний шлях, примітка)] - кандидати в порядку перевірки."""
    if object_type == "Конфигурация":
        rel = _CONFIG_MODULE_FILES.get(module_name)
        return [(rel, "")] if rel else []
    folder = TYPE_FOLDERS.get(object_type)
    if not folder:
        return []
    base = f"{folder}/{object_name}"
    # Модуль вложенного объекта внешнего источника данных: парсер добавляет префикс "<Т>." / "<К>.<И>."
    # (parse_1c_conf.nested_prefix). Из имени не видно, таблица это или куб, - кандидаты для обоих:
    # Tables/<Т>, Cubes/<К>; два уровня - таблица измерений куба Cubes/<К>/DimensionTables/<И>.
    if object_type == "ВнешнийИсточникДанных" and "." in module_name:
        *nested, module_name = module_name.split(".")
        if len(nested) == 1:
            bases = [f"{base}/Tables/{nested[0]}", f"{base}/Cubes/{nested[0]}"]
        else:
            bases = [f"{base}/Cubes/{nested[0]}/DimensionTables/{'.'.join(nested[1:])}"]
        return [c for b in bases for c in _object_module_candidates(object_type, b, module_name)]
    return _object_module_candidates(object_type, base, module_name)


def _object_module_candidates(object_type: str, base: str, module_name: str) -> List[Tuple[str, str]]:
    """Кандидаты модуля объекта (или вложенного объекта) с папкой base."""
    if module_name in _MODULE_FILES:
        return [(f"{base}/{_MODULE_FILES[module_name]}", "")]
    bin_note = "обычная форма: код внутри Form.bin, текст модуля - get_module_full_code"
    if module_name == "МодульФормы":  # загальна форма
        return [(f"{base}/Ext/Form/Module.bsl", ""), (f"{base}/Ext/Form.bin", bin_note)]
    if module_name == "МодульКоманды":  # загальна команда: CommonCommands/<Ім'я>/Ext/CommandModule.bsl
        return [(f"{base}/Ext/CommandModule.bsl", "")]
    dcs_note = "тексты запросов СКД собраны из XML - номера строк к файлу не относятся"
    kind, _, sub = module_name.partition("_")
    if kind == "МодульФормы" and sub:
        return [(f"{base}/Forms/{sub}/Ext/Form/Module.bsl", ""), (f"{base}/Forms/{sub}/Ext/Form.bin", bin_note)]
    if kind == "МодульКоманды" and sub:
        return [(f"{base}/Commands/{sub}/Ext/CommandModule.bsl", "")]
    # Загальний макет: тіло в CommonTemplates/<Ім'я>/Ext/Template.*, без Templates/<Ім'я>/
    template_dir = f"{base}/Ext" if object_type == "ОбщийМакет" else f"{base}/Templates/{sub}/Ext"
    if kind == "Макет" and sub:
        return [(f"{template_dir}/Template.txt", "")]
    if kind == "СКД" and sub:
        return [(f"{template_dir}/Template.xml", dcs_note)]
    return []


def module_file(object_type: str, object_name: str, module_name: str) -> Tuple[Optional[str], str]:
    """Шлях модуля індексу у вивантаженні (як у /config/file/...) і примітка; (None, "") - не знайдено.
    Кеш скидається при зміні відбитка вивантаження."""
    try:
        fp = fingerprint()[1]
    except ConfigFilesError:
        return None, ""
    if _module_file_cache.get("fp") != fp:
        _module_file_cache.clear()
        _module_file_cache["fp"] = fp
    key = f"{object_type}\0{object_name}\0{module_name}"
    if key not in _module_file_cache:
        found: Tuple[Optional[str], str] = (None, "")
        for rel, note in _module_candidates(object_type or "", object_name or "", module_name or ""):
            try:
                if safe_path(rel).is_file():
                    found = (rel, note)
                    break
            except ConfigFilesError:
                break
        _module_file_cache[key] = found
    return _module_file_cache[key]


def module_file_line(object_type: str, object_name: str, module_name: str,
                     start: Optional[int] = None, end: Optional[int] = None) -> str:
    """Рядок відповіді «Файл: Documents/X/Ext/ObjectModule.bsl, рядки 10-50» або "" (вивантаження недоступне)."""
    rel, note = module_file(object_type, object_name, module_name)
    if not rel:
        return ""
    if note:
        return f"Файл: {rel} ({note})"
    lines = f", строки {start}-{end}" if start and end else (f", строка {start}" if start else "")
    return f"Файл: {rel}{lines}"


# ---------------------------------------------------------------- відбиток і manifest
# На Windows-томі в Docker кожна файлова операція коштує ~5 мс: обхід 2833 файлів - 15 с.
# Тому відбиток рахується з ConfigDumpInfo.xml (1С переписує його при кожному вивантаженні, у ньому
# версії всіх об'єктів) - одна операція stat на запит; повний обхід - лише коли відбиток змінився.
_lock = threading.Lock()
_fp_cache: Dict[str, Any] = {}
_manifest_cache: Dict[str, Any] = {}


def _scan_files(base: Path) -> List[Tuple[str, int, int]]:
    files = []
    for dirpath, _dirs, names in os.walk(base):
        for n in names:
            full = Path(dirpath) / n
            st = full.stat()
            files.append((full.relative_to(base).as_posix(), st.st_size, int(st.st_mtime)))
    files.sort()
    return files


def fingerprint() -> Tuple[str, str]:
    """(ім'я конфігурації, відбиток вивантаження)."""
    base = config_dir()
    info = base / "ConfigDumpInfo.xml"
    with _lock:
        if info.exists():
            st = info.stat()
            key = (str(base), st.st_mtime_ns, st.st_size)
            if _fp_cache.get("key") != key:
                _fp_cache.update(key=key, fp=hashlib.sha1(info.read_bytes()).hexdigest())
            return base.name, _fp_cache["fp"]
        # Без ConfigDumpInfo.xml (неповне вивантаження) - відбиток зі списку файлів, не частіше ніж раз на TTL
        if _fp_cache.get("key") != str(base) or time.time() - _fp_cache.get("time", 0) > CONFIG_MANIFEST_TTL:
            h = hashlib.sha1()
            for rel, size, mtime in _scan_files(base):
                h.update(f"{rel}\0{size}\0{mtime}\n".encode("utf-8"))
            _fp_cache.update(key=str(base), fp=h.hexdigest(), time=time.time())
        return base.name, _fp_cache["fp"]


def manifest() -> Dict[str, Any]:
    """Список файлів (шлях, розмір, mtime) для поточного відбитка."""
    name, fp = fingerprint()
    with _lock:
        c = _manifest_cache.get("m")
        if not c or c["fingerprint"] != fp:
            base = config_dir()
            files = _scan_files(base)
            c = {"config": name, "fingerprint": fp, "files": files, "total_size": sum(f[1] for f in files)}
            _manifest_cache["m"] = c
        return c


def manifest_json(prefix: Optional[str] = None, obj: Optional[str] = None, summary: bool = False) -> Dict[str, Any]:
    if summary:
        name, fp = fingerprint()
        return {"config": name, "fingerprint": fp}
    m = manifest()
    out = {"config": m["config"], "fingerprint": m["fingerprint"], "files_count": len(m["files"]),
           "total_size": m["total_size"]}
    prefixes = None
    if obj:
        out["object"], prefixes = object_paths(obj)
    elif prefix:
        prefixes = [prefix.replace("\\", "/").strip("/")]
    files = m["files"]
    if prefixes:
        prefixes = [p.lower() for p in prefixes]
        files = [f for f in files if any(f[0].lower() == p or f[0].lower().startswith(p + "/") for p in prefixes)]
    out["files"] = [{"path": r, "size": s, "mtime": t} for r, s, t in files]
    return out


# ---------------------------------------------------------------- zip
def _iter_files(rel_paths: List[str]):
    base = config_dir()
    for rel in rel_paths:
        p = safe_path(rel)
        if p.is_file():
            yield p, p.relative_to(base).as_posix()
        elif p.is_dir():
            for dirpath, _dirs, names in os.walk(p):
                for n in sorted(names):
                    full = Path(dirpath) / n
                    yield full, full.relative_to(base).as_posix()


def zip_bytes(rel_paths: List[str]) -> bytes:
    """Архів частини вивантаження в пам'яті (об'єкт - сотні КБ). Шляхи в архіві - від кореня вивантаження."""
    buf = io.BytesIO()
    with zipfile.ZipFile(buf, "w", zipfile.ZIP_DEFLATED, compresslevel=6) as z:
        for full, arc in _iter_files(rel_paths):
            z.write(full, arc)
    return buf.getvalue()


_zip_lock = threading.Lock()


def full_zip_path() -> Path:
    """Архів усього вивантаження на диску; перебудовується лише при зміні відбитка
    (на Windows-томі ~20-40 с, далі віддається готовий файл)."""
    name, fp = fingerprint()
    cache = Path(CONFIG_ZIP_CACHE_DIR)
    cache.mkdir(parents=True, exist_ok=True)
    target = cache / f"{name}-{fp[:16]}.zip"
    if target.exists():
        return target
    with _zip_lock:
        if target.exists():
            return target
        m = manifest()
        started = time.time()
        tmp = target.with_suffix(".tmp")
        # compresslevel=1: майже той самий розмір (14 МБ проти 12), але вдвічі менше CPU
        with zipfile.ZipFile(tmp, "w", zipfile.ZIP_DEFLATED, compresslevel=1) as z:
            base = config_dir()
            for rel, _size, _mtime in m["files"]:
                z.write(base / rel, rel)
        tmp.replace(target)
        for old in cache.glob(f"{m['config']}-*.zip"):
            if old != target:
                old.unlink(missing_ok=True)
        logger.info(f"Архів вивантаження {target.name}: {target.stat().st_size // 1024} КБ за {time.time() - started:.1f} с")
        return target
