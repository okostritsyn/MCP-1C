# -*- coding: utf-8 -*-
"""Имена таблиц базы 1С - одно определение для разбора SQL (sql_text, sql_structure) и структуры хранения.

Таблица 1С: префикс вида объекта, необязательный суффикс служебной таблицы, номер; у табличной части и
некоторых служебных таблиц - ещё части `_VT123`:
  _InfoRg326, _Reference21_VT203, _AccumRg10 / _AccumRgT12 (итоги) / _AccumRgTn13 (итоги оборотов) /
  _AccumRgOpt14, _InfoRgSL15 / _InfoRgSF16 (срезы), _ReferenceChngR17 (регистрация изменений),
  _AccRgED18, _AccRgAT019, _ExtDim20, _RefSInf21, _ScheduledJobs22...
Не таблицы 1С: _Fld338 (колонка), _CommonSettings, _YearOffset (служебные без номера).
"""
import re
from typing import Optional

_KINDS = ("InfoRg|AccumRg|AccRg|CRg|Document|DocumentJournal|Reference|RefSInf|Enum|Chrc|Acc|CKinds|Node|BPr|"
          "BPrPoints|Task|Const|Seq|ExtDim|ScheduledJobs")
# Префикс вида + буквы служебного суффикса (T, Tn, SL, SF, ChngR, Opt, ED, AT...) + номер
_HEAD = rf"_(?:{_KINDS})[A-Za-z]*\d+"
TABLE_1C_HEAD_RE = re.compile(rf"^{_HEAD}", re.IGNORECASE)
TABLE_1C_RE = re.compile(rf"^{_HEAD}(?:_[A-Za-z]+\d+)*$", re.IGNORECASE)


def is_1c_table(name: str) -> bool:
    """Имя целиком - таблица 1С (_AccumRgT123, _Reference21_VT203)."""
    return bool(TABLE_1C_RE.match(name or ""))


def table_1c_head(name: str) -> Optional[str]:
    """Таблица 1С в начале имени: _InfoRg1725_X -> _InfoRg1725 (пользовательская таблица / представление с
    именем таблицы 1С); не таблица 1С -> None."""
    m = TABLE_1C_HEAD_RE.match(name or "")
    return m.group(0) if m else None
