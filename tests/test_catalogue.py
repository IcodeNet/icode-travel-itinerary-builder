"""The fictional catalogue loads, and its data follows the money and season rules."""

import pytest
from pydantic import ValidationError

from itinerary_builder.catalogue import Catalogue, Season


def test_catalogue_has_about_thirty_products_on_three_islands(catalogue):
    assert len(catalogue.products) == 30
    assert catalogue.islands == ["Kyranos", "Melidra", "Pelora"]
    assert {p.kind for p in catalogue.products} == {"stay", "transfer", "excursion"}


def test_every_island_has_a_stay_a_transfer_and_excursions(catalogue):
    for island in catalogue.islands:
        for kind in ("stay", "transfer", "excursion"):
            assert catalogue.on_island(island, kind), (island, kind)


def test_prices_are_whole_pence(catalogue):
    for product in catalogue.products:
        assert isinstance(product.price_pence, int) and product.price_pence > 0
        assert product.child_price_pence is None or isinstance(product.child_price_pence, int)


def test_a_price_written_as_pounds_is_refused(catalogue):
    data = catalogue.model_dump()
    data["products"][0]["price_pence"] = 95.00
    with pytest.raises(ValidationError):
        Catalogue.model_validate(data)


def test_duplicate_ids_are_refused(catalogue):
    data = catalogue.model_dump()
    data["products"][1]["id"] = data["products"][0]["id"]
    with pytest.raises(ValidationError):
        Catalogue.model_validate(data)


def test_season_covers_whole_trip_only():
    from datetime import date

    season = Season(start="05-01", end="09-30")
    assert season.covers(date(2027, 5, 1), date(2027, 9, 30))
    assert not season.covers(date(2027, 9, 25), date(2027, 10, 2))
    assert not season.covers(date(2027, 4, 28), date(2027, 5, 5))
    assert season.describe() == "1 May to 30 September"
