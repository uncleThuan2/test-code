"""
Technical indicator calculations.
Provides EMA and other commonly used indicators.
"""

import pandas as pd
import ta
import numpy as np
from typing import Tuple, List, Optional, Dict, Any


class Indicators:
    """Technical indicators calculator."""
    
    @staticmethod
    def calculate_ema(data: List[dict], period: int, price_field: str = "close") -> Optional[float]:
        """
        Calculate Exponential Moving Average.
        
        Args:
            data (List[dict]): List of candle data with OHLCV.
            period (int): EMA period.
            price_field (str): Price field to use (default: 'close').
            
        Returns:
            Optional[float]: Latest EMA value, or None if insufficient data.
        """
        if len(data) < period:
            return None
        
        # Convert to DataFrame for easier calculations
        # Bybit returns data as [time, open, high, low, close, volume]
        df = pd.DataFrame(
            {
                "close": [float(candle[4]) for candle in data],
            }
        )
        
        # Calculate EMA
        ema = df["close"].ewm(span=period, adjust=False).mean()
        
        return float(ema.iloc[-1])
    
    @staticmethod
    def calculate_two_emas(
        data: List[dict],
        short_period: int,
        long_period: int,
    ) -> Tuple[Optional[float], Optional[float]]:
        """
        Calculate two EMAs for crossover strategy.
        
        Args:
            data (List[dict]): List of candle data.
            short_period (int): Short EMA period.
            long_period (int): Long EMA period.
            
        Returns:
            Tuple[Optional[float], Optional[float]]: (short_ema, long_ema).
        """
        if len(data) < long_period:
            return None, None
        
        df = pd.DataFrame(
            {
                "close": [float(candle[4]) for candle in data],
            }
        )
        
        short_ema = df["close"].ewm(span=short_period, adjust=False).mean()
        long_ema = df["close"].ewm(span=long_period, adjust=False).mean()
        
        return float(short_ema.iloc[-1]), float(long_ema.iloc[-1])
    
    @staticmethod
    def check_ema_crossover(
        current_short: float,
        current_long: float,
        previous_short: float,
        previous_long: float,
    ) -> str:
        """
        Detect EMA crossover signals.
        
        Args:
            current_short (float): Current short EMA.
            current_long (float): Current long EMA.
            previous_short (float): Previous short EMA.
            previous_long (float): Previous long EMA.
            
        Returns:
            str: 'BUY', 'SELL', or 'HOLD'.
        """
        # Bullish crossover: short EMA crosses above long EMA
        if (previous_short <= previous_long and
                current_short > current_long):
            return "BUY"
        
        # Bearish crossover: short EMA crosses below long EMA
        if (previous_short >= previous_long and
                current_short < current_long):
            return "SELL"
        
        return "HOLD"
    
    @staticmethod
    def calculate_rsi(data: List[dict], period: int = 14) -> Optional[float]:
        """
        Calculate Relative Strength Index.
        
        Args:
            data (List[dict]): List of candle data.
            period (int): RSI period (default: 14).
            
        Returns:
            Optional[float]: Latest RSI value, or None if insufficient data.
        """
        if len(data) < period:
            return None
        
        df = pd.DataFrame(
            {
                "close": [float(candle[4]) for candle in data],
            }
        )
        
        rsi = ta.momentum.RSIIndicator(df["close"], window=period).rsi()
        
        return float(rsi.iloc[-1])
    
    @staticmethod
    def calculate_macd(data: List[dict]) -> Tuple[Optional[float], Optional[float], Optional[float]]:
        """
        Calculate MACD (Moving Average Convergence Divergence).
        
        Args:
            data (List[dict]): List of candle data.
            
        Returns:
            Tuple: (macd_line, signal_line, histogram), or (None, None, None) if insufficient data.
        """
        if len(data) < 26:
            return None, None, None
        
        df = pd.DataFrame(
            {
                "close": [float(candle[4]) for candle in data],
            }
        )
        
        macd = ta.trend.macd(df["close"])
        
        if len(macd) == 0:
            return None, None, None
        
        return (
            float(macd.iloc[-1, 0]) if len(macd.columns) > 0 else None,
            float(macd.iloc[-1, 1]) if len(macd.columns) > 1 else None,
            float(macd.iloc[-1, 2]) if len(macd.columns) > 2 else None,
        )
    
    @staticmethod
    def calculate_atr(data: List[List], period: int = 14) -> Optional[float]:
        """
        Calculate Average True Range (volatility indicator).
        
        Args:
            data (List[List]): List of candles [time, open, high, low, close, volume].
            period (int): ATR period (default: 14).
            
        Returns:
            Optional[float]: Latest ATR value, or None if insufficient data.
        """
        if len(data) < period:
            return None
        
        # Extract OHLC
        df = pd.DataFrame({
            'high': [float(candle[2]) for candle in data],
            'low': [float(candle[3]) for candle in data],
            'close': [float(candle[4]) for candle in data],
        })
        
        # Manual ATR calculation
        # True Range = max(High - Low, abs(High - Prev Close), abs(Low - Prev Close))
        df['prev_close'] = df['close'].shift(1)
        df['tr'] = df[['high', 'low']].apply(
            lambda row: max(row['high'] - row['low'], 
                          abs(row['high'] - df.loc[row.name - 1, 'close']) if row.name > 0 else row['high'] - row['low'],
                          abs(row['low'] - df.loc[row.name - 1, 'close']) if row.name > 0 else row['high'] - row['low']),
            axis=1
        )
        
        # Simplified: just use high - low for now
        df['tr'] = df['high'] - df['low']
        
        # ATR is the SMA of TR
        atr = df['tr'].rolling(window=period).mean()
        
        if len(atr) == 0 or atr.iloc[-1] is None:
            return None
        
        return float(atr.iloc[-1])
    
    @staticmethod
    def calculate_volatility_percentile(
        data: List[List],
        lookback: int = 50,
        atr_period: int = 14,
    ) -> Optional[float]:
        """
        Calculate current ATR as percentile of historical range.
        Useful for identifying volatility spikes.
        
        Args:
            data (List[List]): List of candles.
            lookback (int): Historical period to compare against.
            atr_period (int): ATR calculation period.
            
        Returns:
            Optional[float]: Percentile 0.0-1.0 (0=lowest vol, 1.0=highest vol).
        """
        if len(data) < max(lookback, atr_period):
            return None
        
        df = pd.DataFrame({
            'high': [float(candle[2]) for candle in data],
            'low': [float(candle[3]) for candle in data],
            'close': [float(candle[4]) for candle in data],
        })
        
        # Manual ATR calculation
        df['tr'] = df['high'] - df['low']
        atr = df['tr'].rolling(window=atr_period).mean()
        
        if len(atr) < lookback:
            return None
        
        # Get last lookback ATRs
        recent_atrs = atr.tail(lookback).values
        
        # Remove NaN values
        recent_atrs = recent_atrs[~np.isnan(recent_atrs)]
        
        if len(recent_atrs) == 0:
            return None
        
        # Calculate percentile
        current_atr = recent_atrs[-1]
        percentile = (np.sum(recent_atrs <= current_atr) / len(recent_atrs))
        
        return float(percentile)
    
    @staticmethod
    def calculate_bollinger_bands(
        data: List[dict],
        period: int = 20,
        std_dev: float = 2.0,
    ) -> Dict[str, Optional[float]]:
        """
        Calculate Bollinger Bands.
        
        Args:
            data (List[dict]): List of candle data.
            period (int): Period for moving average.
            std_dev (float): Standard deviation multiplier.
            
        Returns:
            Dict with 'upper', 'middle', 'lower', 'position' (0-1).
        """
        if len(data) < period:
            return {'upper': None, 'middle': None, 'lower': None, 'position': None}
        
        df = pd.DataFrame({
            'close': [float(candle[4]) for candle in data],
        })
        
        bb = ta.volatility.bollinger_wband(df['close'], window=period, window_dev=std_dev)
        
        if len(bb) == 0:
            return {'upper': None, 'middle': None, 'lower': None, 'position': None}
        
        # BB returns: (high - close) / (high - low)
        # We need actual bands
        sma = df['close'].rolling(window=period).mean()
        std = df['close'].rolling(window=std_dev).std()
        
        upper = sma + (std * std_dev)
        lower = sma - (std * std_dev)
        middle = sma
        
        if len(upper) == 0:
            return {'upper': None, 'middle': None, 'lower': None, 'position': None}
        
        current_price = float(df['close'].iloc[-1])
        upper_val = float(upper.iloc[-1])
        lower_val = float(lower.iloc[-1])
        middle_val = float(middle.iloc[-1])
        
        # Position within bands (0=lower, 1=upper)
        band_range = upper_val - lower_val
        if band_range > 0:
            position = (current_price - lower_val) / band_range
            position = max(0, min(1, position))  # Clamp to 0-1
        else:
            position = 0.5
        
        return {
            'upper': upper_val,
            'middle': middle_val,
            'lower': lower_val,
            'position': position,  # 0=touching lower, 0.5=middle, 1=touching upper
        }
    
    @staticmethod
    def check_volatility_spike(
        current_vol: float,
        vol_percentile: Optional[float],
        threshold: float = 0.75,
    ) -> bool:
        """
        Check if current volatility is unusually high.
        
        Args:
            current_vol (float): Current ATR value.
            vol_percentile (float): 0-1 percentile of ATR.
            threshold (float): Percentile threshold to flag as "spike" (0.75 = top 25%).
            
        Returns:
            bool: True if volatility spike detected.
        """
        if vol_percentile is None:
            return False
        
        return vol_percentile > threshold
