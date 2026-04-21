"""
EMA trend-following pullback strategy.
Buy when trend is up and price pulls back into the EMA zone, then resumes.
Sell when trend is down and price pulls back into the EMA zone, then rejects.
"""

from typing import Optional, Dict, Any
from strategy.indicators import Indicators
from utils.logger import setup_logger
from config import Config


logger = setup_logger(__name__)


class EMAStrategy:
    """EMA trend-following pullback strategy with RSI filter."""
    
    def __init__(self):
        """Initialize the strategy."""
        self.short_period = Config.EMA_SHORT
        self.long_period = Config.EMA_LONG
        self.previous_short_ema: Optional[float] = None
        self.previous_long_ema: Optional[float] = None
        self.current_short_ema: Optional[float] = None
        self.current_long_ema: Optional[float] = None
        self.pullback_tolerance = Config.PULLBACK_TOLERANCE_PCT / 100
        self.max_trend_extension = Config.MAX_TREND_EXTENSION_PCT / 100
        
        # Phase 2: RSI Filter settings
        self.rsi_enabled = Config.RSI_ENABLED
        self.rsi_period = Config.RSI_PERIOD
        self.rsi_buy_threshold = Config.RSI_BUY_THRESHOLD
        self.rsi_sell_threshold = Config.RSI_SELL_THRESHOLD
        self.rsi_overbought = Config.RSI_OVERBOUGHT
        self.rsi_oversold = Config.RSI_OVERSOLD
    
    def analyze(self, klines: list) -> Dict[str, Any]:
        """
        Analyze market data and generate trading signal.
        
        Args:
            klines (list): List of kline candles from Bybit API.
                          Format: [[timestamp, open, high, low, close, volume], ...]
            
        Returns:
            Dict with keys:
                - 'signal': 'BUY', 'SELL', or 'HOLD'
                - 'short_ema': Current short EMA value
                - 'long_ema': Current long EMA value
                - 'prev_short_ema': Previous short EMA value (for comparison)
                - 'prev_long_ema': Previous long EMA value (for comparison)
                - 'reason': Description of the signal
        """
        minimum_bars = max(self.long_period + 1, self.rsi_period if self.rsi_enabled else 0)
        if not klines or len(klines) < minimum_bars:
            return {
                'signal': 'HOLD',
                'short_ema': None,
                'long_ema': None,
                'prev_short_ema': None,
                'prev_long_ema': None,
                'reason': 'Insufficient data to evaluate trend pullback setup'
            }

        self.current_short_ema, self.current_long_ema = Indicators.calculate_two_emas(
            data=klines,
            short_period=self.short_period,
            long_period=self.long_period,
        )
        prev_short, prev_long = Indicators.calculate_two_emas(
            data=klines[:-1],
            short_period=self.short_period,
            long_period=self.long_period,
        )

        self.previous_short_ema = prev_short
        self.previous_long_ema = prev_long

        if (self.current_short_ema is None or self.current_long_ema is None or
                prev_short is None or prev_long is None):
            return {
                'signal': 'HOLD',
                'short_ema': self.current_short_ema,
                'long_ema': self.current_long_ema,
                'prev_short_ema': prev_short,
                'prev_long_ema': prev_long,
                'reason': 'Failed to calculate EMA trend context'
            }

        current_open = float(klines[-1][1])
        current_close = float(klines[-1][4])
        previous_close = float(klines[-2][4])
        previous_high = float(klines[-2][2])
        previous_low = float(klines[-2][3])

        bullish_trend = (
            self.current_short_ema > self.current_long_ema and
            prev_short >= prev_long and
            self.current_short_ema >= prev_short and
            self.current_long_ema >= prev_long
        )
        bearish_trend = (
            self.current_short_ema < self.current_long_ema and
            prev_short <= prev_long and
            self.current_short_ema <= prev_short and
            self.current_long_ema <= prev_long
        )

        signal = 'HOLD'
        reason = 'Trend not aligned on entry timeframe'

        if bullish_trend:
            pullback_seen = (
                previous_low <= self.current_short_ema * (1 + self.pullback_tolerance) and
                previous_close >= self.current_long_ema * (1 - self.pullback_tolerance)
            )
            bullish_confirmation = (
                current_close > current_open and
                current_close > self.current_short_ema and
                current_close >= previous_close
            )
            extension = (current_close - self.current_short_ema) / self.current_short_ema

            if extension > self.max_trend_extension:
                reason = (
                    f"Uptrend intact but price is {extension*100:.2f}% above EMA({self.short_period}) "
                    f"(max {self.max_trend_extension*100:.2f}%)"
                )
            elif not pullback_seen:
                reason = (
                    f"Uptrend intact but no pullback into EMA({self.short_period}/{self.long_period}) zone"
                )
            elif not bullish_confirmation:
                reason = "Uptrend pullback detected, waiting bullish confirmation candle"
            else:
                signal = 'BUY'
                reason = (
                    f"Uptrend pullback confirmed: close {current_close:.2f} reclaimed "
                    f"EMA({self.short_period}) {self.current_short_ema:.2f}"
                )

        elif bearish_trend:
            pullback_seen = (
                previous_high >= self.current_short_ema * (1 - self.pullback_tolerance) and
                previous_close <= self.current_long_ema * (1 + self.pullback_tolerance)
            )
            bearish_confirmation = (
                current_close < current_open and
                current_close < self.current_short_ema and
                current_close <= previous_close
            )
            extension = (self.current_short_ema - current_close) / self.current_short_ema

            if extension > self.max_trend_extension:
                reason = (
                    f"Downtrend intact but price is {extension*100:.2f}% below EMA({self.short_period}) "
                    f"(max {self.max_trend_extension*100:.2f}%)"
                )
            elif not pullback_seen:
                reason = (
                    f"Downtrend intact but no pullback into EMA({self.short_period}/{self.long_period}) zone"
                )
            elif not bearish_confirmation:
                reason = "Downtrend pullback detected, waiting bearish confirmation candle"
            else:
                signal = 'SELL'
                reason = (
                    f"Downtrend pullback confirmed: close {current_close:.2f} rejected "
                    f"EMA({self.short_period}) {self.current_short_ema:.2f}"
                )
        else:
            reason = (
                f"EMA({self.short_period})/EMA({self.long_period}) transition state, waiting clear trend"
            )

        rsi = Indicators.calculate_rsi(klines, period=self.rsi_period) if self.rsi_enabled else None
        if self.rsi_enabled and rsi is not None and signal in ['BUY', 'SELL']:
            if signal == 'BUY' and rsi < self.rsi_buy_threshold:
                reason = (
                    f"Trend BUY setup found but RSI={rsi:.1f} < {self.rsi_buy_threshold} "
                    f"-> HOLD (weak bullish momentum)"
                )
                signal = 'HOLD'
            elif signal == 'SELL' and rsi > self.rsi_sell_threshold:
                reason = (
                    f"Trend SELL setup found but RSI={rsi:.1f} > {self.rsi_sell_threshold} "
                    f"-> HOLD (bearish momentum not strong enough)"
                )
                signal = 'HOLD'
            elif signal != 'HOLD':
                reason += f" | RSI={rsi:.1f} OK"
        
        result = {
            'signal': signal,
            'short_ema': self.current_short_ema,
            'long_ema': self.current_long_ema,
            'prev_short_ema': prev_short,
            'prev_long_ema': prev_long,
            'rsi': rsi,
            'reason': reason
        }
        
        logger.debug(
            f"Strategy analysis: Signal={signal}, "
            f"Short EMA={self.current_short_ema:.2f}, "
            f"Long EMA={self.current_long_ema:.2f}"
        )
        
        return result
    
    def check_exit_signal(self, klines: list, position_side: str) -> Dict[str, Any]:
        """
        Check if should exit current position (Phase 1: Re-entry Logic).
        
        Close position if:
        - LONG (BUY): Close price closes below EMA(21) = weakening uptrend
        - SHORT (SELL): Close price closes above EMA(21) = weakening downtrend
        
        Args:
            klines (list): List of kline candles.
            position_side (str): 'Buy' or 'Sell'.
            
        Returns:
            Dict with:
                - 'should_exit': bool
                - 'reason': str
                - 'current_ema_21': float
        """
        if not klines or len(klines) < self.long_period:
            return {'should_exit': False, 'reason': 'Insufficient data', 'current_ema_21': None}
        
        # Get latest close price and EMA(21)
        current_close = float(klines[-1][4])  # Close price from latest candle
        _, current_ema_21 = Indicators.calculate_two_emas(
            data=klines,
            short_period=self.short_period,
            long_period=self.long_period,
        )
        
        if current_ema_21 is None:
            return {'should_exit': False, 'reason': 'Cannot calculate EMA', 'current_ema_21': None}
        
        # Check exit conditions
        should_exit = False
        reason = "Position OK"
        
        if position_side == "Buy":
            # Long position: Exit if close below EMA(21)
            if current_close < current_ema_21:
                should_exit = True
                reason = f"Close {current_close:.2f} < EMA(21) {current_ema_21:.2f} -> Uptrend weakening"
            # Phase 2: Also exit long if RSI overbought (momentum exhaustion)
            elif self.rsi_enabled:
                rsi = Indicators.calculate_rsi(klines, period=self.rsi_period)
                if rsi is not None and rsi > self.rsi_overbought:
                    should_exit = True
                    reason = f"RSI={rsi:.1f} overbought (>{self.rsi_overbought}) -> Exit long"
        
        elif position_side == "Sell":
            # Short position: Exit if close above EMA(21)
            if current_close > current_ema_21:
                should_exit = True
                reason = f"Close {current_close:.2f} > EMA(21) {current_ema_21:.2f} -> Downtrend weakening"
            # Phase 2: Also exit short if RSI oversold (momentum exhaustion)
            elif self.rsi_enabled:
                rsi = Indicators.calculate_rsi(klines, period=self.rsi_period)
                if rsi is not None and rsi < self.rsi_oversold:
                    should_exit = True
                    reason = f"RSI={rsi:.1f} oversold (<{self.rsi_oversold}) -> Exit short"
        
        return {
            'should_exit': should_exit,
            'reason': reason,
            'current_ema_21': current_ema_21,
        }
    
    def get_trend(self, trend_klines: list) -> str:
        """
        Phase 3: Determine higher-timeframe trend direction.
        
        Uses EMA(9) vs EMA(21) on the higher-TF candles:
        - 'UP'   : EMA(9) > EMA(21)  = uptrend
        - 'DOWN' : EMA(9) < EMA(21)  = downtrend
        - 'FLAT' : insufficient data
        
        Args:
            trend_klines (list): Higher-TF candles (e.g., 60m).
            
        Returns:
            str: 'UP', 'DOWN', or 'FLAT'.
        """
        if not trend_klines or len(trend_klines) < self.long_period:
            return 'FLAT'
        
        short_ema, long_ema = Indicators.calculate_two_emas(
            data=trend_klines,
            short_period=self.short_period,
            long_period=self.long_period,
        )
        
        if short_ema is None or long_ema is None:
            return 'FLAT'
        
        if short_ema > long_ema:
            return 'UP'
        elif short_ema < long_ema:
            return 'DOWN'
        return 'FLAT'
    
    def reset(self):
        """Reset strategy state."""
        self.previous_short_ema = None
        self.previous_long_ema = None
        self.current_short_ema = None
        self.current_long_ema = None
        logger.info("Strategy state reset")
