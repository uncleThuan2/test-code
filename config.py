"""
Configuration module for the trading bot.
Manages environment variables and application settings.
"""

import os
from dotenv import load_dotenv

# Load environment variables from .env file
load_dotenv()


class Config:
    """Application configuration from environment variables."""
    
    # ============ Bybit API Configuration ============
    BYBIT_API_KEY = os.getenv('BYBIT_API_KEY', '')
    BYBIT_API_SECRET = os.getenv('BYBIT_API_SECRET', '')
    BYBIT_TESTNET = os.getenv('BYBIT_TESTNET', 'False').lower() == 'true'
    
    # ============ Binance API Configuration ============
    BINANCE_API_KEY = os.getenv('BINANCE_API_KEY', '')
    BINANCE_API_SECRET = os.getenv('BINANCE_API_SECRET', '')
    
    # ============ Exchange Selection ============
    EXCHANGE = os.getenv('EXCHANGE', 'bybit')  # 'bybit' or 'binance'
    
    # ============ Trading Mode ============
    TRADING_MODE = os.getenv('TRADING_MODE', 'testnet')  # 'testnet', 'live'
    
    # ============ Trading Configuration ============
    SYMBOL = os.getenv('SYMBOL', 'BTCUSDT')  # Single coin (deprecated, use SYMBOLS)
    SYMBOLS = os.getenv('SYMBOLS', 'BTCUSDT')  # Multi-coin: BTCUSDT,ETHUSDT,BNBUSDT or single: BTCUSDT
    
    # ============ Futures/Margin Settings ============
    TRADE_MODE = os.getenv('TRADE_MODE', 'spot')  # 'spot' or 'futures'
    MAX_LEVERAGE = float(os.getenv('MAX_LEVERAGE', '1.0'))  # 1x = no margin
    USE_MARGIN = os.getenv('USE_MARGIN', 'False').lower() == 'true'
    
    # ============ Position Sizing ============
    POSITION_MODE = os.getenv('POSITION_MODE', 'atr')  # 'fixed', 'atr', 'kelly'
    POSITION_SIZE = float(os.getenv('POSITION_SIZE', '0.01'))  # Base position size in BTC/coins
    MAX_POSITION_SIZE = float(os.getenv('MAX_POSITION_SIZE', '1.0'))  # Max position size
    RISK_PERCENT = float(os.getenv('RISK_PERCENT', '1.0'))  # % of account per trade
    MAX_POSITION_RATIO = float(os.getenv('MAX_POSITION_RATIO', '0.05'))  # 5% of account
    
    # ============ Strategy Configuration ============
    EMA_SHORT = int(os.getenv('EMA_SHORT', '9'))
    EMA_LONG = int(os.getenv('EMA_LONG', '21'))
    ATR_PERIOD = int(os.getenv('ATR_PERIOD', '14'))
    KLINE_INTERVAL = int(os.getenv('KLINE_INTERVAL', '5'))  # 1m, 5m, 15m, 60m, etc
    PULLBACK_TOLERANCE_PCT = float(os.getenv('PULLBACK_TOLERANCE_PCT', '0.2'))
    MAX_TREND_EXTENSION_PCT = float(os.getenv('MAX_TREND_EXTENSION_PCT', '0.35'))
    
    # ============ Phase 2: RSI Filter ============
    RSI_ENABLED = os.getenv('RSI_ENABLED', 'True').lower() == 'true'
    RSI_PERIOD = int(os.getenv('RSI_PERIOD', '14'))
    RSI_BUY_THRESHOLD = float(os.getenv('RSI_BUY_THRESHOLD', '50'))   # BUY only when RSI > 50
    RSI_SELL_THRESHOLD = float(os.getenv('RSI_SELL_THRESHOLD', '50'))  # SELL only when RSI < 50
    RSI_OVERBOUGHT = float(os.getenv('RSI_OVERBOUGHT', '70'))          # Exit long if RSI > 70
    RSI_OVERSOLD = float(os.getenv('RSI_OVERSOLD', '30'))              # Exit short if RSI < 30
    
    # ============ Phase 3: Multi-Timeframe Strategy ============
    MULTI_TF_ENABLED = os.getenv('MULTI_TF_ENABLED', 'True').lower() == 'true'
    TREND_TF = int(os.getenv('TREND_TF', '60'))    # Higher TF for trend: 60m candles
    ENTRY_TF = int(os.getenv('ENTRY_TF', '5'))     # Entry TF: 5m candles (same as KLINE_INTERVAL)
    
    # ============ Risk Management ============
    STOP_LOSS_PERCENT = float(os.getenv('STOP_LOSS_PERCENT', '2.0'))
    TAKE_PROFIT_PERCENT = float(os.getenv('TAKE_PROFIT_PERCENT', '3.0'))
    MAX_CONSECUTIVE_LOSSES = int(os.getenv('MAX_CONSECUTIVE_LOSSES', '3'))
    MAX_DAILY_LOSS_PERCENT = float(os.getenv('MAX_DAILY_LOSS_PERCENT', '3.0'))
    MAX_DAILY_TRADES = int(os.getenv('MAX_DAILY_TRADES', '10'))
    VOL_SPIKE_THRESHOLD = float(os.getenv('VOL_SPIKE_THRESHOLD', '0.8'))  # 0-1
    MAX_SPREAD_BPS = float(os.getenv('MAX_SPREAD_BPS', '50'))  # Basis points
    
    # ============ API/Retry Settings ============
    MAX_RETRIES = int(os.getenv('MAX_RETRIES', '3'))
    RETRY_DELAY = int(os.getenv('RETRY_DELAY', '2'))  # Seconds
    ANALYSIS_INTERVAL = int(os.getenv('ANALYSIS_INTERVAL', '30'))  # Seconds between analysis
    
    # ============ Logging ============
    LOG_LEVEL = os.getenv('LOG_LEVEL', 'INFO')
    LOG_FILE = os.getenv('LOG_FILE', 'trading_bot.log')
    
    # ============ Analytics ============
    ANALYTICS_FILE = os.getenv('ANALYTICS_FILE', 'trading_analytics.json')
    
    @classmethod
    def get_trading_symbols(cls) -> list:
        """
        Get list of trading symbols.
        
        Returns:
            list: List of trading symbols.
            
        Examples:
            SYMBOLS=BTCUSDT → ['BTCUSDT']
            SYMBOLS=BTCUSDT,ETHUSDT,BNBUSDT → ['BTCUSDT', 'ETHUSDT', 'BNBUSDT']
        """
        symbols_str = cls.SYMBOLS.strip()
        if not symbols_str:
            symbols_str = cls.SYMBOL  # Fallback to SYMBOL if SYMBOLS empty
        
        symbols = [s.strip().upper() for s in symbols_str.split(',')]
        return list(set(symbols))  # Remove duplicates
    
    @classmethod
    def is_multi_coin(cls) -> bool:
        """
        Check if trading multiple coins.
        
        Returns:
            bool: True if more than one coin configured.
        """
        return len(cls.get_trading_symbols()) > 1
    
    @classmethod
    def validate(cls) -> bool:
        """
        Validate required configuration values.
        
        Returns:
            bool: True if all required configs are valid.
            
        Raises:
            ValueError: If required configuration is missing or invalid.
        """
        # API keys only required for testnet/live
        if cls.TRADING_MODE in ['testnet', 'live']:
            if not cls.BYBIT_API_KEY or not cls.BYBIT_API_SECRET:
                raise ValueError(
                    "BYBIT_API_KEY and BYBIT_API_SECRET must be set for testnet/live mode"
                )
        
        # Validate trading mode
        if cls.TRADING_MODE not in ['testnet', 'live']:
            raise ValueError(
                f"Invalid TRADING_MODE: {cls.TRADING_MODE}. "
                "Must be 'testnet' or 'live'"
            )
        
        # Validate risk settings
        if cls.RISK_PERCENT < 0.1 or cls.RISK_PERCENT > 2.0:
            raise ValueError("RISK_PERCENT should be between 0.1 and 2.0")
        
        # Validate leverage
        if cls.MAX_LEVERAGE < 1.0:
            raise ValueError("MAX_LEVERAGE must be >= 1.0")
        
        if cls.USE_MARGIN and cls.MAX_LEVERAGE == 1.0:
            raise ValueError(
                "Cannot use margin with 1x leverage. Set MAX_LEVERAGE > 1"
            )
        
        # Validate symbols
        symbols = cls.get_trading_symbols()
        if not symbols:
            raise ValueError("SYMBOLS or SYMBOL must be configured")
        
        # Validate EMA periods
        if cls.EMA_SHORT >= cls.EMA_LONG:
            raise ValueError("EMA_SHORT must be less than EMA_LONG")

        if cls.PULLBACK_TOLERANCE_PCT < 0 or cls.PULLBACK_TOLERANCE_PCT > 5:
            raise ValueError("PULLBACK_TOLERANCE_PCT must be between 0 and 5")

        if cls.MAX_TREND_EXTENSION_PCT < 0 or cls.MAX_TREND_EXTENSION_PCT > 10:
            raise ValueError("MAX_TREND_EXTENSION_PCT must be between 0 and 10")
        
        # Validate position sizing
        if cls.POSITION_MODE not in ['fixed', 'atr', 'kelly']:
            raise ValueError(
                f"Invalid POSITION_MODE: {cls.POSITION_MODE}"
            )
        
        # Validate survival rules
        if cls.MAX_CONSECUTIVE_LOSSES < 1:
            raise ValueError("MAX_CONSECUTIVE_LOSSES must be >= 1")
        
        if cls.MAX_DAILY_LOSS_PERCENT < 0.5 or cls.MAX_DAILY_LOSS_PERCENT > 10:
            raise ValueError("MAX_DAILY_LOSS_PERCENT should be between 0.5 and 10")
        
        if cls.VOL_SPIKE_THRESHOLD < 0 or cls.VOL_SPIKE_THRESHOLD > 1:
            raise ValueError("VOL_SPIKE_THRESHOLD must be between 0 and 1")
        
        return True
    
    @classmethod
    def get_summary(cls) -> str:
        """Get config summary for logging."""
        return (
            f"Mode={cls.TRADING_MODE}, Symbol={cls.SYMBOL}, "
            f"Risk={cls.RISK_PERCENT}%, Leverage={cls.MAX_LEVERAGE}x"
        )
