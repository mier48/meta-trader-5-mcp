from mt5_mcp.portfolio import closed, exposure, stats


def test_group():
    d = dict(type=0, symbol="X", time=1, position_id=1, commission=-1)
    deals = [dict(d, entry=0), dict(d, entry=1, profit=10), dict(d, entry=1, profit=-2)]
    assert not closed(deals, {1})
    assert stats(closed(deals, set()))["net"] == 5
    assert (
        exposure([dict(d, volume=1)], [dict(d, volume_current=2, type=3)])["symbols"]["X"][
            "signed_lots"
        ]
        == -1
    )
