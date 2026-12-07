from dataclasses import dataclass, field
from datetime import date
from typing import Dict, List, Optional, Tuple


@dataclass(frozen=True)
class Finding:
    file: str
    where: str
    check_id: str
    severity: str
    message: str


@dataclass(frozen=True)
class Row:
    number: int
    day: date
    cells: Dict[str, Optional[str]]


@dataclass
class Table:
    name: str
    layout: str
    tenors: Tuple[str, ...]
    rows: List[Row] = field(default_factory=list)


@dataclass
class Report:
    findings: List[Finding] = field(default_factory=list)
    files: int = 0
    rows: int = 0

    @property
    def has_error(self) -> bool:
        return any(f.severity == 'error' for f in self.findings)

    def count(self, severity: str) -> int:
        return sum(f.severity == severity for f in self.findings)
