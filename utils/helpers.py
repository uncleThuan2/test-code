"""
Helper utilities for the trading bot.
"""

from typing import List, Dict, Any
from datetime import datetime


def format_price(price: float, decimals: int = 2) -> str:
    """
    Format price for display.
    
    Args:
        price (float): Price value.
        decimals (int): Decimal places.
        
    Returns:
        str: Formatted price string.
    """
    return f"{price:,.{decimals}f}"


def format_percentage(value: float, decimals: int = 2) -> str:
    """
    Format percentage for display.
    
    Args:
        value (float): Percentage value.
        decimals (int): Decimal places.
        
    Returns:
        str: Formatted percentage string.
    """
    return f"{value:.{decimals}f}%"


def timestamp_to_datetime(timestamp_ms: int) -> datetime:
    """
    Convert Bybit timestamp (milliseconds) to datetime.
    
    Args:
        timestamp_ms (int): Timestamp in milliseconds.
        
    Returns:
        datetime: Converted datetime object.
    """
    return datetime.fromtimestamp(timestamp_ms / 1000)


def get_candle_close(candle: List[str]) -> float:
    """
    Extract close price from candle data.
    Bybit format: [timestamp, open, high, low, close, volume]
    
    Args:
        candle (List[str]): Candle data from Bybit.
        
    Returns:
        float: Close price.
    """
    return float(candle[4]) if len(candle) > 4 else 0.0


def get_candle_ohlc(candle: List[str]) -> Dict[str, float]:
    """
    Extract OHLC from candle data.
    
    Args:
        candle (List[str]): Candle data from Bybit.
        
    Returns:
        Dict: OHLC values.
    """
    return {
        'open': float(candle[1]) if len(candle) > 1 else 0.0,
        'high': float(candle[2]) if len(candle) > 2 else 0.0,
        'low': float(candle[3]) if len(candle) > 3 else 0.0,
        'close': float(candle[4]) if len(candle) > 4 else 0.0,
        'volume': float(candle[5]) if len(candle) > 5 else 0.0,
    }


def calculate_pnl(
    entry_price: float,
    exit_price: float,
    position_size: float,
    side: str,
) -> Dict[str, float]:
    """
    Calculate profit/loss for a closed position.
    
    Args:
        entry_price (float): Entry price.
        exit_price (float): Exit price.
        position_size (float): Position size.
        side (str): 'Buy' or 'Sell'.
        
    Returns:
        Dict: PnL metrics.
    """
    if side == "Buy":
        price_diff = exit_price - entry_price
    else:  # Sell
        price_diff = entry_price - exit_price
    
    pnl_usd = price_diff * position_size
    pnl_percent = (price_diff / entry_price) * 100
    
    return {
        'pnl_usd': pnl_usd,
        'pnl_percent': pnl_percent,
        'entry_price': entry_price,
        'exit_price': exit_price,
        'price_diff': price_diff,
    }


def round_price(price: float, symbol: str = "BTCUSDT") -> float:
    """
    Round price to appropriate precision for symbol.
    
    Args:
        price (float): Price to round.
        symbol (str): Trading pair.
        
    Returns:
        float: Rounded price.
    """
    # USD pairs typically use 2 decimal places
    # Crypto pairs typically use 2-8 decimal places
    # Simplified: use 2 decimals for large prices, 8 for small
    
    if price >= 100:
        return round(price, 2)
    else:
        return round(price, 8)


def is_market_hours(symbol: str = "BTCUSDT") -> bool:
    """
    Check if market is open for trading.
    Crypto markets are 24/7, always return True.
    
    Args:
        symbol (str): Trading pair.
        
    Returns:
        bool: Always True for crypto.
    """
    return True


def validate_symbol(symbol: str) -> bool:
    """
    Basic validation of symbol format.
    
    Args:
        symbol (str): Symbol to validate.
        
    Returns:
        bool: True if valid format.
    """
    # Valid format: BTCUSDT, ETHUSDT, etc.
    if len(symbol) < 4:
        return False
    
    if not symbol.isupper():
        return False
    
    return True
