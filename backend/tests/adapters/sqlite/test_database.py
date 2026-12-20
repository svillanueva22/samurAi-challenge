from datetime import UTC, date, datetime, timedelta, timezone

import pytest

from src.adapters.sqlite.database import (
    from_db_date,
    from_db_datetime,
    to_db_date,
    to_db_datetime,
)


def test_to_db_datetime_when_value_has_offset_returns_utc_string():
    # 1. Arrange
    VALUE = datetime(2026, 10, 20, 8, 15, tzinfo=timezone(timedelta(hours=-4)))
    EXPECTED = "2026-10-20T12:15:00.000000Z"

    # 2. Act
    result = to_db_datetime(VALUE)

    # 3. Assert
    assert result == EXPECTED


def test_to_db_datetime_when_value_is_naive_raises_value_error():
    # 1. Arrange
    VALUE = datetime(2026, 10, 20, 8, 15)

    # 2. Act / 3. Assert
    with pytest.raises(ValueError, match="zona horaria"):
        to_db_datetime(VALUE)


def test_from_db_datetime_when_value_has_stored_format_returns_utc_datetime():
    # 1. Arrange
    VALUE = "2026-10-20T12:15:00.129000Z"
    EXPECTED = datetime(2026, 10, 20, 12, 15, 0, 129000, tzinfo=UTC)

    # 2. Act
    result = from_db_datetime(VALUE)

    # 3. Assert
    assert result == EXPECTED
    assert result.tzinfo == UTC


def test_to_db_date_when_value_is_a_date_returns_iso_day():
    # 1. Arrange
    VALUE = date(2026, 10, 21)
    EXPECTED = "2026-10-21"

    # 2. Act
    result = to_db_date(VALUE)

    # 3. Assert
    assert result == EXPECTED


def test_to_db_date_when_value_is_a_datetime_raises_type_error():
    # 1. Arrange
    VALUE = datetime(2026, 10, 21, 8, 15, tzinfo=UTC)

    # 2. Act / 3. Assert
    with pytest.raises(TypeError):
        to_db_date(VALUE)


def test_from_db_date_when_value_has_stored_format_returns_date():
    # 1. Arrange
    VALUE = "2026-10-21"
    EXPECTED = date(2026, 10, 21)

    # 2. Act
    result = from_db_date(VALUE)

    # 3. Assert
    assert result == EXPECTED
    assert type(result) is date
