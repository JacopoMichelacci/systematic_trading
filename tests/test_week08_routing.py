"""Exercise the team's Week 8 signal to venue assignment."""
from types import SimpleNamespace

from team.trader import MyTrader, _SeatPortfolio, _Week08Market


def test_link_followers_route_on_price_and_fee(tmp_path, monkeypatch):
    monkeypatch.setenv("BCP_WEEK08_ROUTER", str(tmp_path))
    clock = [100.0]
    connections = {}
    for venue, fee in (("house", 0.02), ("8767", 0.001), ("8769", 0.002)):
        monkeypatch.setenv("BCP_VENUE", venue)
        owner = MyTrader()
        owner.on_scenario({"week": 8, "position_limit": 1000})
        owner.taker_fee = fee
        owner._now = lambda: clock[0]
        portfolio = _SeatPortfolio()
        portfolio.synced = True
        portfolio.cash = 250_000
        connections[venue] = owner, _Week08Market(owner), portfolio

    def book(venue, symbol, bid, ask, mark):
        connections[venue][1].update_book(SimpleNamespace(
            symbol=symbol, bids=[[bid, 10]], asks=[[ask, 10]],
            mid_price=(bid + ask) / 2, spread=ask - bid, ref_price=mark,
        ))

    def tick(venue):
        owner, market, portfolio = connections[venue]
        return owner.on_tick(market, portfolio)

    for venue, ask, bid in (("house", 99, 98), ("8767", 100, 99), ("8769", 101, 100)):
        book(venue, "GOOGL", bid, ask, 100)
        book(venue, "TSLA", bid, ask, 100)

    book("house", "AMD", 99, 101, 100)
    book("house", "MSFT", 99, 101, 100)
    assert tick("8767") is None
    assert tick("8769") is None

    clock[0] += 0.5
    book("house", "AMD", 99, 101, 100.2)
    book("house", "MSFT", 99, 101, 100.2)
    assert tick("house") is None
    buy = tick("8767")
    sell = tick("8769")
    assert (buy.symbol, buy.side, buy.price) == ("GOOGL", "buy", 100)
    assert (sell.symbol, sell.side, sell.price) == ("TSLA", "sell", 100)
    assert tick("8767") is None
    assert tick("8769") is None

    clock[0] += 2.0
    book("house", "AMD", 99, 101, 100.2)
    clock[0] += 0.5
    book("house", "AMD", 99, 101, 100.4)
    assert tick("house") is None
    assert tick("8767") is None


def test_luna_open_event_sends_subscription(monkeypatch):
    import asyncio

    from shared.messages import IPOSubscribe, SessionEvent
    from team.trader import _SeatBot

    monkeypatch.delenv("BCP_WEEK08_ROUTER", raising=False)
    owner = MyTrader()
    owner.on_scenario({"week": 8, "position_limit": 1000})
    bot = _SeatBot(owner)
    sent = []

    async def send(msg):
        sent.append(msg)

    monkeypatch.setattr(bot, "_send", send)
    asyncio.run(bot._on_session_event(SessionEvent(
        event="IPO_OPEN", message="LUNA bookbuild open",
        data={"symbol": "LUNA", "offer_range": [45, 52], "shares": 3000},
    )))
    assert len(sent) == 1
    assert isinstance(sent[0], IPOSubscribe)
    assert (sent[0].symbol, sent[0].max_price, sent[0].quantity) == ("LUNA", 52, 100)
