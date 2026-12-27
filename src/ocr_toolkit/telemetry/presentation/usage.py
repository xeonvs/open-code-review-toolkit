"""Render comparable spend and workload-normalized usage with readable chart values."""

from collections import defaultdict
from datetime import date
from statistics import median
from typing import Any

from .chart import dot_strip
from .markup import ReportMarkup


def _model(ui: ReportMarkup, name: str) -> str:
    """Use the report alias and translate the unknown model bucket."""
    if name == "unknown":
        return ui.label("unknown")
    if name == "Operator price":
        return ui.label("operator_price")
    if name.startswith("Configuration price "):
        return ui.label("configuration_price").format(id=ui.scalar(name.split()[-1]))
    return ui.scalar(name, field="model")


def _dates(ui: ReportMarkup, value: str) -> str:
    """Keep unknown publication dates visible in the daily comparison."""
    return ui.label("unknown") if value == "unknown" else ui.scalar(value)


def _price(ui: ReportMarkup, amount: float) -> str:
    """Show positive sub-cent chart values on their own scale."""
    return "$" + ui.scalar(f"{amount:.6g}") if 0 < amount < 0.01 else ui.money(amount)


def _daily_columns(ui: ReportMarkup, daily: list[dict[str, Any]], labels: list[str]) -> str:
    """Stack model prices per day on one scale and retain a table of exact buckets."""
    days: dict[str, dict[str, float]] = defaultdict(dict)
    for row in daily:
        days[row["date"]][row["model"]] = row["estimated_usd"]
    dated = [
        (date.fromisoformat(day), values)
        for day, values in sorted(days.items())
        if day != "unknown"
    ]
    first, last = (dated[0][0], dated[-1][0]) if dated else (None, None)
    high = max((sum(values.values()) for _, values in dated), default=0.0)
    rectangles = []
    if first is not None and last is not None:
        step = 640 / ((last - first).days + 1)
        for day, values in dated:
            x = ((day - first).days + 0.12) * step
            bottom = 98.0
            for color, name in enumerate(labels):
                if (value := values.get(name, 0)) > 0:
                    height = 94 * value / high
                    bottom -= height
                    rectangles.append(
                        f'<rect class="plot-mark tone-{color % 8}" x="{x:.3f}" y="{bottom:.3f}" '
                        f'width="{step * 0.76:.3f}" height="{height:.3f}">'
                        f"<title>{day.isoformat()} · {_model(ui, name)} · {_price(ui, value)}</title>"
                        "</rect>"
                    )
    table = ui.table(
        [ui.label("date"), *(_model(ui, name) for name in labels)],
        [
            [
                _dates(ui, day),
                *(_price(ui, values[name]) if name in values else "—" for name in labels),
            ]
            for day, values in sorted(days.items())
        ],
    )
    plot = (
        f'<svg class="cost-columns" aria-hidden="true" viewBox="0 0 640 100" preserveAspectRatio="none">'
        f'{"".join(rectangles)}</svg><div class="plot-axis"><span>{first.isoformat()}</span>'
        f"<span>{_price(ui, high)}</span><span>{last.isoformat()}</span></div>"
        if first is not None and last is not None
        else ""
    )
    undated = (
        ui.note("cost_undated").format(amount=_price(ui, sum(days["unknown"].values())))
        if "unknown" in days
        else ""
    )
    return (
        f"<figure><figcaption>{ui.label('daily_cost_by_model')}</figcaption>"
        + plot
        + undated
        + ui.folded(ui.label("chart_data"), table)
        + "</figure>"
    )


def spend_charts(ui: ReportMarkup, comparison: dict[str, Any]) -> str:
    """Compare daily stacks and individual prices on the same stated basis."""
    daily, reviews = comparison["daily"], comparison["reviews"]
    if not reviews:
        return ui.note("no_data")
    models = sorted({item["model"] for item in reviews})
    colors = {name: index for index, name in enumerate(models)}
    prices = [item["usd"] for item in reviews]
    positive = [price for price in prices if price > 0]
    middle = median(prices)
    lower = [*positive, middle] if middle > 0 else positive
    low, high = (min(lower), max(positive)) if positive else (1.0, 1.0)
    points = [
        (
            item["usd"],
            colors[item["model"]],
            f"{_model(ui, item['model'])} · {_price(ui, item['usd'])}",
        )
        for item in reviews
    ]
    legend = " ".join(
        f'<span><i class="swatch tone-{index % 8}"></i>{_model(ui, model)}</span>'
        for index, model in enumerate(models)
    )
    table = ui.table(
        [ui.label("model"), ui.label("estimated_usd")],
        [[_model(ui, row["model"]), _price(ui, row["usd"])] for row in reviews],
    )
    basis = ui.label("price_basis_" + comparison["basis"])
    return (
        f'<p class="muted">{basis} · {ui.money(comparison["total_usd"])}</p>'
        f'<div class="cost-models">{legend}</div>'
        + _daily_columns(ui, daily, models)
        + f"<figure><figcaption>{ui.label('cost_per_review_log')}</figcaption>"
        + dot_strip(points, (low, high), marker=middle, logarithmic=True)
        + f'<div class="plot-axis"><span>{ui.label("ops_median")} {_price(ui, middle)}</span>'
        + (f"<span>{_price(ui, low)} &ndash; {_price(ui, high)}</span>" if positive else "")
        + (f"<span>{ui.label('cost_zero_lane')}</span>" if len(positive) != len(prices) else "")
        + "</div>"
        + ui.folded(ui.label("chart_data"), table)
        + "</figure>"
    )


def _compared_version(ui: ReportMarkup, row: dict[str, Any]) -> str:
    """Render a ratio, its interval and an explicit directional result when supported."""
    comparison = row["comparison"]
    if comparison is None:
        return "—"
    first, last = map(ui.scalar, comparison["interval90"])
    reference = comparison["reference"]
    return (
        f"{ui.scalar(comparison['ratio'])}&times; ({first}&ndash;{last}) · "
        f"{ui.scalar(reference['toolkit'])} / {ui.scalar(reference['ocr'])} · "
        + ui.label("version_" + (comparison["direction"] or "inconclusive"))
    )


def version_charts(ui: ReportMarkup, observed: dict[str, Any], comparison: dict[str, Any]) -> str:
    """Render version comparisons, coverage and byte counts with no review identities."""
    result = ui.note("version_method").format(files=ui.scalar(observed["reference_files"]))
    result += ui.note("version_included").format(count=ui.scalar(observed["included"]))
    if observed["excluded"]:
        result += ui.folded(
            ui.label("version_exclusions"),
            ui.mapping({"version_" + key: value for key, value in observed["excluded"].items()}),
        )
    columns = (
        "version_pair",
        "version_reviews",
        "version_mrs",
        "tokens",
        "version_interval",
        "version_calls",
        "version_input_per_call",
        "version_ratio",
    )
    for cohort in observed["models"]:
        versions = cohort["versions"]
        rows = []
        samples = [value for row in versions for value in row["sample_tokens"]]
        domain = (min(samples), max(samples)) if samples else (0.0, 0.0)
        for row in versions:
            pair = f"{ui.scalar(row['toolkit'])} / {ui.scalar(row['ocr'])}"
            dots = [(value, 0, ui.scalar(round(value))) for value in row["sample_tokens"]]
            interval = row["interval90"]
            rows.append(
                [
                    pair,
                    ui.scalar(row["reviews"]),
                    ui.scalar(row["merge_requests"]),
                    ui.scalar(round(row["tokens"]))
                    if row["tokens"] is not None
                    else ui.label("version_insufficient"),
                    " &ndash; ".join(ui.scalar(round(value)) for value in interval)
                    if interval
                    else "—",
                    ui.scalar(row["tool_calls"]),
                    ui.scalar(row["mean_input_per_call"]),
                    _compared_version(ui, row),
                ]
            )
            if dots:
                result += (
                    f"<h4>{_model(ui, cohort['model'])} · {pair}</h4>"
                    + dot_strip(dots, domain)
                    + f'<p class="plot-axis"><span>{ui.scalar(round(domain[0]))}</span>'
                    f"<span>{ui.scalar(round(domain[1]))}</span></p>"
                    + ui.folded(
                        ui.label("chart_data"),
                        ui.table([ui.label("tokens")], [[label] for _, _, label in dots]),
                    )
                )
        result += f"<h4>{_model(ui, cohort['model'])}</h4>" + ui.table(
            [ui.label(key) for key in columns], rows
        )
    sizes = [
        {"toolkit": group["toolkit"], "ocr": group["ocr"], **sample}
        for group in observed["input_sizes"]
        for sample in group["samples"]
    ]
    if sizes:
        result += ui.folded(ui.label("version_input_sizes"), ui.value(sizes))
    if comparison.get("versions"):
        result += ui.folded(
            ui.label("version_price"),
            f"<p>{ui.label('price_basis_' + comparison['basis'])}</p>"
            + ui.value(comparison["versions"]),
        )
    return result
