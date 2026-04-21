"""
Advanced Position Sizing Engine.
Calculates position size based on account balance, ATR, and risk tolerance.
For futures trading with leverage control.
"""

from typing import Dict, Any, Optional, Tuple
from dataclasses import dataclass
from enum import Enum
from utils.logger import setup_logger
from config import Config


logger = setup_logger(__name__)


class PositionMode(Enum):
    """Position sizing modes."""
    FIXED = "fixed"  # Fixed size
    PERCENT_ATR = "percent_atr"  # Percent of account / ATR distance
    VOL_ADJUSTED = "vol_adjusted"  # Volatility-adjusted Kelly criterion


@dataclass
class PositionSize:
    """Position sizing result."""
    quantity: float  # How much to trade
    leverage: float  # Leverage to use
    notional_value: float  # Quantity * entry price
    risk_usd: float  # Max loss in USD
    reward_usd: float  # Max profit in USD
    risk_reward_ratio: float  # Reward / Risk


class AdvancedPositionSizer:
    """
    Intelligent position sizing for futures trading.
    Adapts to account balance, volatility, and risk limits.
    
    Philosophy:
    - Trade less, but high quality
    - Preserve capital above all
    - Risk 0.5-1% per trade for small accounts
    - Never risk more than 2% even for large accounts
    """
    
    def __init__(
        self,
        account_balance: float,
        risk_percent: float = 1.0,
        max_leverage: float = 1.0,
    ):
        """
        Initialize position sizer.
        
        Args:
            account_balance (float): Current account balance in USDT.
            risk_percent (float): Max risk % per trade (0.5-2%).
            max_leverage (float): Max leverage allowed (1.0 = no margin).
        """
        self.account_balance = account_balance
        self.risk_percent = max(0.5, min(risk_percent, 2.0))  # Clamp 0.5-2%
        self.max_leverage = max(1.0, max_leverage)  # Min 1x
        self.mode = PositionMode.PERCENT_ATR
    
    def calculate_max_risk_amount(self) -> float:
        """
        Calculate max USD amount to risk per trade.
        
        Returns:
            float: Max loss allowed in USD.
        """
        return self.account_balance * (self.risk_percent / 100)
    
    def calculate_quantity_atr(
        self,
        entry_price: float,
        atr: float,
        stop_loss_distance: Optional[float] = None,
    ) -> PositionSize:
        """
        Calculate position size using ATR-based method.
        
        Strategy:
        - Risk amount = 1% of account
        - Stop loss distance = ATR (or custom)
        - Quantity = Risk amount / SL distance
        
        Example:
            Account: 100 USDT
            Risk 1% = 1 USDT
            Entry: 40000, ATR: 300 (SL at 39700)
            Quantity = 1 / 300 = 0.00333 BTC
            Loss if SL = 0.00333 * 300 = 1 USDT ✓
        
        Args:
            entry_price (float): Entry price.
            atr (float): Average True Range (volatility).
            stop_loss_distance (float, optional): Custom SL distance.
            
        Returns:
            PositionSize: Calculated position.
        """
        # Use ATR as SL distance if not provided
        sl_distance = stop_loss_distance if stop_loss_distance else atr
        
        if sl_distance <= 0:
            logger.error(f"Invalid SL distance: {sl_distance}")
            return PositionSize(0, 0, 0, 0, 0, 0)
        
        # Risk amount = 1% of account
        max_risk = self.calculate_max_risk_amount()
        
        # Position size = Risk / SL distance
        # This ensures: loss_if_sl = quantity * sl_distance = max_risk
        quantity = max_risk / sl_distance
        
        # Apply leverage (increase quantity)
        # For margin trading: actual_quantity = quantity * leverage
        leverage = 1.0  # Default: no margin
        actual_quantity = quantity * leverage
        
        # Calculate values
        notional_value = actual_quantity * entry_price
        stop_loss_price = entry_price - sl_distance
        take_profit_price = entry_price + (sl_distance * 1.5)  # 1:1.5 ratio
        
        reward = actual_quantity * (take_profit_price - entry_price)
        reward_usd = reward
        risk_usd = max_risk
        risk_reward_ratio = reward_usd / risk_usd if risk_usd > 0 else 0
        
        logger.debug(
            f"ATR Position Calc: Entry={entry_price:.2f}, ATR={atr:.2f}, "
            f"Qty={actual_quantity:.8f}, Risk={risk_usd:.2f}$, "
            f"Reward={reward_usd:.2f}$, RR={risk_reward_ratio:.2f}x"
        )
        
        return PositionSize(
            quantity=actual_quantity,
            leverage=leverage,
            notional_value=notional_value,
            risk_usd=risk_usd,
            reward_usd=reward_usd,
            risk_reward_ratio=risk_reward_ratio,
        )
    
    def calculate_quantity_fixed(
        self,
        entry_price: float,
        stop_loss: float,
        leverage: float = 1.0,
    ) -> PositionSize:
        """
        Calculate position size using fixed risk method.
        Risk = entry - stop_loss distance
        
        Args:
            entry_price (float): Entry price.
            stop_loss (float): Stop loss price.
            leverage (float): Leverage to apply.
            
        Returns:
            PositionSize: Calculated position.
        """
        sl_distance = abs(entry_price - stop_loss)
        
        if sl_distance <= 0:
            logger.error(f"Invalid stop loss: {stop_loss}")
            return PositionSize(0, 0, 0, 0, 0, 0)
        
        # Risk amount
        max_risk = self.calculate_max_risk_amount()
        
        # Position size
        quantity = (max_risk / sl_distance) * leverage
        
        # Calculate values
        notional_value = quantity * entry_price
        take_profit = entry_price + (sl_distance * 1.5)
        
        reward = quantity * (take_profit - entry_price)
        
        return PositionSize(
            quantity=quantity,
            leverage=leverage,
            notional_value=notional_value,
            risk_usd=max_risk,
            reward_usd=reward,
            risk_reward_ratio=reward / max_risk if max_risk > 0 else 0,
        )
    
    def validate_position_size(
        self,
        position: PositionSize,
        max_position_ratio: float = 0.05,  # Max 5% of account
    ) -> Tuple[bool, str]:
        """
        Validate position size against risk constraints.
        
        Args:
            position (PositionSize): Position to validate.
            max_position_ratio (float): Max notional value as % of account.
            
        Returns:
            Tuple[bool, str]: (is_valid, reason).
        """
        # Check minimum size
        if position.quantity <= 0:
            return False, "Position quantity must be > 0"
        
        # Check risk/reward ratio
        if position.risk_reward_ratio < 1.0:
            return False, f"Risk/Reward {position.risk_reward_ratio:.2f}x is too low (min 1:1)"
        
        # Check max position size (% of account)
        max_notional = self.account_balance * max_position_ratio
        if position.notional_value > max_notional:
            return False, (
                f"Position notional {position.notional_value:.2f}$ exceeds max "
                f"({max_position_ratio*100}% of account = {max_notional:.2f}$)"
            )
        
        # Check leverage
        if position.leverage > self.max_leverage:
            return False, f"Leverage {position.leverage}x exceeds max {self.max_leverage}x"
        
        # Check risk amount
        max_risk = self.calculate_max_risk_amount()
        if position.risk_usd > max_risk * 1.1:  # Allow 10% margin
            return False, f"Risk {position.risk_usd:.2f}$ exceeds max {max_risk:.2f}$"
        
        return True, "Position size valid"
    
    def adjust_for_volatility(
        self,
        base_quantity: float,
        atr_percentile: float,  # 0-1: where current ATR sits vs historical
    ) -> float:
        """
        Adjust quantity based on volatility.
        Higher volatility = smaller position (preserve capital)
        Lower volatility = larger position (hit harder)
        
        Args:
            base_quantity (float): Base quantity.
            atr_percentile (float): 0.0=low volatility, 1.0=high volatility.
            
        Returns:
            float: Adjusted quantity.
        """
        # When volatility is high (0.8+), reduce by 30%
        # When volatility is low (0.2-), increase by 20%
        if atr_percentile > 0.8:
            adj = 0.7  # 30% reduction
        elif atr_percentile > 0.6:
            adj = 0.85  # 15% reduction
        elif atr_percentile < 0.2:
            adj = 1.2  # 20% increase
        elif atr_percentile < 0.4:
            adj = 1.1  # 10% increase
        else:
            adj = 1.0  # Normal volatility
        
        adjusted = base_quantity * adj
        logger.debug(
            f"Volatility adjustment: {atr_percentile:.1%} → {adj:.0%} multiplier. "
            f"{base_quantity:.8f} → {adjusted:.8f}"
        )
        
        return adjusted
    
    def get_position_summary(self, position: PositionSize) -> Dict[str, Any]:
        """
        Get nice summary of position for logging.
        
        Args:
            position (PositionSize): Position to summarize.
            
        Returns:
            Dict: Summary data.
        """
        return {
            'quantity': f"{position.quantity:.8f}",
            'leverage': f"{position.leverage:.1f}x",
            'notional': f"{position.notional_value:.2f}$",
            'risk': f"{position.risk_usd:.2f}$",
            'reward': f"{position.reward_usd:.2f}$",
            'risk_reward': f"1:{position.risk_reward_ratio:.2f}",
            'account_risk_percent': f"{(position.risk_usd/self.account_balance)*100:.2f}%",
        }
    
    def update_balance(self, new_balance: float) -> None:
        """
        Update account balance (after trades).
        
        Args:
            new_balance (float): New account balance.
        """
        change = new_balance - self.account_balance
        change_pct = (change / self.account_balance) * 100 if self.account_balance > 0 else 0
        
        logger.info(
            f"Account updated: {self.account_balance:.2f}$ → {new_balance:.2f}$ "
            f"({change:+.2f}$ / {change_pct:+.2f}%)"
        )
        
        self.account_balance = new_balance
