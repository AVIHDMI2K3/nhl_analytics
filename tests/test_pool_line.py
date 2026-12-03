"""Tests for compare_view.pool_line, the minimum minutes a percentile table's ranking pool asks for."""

import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parents[1] / "app"))

import compare_view  # noqa: E402
import pandas as pd  # noqa: E402


def test_the_line_is_the_tables_own_minimum():
    table = pd.DataFrame({"player_id": [1, 2], "pool_minutes": [207.2, 207.2]})
    assert compare_view.pool_line(table) == 207.2


def test_a_table_without_the_column_or_rows_uses_the_default():
    assert compare_view.pool_line(pd.DataFrame({"player_id": [1]})) == 600.0
    assert compare_view.pool_line(pd.DataFrame({"player_id": [1]}), 123) == 123.0
    assert compare_view.pool_line(pd.DataFrame({"pool_minutes": []})) == 600.0
    assert compare_view.pool_line(pd.DataFrame({"pool_minutes": [None]})) == 600.0
