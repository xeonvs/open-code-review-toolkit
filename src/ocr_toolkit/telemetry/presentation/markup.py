"""Escaped HTML, tables and inline charts for the standalone report."""

import html
from typing import Any

from ..collection.facts import instant
from .labels import catalog

REPORT_CSS = """
:root{color-scheme:light;--ink:#202a38;--muted:#506070;--line:#d9e3ed;--fill:#edf4fa;--accent:#185d90}
*{box-sizing:border-box}body{margin:0;background:#f2f6fa;color:var(--ink);font:16px/1.55 system-ui,sans-serif}
main{max-width:1260px;margin:auto;padding:clamp(1rem,3vw,2.7rem)}h1{margin:0;font-size:clamp(2.3rem,5vw,3.6rem)}
h2{margin-top:0;font-size:1.55rem}h3{font-size:1.12rem}a{color:var(--accent)}p{max-width:75ch}
header{padding:1.8rem 0}nav{display:flex;gap:.6rem 1.2rem;flex-wrap:wrap;margin:1.4rem 0}
section{padding:clamp(1rem,3vw,2rem);margin:1.1rem 0;background:#fff;border:1px solid var(--line);border-radius:12px}
.num-grid,.charts{display:grid;grid-template-columns:repeat(auto-fit,minmax(min(100%,240px),1fr));gap:1rem}
.num-grid div{background:var(--fill);padding:1rem;border-radius:8px}.num-grid dt{color:var(--muted);font-size:.93rem}
.num-grid dd{margin:0;font-size:1.9rem;font-weight:700;font-variant-numeric:tabular-nums}
figure{margin:0;padding:1rem;border:1px solid var(--line);border-radius:8px;min-width:0}figcaption{font-weight:600;margin-bottom:.8rem}
.bar{display:grid;grid-template-columns:7.2rem minmax(1rem,1fr) minmax(3rem,auto);align-items:center;gap:.45rem;margin:.24rem 0;font-size:.86rem}
meter{display:block;width:100%;height:1.1rem;accent-color:var(--accent)}.bar span:last-child{text-align:right;font-variant-numeric:tabular-nums}
details{margin:.65rem 0;border:1px solid var(--line);border-radius:7px;padding:.4rem .7rem}summary{font-weight:600;cursor:pointer}
.table-wrap{overflow-x:auto}table{width:100%;border-collapse:collapse;font-size:.92rem}th,td{text-align:left;padding:.45rem .65rem;border-bottom:1px solid var(--line);vertical-align:top}
thead th{background:var(--fill)}td{overflow-wrap:anywhere;font-variant-numeric:tabular-nums}
th{overflow-wrap:normal;hyphens:auto}tbody th{width:44%}thead th{width:auto}
.muted,footer{color:var(--muted)}footer{margin-top:1.6rem}.archive{font-size:.84rem;color:var(--muted);font-weight:400}
"""


class _NumericText(str):
    """Keep the original number until a standalone table cell needs its key."""

    number: int | float

    def __new__(cls, text: str, number: int | float) -> "_NumericText":
        instance = super().__new__(cls, text)
        instance.number = number
        return instance


class ReportMarkup:
    """Render localized offline report values with escaping and optional anonymization."""

    def __init__(self, lang: str, *, anonymize: bool) -> None:
        self.lang = lang
        self.labels = catalog(lang)
        self.anonymous = anonymize

    def label(self, key: str) -> str:
        if "." in key:
            return " · ".join(self.label(part) for part in key.split("."))
        text = self.labels.get(key)
        return html.escape(text if text else key.replace("_", " ").capitalize())

    def decimal(self, value: float, places: int = 2) -> str:
        text = f"{value:,.{places}f}"
        return text.replace(",", "\u202f").replace(".", ",") if self.lang == "ru" else text

    def money(self, value: float | None) -> str:
        """Preserve the sign of a cache premium even below one cent."""

        if value is None:
            return "—"
        if value < 0:
            amount = self.decimal(-value) if value <= -0.01 else f"{-value:.3g}"
            if self.lang == "ru" and value > -0.01:
                amount = amount.replace(".", ",")
            return _NumericText("-$" + amount, value)
        prefix = "&lt; " if 0 < value < 0.01 else ""
        return _NumericText(prefix + "$" + self.decimal(0.01 if prefix else value), value)

    def price_capture(self, scope: dict[str, Any]) -> str:
        note = self.label("price_capture_" + scope["prices_at_status"])
        if scope["prices_at"] is not None:
            note = note.format(date=self.scalar(scope["prices_at"]))
        return f'<span class="price-capture">{note}</span>'

    def scalar(self, value: Any, *, field: str | None = None) -> str:
        if value is None:
            return "—"
        if type(value) is bool:
            return self.label("yes" if value else "no")
        if type(value) in (float, int) and field:
            if (
                field.endswith("_usd")
                or field == "estimated_cost_per_100_priced_successful_results"
            ):
                return self.money(value)
            if field.endswith("_seconds") or field == "opening_to_completion_median":
                return self.elapsed(value)
        if type(value) is int:
            grouped = f"{value:,}"
            return _NumericText(
                grouped.replace(",", "\u202f") if self.lang == "ru" else grouped, value
            )
        if type(value) is float:
            if field in {"pooled_delta", "project_equal_delta"}:
                return _NumericText(
                    self.decimal(value * 100, 1) + " " + self.label("percentage_points"), value
                )
            return _NumericText(self.decimal(value), value)
        if isinstance(value, str) and (moment := instant(value)):
            return moment.strftime("%Y-%m-%d %H:%M UTC")
        if self.anonymous and field in {"project", "person", "model"} and isinstance(value, str):
            _, _, index = value.rpartition(" ")
            if index.isascii() and index.isdecimal():
                return html.escape(self.labels[f"anonymous_{field}"].format(id=index))
        if (
            field in {"state", "access", "discovery", "role", "latest_outcome", "population"}
            and isinstance(value, str)
            and value in self.labels
        ):
            return self.label(value)
        return html.escape(str(value))

    def elapsed(self, seconds: int | float | None) -> str:
        if seconds is None:
            return "—"
        if seconds < 60:
            return f'<span data-sort="{seconds}">{self.decimal(seconds)} {self.label("ops_seconds")}</span>'
        value, unit = (
            (seconds / 86400, "unit_days")
            if seconds >= 86400
            else (
                (seconds / 3600, "unit_hours")
                if seconds >= 3600
                else (seconds / 60, "unit_minutes")
            )
        )
        return f'<span data-sort="{seconds}">{self.decimal(value, 1)} {self.label(unit)}</span>'

    def folded(self, title: str, body: str) -> str:
        return f"<details><summary>{title}</summary>{body}</details>"

    @staticmethod
    def cell(text: str) -> str:
        # Plain integers already sort numerically. Composite labels and nested
        # percentages retain their own semantics instead of inheriting a key.
        if isinstance(text, _NumericText) and str(text.number) != text:
            return f'<td><span data-sort="{html.escape(str(text.number))}">{text}</span></td>'
        return f"<td>{text}</td>"

    def table(self, headers: list[str], contents: list[list[str]]) -> str:
        heading = "".join(f'<th scope="col">{value}</th>' for value in headers)
        body = "".join(
            "<tr>" + "".join(self.cell(value) for value in row) + "</tr>" for row in contents
        )
        return f'<div class="table-wrap"><table><thead><tr>{heading}</tr></thead><tbody>{body}</tbody></table></div>'

    def value(self, value: Any, *, field: str | None = None) -> str:
        if isinstance(value, dict):
            if set(value) == {"numerator", "denominator", "value"}:
                if value["value"] is None:
                    return "—"
                return (
                    f'<span data-sort="{value["value"]}">{value["value"]:.1%} '
                    f"({self.scalar(value['numerator'])}/{self.scalar(value['denominator'])})</span>"
                )
            return self.mapping(value)
        if isinstance(value, list):
            if not value:
                return f'<p class="muted">{self.label("no_data")}</p>'
            if all(isinstance(item, dict) for item in value):
                keys = list(dict.fromkeys(key for item in value for key in item))
                if keys:
                    return self.table(
                        [self.label(key) for key in keys],
                        [[self.value(item.get(key), field=key) for key in keys] for item in value],
                    )
            return "<ul>" + "".join(f"<li>{self.scalar(item)}</li>" for item in value) + "</ul>"
        return self.scalar(value, field=field)

    def mapping(self, values: dict[str, Any]) -> str:
        if not values:
            return f'<p class="muted">{self.label("no_data")}</p>'
        literals, sections = [], []
        for key, value in values.items():
            label = self.label(key)
            nested = isinstance(value, (dict, list))
            ratio = isinstance(value, dict) and set(value) == {"numerator", "denominator", "value"}
            if nested and not ratio:
                sections.append(self.folded(label, self.value(value)))
            else:
                literals.append(
                    f'<tr><th scope="row">{label}</th><td>{self.value(value, field=key)}</td></tr>'
                )
        table = (
            f'<div class="table-wrap"><table><tbody>{"".join(literals)}</tbody></table></div>'
            if literals
            else ""
        )
        return table + "".join(sections)

    def panel(self, key: str, content: str) -> str:
        return f'<section id="{key}"><h2>{self.label(key)}</h2>{content}</section>'

    def note(self, key: str) -> str:
        return f'<p class="muted">{self.label(key)}</p>'

    def cards(self, values: dict[str, Any]) -> str:
        cards = "".join(
            f"<div><dt>{self.label(key)}</dt><dd>{self.value(value)}</dd></div>"
            for key, value in values.items()
        )
        return f'<dl class="num-grid">{cards}</dl>'

    def breakdown(self, key: str, values: dict[str, Any]) -> str:
        return f"<h3>{self.label(key)}</h3>" + (
            self.mapping(values) if values else self.note("no_data")
        )
