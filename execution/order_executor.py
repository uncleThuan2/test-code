"""
Order Execution Layer.
Manages order placement, tracking, and state management.
"""

from typing import Dict, Any, Optional, List, Set, Tuple
from datetime import datetime
from exchange.bybit_client import BybitClient
try:
    from exchange.binance_client import BinanceClient
    ExchangeClient = (BybitClient, BinanceClient)
except ImportError:
    ExchangeClient = BybitClient
from risk.risk_manager import RiskManager
from utils.logger import setup_logger
from config import Config


logger = setup_logger(__name__)


class OrderExecutor:
    """
    Order execution engine.
    Handles order placement with risk management and duplicate prevention.
    """
    
    def __init__(self, client):
        """
        Initialize order executor.

        Args:
            client: Exchange API client (BybitClient or BinanceClient).
        """
        self.client = client
        self.risk_manager = RiskManager()
        self.active_orders: Dict[str, Dict[str, Any]] = {}
        self.executed_signals: Set[str] = set()  # Prevent duplicate orders
        self.last_signal_time: Optional[datetime] = None
    
    def can_place_order(self, signal: str, symbol: str) -> Tuple[bool, str]:
        """
        Check if trade should be placed based on current state.
        Prevents duplicate orders on same signal.
        
        Args:
            signal (str): 'BUY' or 'SELL'.
            symbol (str): Trading pair.
            
        Returns:
            Tuple[bool, str]: (can_place, reason).
        """
        # Check for duplicate signal
        signal_key = f"{signal}_{symbol}"
        if signal_key in self.executed_signals:
            return False, f"Duplicate {signal} signal detected, skipping"
        
        # Check for existing opposite position
        try:
            positions = self.client.get_open_positions(symbol)
            if positions:
                position = positions[0]
                current_side = position.get("side")
                
                # Prevent opening same-direction position
                if signal == "BUY" and current_side == "Buy":
                    return False, f"Already have open Buy position for {symbol}"
                if signal == "SELL" and current_side == "Sell":
                    return False, f"Already have open Sell position for {symbol}"
        except Exception as e:
            logger.warning(f"Could not check existing positions: {str(e)}")
            # Continue anyway, allow order placement
        
        return True, "Ready to place order"
    
    def execute_trade(
        self,
        symbol: str,
        signal: str,
        current_price: float,
    ) -> Optional[Dict[str, Any]]:
        """
        Execute a trade based on signal.
        
        Args:
            symbol (str): Trading pair (e.g., 'BTCUSDT').
            signal (str): 'BUY' or 'SELL'.
            current_price (float): Current market price.
            
        Returns:
            Dict: Order response, or None if order not placed.
        """
        if signal not in ['BUY', 'SELL']:
            logger.error(f"Invalid signal: {signal}")
            return None
        
        # Check if order can be placed
        can_place, reason = self.can_place_order(signal, symbol)
        if not can_place:
            logger.info(reason)
            return None
        
        # Calculate risk parameters
        stop_loss, take_profit = self.risk_manager.calculate_stop_loss_and_tp(
            entry_price=current_price,
            side=signal.capitalize(),
        )
        
        position_size = self.risk_manager.calculate_position_size(
            entry_price=current_price,
            stop_loss=stop_loss,
        )
        
        # Validate trade
        is_valid, validation_msg = self.risk_manager.validate_trade(
            entry_price=current_price,
            stop_loss=stop_loss,
            position_size=position_size,
            side=signal.capitalize(),
        )
        
        if not is_valid:
            logger.error(f"Trade validation failed: {validation_msg}")
            return None
        
        # Get risk summary
        risk_summary = self.risk_manager.get_risk_summary(
            entry_price=current_price,
            stop_loss=stop_loss,
            take_profit=take_profit,
            position_size=position_size,
        )
        
        logger.info(
            f"Risk Summary: Risk/Reward = {risk_summary['risk_reward_ratio']:.2f}, "
            f"Risk = {risk_summary['risk_percent']:.2f}%, "
            f"Reward = {risk_summary['reward_percent']:.2f}%"
        )
        
        try:
            # Place market order
            order_response = self.client.place_order(
                symbol=symbol,
                side=signal.capitalize(),
                order_type="Market",
                qty=position_size,
                stop_loss=stop_loss,
                take_profit=take_profit,
            )
            
            order_id = order_response.get("orderId")
            
            # Track order
            self.active_orders[order_id] = {
                'symbol': symbol,
                'signal': signal,
                'entry_price': current_price,
                'stop_loss': stop_loss,
                'take_profit': take_profit,
                'position_size': position_size,
                'timestamp': datetime.now(),
                'order_id': order_id,
                'risk_summary': risk_summary,
            }
            
            # Mark signal as executed
            self.executed_signals.add(f"{signal}_{symbol}")
            self.last_signal_time = datetime.now()
            
            logger.info(
                f"✓ Trade executed: {signal} {position_size} {symbol} "
                f"@ {current_price:.2f}, SL={stop_loss:.2f}, TP={take_profit:.2f}"
            )
            
            return order_response
        
        except Exception as e:
            logger.error(f"Failed to execute trade: {str(e)}")
            return None
    
    def close_position(
        self,
        symbol: str,
        side: str,
        reason: str = "Manual close"
    ) -> bool:
        """
        Close an open position.
        
        Args:
            symbol (str): Trading pair.
            side (str): 'Buy' or 'Sell' (the direction to close).
            reason (str): Reason for closing.
            
        Returns:
            bool: True if close order placed successfully.
        """
        try:
            # Get open positions
            positions = self.client.get_open_positions(symbol)
            
            if not positions:
                logger.warning(f"No open position for {symbol}")
                return False
            
            position = positions[0]
            position_size = float(position.get("size", 0))
            
            if position_size == 0:
                logger.warning(f"Position size is 0 for {symbol}")
                return False
            
            # Close by opening opposite position
            opposite_side = "Sell" if side == "Buy" else "Buy"
            
            close_response = self.client.place_order(
                symbol=symbol,
                side=opposite_side,
                order_type="Market",
                qty=position_size,
            )
            
            logger.info(
                f"Position closed for {symbol}: {position_size} @ {reason}"
            )
            
            # Reset signal tracking for this symbol
            self.executed_signals.discard(f"BUY_{symbol}")
            self.executed_signals.discard(f"SELL_{symbol}")
            
            return True
        
        except Exception as e:
            logger.error(f"Failed to close position for {symbol}: {str(e)}")
            return False
    
    def get_active_orders(self) -> Dict[str, Dict[str, Any]]:
        """
        Get all active orders.
        
        Returns:
            Dict: Active orders by order ID.
        """
        return self.active_orders.copy()
    
    def update_order_status(self, symbol: str) -> None:
        """
        Update status of an order from API.
        
        Args:
            symbol (str): Trading pair.
        """
        try:
            positions = self.client.get_open_positions(symbol)
            
            if positions:
                position = positions[0]
                logger.debug(
                    f"Position update for {symbol}: "
                    f"Size={position.get('size')}, "
                    f"Entry={position.get('avgPrice')}"
                )
        
        except Exception as e:
            logger.warning(f"Could not update order status: {str(e)}")
    
    def reset_signal_tracking(self, symbol: str) -> None:
        """
        Reset signal tracking for a symbol (allows new signals).
        
        Args:
            symbol (str): Trading pair.
        """
        self.executed_signals.discard(f"BUY_{symbol}")
        self.executed_signals.discard(f"SELL_{symbol}")
        logger.info(f"Signal tracking reset for {symbol}")
