"""Network measurement intervals and nearby contacts at the publication boundary."""

import pytest

from ocr_toolkit.context.code_text import TextSink
from ocr_toolkit.context.contracts import TextBudgets
from ocr_toolkit.context.dlp import check_text

_BUDGETS = TextBudgets(4000, 16000, 100)
_ROW = "[ 5] 0.00-1.00 sec 12.5 MBytes 104.9 Mbits/sec 0 128 KBytes"
_TRANSCRIPT = (
    "Connecting to host 192.0.2.1, port 5201\n"
    "[ 5] local 192.0.2.2 port 5201 connected to 198.51.100.8 port 5201\n"
    "[ 5] TX interval transfer bitrate retransmits window\n" + _ROW
)


@pytest.mark.parametrize("sink", [TextSink.PROSE, TextSink.LITERAL_CODE])
@pytest.mark.parametrize(
    "text",
    [
        _ROW,
        _ROW.removeprefix("[ 5] "),
        _TRANSCRIPT,
        _TRANSCRIPT + "\nRun complete.",
        "Packet capture 0.000-30.000 ms 2048 bytes 0.20 ms",
        "Transfer 0.00 - 1.00 s 32 KiB 260 kbit/s",
    ],
)
def test_elapsed_interval_is_admitted_with_its_measurement_units(sink, text):
    """Allow typed ranges in several measurement formats regardless of tool name."""
    result = check_text(text, budgets=_BUDGETS, publication=True, sink=sink, enabled=True)
    assert result.admitted


@pytest.mark.parametrize("sink", [TextSink.PROSE, TextSink.LITERAL_CODE])
@pytest.mark.parametrize(
    "text",
    [
        _ROW.replace("0.00-1.00", "1.00-0.00"),
        _ROW.replace("Mbits/sec", "unknown"),
        "phone: " + _ROW,
        "phone:" + _ROW,
        "phone: " + _ROW.removeprefix("[ 5] "),
        _ROW.replace("[ 5]", "[telephone]"),
        _ROW + " Call +1 202 555 0142",
        "Contact +1 202 555 0142\n" + _TRANSCRIPT,
        _TRANSCRIPT + "\nPASSWORD=synthetic-value",
    ],
)
def test_elapsed_interval_does_not_clear_contacts_or_arbitrary_numeric_ranges(sink, text):
    """Keep malformed rows, explicit contacts and nearby secrets subject to DLP."""
    result = check_text(text, budgets=_BUDGETS, publication=True, sink=sink, enabled=True)
    assert not result.admitted and result.reason in {"pii", "secret"}
