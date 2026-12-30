from datetime import date

import pytest

from scripts.backfill_inventory_lots import LOT_SLOTS, lot_dates

AS_OF = date(2026, 12, 30)


@pytest.mark.parametrize("months", [None, 3, 6, 12, 36, 120])
def test_lot_dates_get_newer_as_slot_increases(months):
    for product_id in range(1, 61):
        lots = [lot_dates(product_id, slot, AS_OF, months) for slot in range(LOT_SLOTS)]
        received, manufactured, expires = zip(*lots)
        dated = [received] if months is None else [received, manufactured, expires]
        for values in dated:
            assert all(older < newer for older, newer in zip(values, values[1:]))
        if months is None:
            assert set(manufactured) == set(expires) == {None}
