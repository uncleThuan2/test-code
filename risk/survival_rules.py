"""
Survival Rules Engine.
Implements rules to prevent trader death: excessive losses, overtrading, etc.

Rules (Bộ luật sống còn):
1. Stop after 3 consecutive losses
2. Stop if daily loss > 3%
3. Don't trade during high volatility spikes
4. Avoid large spreads
5. Skip major news events
6. Enforce daily trade limit
"""

from typing import Dict, Any, List, Tuple, Optional
from datetime import datetime, timedelta
from dataclasses import dataclass, field
from enum import Enum
from utils.logger import setup_logger
from config import Config


logger = setup_logger(__name__)


class TradeResult(Enum):
    """Trade outcome."""
    WIN = "win"
    LOSS = "loss"
    BREAK_EVEN = "break_even"
    UNKNOWN = "unknown"


@dataclass
class DailyStats:
    """Daily trading statistics."""
    date: str  # YYYY-MM-DD
    trades_count: int = 0
    wins: int = 0
    losses: int = 0
    break_evens: int = 0
    pnl_usd: float = 0.0
    pnl_percent: float = 0.0
    max_loss: float = 0.0
    max_win: float = 0.0
    consecutive_losses: int = 0


@dataclass
class BotStatus:
    """Bot trading status."""
    is_trading_allowed: bool = True
    reason: str = ""
    stop_until: Optional[datetime] = None


class SurvivalRules:
    """
    Survival rules engine for capital preservation.
    
    Philosophy:
    - Preserve capital first
    - Take good trades only
    - Rest when losing
    - Avoid dangerous conditions
    """
    
    def __init__(
        self,
        max_consecutive_losses: int = 3,
        max_daily_loss_percent: float = 3.0,
        max_daily_trades: int = 10,
        vol_spike_threshold: float = 0.8,  # 0-1
        max_spread_bps: float = 50,  # Basis points
    ):
        """
        Initialize survival rules.
        
        Args:
            max_consecutive_losses (int): Stop trading after N losses in a row.
            max_daily_loss_percent (float): Stop if day loss > this %.
            max_daily_trades (int): Don't trade more than N times per day.
            vol_spike_threshold (float): ATR percentile to flag volatility spike.
            max_spread_bps (float): Max spread in basis points.
        """
        self.max_consecutive_losses = max_consecutive_losses
        self.max_daily_loss_percent = max_daily_loss_percent
        self.max_daily_trades = max_daily_trades
        self.vol_spike_threshold = vol_spike_threshold
        self.max_spread_bps = max_spread_bps
        
        # State tracking
        self.daily_stats = self._create_daily_stats()
        self.consecutive_losses = 0
        self.trading_disabled_until: Optional[datetime] = None
    
    def _create_daily_stats(self) -> DailyStats:
        """Create today's stats."""
        today = datetime.now().strftime('%Y-%m-%d')
        return DailyStats(date=today)
    
    def _check_daily_boundary(self) -> None:
        """Reset stats if new day."""
        today = datetime.now().strftime('%Y-%m-%d')
        if today != self.daily_stats.date:
            logger.info(
                f"Daily stats: {self.daily_stats.trades_count} trades, "
                f"W/L={self.daily_stats.wins}/{self.daily_stats.losses}, "
                f"PNL={self.daily_stats.pnl_usd:+.2f}$ ({self.daily_stats.pnl_percent:+.2f}%)"
            )
            self.daily_stats = self._create_daily_stats()
            self.consecutive_losses = 0  # Reset loss streak daily
    
    def check_can_trade(
        self,
        current_vol_percentile: Optional[float] = None,
        current_spread_bps: float = 0,
    ) -> BotStatus:
        """
        Check if bot is allowed to trade now.
        
        Args:
            current_vol_percentile (float): Current ATR percentile (0-1).
            current_spread_bps (float): Current bid-ask spread in basis points.
            
        Returns:
            BotStatus: Trading allowed and reason.
        """
        self._check_daily_boundary()
        
        # Rule 1: Check if trading is paused
        if self.trading_disabled_until:
            if datetime.now() < self.trading_disabled_until:
                elapsed = (self.trading_disabled_until - datetime.now()).total_seconds()
                return BotStatus(
                    is_trading_allowed=False,
                    reason=f"Trading paused for {elapsed:.0f}s more"
                )
            else:
                self.trading_disabled_until = None  # Resume
        
        # Rule 2: Check consecutive losses
        if self.consecutive_losses >= self.max_consecutive_losses:
            self._pause_trading(minutes=30)
            return BotStatus(
                is_trading_allowed=False,
                reason=f"{self.consecutive_losses} consecutive losses. Pausing 30min"
            )
        
        # Rule 3: Check daily loss limit
        if self.daily_stats.pnl_percent < -self.max_daily_loss_percent:
            self._pause_trading(minutes=60)
            return BotStatus(
                is_trading_allowed=False,
                reason=f"Daily loss {self.daily_stats.pnl_percent:.2f}% > {-self.max_daily_loss_percent}%. Pausing 1h"
            )
        
        # Rule 4: Check daily trade limit
        if self.daily_stats.trades_count >= self.max_daily_trades:
            self._pause_trading(minutes=120)
            return BotStatus(
                is_trading_allowed=False,
                reason=f"Daily limit {self.daily_stats.trades_count} trades reached. Pausing 2h"
            )
        
        # Rule 5: Check volatility spike
        if current_vol_percentile and current_vol_percentile > self.vol_spike_threshold:
            return BotStatus(
                is_trading_allowed=False,
                reason=f"High volatility spike: {current_vol_percentile:.1%}. Waiting..."
            )
        
        # Rule 6: Check spread
        if current_spread_bps > self.max_spread_bps:
            return BotStatus(
                is_trading_allowed=False,
                reason=f"Spread {current_spread_bps:.0f} bps > {self.max_spread_bps}. Too wide"
            )
        
        # All checks passed
        return BotStatus(is_trading_allowed=True, reason="Ready to trade")
    
    def record_trade(
        self,
        pnl_usd: float,
        entry_price: float,
        exit_price: float,
    ) -> None:
        """
        Record completed trade result.
        
        Args:
            pnl_usd (float): Profit/loss in USD.
            entry_price (float): Entry price.
            exit_price (float): Exit price.
        """
        self._check_daily_boundary()
        
        # Determine result
        if pnl_usd > 0:
            result = TradeResult.WIN
            self.consecutive_losses = 0
            self.daily_stats.wins += 1
        elif pnl_usd < 0:
            result = TradeResult.LOSS
            self.consecutive_losses += 1
            self.daily_stats.losses += 1
        else:
            result = TradeResult.BREAK_EVEN
            self.daily_stats.break_evens += 1
        
        # Update stats
        self.daily_stats.trades_count += 1
        self.daily_stats.pnl_usd += pnl_usd
        self.daily_stats.max_win = max(self.daily_stats.max_win, pnl_usd)
        self.daily_stats.max_loss = min(self.daily_stats.max_loss, pnl_usd)
        
        # Calculate daily PNL %
        # Assuming we started with account balance
        account_balance = Config.ACCOUNT_BALANCE  # Need to add to config
        if account_balance > 0:
            self.daily_stats.pnl_percent = (self.daily_stats.pnl_usd / account_balance) * 100
        
        logger.info(
            f"Trade closed: {result.value} | PNL={pnl_usd:+.2f}$ | "
            f"Daily: {self.daily_stats.pnl_usd:+.2f}$ ({self.daily_stats.pnl_percent:+.2f}%) | "
            f"Streak: {self.consecutive_losses if result == TradeResult.LOSS else 'reset'}"
        )
        
        # Trigger survival rules checks
        status = self.check_can_trade()
        if not status.is_trading_allowed:
            logger.warning(f"Survival rule triggered: {status.reason}")
    
    def _pause_trading(self, minutes: int) -> None:
        """
        Pause trading for N minutes.
        
        Args:
            minutes (int): Minutes to pause.
        """
        self.trading_disabled_until = datetime.now() + timedelta(minutes=minutes)
        logger.warning(
            f"🛑 TRADING PAUSED for {minutes} minutes until "
            f"{self.trading_disabled_until.strftime('%H:%M:%S')}"
        )
    
    def reset_daily_loss(self) -> None:
        """
        Manually reset daily loss counter (admin only).
        Use with caution!
        """
        logger.warning("⚠️  Manually resetting daily loss counter")
        self.daily_stats.pnl_usd = 0
        self.daily_stats.pnl_percent = 0
        self.consecutive_losses = 0
    
    def get_status(self) -> Dict[str, Any]:
        """Get full status report."""
        self._check_daily_boundary()
        can_trade = self.check_can_trade()
        
        return {
            'can_trade': can_trade.is_trading_allowed,
            'reason': can_trade.reason,
            'daily': {
                'date': self.daily_stats.date,
                'trades': self.daily_stats.trades_count,
                'wins': self.daily_stats.wins,
                'losses': self.daily_stats.losses,
                'break_evens': self.daily_stats.break_evens,
                'win_rate': (self.daily_stats.wins / max(1, self.daily_stats.trades_count)) * 100,
                'pnl_usd': self.daily_stats.pnl_usd,
                'pnl_percent': self.daily_stats.pnl_percent,
                'max_win': self.daily_stats.max_win,
                'max_loss': self.daily_stats.max_loss,
            },
            'consecutive_losses': self.consecutive_losses,
            'max_consecutive_losses': self.max_consecutive_losses,
            'trading_paused_until': self.trading_disabled_until.isoformat() if self.trading_disabled_until else None,
        }
    
    def get_daily_summary(self) -> str:
        """Get printable daily summary."""
        self._check_daily_boundary()
        
        stats = self.daily_stats
        win_rate = (stats.wins / max(1, stats.trades_count)) * 100 if stats.trades_count > 0 else 0
        
        return (
            f"Daily Stats ({stats.date}):\n"
            f"  Trades: {stats.trades_count} | W/L: {stats.wins}/{stats.losses} "
            f"| WinRate: {win_rate:.1f}%\n"
            f"  PNL: {stats.pnl_usd:+.2f}$ ({stats.pnl_percent:+.2f}%)\n"
            f"  Range: {stats.max_win:+.2f}$ to {stats.max_loss:+.2f}$\n"
            f"  Consecutive Losses: {self.consecutive_losses}/{self.max_consecutive_losses}"
        )
