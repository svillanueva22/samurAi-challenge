import pytest

from src.shared.pagination import Page, build_link_header, last_page

PATH = "/orders"
PAGE_SIZE = 50


def test_last_page_when_there_are_no_results_returns_one():
    # 1. Arrange
    TOTAL = 0

    # 2. Act
    result = last_page(TOTAL, PAGE_SIZE)

    # 3. Assert
    assert result == 1


def test_last_page_when_total_is_a_multiple_of_page_size_returns_exact_quotient():
    # 1. Arrange
    TOTAL = PAGE_SIZE * 2

    # 2. Act
    result = last_page(TOTAL, PAGE_SIZE)

    # 3. Assert
    assert result == 2


def test_last_page_when_total_has_remainder_returns_rounded_up_page():
    # 1. Arrange
    TOTAL = 342

    # 2. Act
    result = last_page(TOTAL, PAGE_SIZE)

    # 3. Assert
    assert result == 7


def test_build_link_header_when_page_is_in_the_middle_returns_all_four_links():
    # 1. Arrange
    QUERY = [("status", "confirmed"), ("page", "2"), ("page_size", str(PAGE_SIZE))]
    PAGE = Page[int](items=[], total=342, page=2, page_size=PAGE_SIZE)
    EXPECTED = (
        '</orders?status=confirmed&page=1&page_size=50>; rel="first", '
        '</orders?status=confirmed&page=1&page_size=50>; rel="prev", '
        '</orders?status=confirmed&page=3&page_size=50>; rel="next", '
        '</orders?status=confirmed&page=7&page_size=50>; rel="last"'
    )

    # 2. Act
    result = build_link_header(PATH, QUERY, PAGE)

    # 3. Assert
    assert result == EXPECTED


def test_build_link_header_when_page_is_the_first_returns_links_without_prev():
    # 1. Arrange
    QUERY = [("page", "1"), ("page_size", str(PAGE_SIZE))]
    PAGE = Page[int](items=[], total=120, page=1, page_size=PAGE_SIZE)
    EXPECTED = (
        '</orders?page=1&page_size=50>; rel="first", '
        '</orders?page=2&page_size=50>; rel="next", '
        '</orders?page=3&page_size=50>; rel="last"'
    )

    # 2. Act
    result = build_link_header(PATH, QUERY, PAGE)

    # 3. Assert
    assert result == EXPECTED


def test_build_link_header_when_page_is_the_last_returns_links_without_next():
    # 1. Arrange
    QUERY = [("page", "3"), ("page_size", str(PAGE_SIZE))]
    PAGE = Page[int](items=[], total=120, page=3, page_size=PAGE_SIZE)
    EXPECTED = (
        '</orders?page=1&page_size=50>; rel="first", '
        '</orders?page=2&page_size=50>; rel="prev", '
        '</orders?page=3&page_size=50>; rel="last"'
    )

    # 2. Act
    result = build_link_header(PATH, QUERY, PAGE)

    # 3. Assert
    assert result == EXPECTED


def test_build_link_header_when_there_are_no_results_returns_first_and_last_on_page_one():
    # 1. Arrange
    QUERY = [("status", "cancelled")]
    PAGE = Page[int](items=[], total=0, page=1, page_size=PAGE_SIZE)
    EXPECTED = (
        '</orders?status=cancelled&page=1&page_size=50>; rel="first", '
        '</orders?status=cancelled&page=1&page_size=50>; rel="last"'
    )

    # 2. Act
    result = build_link_header(PATH, QUERY, PAGE)

    # 3. Assert
    assert result == EXPECTED


def test_build_link_header_when_query_has_several_filters_returns_links_keeping_them():
    # 1. Arrange
    QUERY = [
        ("page_size", str(PAGE_SIZE)),
        ("status", "paid"),
        ("page", "1"),
        ("logistic_type", "self_service"),
    ]
    PAGE = Page[int](items=[], total=10, page=1, page_size=PAGE_SIZE)
    EXPECTED = (
        '</orders?status=paid&logistic_type=self_service&page=1&page_size=50>; rel="first", '
        '</orders?status=paid&logistic_type=self_service&page=1&page_size=50>; rel="last"'
    )

    # 2. Act
    result = build_link_header(PATH, QUERY, PAGE)

    # 3. Assert
    assert result == EXPECTED


def test_build_link_header_when_page_is_after_the_last_raises_value_error():
    # 1. Arrange
    QUERY = [("page", "4")]
    PAGE = Page[int](items=[], total=120, page=4, page_size=PAGE_SIZE)

    # 2. Act / 3. Assert
    with pytest.raises(ValueError, match="posterior a la última"):
        build_link_header(PATH, QUERY, PAGE)
