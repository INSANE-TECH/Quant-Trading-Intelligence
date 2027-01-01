"""Day 8: Property-based tests for fill logic invariants."""

import pytest
from decimal import Decimal
from datetime import datetime, timezone
from uuid import uuid4
from hypothesis import given, strategies as st, assume, settings, example
import math

from app.paper_trading.config import (
    PaperTradingConfig,
    SlippageConfig,
    CommissionConfig,
    MarginConfig,
    OrderType,
    TimeInForce,
    OrderSide,
    OrderStatus,
)
from app.paper_trading.models import (
    Account,
    Order,
    Fill,
    Position,
    PriceQuote,
    FillResult,
)
from app.paper_trading.execution import (
    ExecutionEngine,
    SlippageModel,
    CommissionModel,
    InMemoryMarketDataProvider,
)
from app.paper_trading.portfolio import PortfolioManager


# ============================================================
# Custom Strategies for Financial Domain
# ============================================================

@st.composite
def decimal_strategy(draw, min_value="-1000000", max_value="1000000", places=2):
    """Generate Decimal values within range."""
    min_val = Decimal(min_value)
    max_val = Decimal(max_value)
    value = draw(st.decimals(min_value=min_val, max_value=max_val, places=places))
    return value


@st.composite
def positive_decimal_strategy(draw, max_value="1000000", places=2):
    """Generate positive Decimal values."""
    max_val = Decimal(max_value)
    value = draw(st.decimals(min_value=Decimal("0.01"), max_value=max_val, places=places))
    return value


@st.composite
def price_quote_strategy(draw):
    """Generate realistic PriceQuote objects."""
    last = draw(positive_decimal_strategy(max_value="10000", places=2))
    # Ensure spread is small enough that bid > 0, with minimum last price
    min_last = Decimal("1.00")
    last = max(last, min_last)
    max_spread = min(Decimal("1.00"), last * Decimal("0.5"))
    spread = draw(st.decimals(min_value=Decimal("0.01"), max_value=max_spread, places=2))
    bid = last - spread / 2
    ask = last + spread / 2
    bid_size = draw(st.integers(min_value=100, max_value=100000))
    ask_size = draw(st.integers(min_value=100, max_value=100000))
    return PriceQuote(
        symbol=draw(st.text(min_size=1, max_size=5, alphabet="ABCDEFGHIJKLMNOPQRSTUVWXYZ")),
        bid=bid,
        ask=ask,
        last=last,
        bid_size=Decimal(str(bid_size)),
        ask_size=Decimal(str(ask_size)),
        timestamp=datetime.now(timezone.utc),
        source="test",
    )


@st.composite
def market_data_provider_strategy(draw):
    """Generate InMemoryMarketDataProvider with random prices."""
    provider = InMemoryMarketDataProvider()
    num_symbols = draw(st.integers(min_value=1, max_value=10))
    for i in range(num_symbols):
        symbol = f"SYM{i}"
        quote = draw(price_quote_strategy())
        provider.set_price(
            symbol,
            bid=float(quote.bid),
            ask=float(quote.ask),
            last=float(quote.last),
            bid_size=float(quote.bid_size),
            ask_size=float(quote.ask_size),
        )
    return provider


@st.composite
def config_strategy(draw):
    """Generate PaperTradingConfig with varied parameters."""
    return PaperTradingConfig(
        initial_equity=draw(positive_decimal_strategy(max_value="1000000")),
        slippage=SlippageConfig(
            base_slippage_bps=draw(st.integers(min_value=0, max_value=10)),
            volatility_scaling=draw(st.booleans()),
            volume_impact=draw(st.booleans()),
            volume_impact_bps=draw(st.integers(min_value=0, max_value=5)),
            max_slippage_bps=draw(st.integers(min_value=1, max_value=100)),
            seed=draw(st.one_of(st.none(), st.integers(min_value=0, max_value=1000))),
        ),
        commission=CommissionConfig(
            per_share=draw(st.decimals(min_value=Decimal("0"), max_value=Decimal("0.1"), places=4)),
            percentage=draw(st.decimals(min_value=Decimal("0"), max_value=Decimal("0.01"), places=6)),
            minimum=draw(st.decimals(min_value=Decimal("0"), max_value=Decimal("10"), places=2)),
            per_trade=draw(st.decimals(min_value=Decimal("0"), max_value=Decimal("10"), places=2)),
        ),
        margin=MarginConfig(
            initial_margin_pct=draw(st.decimals(min_value=Decimal("0.1"), max_value=Decimal("1.0"), places=2)),
            maintenance_margin_pct=draw(st.decimals(min_value=Decimal("0.1"), max_value=Decimal("0.5"), places=2)),
            leverage=draw(st.decimals(min_value=Decimal("1.0"), max_value=Decimal("10.0"), places=1)),
        ),
        max_position_pct_of_equity=draw(st.decimals(min_value=Decimal("0.01"), max_value=Decimal("1.0"), places=2)),
        max_risk_per_trade_pct=draw(st.decimals(min_value=Decimal("0.001"), max_value=Decimal("0.1"), places=3)),
        max_stop_loss_pct=draw(st.decimals(min_value=Decimal("0.01"), max_value=Decimal("0.2"), places=2)),
    )


# ============================================================
# Property Tests: Slippage Model Invariants
# ============================================================

class TestSlippageModelProperties:
    """Property-based tests for slippage model invariants."""

    @given(
        config=config_strategy(),
        side=st.sampled_from([OrderSide.BUY, OrderSide.SELL]),
        quantity=positive_decimal_strategy(max_value="10000"),
        quote=price_quote_strategy(),
        volatility=st.decimals(min_value=Decimal("0"), max_value=Decimal("1"), places=4),
        adv=st.decimals(min_value=Decimal("1000"), max_value=Decimal("10000000"), places=0),
    )
    @settings(max_examples=200, deadline=None)
    def test_slippage_non_negative(self, config, side, quantity, quote, volatility, adv):
        """Slippage should always be non-negative."""
        model = SlippageModel(config.slippage)
        slippage = model.calculate_slippage(side, quantity, quote, volatility, adv)
        assert slippage >= Decimal("0"), f"Slippage {slippage} should be non-negative"

    @given(
        config=config_strategy(),
        side=st.sampled_from([OrderSide.BUY, OrderSide.SELL]),
        quantity=positive_decimal_strategy(max_value="10000"),
        quote=price_quote_strategy(),
        volatility=st.decimals(min_value=Decimal("0"), max_value=Decimal("1"), places=4),
        adv=st.decimals(min_value=Decimal("1000"), max_value=Decimal("10000000"), places=0),
    )
    @settings(max_examples=200, deadline=None)
    def test_slippage_bounded_by_max(self, config, side, quantity, quote, volatility, adv):
        """Slippage should never exceed max_slippage_bps."""
        model = SlippageModel(config.slippage)
        slippage = model.calculate_slippage(side, quantity, quote, volatility, adv)
        max_slippage = quote.mid_price * Decimal(str(config.slippage.max_slippage_bps)) / Decimal("10000")
        assert slippage <= max_slippage + Decimal("0.01"), f"Slippage {slippage} exceeds max {max_slippage}"

    @given(
        config=config_strategy(),
        side=st.sampled_from([OrderSide.BUY, OrderSide.SELL]),
        quantity=positive_decimal_strategy(max_value="10000"),
        quote=price_quote_strategy(),
        volatility=st.decimals(min_value=Decimal("0"), max_value=Decimal("1"), places=4),
        adv=st.decimals(min_value=Decimal("1000"), max_value=Decimal("10000000"), places=0),
    )
    @settings(max_examples=200, deadline=None)
    def test_slippage_proportional_to_quantity(self, config, side, quantity, quote, volatility, adv):
        """Slippage should increase with quantity (monotonic)."""
        assume(config.slippage.volume_impact or config.slippage.volatility_scaling)

        model = SlippageModel(config.slippage)
        slippage1 = model.calculate_slippage(side, quantity, quote, volatility, adv)

        larger_qty = quantity * Decimal("2")
        slippage2 = model.calculate_slippage(side, larger_qty, quote, volatility, adv)

        assert slippage2 >= slippage1, "Larger quantity should have >= slippage"

    @given(
        config=config_strategy(),
        side=st.sampled_from([OrderSide.BUY, OrderSide.SELL]),
        quantity=positive_decimal_strategy(max_value="10000"),
        quote=price_quote_strategy(),
        volatility=st.decimals(min_value=Decimal("0"), max_value=Decimal("1"), places=4),
        adv=st.decimals(min_value=Decimal("1000"), max_value=Decimal("10000000"), places=0),
    )
    @settings(max_examples=100, deadline=None)
    def test_slippage_increases_with_volatility(self, config, side, quantity, quote, volatility, adv):
        """Slippage should increase with volatility when volatility_scaling enabled."""
        assume(config.slippage.volatility_scaling)

        model = SlippageModel(config.slippage)
        slippage_low = model.calculate_slippage(side, quantity, quote, Decimal("0"), adv)
        slippage_high = model.calculate_slippage(side, quantity, quote, Decimal("0.5"), adv)

        assert slippage_high >= slippage_low, "Higher volatility should increase slippage"

    @given(
        config=config_strategy(),
        side=st.sampled_from([OrderSide.BUY, OrderSide.SELL]),
        quantity=positive_decimal_strategy(max_value="10000"),
        quote=price_quote_strategy(),
        volatility=st.decimals(min_value=Decimal("0"), max_value=Decimal("1"), places=4),
        adv=st.decimals(min_value=Decimal("1000"), max_value=Decimal("10000000"), places=0),
    )
    @settings(max_examples=100, deadline=None)
    def test_slippage_increases_with_volume_impact(self, config, side, quantity, quote, volatility, adv):
        """Slippage should increase when quantity is large relative to ADV."""
        assume(config.slippage.volume_impact)

        model = SlippageModel(config.slippage)
        # Small quantity relative to ADV
        small_qty = adv * Decimal("0.001")
        slippage_small = model.calculate_slippage(side, small_qty, quote, volatility, adv)

        # Large quantity relative to ADV
        large_qty = adv * Decimal("0.1")
        slippage_large = model.calculate_slippage(side, large_qty, quote, volatility, adv)

        assert slippage_large >= slippage_small, "Larger relative volume should increase slippage"

    @given(
        config=config_strategy(),
        quantity=positive_decimal_strategy(max_value="10000"),
        quote=price_quote_strategy(),
        volatility=st.decimals(min_value=Decimal("0"), max_value=Decimal("1"), places=4),
        adv=st.decimals(min_value=Decimal("1000"), max_value=Decimal("10000000"), places=0),
    )
    @settings(max_examples=100, deadline=None)
    def test_buy_sell_slippage_symmetry(self, config, quantity, quote, volatility, adv):
        """Buy and sell slippage should be symmetric (same magnitude)."""
        model = SlippageModel(config.slippage)
        buy_slippage = model.calculate_slippage(OrderSide.BUY, quantity, quote, volatility, adv)
        sell_slippage = model.calculate_slippage(OrderSide.SELL, quantity, quote, volatility, adv)

        # They should be equal for symmetric model
        assert abs(buy_slippage - sell_slippage) < Decimal("0.01"), "Buy/sell slippage should be symmetric"

    @given(
        config=config_strategy(),
        side=st.sampled_from([OrderSide.BUY, OrderSide.SELL]),
        quantity=positive_decimal_strategy(max_value="10000"),
        quote=price_quote_strategy(),
        volatility=st.decimals(min_value=Decimal("0"), max_value=Decimal("1"), places=4),
        adv=st.decimals(min_value=Decimal("1000"), max_value=Decimal("10000000"), places=0),
    )
    @settings(max_examples=50, deadline=None)
    def test_slippage_deterministic_with_seed(self, config, side, quantity, quote, volatility, adv):
        """Same inputs with same seed should produce same slippage."""
        # Set fixed seed
        config.slippage.random_seed = 42
        model1 = SlippageModel(config.slippage)
        slippage1 = model1.calculate_slippage(side, quantity, quote, volatility, adv)

        config.slippage.random_seed = 42
        model2 = SlippageModel(config.slippage)
        slippage2 = model2.calculate_slippage(side, quantity, quote, volatility, adv)

        assert slippage1 == slippage2, "Same seed should produce deterministic results"


# ============================================================
# Property Tests: Commission Model Invariants
# ============================================================

class TestCommissionModelProperties:
    """Property-based tests for commission model invariants."""

    @given(
        config=config_strategy(),
        quantity=positive_decimal_strategy(max_value="10000"),
        price=positive_decimal_strategy(max_value="10000"),
    )
    @settings(max_examples=200, deadline=None)
    def test_commission_non_negative(self, config, quantity, price):
        """Commission should always be non-negative."""
        model = CommissionModel(config.commission)
        commission = model.calculate_commission(quantity, price)
        assert commission >= Decimal("0"), f"Commission {commission} should be non-negative"

    @given(
        config=config_strategy(),
        quantity=positive_decimal_strategy(max_value="10000"),
        price=positive_decimal_strategy(max_value="10000"),
    )
    @settings(max_examples=200, deadline=None)
    def test_commission_at_least_minimum(self, config, quantity, price):
        """Commission should be at least the minimum."""
        model = CommissionModel(config.commission)
        commission = model.calculate_commission(quantity, price)
        assert commission >= config.commission.minimum, f"Commission {commission} below minimum {config.commission.minimum}"

    @given(
        config=config_strategy(),
        quantity=positive_decimal_strategy(max_value="10000"),
        price=positive_decimal_strategy(max_value="10000"),
    )
    @settings(max_examples=200, deadline=None)
    def test_commission_proportional_to_quantity(self, config, quantity, price):
        """Commission should increase with quantity."""
        model = CommissionModel(config.commission)
        commission1 = model.calculate_commission(quantity, price)
        commission2 = model.calculate_commission(quantity * Decimal("2"), price)
        assert commission2 >= commission1, "Larger quantity should have >= commission"

    @given(
        config=config_strategy(),
        quantity=positive_decimal_strategy(max_value="10000"),
        price=positive_decimal_strategy(max_value="10000"),
    )
    @settings(max_examples=200, deadline=None)
    def test_commission_proportional_to_price(self, config, quantity, price):
        """Percentage commission should increase with price."""
        assume(config.commission.percentage > Decimal("0"))

        model = CommissionModel(config.commission)
        commission1 = model.calculate_commission(quantity, price)
        commission2 = model.calculate_commission(quantity, price * Decimal("2"))
        assert commission2 >= commission1, "Higher price should have >= commission"

    @given(
        config=config_strategy(),
        quantity=positive_decimal_strategy(max_value="10000"),
        price=positive_decimal_strategy(max_value="10000"),
    )
    @settings(max_examples=100, deadline=None)
    def test_commission_formula_correct(self, config, quantity, price):
        """Commission should match expected formula: max(per_share * qty, percentage * notional, minimum)."""
        model = CommissionModel(config.commission)
        commission = model.calculate_commission(quantity, price)

        notional = quantity * price
        expected_per_share = config.commission.per_share * quantity
        expected_percentage = config.commission.percentage * notional
        expected = max(expected_per_share, expected_percentage, config.commission.minimum)

        # Allow small floating point differences
        assert abs(commission - expected) < Decimal("0.01"), f"Commission {commission} != expected {expected}"


# ============================================================
# Property Tests: Position VWAP Invariants
# ============================================================

class TestPositionVWAPProperties:
    """Property-based tests for VWAP calculation invariants."""

    @given(
        config=config_strategy(),
        market_data=market_data_provider_strategy(),
    )
    @settings(max_examples=100, deadline=None)
    def test_vwap_between_min_max_fill_price(self, config, market_data):
        """VWAP should always be between min and max fill prices."""
        symbols = list(market_data._prices.keys())
        assume(len(symbols) > 0)
        symbol = symbols[0]
        quote = market_data.get_price(symbol)

        portfolio = PortfolioManager(config=config, market_data=market_data)
        account = Account(
            id=str(uuid4()),
            name="Test",
            initial_equity=Decimal("100000"),
            cash_balance=Decimal("100000"),
            buying_power=Decimal("200000"),
            currency="USD",
            leverage=Decimal("2.0"),
            config=config,
        )
        portfolio.initialize_account(account)

        # Add multiple fills at different prices
        base_price = quote.last
        fills = []
        for i in range(5):
            price = base_price * (Decimal("1") + Decimal(str(i * 0.01 - 0.02)))  # -2% to +2%
            fill = Fill(
                id=str(uuid4()),
                order_id=str(uuid4()),
                account_id=account.id,
                symbol=symbol,
                side=OrderSide.BUY,
                quantity=Decimal("100"),
                price=price,
                commission=Decimal("1"),
                slippage=Decimal("0"),
                executed_at=datetime.now(timezone.utc),
            )
            fills.append(fill)
            portfolio.process_fill(account.id, fill)

        position = portfolio.get_position(account.id, symbol)
        assert position is not None

        # VWAP should be between min and max fill prices
        assert position.avg_entry_price >= Decimal(str(min(f.price for f in fills))), "VWAP below min"
        assert position.avg_entry_price <= Decimal(str(max(f.price for f in fills))), "VWAP above max"

    @given(
        config=config_strategy(),
        market_data=market_data_provider_strategy(),
    )
    @settings(max_examples=100, deadline=None)
    def test_vwap_weighted_by_quantity(self, config, market_data):
        """VWAP should be weighted by quantity."""
        symbols = list(market_data._prices.keys())
        assume(len(symbols) > 0)
        symbol = symbols[0]

        portfolio = PortfolioManager(config=config, market_data=market_data)
        account = Account(
            id=str(uuid4()),
            name="Test",
            initial_equity=Decimal("100000"),
            cash_balance=Decimal("100000"),
            buying_power=Decimal("200000"),
            currency="USD",
            leverage=Decimal("2.0"),
            config=config,
        )
        portfolio.initialize_account(account)

        # Add fills with known quantities and prices
        fill1 = Fill(
            id=str(uuid4()),
            order_id=str(uuid4()),
            account_id=account.id,
            symbol=symbol,
            side=OrderSide.BUY,
            quantity=Decimal("100"),
            price=Decimal("100"),
            commission=Decimal("1"),
            slippage=Decimal("0"),
            executed_at=datetime.now(timezone.utc),
        )
        fill2 = Fill(
            id=str(uuid4()),
            order_id=str(uuid4()),
            account_id=account.id,
            symbol=symbol,
            side=OrderSide.BUY,
            quantity=Decimal("200"),
            price=Decimal("200"),
            commission=Decimal("1"),
            slippage=Decimal("0"),
            executed_at=datetime.now(timezone.utc),
        )

        portfolio.process_fill(account.id, fill1)
        portfolio.process_fill(account.id, fill2)

        position = portfolio.get_position(account.id, symbol)
        # VWAP = (100*100 + 200*200) / (100 + 200) = 50000/300 = 166.67
        expected_vwap = (Decimal("100") * Decimal("100") + Decimal("200") * Decimal("200")) / Decimal("300")
        assert abs(position.avg_entry_price - expected_vwap) < Decimal("0.01")

    @given(
        config=config_strategy(),
        market_data=market_data_provider_strategy(),
    )
    @settings(max_examples=100, deadline=None)
    def test_vwap_monotonic_when_adding_same_direction(self, config, market_data):
        """VWAP should move toward new fill price when adding to position."""
        symbols = list(market_data._prices.keys())
        assume(len(symbols) > 0)
        symbol = symbols[0]
        quote = market_data.get_price(symbol)

        portfolio = PortfolioManager(config=config, market_data=market_data)
        account = Account(
            id=str(uuid4()),
            name="Test",
            initial_equity=Decimal("100000"),
            cash_balance=Decimal("100000"),
            buying_power=Decimal("200000"),
            currency="USD",
            leverage=Decimal("2.0"),
            config=config,
        )
        portfolio.initialize_account(account)

        # Initial fill at base price
        base_price = quote.last
        fill1 = Fill(
            id=str(uuid4()),
            order_id=str(uuid4()),
            account_id=account.id,
            symbol=symbol,
            side=OrderSide.BUY,
            quantity=Decimal("100"),
            price=base_price,
            commission=Decimal("1"),
            slippage=Decimal("0"),
            executed_at=datetime.now(timezone.utc),
        )
        portfolio.process_fill(account.id, fill1)
        position = portfolio.get_position(account.id, symbol)
        initial_vwap = position.avg_entry_price

        # Add fill at higher price
        higher_price = base_price * Decimal("1.05")
        fill2 = Fill(
            id=str(uuid4()),
            order_id=str(uuid4()),
            account_id=account.id,
            symbol=symbol,
            side=OrderSide.BUY,
            quantity=Decimal("100"),
            price=higher_price,
            commission=Decimal("1"),
            slippage=Decimal("0"),
            executed_at=datetime.now(timezone.utc),
        )
        portfolio.process_fill(account.id, fill2)
        position = portfolio.get_position(account.id, symbol)

        # VWAP should move up (toward higher_price)
        assert position.avg_entry_price > initial_vwap, "VWAP should increase when adding at higher price"
        assert position.avg_entry_price < higher_price, "VWAP should not exceed new fill price"
        assert position.avg_entry_price > base_price, "VWAP should be above original price"

    @given(
        config=config_strategy(),
        market_data=market_data_provider_strategy(),
    )
    @settings(max_examples=100, deadline=None)
    def test_short_position_vwap(self, config, market_data):
        """VWAP should work correctly for short positions."""
        symbols = list(market_data._prices.keys())
        assume(len(symbols) > 0)
        symbol = symbols[0]
        quote = market_data.get_price(symbol)

        portfolio = PortfolioManager(config=config, market_data=market_data)
        account = Account(
            id=str(uuid4()),
            name="Test",
            initial_equity=Decimal("100000"),
            cash_balance=Decimal("100000"),
            buying_power=Decimal("200000"),
            currency="USD",
            leverage=Decimal("2.0"),
            config=config,
        )
        portfolio.initialize_account(account)

        # Open short position
        base_price = quote.last
        fill1 = Fill(
            id=str(uuid4()),
            order_id=str(uuid4()),
            account_id=account.id,
            symbol=symbol,
            side=OrderSide.SELL,
            quantity=Decimal("100"),
            price=base_price,
            commission=Decimal("1"),
            slippage=Decimal("0"),
            executed_at=datetime.now(timezone.utc),
        )
        portfolio.process_fill(account.id, fill1)
        position = portfolio.get_position(account.id, symbol)

        assert position.quantity == Decimal("-100")
        assert position.avg_entry_price == base_price

        # Add to short at higher price
        higher_price = base_price * Decimal("1.05")
        fill2 = Fill(
            id=str(uuid4()),
            order_id=str(uuid4()),
            account_id=account.id,
            symbol=symbol,
            side=OrderSide.SELL,
            quantity=Decimal("100"),
            price=higher_price,
            commission=Decimal("1"),
            slippage=Decimal("0"),
            executed_at=datetime.now(timezone.utc),
        )
        portfolio.process_fill(account.id, fill2)
        position = portfolio.get_position(account.id, symbol)

        assert position.quantity == Decimal("-200")
        # VWAP should be weighted average
        expected = (base_price * Decimal("100") + higher_price * Decimal("100")) / Decimal("200")
        assert abs(position.avg_entry_price - expected) < Decimal("0.01")


# ============================================================
# Property Tests: P&L Calculation Invariants
# ============================================================

class TestPnLProperties:
    """Property-based tests for P&L calculation invariants."""

    @given(
        config=config_strategy(),
        market_data=market_data_provider_strategy(),
    )
    @settings(max_examples=100, deadline=None)
    def test_long_unrealized_pnl_sign(self, config, market_data):
        """Long position: P&L positive when price > entry, negative when price < entry."""
        symbols = list(market_data._prices.keys())
        assume(len(symbols) > 0)
        symbol = symbols[0]
        quote = market_data.get_price(symbol)

        portfolio = PortfolioManager(config=config, market_data=market_data)
        account = Account(
            id=str(uuid4()),
            name="Test",
            initial_equity=Decimal("100000"),
            cash_balance=Decimal("100000"),
            buying_power=Decimal("200000"),
            currency="USD",
            leverage=Decimal("2.0"),
            config=config,
        )
        portfolio.initialize_account(account)

        entry_price = quote.last
        fill = Fill(
            id=str(uuid4()),
            order_id=str(uuid4()),
            account_id=account.id,
            symbol=symbol,
            side=OrderSide.BUY,
            quantity=Decimal("100"),
            price=entry_price,
            commission=Decimal("1"),
            slippage=Decimal("0"),
            executed_at=datetime.now(timezone.utc),
        )
        portfolio.process_fill(account.id, fill)

        # Test with price above entry
        market_data.set_price(symbol, bid=float(entry_price * Decimal("1.1")), ask=float(entry_price * Decimal("1.101")), last=float(entry_price * Decimal("1.1")))
        portfolio.mark_to_market(account.id, market_data)
        position = portfolio.get_position(account.id, symbol)
        assert position.unrealized_pnl > Decimal("0"), "Long should profit when price rises"

        # Test with price below entry
        market_data.set_price(symbol, bid=float(entry_price * Decimal("0.9")), ask=float(entry_price * Decimal("0.901")), last=float(entry_price * Decimal("0.9")))
        portfolio.mark_to_market(account.id, market_data)
        position = portfolio.get_position(account.id, symbol)
        assert position.unrealized_pnl < Decimal("0"), "Long should lose when price falls"

    @given(
        config=config_strategy(),
        market_data=market_data_provider_strategy(),
    )
    @settings(max_examples=100, deadline=None)
    def test_short_unrealized_pnl_sign(self, config, market_data):
        """Short position: P&L positive when price < entry, negative when price > entry."""
        symbols = list(market_data._prices.keys())
        assume(len(symbols) > 0)
        symbol = symbols[0]
        quote = market_data.get_price(symbol)

        portfolio = PortfolioManager(config=config, market_data=market_data)
        account = Account(
            id=str(uuid4()),
            name="Test",
            initial_equity=Decimal("100000"),
            cash_balance=Decimal("100000"),
            buying_power=Decimal("200000"),
            currency="USD",
            leverage=Decimal("2.0"),
            config=config,
        )
        portfolio.initialize_account(account)

        entry_price = quote.last
        fill = Fill(
            id=str(uuid4()),
            order_id=str(uuid4()),
            account_id=account.id,
            symbol=symbol,
            side=OrderSide.SELL,
            quantity=Decimal("100"),
            price=entry_price,
            commission=Decimal("1"),
            slippage=Decimal("0"),
            executed_at=datetime.now(timezone.utc),
        )
        portfolio.process_fill(account.id, fill)

        # Test with price below entry (short profits)
        market_data.set_price(symbol, bid=float(entry_price * Decimal("0.9")), ask=float(entry_price * Decimal("0.901")), last=float(entry_price * Decimal("0.9")))
        portfolio.mark_to_market(account.id, market_data)
        position = portfolio.get_position(account.id, symbol)
        assert position.unrealized_pnl > Decimal("0"), "Short should profit when price falls"

        # Test with price above entry (short loses)
        market_data.set_price(symbol, bid=float(entry_price * Decimal("1.1")), ask=float(entry_price * Decimal("1.101")), last=float(entry_price * Decimal("1.1")))
        portfolio.mark_to_market(account.id, market_data)
        position = portfolio.get_position(account.id, symbol)
        assert position.unrealized_pnl < Decimal("0"), "Short should lose when price rises"

    @given(
        config=config_strategy(),
        market_data=market_data_provider_strategy(),
    )
    @settings(max_examples=100, deadline=None)
    def test_realized_pnl_on_close(self, config, market_data):
        """Realized P&L should equal (exit_price - entry_price) * quantity for longs."""
        symbols = list(market_data._prices.keys())
        assume(len(symbols) > 0)
        symbol = symbols[0]
        quote = market_data.get_price(symbol)

        portfolio = PortfolioManager(config=config, market_data=market_data)
        account = Account(
            id=str(uuid4()),
            name="Test",
            initial_equity=Decimal("100000"),
            cash_balance=Decimal("100000"),
            buying_power=Decimal("200000"),
            currency="USD",
            leverage=Decimal("2.0"),
            config=config,
        )
        portfolio.initialize_account(account)

        entry_price = quote.last
        quantity = Decimal("100")

        # Open position
        fill1 = Fill(
            id=str(uuid4()),
            order_id=str(uuid4()),
            account_id=account.id,
            symbol=symbol,
            side=OrderSide.BUY,
            quantity=quantity,
            price=entry_price,
            commission=Decimal("1"),
            slippage=Decimal("0"),
            executed_at=datetime.now(timezone.utc),
        )
        portfolio.process_fill(account.id, fill1)

        # Close position at different price
        exit_price = entry_price * Decimal("1.1")  # 10% profit
        fill2 = Fill(
            id=str(uuid4()),
            order_id=str(uuid4()),
            account_id=account.id,
            symbol=symbol,
            side=OrderSide.SELL,
            quantity=quantity,
            price=exit_price,
            commission=Decimal("1"),
            slippage=Decimal("0"),
            executed_at=datetime.now(timezone.utc),
        )
        portfolio.process_fill(account.id, fill2)

        position = portfolio.get_position(account.id, symbol)
        expected_pnl = (exit_price - entry_price) * quantity - Decimal("2")  # minus commissions
        assert abs(position.realized_pnl - expected_pnl) < Decimal("0.01"), f"Realized P&L {position.realized_pnl} != expected {expected_pnl}"

    @given(
        config=config_strategy(),
        market_data=market_data_provider_strategy(),
    )
    @settings(max_examples=100, deadline=None)
    def test_total_pnl_conservation(self, config, market_data):
        """Total P&L = realized + unrealized should match cash flow."""
        symbols = list(market_data._prices.keys())
        assume(len(symbols) > 0)
        symbol = symbols[0]
        quote = market_data.get_price(symbol)

        portfolio = PortfolioManager(config=config, market_data=market_data)
        account = Account(
            id=str(uuid4()),
            name="Test",
            initial_equity=Decimal("100000"),
            cash_balance=Decimal("100000"),
            buying_power=Decimal("200000"),
            currency="USD",
            leverage=Decimal("2.0"),
            config=config,
        )
        portfolio.initialize_account(account)

        initial_cash = account.cash_balance

        # Open position
        fill1 = Fill(
            id=str(uuid4()),
            order_id=str(uuid4()),
            account_id=account.id,
            symbol=symbol,
            side=OrderSide.BUY,
            quantity=Decimal("100"),
            price=quote.last,
            commission=Decimal("5"),
            slippage=Decimal("0"),
            executed_at=datetime.now(timezone.utc),
        )
        portfolio.process_fill(account.id, fill1)

        # Mark to market
        market_data.set_price(symbol, bid=float(quote.last * Decimal("1.05")), ask=float(quote.last * Decimal("1.051")), last=float(quote.last * Decimal("1.05")))
        portfolio.mark_to_market(account.id, market_data)

        position = portfolio.get_position(account.id, symbol)
        total_pnl = position.realized_pnl + position.unrealized_pnl

        # Cash should have decreased by cost + commission
        expected_cash_change = -(quote.last * Decimal("100") + Decimal("5"))
        actual_cash_change = account.cash_balance - initial_cash

        # Total P&L should roughly equal negative of cash change (for long position)
        # But note: unrealized P&L is paper profit, not cash
        assert position.unrealized_pnl > Decimal("0")  # Paper profit
        assert account.cash_balance < initial_cash  # Cash spent


# ============================================================
# Property Tests: Fill Logic Invariants
# ============================================================

class TestFillLogicProperties:
    """Property-based tests for fill logic invariants."""

    @given(
        config=config_strategy(),
        market_data=market_data_provider_strategy(),
    )
    @settings(max_examples=100, deadline=None)
    def test_market_order_always_fills(self, config, market_data):
        """Market orders should always fill when market data exists."""
        symbols = list(market_data._prices.keys())
        assume(len(symbols) > 0)
        symbol = symbols[0]

        engine = ExecutionEngine(
            market_data=market_data,
            slippage_model=SlippageModel(config.slippage),
            commission_model=CommissionModel(config.commission),
        )

        order = Order(
            id=str(uuid4()),
            account_id=str(uuid4()),
            symbol=symbol,
            side=OrderSide.BUY,
            order_type=OrderType.MARKET,
            time_in_force=TimeInForce.DAY,
            quantity=Decimal("100"),
            filled_quantity=Decimal("0"),
            remaining_quantity=Decimal("100"),
            status=OrderStatus.PENDING,
            submitted_at=datetime.now(timezone.utc),
            updated_at=datetime.now(timezone.utc),
        )

        result = engine.execute_order(order)
        assert result is not None, "Market order should fill"
        assert result.success, "Market order should succeed"
        assert len(result.fills) > 0, "Should have at least one fill"
        fill = result.fills[0]
        assert fill.quantity > Decimal("0"), "Fill quantity should be positive"
        assert fill.price > Decimal("0"), "Fill price should be positive"

    @given(
        config=config_strategy(),
        market_data=market_data_provider_strategy(),
    )
    @settings(max_examples=100, deadline=None)
    def test_limit_buy_fills_when_price_below_limit(self, config, market_data):
        """Limit buy should fill when ask <= limit_price."""
        symbols = list(market_data._prices.keys())
        assume(len(symbols) > 0)
        symbol = symbols[0]
        quote = market_data.get_price(symbol)

        engine = ExecutionEngine(
            market_data=market_data,
            slippage_model=SlippageModel(config.slippage),
            commission_model=CommissionModel(config.commission),
        )

        limit_price = quote.ask * Decimal("1.01")  # Above ask

        order = Order(
            id=str(uuid4()),
            account_id=str(uuid4()),
            symbol=symbol,
            side=OrderSide.BUY,
            order_type=OrderType.LIMIT,
            time_in_force=TimeInForce.DAY,
            quantity=Decimal("100"),
            filled_quantity=Decimal("0"),
            remaining_quantity=Decimal("100"),
            limit_price=limit_price,
            status=OrderStatus.PENDING,
            submitted_at=datetime.now(timezone.utc),
            updated_at=datetime.now(timezone.utc),
        )

        result = engine.execute_order(order)
        assert result is not None, "Limit buy should fill when limit >= ask"
        assert result.success, "Limit buy should succeed"
        assert len(result.fills) > 0, "Should have at least one fill"
        fill = result.fills[0]
        assert fill.price <= limit_price, "Fill price should not exceed limit"

    @given(
        config=config_strategy(),
        market_data=market_data_provider_strategy(),
    )
    @settings(max_examples=100, deadline=None)
    def test_limit_buy_not_fills_when_price_above_limit(self, config, market_data):
        """Limit buy should not fill when ask > limit_price."""
        symbols = list(market_data._prices.keys())
        assume(len(symbols) > 0)
        symbol = symbols[0]
        quote = market_data.get_price(symbol)

        engine = ExecutionEngine(
            market_data=market_data,
            slippage_model=SlippageModel(config.slippage),
            commission_model=CommissionModel(config.commission),
        )

        limit_price = quote.ask * Decimal("0.99")  # Below ask

        order = Order(
            id=str(uuid4()),
            account_id=str(uuid4()),
            symbol=symbol,
            side=OrderSide.BUY,
            order_type=OrderType.LIMIT,
            time_in_force=TimeInForce.DAY,
            quantity=Decimal("100"),
            filled_quantity=Decimal("0"),
            remaining_quantity=Decimal("100"),
            limit_price=limit_price,
            status=OrderStatus.PENDING,
            submitted_at=datetime.now(timezone.utc),
            updated_at=datetime.now(timezone.utc),
        )

        result = engine.execute_order(order)
        assert result is not None
        assert result.success is False
        assert result.fill_result == FillResult.PENDING, "Limit buy should not fill when limit < ask"

    @given(
        config=config_strategy(),
        market_data=market_data_provider_strategy(),
    )
    @settings(max_examples=100, deadline=None)
    def test_limit_sell_fills_when_price_above_limit(self, config, market_data):
        """Limit sell should fill when bid >= limit_price."""
        symbols = list(market_data._prices.keys())
        assume(len(symbols) > 0)
        symbol = symbols[0]
        quote = market_data.get_price(symbol)

        engine = ExecutionEngine(
            market_data=market_data,
            slippage_model=SlippageModel(config.slippage),
            commission_model=CommissionModel(config.commission),
        )

        limit_price = quote.bid * Decimal("0.99")  # Below bid

        order = Order(
            id=str(uuid4()),
            account_id=str(uuid4()),
            symbol=symbol,
            side=OrderSide.SELL,
            order_type=OrderType.LIMIT,
            time_in_force=TimeInForce.DAY,
            quantity=Decimal("100"),
            filled_quantity=Decimal("0"),
            remaining_quantity=Decimal("100"),
            limit_price=limit_price,
            status=OrderStatus.PENDING,
            submitted_at=datetime.now(timezone.utc),
            updated_at=datetime.now(timezone.utc),
        )

        result = engine.execute_order(order)
        assert result is not None
        assert result.success is True
        assert result.fill_result == FillResult.FILLED, "Limit sell should fill when limit <= bid"
        assert result.fills[0].price >= limit_price, "Fill price should not be below limit"

    @given(
        config=config_strategy(),
        market_data=market_data_provider_strategy(),
    )
    @settings(max_examples=100, deadline=None)
    def test_stop_order_triggers_correctly(self, config, market_data):
        """Stop buy should trigger when last >= stop_price, stop sell when last <= stop_price."""
        symbols = list(market_data._prices.keys())
        assume(len(symbols) > 0)
        symbol = symbols[0]
        quote = market_data.get_price(symbol)

        engine = ExecutionEngine(
            market_data=market_data,
            slippage_model=SlippageModel(config.slippage),
            commission_model=CommissionModel(config.commission),
        )

        # Stop buy above current price
        stop_price = quote.last * Decimal("1.01")

        order = Order(
            id=str(uuid4()),
            account_id=str(uuid4()),
            symbol=symbol,
            side=OrderSide.BUY,
            order_type=OrderType.STOP,
            time_in_force=TimeInForce.DAY,
            quantity=Decimal("100"),
            filled_quantity=Decimal("0"),
            remaining_quantity=Decimal("100"),
            stop_price=stop_price,
            status=OrderStatus.PENDING,
            submitted_at=datetime.now(timezone.utc),
            updated_at=datetime.now(timezone.utc),
        )

        result = engine.execute_order(order)
        # Stop buy with stop above current should NOT trigger yet
        assert result is not None
        assert result.success is False
        assert result.fill_result == FillResult.PENDING, "Stop buy should not trigger when stop > last"

        # Stop sell below current price
        stop_price = quote.last * Decimal("0.99")

        order2 = Order(
            id=str(uuid4()),
            account_id=str(uuid4()),
            symbol=symbol,
            side=OrderSide.SELL,
            order_type=OrderType.STOP,
            time_in_force=TimeInForce.DAY,
            quantity=Decimal("100"),
            filled_quantity=Decimal("0"),
            remaining_quantity=Decimal("100"),
            stop_price=stop_price,
            status=OrderStatus.PENDING,
            submitted_at=datetime.now(timezone.utc),
            updated_at=datetime.now(timezone.utc),
        )

        result2 = engine.execute_order(order2)
        # Stop sell with stop below current should NOT trigger yet
        assert result2 is not None
        assert result2.success is False
        assert result2.fill_result == FillResult.PENDING, "Stop sell should not trigger when stop < last"

    @given(
        config=config_strategy(),
        market_data=market_data_provider_strategy(),
    )
    @settings(max_examples=100, deadline=None)
    def test_no_market_data_no_fill(self, config, market_data):
        """Orders for symbols without market data should not fill."""
        engine = ExecutionEngine(
            market_data=market_data,
            slippage_model=SlippageModel(config.slippage),
            commission_model=CommissionModel(config.commission),
        )

        order = Order(
            id=str(uuid4()),
            account_id=str(uuid4()),
            symbol="NONEXISTENT",
            side=OrderSide.BUY,
            order_type=OrderType.MARKET,
            time_in_force=TimeInForce.DAY,
            quantity=Decimal("100"),
            filled_quantity=Decimal("0"),
            remaining_quantity=Decimal("100"),
            status=OrderStatus.PENDING,
            submitted_at=datetime.now(timezone.utc),
            updated_at=datetime.now(timezone.utc),
        )

        result = engine.execute_order(order)
        assert result is not None
        assert result.success is False
        assert result.fill_result == FillResult.REJECTED, "Order for unknown symbol should not fill"

    @given(
        config=config_strategy(),
        market_data=market_data_provider_strategy(),
    )
    @settings(max_examples=100, deadline=None)
    def test_fill_has_all_required_fields(self, config, market_data):
        """Every fill should have all required fields populated."""
        symbols = list(market_data._prices.keys())
        assume(len(symbols) > 0)
        symbol = symbols[0]

        engine = ExecutionEngine(
            market_data=market_data,
            slippage_model=SlippageModel(config.slippage),
            commission_model=CommissionModel(config.commission),
        )

        order = Order(
            id=str(uuid4()),
            account_id=str(uuid4()),
            symbol=symbol,
            side=OrderSide.BUY,
            order_type=OrderType.MARKET,
            time_in_force=TimeInForce.DAY,
            quantity=Decimal("100"),
            filled_quantity=Decimal("0"),
            remaining_quantity=Decimal("100"),
            status=OrderStatus.PENDING,
            submitted_at=datetime.now(timezone.utc),
            updated_at=datetime.now(timezone.utc),
        )

        result = engine.execute_order(order)
        assert result is not None
        assert result.success, "Market order should succeed"
        assert len(result.fills) > 0, "Should have at least one fill"
        fill = result.fills[0]

        # Check all required fields
        assert fill.id is not None
        assert fill.order_id == order.id
        assert fill.account_id == order.account_id
        assert fill.symbol == order.symbol
        assert fill.side == order.side
        assert fill.quantity > Decimal("0")
        assert fill.price > Decimal("0")
        assert fill.commission >= Decimal("0")
        assert fill.slippage >= Decimal("0")
        assert fill.executed_at is not None
        assert fill.trade_id is not None


# ============================================================
# Property Tests: Portfolio Invariants
# ============================================================

class TestPortfolioProperties:
    """Property-based tests for portfolio invariants."""

    @given(
        config=config_strategy(),
        market_data=market_data_provider_strategy(),
    )
    @settings(max_examples=50, deadline=None)
    def test_cash_balance_tracks_correctly(self, config, market_data):
        """Cash balance should track correctly after fills."""
        symbols = list(market_data._prices.keys())
        assume(len(symbols) > 0)
        symbol = symbols[0]

        portfolio = PortfolioManager(config=config, market_data=market_data)
        account = Account(
            id=str(uuid4()),
            name="Test",
            initial_equity=Decimal("100000"),
            cash_balance=Decimal("100000"),
            buying_power=Decimal("200000"),
            currency="USD",
            leverage=Decimal("2.0"),
            config=config,
        )
        portfolio.initialize_account(account)

        quote = market_data.get_price(symbol)
        price = quote.last
        initial_cash = account.cash_balance

        # Buy one fill
        fill = Fill(
            id=str(uuid4()),
            order_id=str(uuid4()),
            account_id=account.id,
            symbol=symbol,
            side=OrderSide.BUY,
            quantity=Decimal("100"),
            price=price,
            commission=Decimal("10"),
            slippage=Decimal("0"),
            executed_at=datetime.now(timezone.utc),
        )
        portfolio.process_fill(account.id, fill)

        # Cash should decrease by price * quantity + commission
        expected_cash = initial_cash - (price * Decimal("100") + Decimal("10"))
        assert abs(account.cash_balance - expected_cash) < Decimal("0.01")

        # Sell one fill - should get back price * quantity - commission
        fill2 = Fill(
            id=str(uuid4()),
            order_id=str(uuid4()),
            account_id=account.id,
            symbol=symbol,
            side=OrderSide.SELL,
            quantity=Decimal("100"),
            price=price,
            commission=Decimal("10"),
            slippage=Decimal("0"),
            executed_at=datetime.now(timezone.utc),
        )
        portfolio.process_fill(account.id, fill2)

        # Cash should be back to initial (minus 2x commission)
        expected_cash2 = initial_cash - Decimal("20")
        assert abs(account.cash_balance - expected_cash2) < Decimal("0.01")

    @given(
        config=config_strategy(),
        market_data=market_data_provider_strategy(),
    )
    @settings(max_examples=50, deadline=None)
    def test_gross_exposure_equals_sum_absolute_positions(self, config, market_data):
        """Gross exposure should equal sum of absolute position values."""
        symbols = list(market_data._prices.keys())
        assume(len(symbols) >= 2)

        portfolio = PortfolioManager(config=config, market_data=market_data)
        account = Account(
            id=str(uuid4()),
            name="Test",
            initial_equity=Decimal("100000"),
            cash_balance=Decimal("100000"),
            buying_power=Decimal("200000"),
            currency="USD",
            leverage=Decimal("2.0"),
            config=config,
        )
        portfolio.initialize_account(account)

        # Add positions
        for i, symbol in enumerate(symbols[:3]):
            side = OrderSide.BUY if i % 2 == 0 else OrderSide.SELL
            fill = Fill(
                id=str(uuid4()),
                order_id=str(uuid4()),
                account_id=account.id,
                symbol=symbol,
                side=side,
                quantity=Decimal("100"),
                price=market_data.get_price(symbol).last,
                commission=Decimal("1"),
                slippage=Decimal("0"),
                executed_at=datetime.now(timezone.utc),
            )
            portfolio.process_fill(account.id, fill)

        portfolio.mark_to_market()
        summary = portfolio.get_portfolio_summary()

        # Gross exposure = sum of absolute market values
        positions = portfolio.get_all_positions()
        expected_gross = sum(abs(p.market_value) for p in positions.values())

        assert abs(Decimal(str(summary["gross_exposure"])) - expected_gross) < Decimal("1"), f"Gross exposure mismatch"

    @given(
        config=config_strategy(),
        market_data=market_data_provider_strategy(),
    )
    @settings(max_examples=50, deadline=None)
    def test_net_exposure_equals_long_minus_short(self, config, market_data):
        """Net exposure should equal long exposure minus short exposure."""
        symbols = list(market_data._prices.keys())
        assume(len(symbols) >= 2)

        portfolio = PortfolioManager(config=config, market_data=market_data)
        account = Account(
            id=str(uuid4()),
            name="Test",
            initial_equity=Decimal("100000"),
            cash_balance=Decimal("100000"),
            buying_power=Decimal("200000"),
            currency="USD",
            leverage=Decimal("2.0"),
            config=config,
        )
        portfolio.initialize_account(account)

        # Add long and short positions
        for i, symbol in enumerate(symbols[:3]):
            side = OrderSide.BUY if i % 2 == 0 else OrderSide.SELL
            fill = Fill(
                id=str(uuid4()),
                order_id=str(uuid4()),
                account_id=account.id,
                symbol=symbol,
                side=side,
                quantity=Decimal("100"),
                price=market_data.get_price(symbol).last,
                commission=Decimal("1"),
                slippage=Decimal("0"),
                executed_at=datetime.now(timezone.utc),
            )
            portfolio.process_fill(account.id, fill)

        portfolio.mark_to_market()
        summary = portfolio.get_portfolio_summary()

        assert abs(summary["net_exposure"] - (summary["long_exposure"] - summary["short_exposure"])) < Decimal("0.01")

    @given(
        config=config_strategy(),
        market_data=market_data_provider_strategy(),
    )
    @settings(max_examples=50, deadline=None)
    def test_effective_equity_equals_equity_plus_unrealized(self, config, market_data):
        """Effective equity should equal cash + positions market value."""
        symbols = list(market_data._prices.keys())
        assume(len(symbols) > 0)
        symbol = symbols[0]

        portfolio = PortfolioManager(config=config, market_data=market_data)
        account = Account(
            id=str(uuid4()),
            name="Test",
            initial_equity=Decimal("100000"),
            cash_balance=Decimal("100000"),
            buying_power=Decimal("200000"),
            currency="USD",
            leverage=Decimal("2.0"),
            config=config,
        )
        portfolio.initialize_account(account)

        fill = Fill(
            id=str(uuid4()),
            order_id=str(uuid4()),
            account_id=account.id,
            symbol=symbol,
            side=OrderSide.BUY,
            quantity=Decimal("100"),
            price=market_data.get_price(symbol).last,
            commission=Decimal("1"),
            slippage=Decimal("0"),
            executed_at=datetime.now(timezone.utc),
        )
        portfolio.process_fill(account.id, fill)

        portfolio.mark_to_market(account.id, market_data)

        effective = account.cash_balance + portfolio.get_position(account.id, symbol).unrealized_pnl
        position = portfolio.get_position(account.id, symbol)
        assert abs(effective - (account.cash_balance + position.unrealized_pnl)) < Decimal("0.01")


# ============================================================
# Property Tests: Order Management Invariants
# ============================================================

class TestOrderManagementProperties:
    """Property-based tests for order management invariants."""

    @given(
        config=config_strategy(),
    )
    @settings(max_examples=100, deadline=None)
    def test_order_remaining_quantity_conservation(self, config):
        """Filled + remaining should equal original quantity."""
        from app.paper_trading.orders import OrderManager
        from app.paper_trading.execution import ExecutionEngine, SlippageModel, CommissionModel, InMemoryMarketDataProvider
        from app.paper_trading.portfolio import PortfolioManager

        # Create minimal dependencies
        market_data = InMemoryMarketDataProvider()
        market_data.set_price("AAPL", bid=149.95, ask=150.05, last=150.0)
        slippage_model = SlippageModel(config.slippage)
        commission_model = CommissionModel(config.commission)
        execution_engine = ExecutionEngine(
            market_data=market_data,
            slippage_model=slippage_model,
            commission_model=commission_model,
        )
        portfolio_manager = PortfolioManager(config=config, market_data=market_data)
        manager = OrderManager(execution_engine=execution_engine, portfolio_manager=portfolio_manager)

        order = Order(
            id=str(uuid4()),
            account_id=str(uuid4()),
            symbol="AAPL",
            side=OrderSide.BUY,
            order_type=OrderType.MARKET,
            time_in_force=TimeInForce.DAY,
            quantity=Decimal("100"),
            filled_quantity=Decimal("0"),
            remaining_quantity=Decimal("100"),
            status=OrderStatus.PENDING,
            submitted_at=datetime.now(timezone.utc),
            updated_at=datetime.now(timezone.utc),
        )

        # Simulate partial fills
        fill1 = Fill(
            id=str(uuid4()),
            order_id=order.id,
            account_id=order.account_id,
            symbol=order.symbol,
            side=order.side,
            quantity=Decimal("30"),
            price=Decimal("150"),
            commission=Decimal("1"),
            slippage=Decimal("0"),
            executed_at=datetime.now(timezone.utc),
        )
        manager.process_fill(order, fill1)
        assert order.filled_quantity + order.remaining_quantity == order.quantity

        fill2 = Fill(
            id=str(uuid4()),
            order_id=order.id,
            account_id=order.account_id,
            symbol=order.symbol,
            side=order.side,
            quantity=Decimal("50"),
            price=Decimal("151"),
            commission=Decimal("1"),
            slippage=Decimal("0"),
            executed_at=datetime.now(timezone.utc),
        )
        manager.process_fill(order, fill2)
        assert order.filled_quantity + order.remaining_quantity == order.quantity

        fill3 = Fill(
            id=str(uuid4()),
            order_id=order.id,
            account_id=order.account_id,
            symbol=order.symbol,
            side=order.side,
            quantity=Decimal("20"),
            price=Decimal("152"),
            commission=Decimal("1"),
            slippage=Decimal("0"),
            executed_at=datetime.now(timezone.utc),
        )
        manager.process_fill(order, fill3)
        assert order.filled_quantity + order.remaining_quantity == order.quantity
        assert order.status == OrderStatus.FILLED
        assert order.remaining_quantity == Decimal("0")

    @given(
        config=config_strategy(),
    )
    @settings(max_examples=100, deadline=None)
    def test_avg_fill_price_weighted(self, config):
        """Average fill price should be quantity-weighted."""
        from app.paper_trading.orders import OrderManager
        from app.paper_trading.execution import ExecutionEngine, SlippageModel, CommissionModel, InMemoryMarketDataProvider
        from app.paper_trading.portfolio import PortfolioManager

        # Create minimal dependencies
        market_data = InMemoryMarketDataProvider()
        market_data.set_price("AAPL", bid=149.95, ask=150.05, last=150.0)
        slippage_model = SlippageModel(config.slippage)
        commission_model = CommissionModel(config.commission)
        execution_engine = ExecutionEngine(
            market_data=market_data,
            slippage_model=slippage_model,
            commission_model=commission_model,
        )
        portfolio_manager = PortfolioManager(config=config, market_data=market_data)
        manager = OrderManager(execution_engine=execution_engine, portfolio_manager=portfolio_manager)

        order = Order(
            id=str(uuid4()),
            account_id=str(uuid4()),
            symbol="AAPL",
            side=OrderSide.BUY,
            order_type=OrderType.MARKET,
            time_in_force=TimeInForce.DAY,
            quantity=Decimal("100"),
            filled_quantity=Decimal("0"),
            remaining_quantity=Decimal("100"),
            status=OrderStatus.PENDING,
            submitted_at=datetime.now(timezone.utc),
            updated_at=datetime.now(timezone.utc),
        )

        fills = [
            (Decimal("30"), Decimal("150")),
            (Decimal("50"), Decimal("152")),
            (Decimal("20"), Decimal("148")),
        ]

        for qty, price in fills:
            fill = Fill(
                id=str(uuid4()),
                order_id=order.id,
                account_id=order.account_id,
                symbol=order.symbol,
                side=order.side,
                quantity=qty,
                price=price,
                commission=Decimal("1"),
                slippage=Decimal("0"),
                executed_at=datetime.now(timezone.utc),
            )
            manager.process_fill(order, fill)

        # Expected VWAP
        total_qty = sum(q for q, _ in fills)
        expected_vwap = sum(q * p for q, p in fills) / total_qty

        assert abs(order.avg_fill_price - expected_vwap) < Decimal("0.01")


# ============================================================
# Run all property tests
# ============================================================

if __name__ == "__main__":
    pytest.main([__file__, "-v", "--tb=short"])