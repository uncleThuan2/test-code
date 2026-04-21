"""
Risk Management Layer.
Manages position sizing, stop loss, take profit, and risk exposure.
"""

from typing import Dict, Any, Optional, Tuple
from dataclasses import dataclass
from utils.logger import setup_logger
from config import Config


logger = setup_logger(__name__)


@dataclass
class RiskParameters:
    """Risk parameters for a trade."""
    entry_price: float
    position_size: float
    stop_loss: float
    take_profit: float
    risk_percent: float
    max_risk_usd: float


class RiskManager:
    """
    Risk management for trading operations.
    Calculates position sizing, stop loss, and take profit levels.
    """
    
    def __init__(self):
        """Initialize risk manager."""
        self.risk_percent = Config.RISK_PERCENT
        self.stop_loss_percent = Config.STOP_LOSS_PERCENT
        self.take_profit_percent = Config.TAKE_PROFIT_PERCENT
        self.max_position_size = Config.MAX_POSITION_SIZE
        self.position_size = Config.POSITION_SIZE
        self.account_balance = Config.ACCOUNT_BALANCE
    
    def calculate_position_size(
        self,
        entry_price: float,
        stop_loss: float,
    ) -> float:
        """
        Calculate position size based on risk percentage.
        
        Args:
            entry_price (float): Entry price.
            stop_loss (float): Stop loss price.
            
        Returns:
            float: Position size in base currency.
        """
        price_diff = abs(entry_price - stop_loss)
        
        if price_diff == 0:
            return min(self.position_size, self.max_position_size)
        
        # Position size = (Risk amount) / (Price distance to SL)
        # Simplified: use configured position size as base
        size = min(self.position_size, self.max_position_size)
        
        logger.debug(
            f"Calculated position size: {size} "
            f"(Entry: {entry_price}, SL: {stop_loss})"
        )
        
        return size
    
    def calculate_stop_loss_and_tp(
        self,
        entry_price: float,
        side: str,
    ) -> Tuple[float, float]:
        """
        Calculate stop loss and take profit prices.
        
        Args:
            entry_price (float): Entry price.
            side (str): 'Buy' or 'Sell'.
            
        Returns:
            Tuple[float, float]: (stop_loss_price, take_profit_price).
        """
        if side == "Buy":
            sl = entry_price * (1 - self.stop_loss_percent / 100)
            tp = entry_price * (1 + self.take_profit_percent / 100)
        else:  # Sell
            sl = entry_price * (1 + self.stop_loss_percent / 100)
            tp = entry_price * (1 - self.take_profit_percent / 100)
        
        logger.debug(
            f"Risk levels calculated for {side}: "
            f"SL={sl:.2f}, TP={tp:.2f}"
        )
        
        return sl, tp
    
    def validate_trade(
        self,
        entry_price: float,
        stop_loss: float,
        position_size: float,
        side: str,
    ) -> Tuple[bool, str]:
        """
        Validate trade parameters against risk constraints.
        
        Args:
            entry_price (float): Entry price.
            stop_loss (float): Stop loss price.
            position_size (float): Position size.
            side (str): 'Buy' or 'Sell'.
            
        Returns:
            Tuple[bool, str]: (is_valid, message).
        """
        # Check position size
        if position_size <= 0:
            return False, "Position size must be greater than 0"
        
        if position_size > self.max_position_size:
            return False, f"Position size {position_size} exceeds max {self.max_position_size}"
        
        # Check entry and stop loss
        if entry_price <= 0 or stop_loss <= 0:
            return False, "Entry and stop loss prices must be positive"
        
        # For Buy orders: SL should be below entry
        # For Sell orders: SL should be above entry
        if side == "Buy" and stop_loss >= entry_price:
            return False, "Stop loss must be below entry price for Buy orders"
        
        if side == "Sell" and stop_loss <= entry_price:
            return False, "Stop loss must be above entry price for Sell orders"
        
        # Calculate risk
        risk_distance = abs(entry_price - stop_loss) / entry_price
        if risk_distance > (self.stop_loss_percent / 100) * 1.5:
            logger.warning(
                f"Risk distance {risk_distance:.2%} seems large, "
                f"max expected ~{self.stop_loss_percent / 100:.2%}"
            )
        
        return True, "Trade parameters valid"
    
    def get_risk_summary(
        self,
        entry_price: float,
        stop_loss: float,
        take_profit: float,
        position_size: float,
    ) -> Dict[str, Any]:
        """
        Get risk summary for a potential trade.
        
        Args:
            entry_price (float): Entry price.
            stop_loss (float): Stop loss price.
            take_profit (float): Take profit price.
            position_size (float): Position size.
            
        Returns:
            Dict: Risk metrics and summary.
        """
        risk_distance = abs(entry_price - stop_loss)
        reward_distance = abs(take_profit - entry_price)
        
        risk_reward_ratio = (
            reward_distance / risk_distance
            if risk_distance > 0
            else 0
        )
        
        return {
            'entry_price': entry_price,
            'stop_loss': stop_loss,
            'take_profit': take_profit,
            'position_size': position_size,
            'risk_distance': risk_distance,
            'reward_distance': reward_distance,
            'risk_reward_ratio': risk_reward_ratio,
            'risk_percent': (risk_distance / entry_price) * 100,
            'reward_percent': (reward_distance / entry_price) * 100,
        }
