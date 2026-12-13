"""Live finale signals from public headlines and order-book snapshots."""

from __future__ import annotations

import logging
import math
import re

from shared.messages import Signal
from trader.trader import MarketData

from team.tells import TellReader

logger = logging.getLogger("team.trader")
NEWS_EVENTS = {"NEWS", "NEWS_HEADLINE", "HEADLINE", "NEWS_TAPE", "NEWS_RELEASE"}
DESK_EVENTS = {"DESK_TELL", "DESK_SIGNAL", "TELL", "HOUSE_TELL"}
NEWS_ORDER_WINDOW = 3.0
NEWS_QUIET_WINDOW = 20.0
TELL_ORDER_WINDOW = 3.0
BOOK_MAX_AGE = 3.0
MAX_SHARES = 12
MAX_SHORT = 8
MAX_GROSS = 12_000.0
MIN_CASH = 20_000.0

COMPANIES = {
    "apple": "AAPL", "microsoft": "MSFT", "intel": "INTC", "nvidia": "NVDA",
    "tesla": "TSLA", "amazon": "AMZN", "alphabet": "GOOGL", "google": "GOOGL",
    "meta": "META", "netflix": "NFLX", "advanced micro devices": "AMD",
}
BULLISH = re.compile(
    r"\b(?:beat(?:s|ing)?|exceed(?:s|ed)?|upgrad(?:e[sd]?|ing)|"
    r"rais(?:e[sd]?|ing) (?:its )?(?:guidance|outlook|forecast)|"
    r"(?:guidance|outlook|forecast) (?:raised|increased)|"
    r"surges?|jumps?|stronger than expected|raises? dividend|record (?:profits?|sales|revenue)|"
    r"wins? (?:a |new |major )?contract|(?:above|tops?) expectations)\b"
)
BEARISH = re.compile(
    r"\b(?:miss(?:es|ed|ing)?|downgrad(?:e[sd]?|ing)|"
    r"(?:cuts?|lowers?|slash(?:es|ed)?) (?:its )?(?:guidance|outlook|forecast)|"
    r"(?:guidance|outlook|forecast) (?:cut|lowered|reduced)|"
    r"plunges?|slumps?|recalls?|fraud|bankruptcy|weaker than expected|cuts? dividend|"
    r"(?:below|falls? short of) expectations|profit warning|data breach)\b"
)
NEUTRAL = re.compile(
    r"\b(?:in line|in-line|as expected|meets? expectations|unchanged|"
    r"denies|no (?:change|plans?)|(?:did|does|will) not)\b"
)


def headline_side(headline: str) -> str | None:
    """Classify explicit financial language and abstain on mixed evidence."""
    headline = headline.casefold()
    if NEUTRAL.search(headline):
        return None
    positive = bool(BULLISH.search(headline))
    negative = bool(BEARISH.search(headline))
    if positive == negative:
        return None
    return "buy" if positive else "sell"


class FinaleMarket(MarketData):
    def __init__(self, clock):
        super().__init__()
        self.clock = clock
        self.updated = {}
        self.microprices = {}
        self.tells = TellReader()

    def update_trade(self, execution):
        super().update_trade(execution)
        self.tells.on_print(execution.symbol, execution.buyer_id, execution.seller_id,
                            execution.quantity, self.clock())

    def update_book(self, snapshot):
        super().update_book(snapshot)
        self.updated[snapshot.symbol] = self.clock()
        self.microprices[snapshot.symbol] = snapshot.microprice

    def desk_pressure(self, symbol):
        """Use signed depth imbalance, with microprice as corroboration."""
        imbalance = self.order_book_imbalance(symbol)
        bid, ask = self.best_bid(symbol), self.best_ask(symbol)
        micro = self.microprices.get(symbol, 0.0)
        if bid < micro < ask:
            return 0.7 * imbalance + 0.3 * (2 * (micro - bid) / (ask - bid) - 1)
        return imbalance


class FinaleStrategy:
    def __init__(self, symbols, session_caps=False, tell_model=False):
        self.symbols = symbols
        # BCP_SESSION_CAPS: MAX_SHARES and MAX_GROSS limit what this session has
        # added on top of `carried`, the positions held at its first decision.
        self.session_caps = session_caps
        # BCP_TELL_MODEL: trade the desk's tells and drop the depth-imbalance rule.
        self.tell_model = tell_model
        self.calls = {}
        self.carried = None
        self.news = {}
        self.desk = {}
        self.seen_news = set()
        self.last_desk = {}
        self.next_order = 0.0

    def new_session(self):
        self.clear_feed()
        self.carried = None
        self.seen_news.clear()

    def clear_feed(self):
        self.news.clear()
        self.desk.clear()
        self.calls.clear()

    def event(self, event, message, data, now):
        event = event.upper()
        if event not in NEWS_EVENTS and event not in DESK_EVENTS:
            return
        nested = data.get("headline")
        if isinstance(nested, dict):
            data = {**data, **nested}
        raw_symbol = data.get("symbol") or data.get("ticker")
        symbol = raw_symbol.upper().lstrip("$") if isinstance(raw_symbol, str) else None
        if event in DESK_EVENTS:
            if symbol in self.symbols:
                self.desk[symbol] = now + NEWS_ORDER_WINDOW
            return

        headline = next((data[key] for key in ("headline", "title", "text")
                         if isinstance(data.get(key), str)), message)
        if not isinstance(headline, str) or not headline.strip():
            return
        if symbol is None:
            tickers = set(re.findall(r"\b[A-Z]{2,5}\b", headline)) & self.symbols
            if not tickers:
                tickers = {ticker for name, ticker in COMPANIES.items()
                           if re.search(rf"\b{re.escape(name)}\b", headline.casefold())}
            if len(tickers) != 1:
                return
            symbol = tickers.pop()
        if symbol not in self.symbols:
            return
        key = symbol, " ".join(headline.casefold().split())
        if key in self.seen_news:
            return
        self.seen_news.add(key)
        side = headline_side(headline)
        self.news[symbol] = (now, side)
        logger.info("FINALE NEWS %s %s | %s", symbol, side or "ABSTAIN", headline)

    def select(self, market, portfolio, now, halted, ssr, seat_cap, team_cap):
        if self.tell_model and isinstance(market, FinaleMarket):
            for symbol, direction in market.tells.calls(now):
                if symbol in self.symbols:
                    self.calls[symbol] = now, "buy" if direction > 0 else "sell"
        if now < self.next_order or not portfolio.synced or not isinstance(market, FinaleMarket):
            return None
        if self.carried is None:
            self.carried = dict(portfolio.positions)
        for symbol, (received, side) in sorted(self.news.items(), key=lambda item: item[1][0]):
            if side and now - received <= NEWS_ORDER_WINDOW:
                signal = self._order(market, portfolio, now, symbol, side,
                                     halted, ssr, seat_cap, team_cap)
                if signal:
                    self.news[symbol] = (received, None)
                    return self._sent(signal, now, "NEWS")

        if self.tell_model:
            for symbol, (seen, side) in list(self.calls.items()):
                if now - seen > TELL_ORDER_WINDOW:
                    del self.calls[symbol]
                    continue
                signal = self._order(market, portfolio, now, symbol, side,
                                     halted, ssr, seat_cap, team_cap)
                if signal:
                    del self.calls[symbol]
                    return self._sent(signal, now, "MODEL")
            return None

        candidates = []
        for symbol in self.symbols:
            if symbol in self.news and now - self.news[symbol][0] < NEWS_QUIET_WINDOW:
                continue
            explicit = self.desk.get(symbol, 0.0) > now
            if not explicit and now - self.last_desk.get(symbol, -math.inf) < 5.0:
                continue
            if self._touch(market, now, symbol) is None:
                continue
            pressure = market.desk_pressure(symbol)
            if abs(pressure) >= (0.05 if explicit else 0.30):
                candidates.append((explicit, abs(pressure), symbol, "buy" if pressure > 0 else "sell"))
        for explicit, _, symbol, side in sorted(candidates, reverse=True):
            signal = self._order(market, portfolio, now, symbol, side,
                                 halted, ssr, seat_cap, team_cap)
            if signal:
                self.last_desk[symbol] = now
                self.desk.pop(symbol, None)
                return self._sent(signal, now, "TELL" if explicit else "BOOK")
        return None

    @staticmethod
    def _touch(market, now, symbol):
        if now - market.updated.get(symbol, -math.inf) > BOOK_MAX_AGE:
            return None
        bid, ask = market.best_bid(symbol), market.best_ask(symbol)
        if bid is None or ask is None or not (0 < bid <= ask < math.inf):
            return None
        if (ask - bid) / ask > 0.02:
            return None
        return bid, ask

    def _order(self, market, portfolio, now, symbol, side, halted, ssr, seat_cap, team_cap):
        touch = self._touch(market, now, symbol)
        if touch is None or symbol in halted:
            return None
        bid, ask = touch
        price = ask if side == "buy" else bid
        delta = 1 if side == "buy" else -1
        own = portfolio.positions.get(symbol, 0)
        position = own + delta
        team = own + (portfolio.teammates or {}).get(symbol, 0)
        base = self.carried or {} if self.session_caps else {}
        added = position - base.get(symbol, 0)
        if abs(team + delta) > team_cap or abs(added) > min(seat_cap, MAX_SHARES):
            return None
        if side == "sell" and position < 0 and (position < -MAX_SHORT or symbol in ssr):
            return None
        if not math.isfinite(portfolio.cash) or portfolio.cash - ask * 1.05 < MIN_CASH:
            return None

        gross = abs(added) * ask
        for held in portfolio.positions.keys() | base.keys():
            quantity = portfolio.positions.get(held, 0) - base.get(held, 0)
            if held == symbol or not quantity:
                continue
            other = self._touch(market, now, held)
            if other is None:
                return None
            gross += abs(quantity) * other[1]
        if gross > MAX_GROSS and abs(added) >= abs(added - delta):
            return None
        return Signal(symbol=symbol, side=side, price=price, quantity=1)

    def _sent(self, signal, now, source):
        self.next_order = now + (1.5 if source in ("BOOK", "TELL") else 0.6)
        logger.info("FINALE %s ORDER %s %d %s @ %.2f", source,
                    signal.side.upper(), signal.quantity, signal.symbol, signal.price)
        return signal
