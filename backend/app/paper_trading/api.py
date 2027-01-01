"""Day 8: Paper Trading Engine - FastAPI Endpoints.

REST API for paper trading: accounts, orders, positions, P&L, execution step.
"""

from __future__ import annotations

from dataclasses import dataclass
from datetime import datetime, timezone
from decimal import Decimal
from typing import Any, Dict, List, Optional
from uuid import uuid4

from fastapi import APIRouter, Depends, HTTPException, Query, status
from pydantic import BaseModel, Field, field_validator

from .config import (
    PaperTradingConfig,
    OrderType,
    TimeInForce,
    OrderSide,
    OrderStatus,
    SlippageConfig,
    CommissionConfig,
    MarginConfig,
)
from .models import (
    Account,
    Order,
    Fill,
    Position,
    PortfolioSnapshot,
    PriceQuote,
    TradeDecision,
    OrderRequest,
    RiskEvent,
    SectorCurrencyExposure,
)
from .execution import (
    ExecutionEngine,
    SlippageModel,
    CommissionModel,
    MarketDataProvider,
    InMemoryMarketDataProvider,
)
from .portfolio import PortfolioManager
from .orders import OrderManager, OrderRouter
from .risk_integration import (
    PaperTradingRiskManager,
    PaperTradingRiskAction,
    RiskCheckResult,
    create_risk_manager,
)
from .persistence import (
    PaperTradingDatabase,
    DatabaseConfig,
    get_db,
)


# ==================== Pydantic Models ====================

class AccountCreateRequest(BaseModel):
    """Request to create a paper trading account."""
    name: str = Field(..., min_length=1, max_length=100)
    initial_equity: Decimal = Field(..., gt=0)
    currency: str = Field(default="USD", min_length=3, max_length=3)
    leverage: Decimal = Field(default=Decimal("1.0"), ge=Decimal("1.0"), le=Decimal("10.0"))
    config: Optional[PaperTradingConfig] = None

    @field_validator('initial_equity', mode='before')
    @classmethod
    def parse_initial_equity(cls, v):
        if isinstance(v, (int, float, str)):
            return Decimal(str(v))
        return v


class AccountResponse(BaseModel):
    """Account response model."""
    id: str
    name: str
    initial_equity: Decimal
    cash_balance: Decimal
    buying_power: Decimal
    margin_used: Decimal
    maintenance_margin: Decimal
    currency: str
    leverage: Decimal
    effective_equity: Decimal
    unrealized_pnl: Decimal
    realized_pnl: Decimal
    created_at: datetime
    updated_at: datetime
    is_active: bool


class OrderCreateRequest(BaseModel):
    """Request to create an order."""
    symbol: str = Field(..., min_length=1, max_length=20)
    side: OrderSide
    order_type: OrderType = Field(default=OrderType.MARKET)
    time_in_force: TimeInForce = Field(default=TimeInForce.DAY)
    quantity: Decimal = Field(..., gt=0)
    limit_price: Optional[Decimal] = None
    stop_price: Optional[Decimal] = None
    client_order_id: Optional[str] = None
    tags: Optional[Dict[str, Any]] = None

    @field_validator('quantity', 'limit_price', 'stop_price', mode='before')
    @classmethod
    def parse_decimal(cls, v):
        if isinstance(v, (int, float, str)):
            return Decimal(str(v)) if v is not None else None
        return v


class OrderResponse(BaseModel):
    """Order response model."""
    id: str
    account_id: str
    client_order_id: Optional[str]
    symbol: str
    side: OrderSide
    order_type: OrderType
    time_in_force: TimeInForce
    quantity: Decimal
    filled_quantity: Decimal
    remaining_quantity: Decimal
    limit_price: Optional[Decimal]
    stop_price: Optional[Decimal]
    avg_fill_price: Optional[Decimal]
    status: OrderStatus
    submitted_at: Optional[datetime]
    updated_at: datetime
    filled_at: Optional[datetime]
    cancelled_at: Optional[datetime]
    rejected_at: Optional[datetime]
    rejection_reason: Optional[str]


class PositionResponse(BaseModel):
    """Position response model."""
    id: str
    account_id: str
    symbol: str
    quantity: Decimal
    avg_entry_price: Decimal
    current_price: Decimal
    market_value: Decimal
    unrealized_pnl: Decimal
    realized_pnl: Decimal
    total_cost_basis: Decimal
    is_open: bool
    opened_at: Optional[datetime]
    updated_at: datetime
    closed_at: Optional[datetime]


class PnLResponse(BaseModel):
    """P&L response model."""
    account_id: str
    total_equity: Decimal
    cash_balance: Decimal
    buying_power: Decimal
    margin_used: Decimal
    total_unrealized_pnl: Decimal
    total_realized_pnl: Decimal
    total_pnl: Decimal
    drawdown_pct: Decimal
    peak_equity: Decimal
    gross_exposure: Decimal
    net_exposure: Decimal
    long_exposure: Decimal
    short_exposure: Decimal
    num_positions: int
    sector_exposure: Dict[str, Decimal]
    currency_exposure: Dict[str, Decimal]
    timestamp: datetime


class StepResponse(BaseModel):
    """Step execution response."""
    account_id: str
    timestamp: datetime
    orders_processed: int
    fills_generated: int
    positions_updated: int
    total_unrealized_pnl: Decimal
    total_realized_pnl: Decimal
    risk_events: List[Dict[str, Any]]


class RiskCheckRequest(BaseModel):
    """Request to check risk for an order."""
    symbol: str
    side: OrderSide
    quantity: Decimal
    order_type: OrderType = OrderType.MARKET
    limit_price: Optional[Decimal] = None
    stop_price: Optional[Decimal] = None

    @field_validator('quantity', 'limit_price', 'stop_price', mode='before')
    @classmethod
    def parse_decimal(cls, v):
        if isinstance(v, (int, float, str)):
            return Decimal(str(v)) if v is not None else None
        return v


class RiskCheckResponse(BaseModel):
    """Risk check response."""
    action: PaperTradingRiskAction
    approved: bool
    adjusted_quantity: Optional[Decimal]
    violations: List[Dict[str, Any]]
    warnings: List[str]
    message: str


# ==================== Dependency Injection ====================

# Global state - in production use proper DI container
_paper_trading_state: Dict[str, Any] = {}


# Global state - in production use proper DI container
_paper_trading_state: Dict[str, Any] = {}

# MOCK_SYMBOLS from frontend - pre-populate paper trading engine with quotes
MOCK_SYMBOLS = [
    'AAPL', 'MSFT', 'GOOGL', 'AMZN', 'META', 'TSLA', 'NVDA', 'JPM', 'V', 'JNJ',
    'WMT', 'PG', 'MA', 'UNH', 'HD', 'BAC', 'XOM', 'CVX', 'PFE', 'KO'
]

# Base prices for mock symbols (approximate realistic prices)
MOCK_BASE_PRICES = {
    'AAPL': 185.0, 'MSFT': 380.0, 'GOOGL': 140.0, 'AMZN': 145.0, 'META': 320.0,
    'TSLA': 250.0, 'NVDA': 450.0, 'JPM': 155.0, 'V': 255.0, 'JNJ': 160.0,
    'WMT': 155.0, 'PG': 150.0, 'MA': 420.0, 'UNH': 500.0, 'HD': 320.0,
    'BAC': 35.0, 'XOM': 105.0, 'CVX': 155.0, 'PFE': 28.0, 'KO': 60.0,
}


def _get_market_data_provider() -> MarketDataProvider:
    """Get market data provider (internal)."""
    if 'market_data' not in _paper_trading_state:
        # Pre-populate with mock symbols so quote endpoints don't return 404
        initial_prices = {sym: MOCK_BASE_PRICES.get(sym, 100.0) for sym in MOCK_SYMBOLS}
        _paper_trading_state['market_data'] = InMemoryMarketDataProvider(initial_prices)
    return _paper_trading_state['market_data']


def _get_execution_engine() -> ExecutionEngine:
    """Get execution engine (internal)."""
    if 'execution_engine' not in _paper_trading_state:
        config = PaperTradingConfig()
        _paper_trading_state['execution_engine'] = ExecutionEngine(
            market_data=_get_market_data_provider(),
            slippage_model=SlippageModel(config.slippage),
            commission_model=CommissionModel(config.commission),
        )
    return _paper_trading_state['execution_engine']


def _get_portfolio_manager() -> PortfolioManager:
    """Get portfolio manager (internal)."""
    if 'portfolio_manager' not in _paper_trading_state:
        config = PaperTradingConfig()
        _paper_trading_state['portfolio_manager'] = PortfolioManager(
            market_data=_get_market_data_provider(),
            config=config,
        )
    return _paper_trading_state['portfolio_manager']


def _get_order_manager() -> OrderManager:
    """Get order manager (internal)."""
    if 'order_manager' not in _paper_trading_state:
        om = OrderManager(
            execution_engine=_get_execution_engine(),
            portfolio_manager=_get_portfolio_manager(),
            database=get_database(),  # Pass database for callbacks
        )
        # Set up callback to persist order updates to database
        def persist_order_update(order: Order):
            try:
                if om.database:
                    om.database.update_order(order)
            except Exception:
                pass  # Don't let DB errors break order processing
        om.on_order_update = persist_order_update
        _paper_trading_state['order_manager'] = om
    return _paper_trading_state['order_manager']


def _get_order_router() -> OrderRouter:
    """Get order router (internal)."""
    if 'order_router' not in _paper_trading_state:
        _paper_trading_state['order_router'] = OrderRouter(
            order_manager=_get_order_manager(),
        )
    return _paper_trading_state['order_router']


def _get_risk_manager(account_id: str = None) -> Optional[PaperTradingRiskManager]:
    """Get risk manager for an account (internal)."""
    # In practice, this would be per-account
    if account_id:
        return _paper_trading_state.get(f'risk_manager_{account_id}')
    return _paper_trading_state.get('risk_manager')


def get_database() -> PaperTradingDatabase:
    """Get database instance (FastAPI dependency)."""
    return get_db()


def get_market_data_provider() -> MarketDataProvider:
    """Get market data provider (FastAPI dependency)."""
    return _get_market_data_provider()


def get_execution_engine() -> ExecutionEngine:
    """Get execution engine (FastAPI dependency)."""
    return _get_execution_engine()


def get_portfolio_manager() -> PortfolioManager:
    """Get portfolio manager (FastAPI dependency)."""
    return _get_portfolio_manager()


def get_order_manager() -> OrderManager:
    """Get order manager (FastAPI dependency)."""
    return _get_order_manager()


def get_order_router() -> OrderRouter:
    """Get order router (FastAPI dependency)."""
    return _get_order_router()


def get_risk_manager(account_id: str = None) -> Optional[PaperTradingRiskManager]:
    """Get risk manager for an account (FastAPI dependency)."""
    return _get_risk_manager(account_id)


# ==================== Router ====================

router = APIRouter(prefix="/paper", tags=["Paper Trading"])


# --- Account Endpoints ---

@router.post("/account", response_model=AccountResponse, status_code=status.HTTP_201_CREATED)
async def create_account(
    request: AccountCreateRequest,
    db: PaperTradingDatabase = Depends(get_database),
):
    """Create a new paper trading account."""
    account_id = str(uuid4())
    now = datetime.now(timezone.utc)

    config = request.config or PaperTradingConfig()

    account = Account(
        id=account_id,
        name=request.name,
        initial_equity=request.initial_equity,
        cash_balance=request.initial_equity,
        buying_power=request.initial_equity * Decimal(str(config.margin.leverage)),
        margin_used=Decimal("0"),
        maintenance_margin=Decimal("0"),
        currency=request.currency,
        leverage=request.leverage,
        created_at=now,
        updated_at=now,
        is_active=True,
        config=config,
    )

    db.create_account(account)

    # Initialize portfolio manager for this account
    portfolio_manager = get_portfolio_manager()
    portfolio_manager.initialize_account(account)

    # Initialize risk manager
    risk_manager = create_risk_manager(account, portfolio_manager, config)
    _paper_trading_state[f'risk_manager_{account_id}'] = risk_manager
    _paper_trading_state['risk_manager'] = risk_manager  # Default

    return _account_to_response(account, portfolio_manager)


@router.get("/account/{account_id}", response_model=AccountResponse)
async def get_account(
    account_id: str,
    db: PaperTradingDatabase = Depends(get_database),
    portfolio_manager: PortfolioManager = Depends(get_portfolio_manager),
):
    """Get account by ID."""
    account = db.get_account(account_id)
    if not account:
        raise HTTPException(status_code=404, detail="Account not found")

    return _account_to_response(account, portfolio_manager)


@router.get("/account", response_model=List[AccountResponse])
async def list_accounts(
    active_only: bool = True,
    db: PaperTradingDatabase = Depends(get_database),
    portfolio_manager: PortfolioManager = Depends(get_portfolio_manager),
):
    """List all accounts."""
    accounts = db.list_accounts(active_only=active_only)
    return [_account_to_response(acc, portfolio_manager) for acc in accounts]


def _account_to_response(account: Account, portfolio_manager: PortfolioManager) -> AccountResponse:
    """Convert Account to response model."""
    # Get latest portfolio data
    positions = portfolio_manager.get_all_positions()
    unrealized_pnl = sum(p.unrealized_pnl for p in positions.values())
    realized_pnl = sum(p.realized_pnl for p in positions.values())

    return AccountResponse(
        id=account.id,
        name=account.name,
        initial_equity=account.initial_equity,
        cash_balance=account.cash_balance,
        buying_power=account.buying_power,
        margin_used=account.margin_used,
        maintenance_margin=account.maintenance_margin,
        currency=account.currency,
        leverage=account.leverage,
        effective_equity=account.effective_equity,
        unrealized_pnl=unrealized_pnl,
        realized_pnl=realized_pnl,
        created_at=account.created_at,
        updated_at=account.updated_at,
        is_active=account.is_active,
    )


# --- Order Endpoints ---

@router.post("/account/{account_id}/orders", response_model=OrderResponse, status_code=status.HTTP_201_CREATED)
async def create_order(
    account_id: str,
    request: OrderCreateRequest,
    db: PaperTradingDatabase = Depends(get_database),
    order_router: OrderRouter = Depends(get_order_router),
    risk_manager: PaperTradingRiskManager = Depends(get_risk_manager),
):
    """Place a new order with risk validation."""
    # Verify account exists
    account = db.get_account(account_id)
    if not account:
        raise HTTPException(status_code=404, detail="Account not found")

    # Risk check
    if risk_manager:
        from app.paper_trading.models import OrderRequest
        # Get market data provider for pricing
        market_data = get_market_data_provider()

        # Create an OrderRequest for risk check
        order_request = OrderRequest(
            account_id=account_id,
            symbol=request.symbol,
            side=request.side,
            order_type=request.order_type,
            time_in_force=request.time_in_force,
            quantity=request.quantity,
            limit_price=request.limit_price,
            stop_price=request.stop_price,
        )
        risk_result = risk_manager.validate_order(order_request, account, market_data)

        if not risk_result.approved:
            if risk_result.action == PaperTradingRiskAction.HALT:
                raise HTTPException(
                    status_code=403,
                    detail=f"Trading halted: {risk_result.message}"
                )
            elif risk_result.action == PaperTradingRiskAction.REJECT:
                raise HTTPException(
                    status_code=400,
                    detail=f"Order rejected by risk: {risk_result.message}; violations: {risk_result.violations}"
                )
            # For REDUCE, adjust quantity
            if risk_result.adjusted_quantity:
                request.quantity = Decimal(str(risk_result.adjusted_quantity))

    # Route order
    order = order_router.place_order(
        OrderRequest(
            account_id=account_id,
            symbol=request.symbol,
            side=request.side,
            order_type=request.order_type,
            time_in_force=request.time_in_force,
            quantity=request.quantity,
            limit_price=request.limit_price,
            stop_price=request.stop_price,
            client_order_id=request.client_order_id,
        )
    )

    # Persist order
    db.create_order(order)

    return _order_to_response(order)


@router.get("/account/{account_id}/orders", response_model=List[OrderResponse])
async def list_orders(
    account_id: str,
    status: Optional[OrderStatus] = None,
    symbol: Optional[str] = None,
    limit: int = Query(default=100, le=1000),
    offset: int = Query(default=0, ge=0),
    db: PaperTradingDatabase = Depends(get_database),
):
    """List orders for an account."""
    account = db.get_account(account_id)
    if not account:
        raise HTTPException(status_code=404, detail="Account not found")

    orders = db.list_orders(account_id, status=status, symbol=symbol, limit=limit, offset=offset)
    return [_order_to_response(o) for o in orders]


@router.get("/account/{account_id}/orders/{order_id}", response_model=OrderResponse)
async def get_order(
    account_id: str,
    order_id: str,
    db: PaperTradingDatabase = Depends(get_database),
):
    """Get a specific order."""
    order = db.get_order(order_id)
    if not order or order.account_id != account_id:
        raise HTTPException(status_code=404, detail="Order not found")
    return _order_to_response(order)


@router.post("/account/{account_id}/orders/{order_id}/cancel", response_model=OrderResponse)
async def cancel_order(
    account_id: str,
    order_id: str,
    db: PaperTradingDatabase = Depends(get_database),
    order_manager: OrderManager = Depends(get_order_manager),
):
    """Cancel an open order."""
    order = db.get_order(order_id)
    if not order or order.account_id != account_id:
        raise HTTPException(status_code=404, detail="Order not found")

    if order.status not in (OrderStatus.PENDING, OrderStatus.SUBMITTED, OrderStatus.PARTIAL):
        raise HTTPException(status_code=400, detail=f"Cannot cancel order in status {order.status}")

    success = order_manager.cancel_order(order_id)
    if not success:
        raise HTTPException(status_code=400, detail="Failed to cancel order")

    # Update in database
    order = order_manager.get_order(order_id)
    db.update_order(order)

    return _order_to_response(order)


def _order_to_response(order: Order) -> OrderResponse:
    """Convert Order to response model."""
    return OrderResponse(
        id=order.id,
        account_id=order.account_id,
        client_order_id=order.client_order_id,
        symbol=order.symbol,
        side=order.side,
        order_type=order.order_type,
        time_in_force=order.time_in_force,
        quantity=order.quantity,
        filled_quantity=order.filled_quantity,
        remaining_quantity=order.remaining_quantity,
        limit_price=order.limit_price,
        stop_price=order.stop_price,
        avg_fill_price=order.avg_fill_price,
        status=order.status,
        submitted_at=order.submitted_at,
        updated_at=order.updated_at,
        filled_at=order.filled_at,
        cancelled_at=order.cancelled_at,
        rejected_at=order.rejected_at,
        rejection_reason=order.rejected_reason,
    )


# --- Position Endpoints ---

@router.get("/account/{account_id}/positions", response_model=List[PositionResponse])
async def get_positions(
    account_id: str,
    open_only: bool = True,
    db: PaperTradingDatabase = Depends(get_database),
    portfolio_manager: PortfolioManager = Depends(get_portfolio_manager),
):
    """Get all positions for an account."""
    account = db.get_account(account_id)
    if not account:
        raise HTTPException(status_code=404, detail="Account not found")

    positions = portfolio_manager.get_all_positions()
    if open_only:
        positions = {k: v for k, v in positions.items() if v.is_open}

    return [_position_to_response(p) for p in positions.values()]


@router.get("/account/{account_id}/positions/{symbol}", response_model=PositionResponse)
async def get_position(
    account_id: str,
    symbol: str,
    db: PaperTradingDatabase = Depends(get_database),
    portfolio_manager: PortfolioManager = Depends(get_portfolio_manager),
):
    """Get a specific position."""
    account = db.get_account(account_id)
    if not account:
        raise HTTPException(status_code=404, detail="Account not found")

    position = portfolio_manager.get_position(symbol)
    if not position:
        raise HTTPException(status_code=404, detail="Position not found")

    return _position_to_response(position)


def _position_to_response(position: Position) -> PositionResponse:
    """Convert Position to response model."""
    return PositionResponse(
        id=position.id,
        account_id=position.account_id,
        symbol=position.symbol,
        quantity=position.quantity,
        avg_entry_price=position.avg_entry_price,
        current_price=position.current_price,
        market_value=position.market_value,
        unrealized_pnl=position.unrealized_pnl,
        realized_pnl=position.realized_pnl,
        total_cost_basis=position.total_cost_basis,
        is_open=position.is_open,
        opened_at=position.opened_at,
        updated_at=position.updated_at,
        closed_at=position.closed_at,
    )


# --- P&L Endpoint ---

@router.get("/account/{account_id}/pnl", response_model=PnLResponse)
async def get_pnl(
    account_id: str,
    db: PaperTradingDatabase = Depends(get_database),
    portfolio_manager: PortfolioManager = Depends(get_portfolio_manager),
):
    """Get P&L and portfolio summary for an account."""
    account = db.get_account(account_id)
    if not account:
        raise HTTPException(status_code=404, detail="Account not found")

    # Get portfolio snapshot
    snapshot = portfolio_manager.create_snapshot()

    # Get sector/currency exposure
    sector_exp = portfolio_manager.get_exposure_by_sector()
    currency_exp = portfolio_manager.get_exposure_by_currency()

    return PnLResponse(
        account_id=account_id,
        total_equity=snapshot.total_equity,
        cash_balance=snapshot.cash_balance,
        buying_power=snapshot.buying_power,
        margin_used=snapshot.margin_used,
        total_unrealized_pnl=snapshot.total_unrealized_pnl,
        total_realized_pnl=snapshot.total_realized_pnl,
        total_pnl=snapshot.total_unrealized_pnl + snapshot.total_realized_pnl,
        drawdown_pct=snapshot.drawdown_pct,
        peak_equity=snapshot.peak_equity,
        gross_exposure=snapshot.gross_exposure,
        net_exposure=snapshot.net_exposure,
        long_exposure=snapshot.long_exposure,
        short_exposure=snapshot.short_exposure,
        num_positions=snapshot.num_positions,
        sector_exposure=sector_exp,
        currency_exposure=currency_exp,
        timestamp=snapshot.timestamp,
    )


# --- Execution Step Endpoint ---

@router.post("/account/{account_id}/step", response_model=StepResponse)
async def step_execution(
    account_id: str,
    db: PaperTradingDatabase = Depends(get_database),
    order_router: OrderRouter = Depends(get_order_router),
    portfolio_manager: PortfolioManager = Depends(get_portfolio_manager),
    risk_manager: PaperTradingRiskManager = Depends(get_risk_manager),
):
    """Execute one simulation step: process pending orders, update marks, compute P&L."""
    # Get market data provider directly to avoid Depends resolution issues
    market_data = get_market_data_provider()
    account = db.get_account(account_id)
    if not account:
        raise HTTPException(status_code=404, detail="Account not found")

    # Ensure order manager uses the current database for persistence callbacks
    order_manager = order_router.order_manager
    order_manager.database = db

    # Process pending orders
    open_orders = db.get_open_orders(account_id)
    orders_processed = 0
    fills_generated = 0
    risk_events = []

    for order in open_orders:
        # Check risk before processing
        if risk_manager:
            # Convert Order to OrderRequest for validation
            from app.paper_trading.models import OrderRequest
            order_request = OrderRequest(
                account_id=account_id,
                symbol=order.symbol,
                side=order.side,
                order_type=order.order_type,
                time_in_force=order.time_in_force,
                quantity=order.quantity,
                limit_price=order.limit_price,
                stop_price=order.stop_price,
            )
            risk_result = risk_manager.validate_order(order_request, account, market_data)
            if risk_result.action == PaperTradingRiskAction.HALT:
                risk_events.append({
                    "type": "HALT",
                    "order_id": order.id,
                    "message": risk_result.message,
                })
                continue
            elif risk_result.action == PaperTradingRiskAction.REJECT:
                order_manager.reject_order(order.id, risk_result.message)
                db.update_order(order)
                risk_events.append({
                    "type": "REJECT",
                    "order_id": order.id,
                    "message": risk_result.message,
                })
                continue
            elif risk_result.adjusted_quantity:
                order.quantity = Decimal(str(risk_result.adjusted_quantity))
                order.remaining_quantity = order.quantity - order.filled_quantity

        # Execute order
        fills = order_router.execute_pending_order(order)
        if fills:
            fills_generated += len(fills)
            for fill in fills:
                db.create_fill(fill)
        orders_processed += 1

    # Update portfolio marks
    portfolio_manager.mark_to_market(market_data)

    # Update drawdown
    if risk_manager:
        risk_manager.update_drawdown()
        cb_status = risk_manager.get_circuit_breaker_status()
        if cb_status["should_reduce"]:
            risk_events.append({
                "type": "DRAWDOWN_WARNING",
                "message": f"Drawdown trigger: {cb_status}",
            })

    # Create snapshot
    snapshot = portfolio_manager.create_snapshot()
    db.create_snapshot(snapshot)

    # Update account from portfolio manager
    account.cash_balance = portfolio_manager.account.cash_balance
    account.buying_power = portfolio_manager.account.buying_power
    account.margin_used = portfolio_manager.account.margin_used
    account.updated_at = datetime.now(timezone.utc)
    db.update_account(account)

    # Save risk state
    if risk_manager:
        risk_manager.save_state()

    positions = portfolio_manager.get_all_positions()
    positions_updated = len(positions)
    total_unrealized = sum(p.unrealized_pnl for p in positions.values())
    total_realized = sum(p.realized_pnl for p in positions.values())

    return StepResponse(
        account_id=account_id,
        timestamp=datetime.now(timezone.utc),
        orders_processed=orders_processed,
        fills_generated=fills_generated,
        positions_updated=positions_updated,
        total_unrealized_pnl=total_unrealized,
        total_realized_pnl=total_realized,
        risk_events=risk_events,
    )


# --- Risk Check Endpoint ---

@router.post("/account/{account_id}/risk/check", response_model=RiskCheckResponse)
async def check_risk(
    account_id: str,
    request: RiskCheckRequest,
    db: PaperTradingDatabase = Depends(get_database),
    risk_manager: PaperTradingRiskManager = Depends(get_risk_manager),
    market_data: MarketDataProvider = Depends(get_market_data_provider),
):
    """Check risk for a hypothetical order without placing it."""
    account = db.get_account(account_id)
    if not account:
        raise HTTPException(status_code=404, detail="Account not found")

    if not risk_manager:
        raise HTTPException(status_code=503, detail="Risk manager not initialized")

    # Create OrderRequest for validation
    from app.paper_trading.models import OrderRequest
    order_request = OrderRequest(
        account_id=account_id,
        symbol=request.symbol,
        side=request.side,
        order_type=request.order_type,
        time_in_force=TimeInForce.DAY,
        quantity=request.quantity,
        limit_price=request.limit_price,
        stop_price=request.stop_price,
    )

    result = risk_manager.validate_order(order_request, account, market_data)

    return RiskCheckResponse(
        action=result.action,
        approved=result.approved,
        adjusted_quantity=Decimal(str(result.adjusted_quantity)) if result.adjusted_quantity else None,
        violations=result.violations,
        warnings=result.warnings,
        message=result.message,
    )


# --- Market Data Endpoint ---

@router.post("/market/quote")
async def set_market_quote(
    symbol: str,
    bid: Decimal,
    ask: Decimal,
    last: Decimal,
    bid_size: Decimal = Decimal("0"),
    ask_size: Decimal = Decimal("0"),
    source: str = "MANUAL",
    market_data: MarketDataProvider = Depends(get_market_data_provider),
):
    """Set a market price quote (for testing/simulation)."""
    quote = PriceQuote(
        symbol=symbol.upper(),
        bid=bid,
        ask=ask,
        last=last,
        bid_size=bid_size,
        ask_size=ask_size,
        timestamp=datetime.now(timezone.utc),
        source=source,
    )

    if hasattr(market_data, 'set_price'):
        market_data.set_price(symbol.upper(), quote)

    return {"status": "ok", "symbol": symbol.upper()}


@router.get("/market/quote/{symbol}", response_model=PriceQuote)
async def get_market_quote(
    symbol: str,
    market_data: MarketDataProvider = Depends(get_market_data_provider),
):
    """Get current market quote for a symbol."""
    quote = market_data.get_price(symbol.upper())
    if not quote:
        raise HTTPException(status_code=404, detail="No quote available for symbol")
    return quote


# --- Risk Events Endpoint ---

@router.get("/account/{account_id}/risk/events", response_model=List[RiskEvent])
async def get_risk_events(
    account_id: str,
    severity: Optional[str] = None,
    event_type: Optional[str] = None,
    limit: int = Query(default=100, le=1000),
    db: PaperTradingDatabase = Depends(get_database),
):
    """Get risk events for an account."""
    account = db.get_account(account_id)
    if not account:
        raise HTTPException(status_code=404, detail="Account not found")

    events = db.get_risk_events(account_id, severity=severity, event_type=event_type, limit=limit)
    return events


# --- Recovery & Reconciliation Endpoints ---

class RecoverResponse(BaseModel):
    """Response for account recovery."""
    account_id: str
    success: bool
    positions_restored: int
    orders_restored: int
    risk_state_restored: bool
    message: str


class ReconcileResponse(BaseModel):
    """Response for reconciliation."""
    account_id: str
    total_fills_checked: int
    discrepancies_found: int
    discrepancies: List[Dict[str, Any]]
    status: str


@router.post("/account/{account_id}/recover", response_model=RecoverResponse)
async def recover_account(
    account_id: str,
    db: PaperTradingDatabase = Depends(get_database),
    portfolio_manager: PortfolioManager = Depends(get_portfolio_manager),
    order_manager: OrderManager = Depends(get_order_manager),
    risk_manager: PaperTradingRiskManager = Depends(get_risk_manager),
):
    """Recover account state from database on restart.

    Restores:
    - All positions (open and closed)
    - All open orders
    - Risk tracking state (drawdown, circuit breaker, period metadata)
    - Fill history
    - Portfolio snapshots
    """
    account = db.get_account(account_id)
    if not account:
        raise HTTPException(status_code=404, detail="Account not found")

    # Set database references for persistence
    portfolio_manager.database = db
    order_manager.database = db
    if risk_manager:
        risk_manager.database = db

    # Restore positions and portfolio state
    positions_restored = 0
    try:
        if portfolio_manager.restore_from_database(account_id):
            positions_restored = len(portfolio_manager.get_all_positions())
    except Exception as e:
        raise HTTPException(status_code=500, detail=f"Failed to restore positions: {str(e)}")

    # Restore open orders
    orders_restored = 0
    try:
        orders_restored = order_manager.restore_open_orders(account_id)
    except Exception as e:
        raise HTTPException(status_code=500, detail=f"Failed to restore orders: {str(e)}")

    # Restore risk state
    risk_state_restored = False
    if risk_manager:
        try:
            risk_state_restored = risk_manager.restore_from_database()
        except Exception:
            risk_state_restored = False

    # Re-initialize account in portfolio manager with restored data
    portfolio_manager.initialize_account(account)

    return RecoverResponse(
        account_id=account_id,
        success=True,
        positions_restored=positions_restored,
        orders_restored=orders_restored,
        risk_state_restored=risk_state_restored,
        message=f"Recovery complete: {positions_restored} positions, {orders_restored} orders restored"
    )


@router.get("/account/{account_id}/reconcile", response_model=ReconcileResponse)
async def reconcile_account(
    account_id: str,
    db: PaperTradingDatabase = Depends(get_database),
    portfolio_manager: PortfolioManager = Depends(get_portfolio_manager),
):
    """Reconcile fills with external broker records.

    Compares local fill history with external source and reports discrepancies.
    """
    account = db.get_account(account_id)
    if not account:
        raise HTTPException(status_code=404, detail="Account not found")

    # Get recent fills from database
    local_fills = db.get_fills_for_account(account_id, limit=10000)

    # For now, compare with portfolio manager's fill history
    # In production, this would fetch from broker API
    portfolio_fills = portfolio_manager.get_fill_history()

    # Build lookup by fill ID for comparison
    local_by_id = {f.id: f for f in local_fills}
    portfolio_by_id = {f.id: f for f in portfolio_fills}

    discrepancies = []

    # Check for fills in DB but not in portfolio
    for fill_id, local_fill in local_by_id.items():
        if fill_id not in portfolio_by_id:
            discrepancies.append({
                "type": "MISSING_IN_PORTFOLIO",
                "fill_id": fill_id,
                "symbol": local_fill.symbol,
                "side": local_fill.side.value,
                "quantity": str(local_fill.quantity),
                "price": str(local_fill.price),
                "message": "Fill exists in database but not in portfolio manager"
            })

    # Check for fills in portfolio but not in DB
    for fill_id, pf_fill in portfolio_by_id.items():
        if fill_id not in local_by_id:
            discrepancies.append({
                "type": "MISSING_IN_DATABASE",
                "fill_id": fill_id,
                "symbol": pf_fill.symbol,
                "side": pf_fill.side.value,
                "quantity": str(pf_fill.quantity),
                "price": str(pf_fill.price),
                "message": "Fill exists in portfolio manager but not in database"
            })

    # Check for mismatched fills (same ID, different values)
    for fill_id in set(local_by_id.keys()) & set(portfolio_by_id.keys()):
        local = local_by_id[fill_id]
        pf = portfolio_by_id[fill_id]

        if local.symbol != pf.symbol or local.quantity != pf.quantity or local.price != pf.price:
            discrepancies.append({
                "type": "MISMATCH",
                "fill_id": fill_id,
                "symbol": local.symbol,
                "db_quantity": str(local.quantity),
                "portfolio_quantity": str(pf.quantity),
                "db_price": str(local.price),
                "portfolio_price": str(pf.price),
                "message": "Fill data differs between database and portfolio manager"
            })

    return ReconcileResponse(
        account_id=account_id,
        total_fills_checked=len(local_by_id) + len(portfolio_by_id) - len(set(local_by_id.keys()) & set(portfolio_by_id.keys())),
        discrepancies_found=len(discrepancies),
        discrepancies=discrepancies,
        status="RECONCILED" if len(discrepancies) == 0 else "DISCREPANCIES_FOUND"
    )


# ==================== Router Export ====================

def get_paper_trading_router() -> APIRouter:
    """Get the paper trading router."""
    return router