"""
Bot implementation - Single Coin and Multi Coin modes.

Internal module - do not run directly.
Use main.py to run the bot.
"""

import time
import sys
from typing import Optional, Dict, List
from datetime import datetime

from config import Config
from exchange.bybit_client import BybitClient
from exchange.binance_client import BinanceClient
from execution.order_executor import OrderExecutor
from execution.analytics import TradingAnalytics
from strategy.ema_strategy import EMAStrategy
from strategy.indicators import Indicators
from risk.position_sizer import AdvancedPositionSizer
from risk.survival_rules import SurvivalRules
from utils.logger import setup_logger


logger = setup_logger("TradingBot")


class TradingBotV2:
    """Single-Coin Trading Bot (v2.0)"""
    
    def __init__(self, mode: Optional[str] = None):
        """Initialize trading bot."""
        Config.validate()
        self.mode = mode or Config.TRADING_MODE
        self.symbols = Config.get_trading_symbols()
        self.symbol = self.symbols[0]  # Single coin
        
        self._init_trading_mode()
        self._init_trading_capital()
        self._init_strategy()
        self._init_risk_management()
        self._init_analytics()
        
        self.is_running = False
        self.cycle_count = 0
        
        # Phase 1: Re-entry Logic - Track open positions
        self.current_position = None  # 'Buy' or 'Sell' or None
        self.position_entry_price = None
        self.position_quantity = None  # qty for P&L calc
        self.last_processed_candle_time = None
        
        # P&L tracking
        self.total_realized_pnl = 0.0
        
        self._print_init_summary()
    
    def _print_init_summary(self) -> None:
        """Print initialization summary."""
        mode_str = f"{Config.EXCHANGE.capitalize()} {'Futures' if Config.TRADE_MODE == 'futures' else 'Spot'}"
        rsi_str = f"RSI({Config.RSI_PERIOD}) {'ON' if Config.RSI_ENABLED else 'OFF'}"
        mtf_str = f"MTF({Config.TREND_TF}m) {'ON' if Config.MULTI_TF_ENABLED else 'OFF'}"
        logger.info("=" * 70)
        logger.info(
            f"TRADING BOT | {self.symbol} | {self.mode.upper()} | {mode_str}"
        )
        logger.info(
            f"Wallet: {self.wallet_balance:.2f} USDT | Trade Capital: {self.initial_trading_balance:.2f} USDT | "
            f"Risk: {Config.RISK_PERCENT}% | "
            f"SL/TP: {Config.STOP_LOSS_PERCENT}%/{Config.TAKE_PROFIT_PERCENT}% | "
            f"EMA({Config.EMA_SHORT}/{Config.EMA_LONG}) | {rsi_str} | {mtf_str}"
        )
        logger.info("=" * 70)

    def _get_equity_summary(self) -> str:
        """Return current asset/equity summary vs initial balance."""
        delta = self.running_balance - self.initial_trading_balance
        delta_pct = (delta / self.initial_trading_balance) * 100 if self.initial_trading_balance else 0.0
        return (
            f"Assets={self.running_balance:.2f} USDT | "
            f"Change={delta:+.2f} USDT ({delta_pct:+.2f}%)"
        )

    def _init_trading_capital(self) -> None:
        """Fetch real wallet balance and allocate 50% as trading capital."""
        self.wallet_balance = self.client.get_usdt_balance()
        if self.wallet_balance <= 0:
            raise ValueError("USDT wallet balance must be > 0 to start trading")

        self.initial_trading_balance = self.wallet_balance * 0.5
        self.running_balance = self.initial_trading_balance

        logger.info(
            f"Wallet balance fetched: {self.wallet_balance:.2f} USDT | "
            f"Allocated to bot: {self.initial_trading_balance:.2f} USDT (50%)"
        )
    
    def _init_trading_mode(self) -> None:
        """Initialize trading mode (testnet/live)."""
        if self.mode == 'testnet':
            if Config.EXCHANGE == 'binance':
                self.client = BinanceClient(testnet=True)
            else:
                self.client = BybitClient(testnet=True)
            self.executor = OrderExecutor(self.client)
        
        elif self.mode == 'live':
            logger.warning("LIVE TRADING MODE - REAL MONEY AT RISK!")
            response = input("Type 'YES' to confirm: ").strip()
            if response.upper() != "YES":
                logger.info("Live trading cancelled")
                sys.exit(0)
            
            if Config.EXCHANGE == 'binance':
                self.client = BinanceClient(testnet=False)
            else:
                self.client = BybitClient(testnet=False)
            self.executor = OrderExecutor(self.client)
            logger.info(f"Live Trading Mode ({Config.EXCHANGE.capitalize()})")
        
        else:
            raise ValueError(f"Invalid mode: {self.mode}. Must be 'testnet' or 'live')")
    
    def _init_strategy(self) -> None:
        """Initialize trading strategy."""
        self.strategy = EMAStrategy()
    
    def _init_risk_management(self) -> None:
        """Initialize risk management."""
        self.position_sizer = AdvancedPositionSizer(
            account_balance=self.running_balance,
            risk_percent=Config.RISK_PERCENT,
            max_leverage=Config.MAX_LEVERAGE,
        )
        
        self.survival_rules = SurvivalRules(
            max_consecutive_losses=Config.MAX_CONSECUTIVE_LOSSES,
            max_daily_loss_percent=Config.MAX_DAILY_LOSS_PERCENT,
            max_daily_trades=Config.MAX_DAILY_TRADES,
            vol_spike_threshold=Config.VOL_SPIKE_THRESHOLD,
            max_spread_bps=Config.MAX_SPREAD_BPS,
            starting_balance=self.initial_trading_balance,
        )
    
    def _init_analytics(self) -> None:
        """Initialize analytics."""
        self.analytics = TradingAnalytics(Config.ANALYTICS_FILE)
    
    def fetch_candles(self, limit: int = 100) -> Optional[list]:
        """Fetch entry-TF candles (KLINE_INTERVAL)."""
        try:
            candles = self.client.get_klines(
                symbol=self.symbol,
                interval=str(Config.KLINE_INTERVAL),
                limit=limit,
            )
            return candles if candles else None
        except Exception as e:
            logger.error(f"[{self.symbol}] Failed to fetch candles: {str(e)}")
            return None
    
    def fetch_trend_candles(self, limit: int = 100) -> Optional[list]:
        """Phase 3: Fetch higher-TF candles for trend detection (TREND_TF)."""
        try:
            candles = self.client.get_klines(
                symbol=self.symbol,
                interval=str(Config.TREND_TF),
                limit=limit,
            )
            return candles if candles else None
        except Exception as e:
            logger.error(f"[{self.symbol}] Failed to fetch trend candles: {str(e)}")
            return None
    
    def get_current_price(self) -> Optional[float]:
        """Get current market price."""
        try:
            ticker = self.client.get_ticker(self.symbol)
            return float(ticker.get("lastPrice", 0)) if ticker else None
        except Exception as e:
            logger.error(f"[{self.symbol}] Failed to get price: {str(e)}")
            return None
    
    def analyze_market(self, candles: list) -> dict:
        """Analyze market with strategy."""
        analysis = self.strategy.analyze(candles)
        atr = Indicators.calculate_atr(candles, period=Config.ATR_PERIOD)
        vol_percentile = Indicators.calculate_volatility_percentile(
            candles, lookback=50, atr_period=Config.ATR_PERIOD
        )
        analysis['atr'] = atr
        analysis['vol_percentile'] = vol_percentile
        return analysis
    
    def check_position_exit(self, candles: list, current_price: float = 0.0) -> bool:
        """
        Phase 1: Check if should close current position (Re-entry Logic).
        
        Closes position if:
        - LONG (Buy): Close price < EMA(21) = uptrend weakening
        - SHORT (Sell): Close price > EMA(21) = downtrend weakening
        
        Args:
            candles (list): Historical candles.
            
        Returns:
            bool: True if position should be closed.
        """
        if not self.current_position:
            return False
        
        exit_result = self.strategy.check_exit_signal(candles, self.current_position)
        
        if exit_result['should_exit']:
            # Calculate realized P&L
            exit_price = current_price
            qty = self.position_quantity or 0.0
            if self.current_position == 'Buy':
                pnl = (exit_price - self.position_entry_price) * qty
            else:
                pnl = (self.position_entry_price - exit_price) * qty
            
            self.running_balance += pnl
            self.total_realized_pnl += pnl
            self.position_sizer.update_balance(self.running_balance)
            pnl_sign = '+' if pnl >= 0 else ''
            
            logger.info(
                f"EXIT: {exit_result['reason']} | "
                f"Entry={self.position_entry_price:.2f} Exit={exit_price:.2f} | "
                f"P&L={pnl_sign}{pnl:.2f} USDT | "
                f"{self._get_equity_summary()} | TotalRealized={self.total_realized_pnl:+.2f} USDT"
            )
            
            self.current_position = None
            self.position_entry_price = None
            self.position_quantity = None
            return True
        
        return False
    
    def analyze_and_trade(self) -> None:
        """Main trading cycle."""
        self.cycle_count += 1
        
        candles = self.fetch_candles(limit=100)
        if not candles:
            logger.warning("No candles available")
            return

        latest_candle_time = candles[-1][0]
        if self.last_processed_candle_time == latest_candle_time:
            logger.info(
                f"[Cycle {self.cycle_count}] Waiting for new {Config.KLINE_INTERVAL}m candle close"
            )
            return
        self.last_processed_candle_time = latest_candle_time
        
        current_price = self.get_current_price()
        if not current_price:
            logger.warning("No current price available")
            return
        
        analysis = self.analyze_market(candles)
        signal = analysis.get('signal', 'HOLD')
        atr = analysis.get('atr')
        vol_percentile = analysis.get('vol_percentile')
        rsi = analysis.get('rsi')
        reason = analysis.get('reason', '')
        
        rsi_str = f" | RSI={rsi:.1f}" if rsi is not None else ""
        logger.info(
            f"[Cycle {self.cycle_count}] Signal={signal} | "
            f"EMA({Config.EMA_SHORT})={analysis['short_ema']:.2f} | "
            f"EMA({Config.EMA_LONG})={analysis['long_ema']:.2f} | "
            f"Price={current_price:.2f}{rsi_str}"
        )
        if reason:
            logger.info(f"  Reason: {reason}")
        
        if atr:
            logger.info(f"  ATR={atr:.2f} | Vol={vol_percentile:.1%}")
        
        # Log position tracking
        if self.current_position:
            logger.info(f"  Position: {self.current_position} @ {self.position_entry_price:.2f}")
        
        # Phase 1: Check if should close current position (before checking entry)
        self.check_position_exit(candles, current_price)
        
        status = self.survival_rules.check_can_trade(current_vol_percentile=vol_percentile)
        
        if not status.is_trading_allowed:
            logger.warning(f"  [{status.reason}]")
            return
        
        # Phase 3: Multi-Timeframe trend filter
        if Config.MULTI_TF_ENABLED and signal in ['BUY', 'SELL']:
            trend_candles = self.fetch_trend_candles(limit=100)
            if trend_candles:
                higher_tf_trend = self.strategy.get_trend(trend_candles)
                logger.info(f"  MTF Trend ({Config.TREND_TF}m): {higher_tf_trend}")
                
                # Only trade in direction of higher TF trend
                if signal == 'BUY' and higher_tf_trend != 'UP':
                    logger.info(f"  [MTF BLOCK] BUY signal blocked: {Config.TREND_TF}m trend is {higher_tf_trend}")
                    signal = 'HOLD'
                elif signal == 'SELL' and higher_tf_trend != 'DOWN':
                    logger.info(f"  [MTF BLOCK] SELL signal blocked: {Config.TREND_TF}m trend is {higher_tf_trend}")
                    signal = 'HOLD'
        
        # Only allow new entry if no position is open (Phase 1: Re-entry Logic)
        if not self.current_position and signal in ['BUY', 'SELL']:
            self._execute_trade(signal, current_price, atr)
        
        if self.cycle_count % 10 == 0:
            self.print_dashboard()
    
    def _execute_trade(self, signal: str, current_price: float, atr: Optional[float]) -> None:
        """Execute trade based on signal."""
        # Spot mode: short selling not supported, skip SELL signals
        if Config.TRADE_MODE == 'spot' and signal == 'SELL':
            logger.info("  [SPOT MODE] SELL signal skipped — spot doesn't support short selling")
            return

        logger.info(f"Signal: {signal} | {self._get_equity_summary()}")
        
        if atr:
            sl_distance = atr
        else:
            sl_distance = current_price * (Config.STOP_LOSS_PERCENT / 100)
        
        # Use fixed position mode if configured (avoids ATR inflating position too large)
        if Config.POSITION_MODE == 'fixed':
            sl_distance = current_price * (Config.STOP_LOSS_PERCENT / 100)
        
        position = self.position_sizer.calculate_quantity_atr(
            entry_price=current_price, atr=sl_distance
        )
        
        is_valid, reason = self.position_sizer.validate_position_size(
            position, 
            max_position_ratio=Config.MAX_POSITION_RATIO
        )
        if not is_valid:
            logger.warning(f"  SKIP {reason}")
            return
        
        if signal == 'BUY':
            stop_loss = current_price - sl_distance
            take_profit = current_price + (sl_distance * 1.5)
        else:
            stop_loss = current_price + sl_distance
            take_profit = current_price - (sl_distance * 1.5)
        
        notional = position.quantity * current_price
        risk_usd = abs(current_price - stop_loss) * position.quantity
        target_usd = abs(take_profit - current_price) * position.quantity
        logger.info(
            f"  Entry={current_price:.2f} | SL={stop_loss:.2f} | TP={take_profit:.2f}\n"
            f"  Qty={position.quantity:.6f} | Notional={notional:.2f} USDT | "
            f"Risk=-{risk_usd:.2f} USDT | Target=+{target_usd:.2f} USDT\n"
            f"  {self._get_equity_summary()}"
        )
        
        try:
            order_response = self.client.place_order(
                symbol=self.symbol,
                side=signal.capitalize(),
                order_type='Market',
                qty=position.quantity,
                stop_loss=stop_loss,
                take_profit=take_profit,
            )
            
            logger.info(
                f"  [OK] Order placed | Side={signal} | Entry={current_price:.2f} | "
                f"{self._get_equity_summary()}"
            )
            
            # Phase 1: Track open position for re-entry logic
            self.current_position = signal.capitalize()
            self.position_entry_price = current_price
            self.position_quantity = position.quantity
            
            self.analytics.record_trade_open(
                symbol=self.symbol,
                signal_type=signal,
                entry_price=current_price,
                quantity=position.quantity,
                leverage=position.leverage,
                stop_loss=stop_loss,
                take_profit=take_profit,
            )
        except Exception as e:
            logger.error(f"  [FAIL] Order failed: {str(e)}")
    
    def print_dashboard(self) -> None:
        """Print trading dashboard."""
        logger.info("\n" + "="*70)
        status = self.survival_rules.get_status()
        logger.info(f"Status: {status['reason']}")
        
        daily = status['daily']
        logger.info(
            f"Today: {daily['trades']} trades | "
            f"W/L {daily['wins']}/{daily['losses']} | "
            f"WR {daily['win_rate']:.1f}% | "
            f"PNL {daily['pnl_usd']:+.2f}$"
        )
        
        metrics = self.analytics.get_performance_metrics()
        logger.info(
            f"All-time: {metrics['closed_trades']} trades | "
            f"WR {metrics['win_rate']:.1f}% | "
            f"PF {metrics['profit_factor']:.2f}x"
        )
        logger.info("="*70 + "\n")
    
    def run(self, cycles: Optional[int] = None) -> None:
        """Run bot continuously."""
        self.is_running = True
        logger.info(f"Starting {self.mode.upper()} mode...")
        logger.info(f"Analysis every {Config.ANALYSIS_INTERVAL}s")
        logger.info("Press Ctrl+C to stop\n")
        
        try:
            while self.is_running:
                self.analyze_and_trade()
                if cycles and self.cycle_count >= cycles:
                    break
                time.sleep(Config.ANALYSIS_INTERVAL)
        except KeyboardInterrupt:
            logger.info("\n[STOP] Bot stopped by user")
        except Exception as e:
            logger.error(f"Fatal error: {str(e)}")
        finally:
            self.shutdown()
    
    def shutdown(self) -> None:
        """Graceful shutdown."""
        logger.info("\n" + "="*70)
        logger.info("TRADING BOT SHUTDOWN")
        logger.info("="*70)
        self.print_dashboard()
        self.is_running = False


class TradingBotMultiCoin(TradingBotV2):
    """Multi-Coin Trading Bot (v2.0+)"""
    
    def __init__(self, mode: Optional[str] = None):
        """Initialize multi-coin bot."""
        Config.validate()
        self.mode = mode or Config.TRADING_MODE
        self.symbols = Config.get_trading_symbols()
        self.strategies: Dict[str, EMAStrategy] = {}
        self.last_prices: Dict[str, float] = {}
        self.last_signals: Dict[str, str] = {}
        self.last_processed_candle_times: Dict[str, str] = {}
        
        if len(self.symbols) < 2:
            raise ValueError(f"Need 2+ symbols for multi-coin. Got {len(self.symbols)}")
        
        self._init_trading_mode()
        self._init_trading_capital()
        self._init_strategies()
        self._init_risk_management()
        self._init_analytics()
        
        # Phase 1: Re-entry Logic - Track positions per symbol
        self.current_positions: Dict[str, str] = {}  # symbol -> 'Buy'/'Sell' or None
        self.position_entry_prices: Dict[str, float] = {}
        self.position_quantities: Dict[str, float] = {}  # for P&L calc
        
        # P&L tracking
        self.total_realized_pnl = 0.0
        
        self.is_running = False
        self.cycle_count = 0
        
        self._print_init_summary()
    
    def _print_init_summary(self) -> None:
        """Print initialization summary."""
        logger.info("="*70)
        logger.info(f"TRADING BOT V2.0+ - MULTI COIN")
        logger.info("="*70)
        logger.info(f"Mode:          {self.mode.upper()}")
        logger.info(f"Coins:         {', '.join(self.symbols)} ({len(self.symbols)} total)")
        logger.info(f"Wallet:        {self.wallet_balance:.2f} USDT")
        logger.info(f"Trade Capital: {self.initial_trading_balance:.2f} USDT (50%)")
        logger.info(f"Risk/Trade:    {Config.RISK_PERCENT}%")
        logger.info(f"Max Trades:    {Config.MAX_DAILY_TRADES} (total)")
        logger.info("="*70)
    
    def _init_strategies(self) -> None:
        """Initialize strategy for each symbol."""
        for symbol in self.symbols:
            self.strategies[symbol] = EMAStrategy()
            self.last_signals[symbol] = 'HOLD'
        logger.info(f"Strategy: EMA({Config.EMA_SHORT}/{Config.EMA_LONG}) for {len(self.symbols)} coins")
    
    def _init_strategy(self) -> None:
        """Override parent method."""
        self._init_strategies()
    
    def analyze_and_trade(self) -> None:
        """Analyze and trade all symbols."""
        self.cycle_count += 1
        
        logger.info(f"\n{'='*70}")
        logger.info(f"CYCLE {self.cycle_count} - {len(self.symbols)} coins")
        logger.info(f"{'='*70}")
        
        for symbol in self.symbols:
            try:
                self.analyze_and_trade_symbol(symbol)
            except Exception as e:
                logger.error(f"[{symbol}] Error: {str(e)}")
        
        if self.cycle_count % 10 == 0:
            self.print_dashboard()
    
    def analyze_and_trade_symbol(self, symbol: str) -> None:
        """Analyze and trade a single symbol."""
        try:
            candles = self.client.get_klines(
                symbol=symbol,
                interval=str(Config.KLINE_INTERVAL),
                limit=100,
            )
            if not candles:
                return

            latest_candle_time = candles[-1][0]
            if self.last_processed_candle_times.get(symbol) == latest_candle_time:
                logger.info(
                    f"[{symbol}] Waiting for new {Config.KLINE_INTERVAL}m candle close"
                )
                return
            self.last_processed_candle_times[symbol] = latest_candle_time
            
            ticker = self.client.get_ticker(symbol)
            current_price = float(ticker.get("lastPrice", 0)) if ticker else None
            if not current_price:
                return
            
            self.last_prices[symbol] = current_price
            
            analysis = self.strategies[symbol].analyze(candles)
            signal = analysis.get('signal', 'HOLD')
            atr = Indicators.calculate_atr(candles, period=Config.ATR_PERIOD)
            vol_percentile = Indicators.calculate_volatility_percentile(
                candles, lookback=50, atr_period=Config.ATR_PERIOD
            )
            
            logger.info(
                f"[{symbol}] Signal={signal} | "
                f"EMA({Config.EMA_SHORT})={analysis['short_ema']:.2f} | "
                f"Price={current_price:.4f}"
            )
            reason = analysis.get('reason', '')
            if reason:
                logger.info(f"  [{symbol}] Reason: {reason}")
            
            # Phase 1: Check if should close current position
            if symbol in self.current_positions:
                exit_result = self.strategies[symbol].check_exit_signal(
                    candles, self.current_positions[symbol]
                )
                if exit_result['should_exit']:
                    exit_price = current_price
                    qty = self.position_quantities.get(symbol, 0.0)
                    entry_p = self.position_entry_prices.get(symbol, exit_price)
                    if self.current_positions[symbol] == 'BUY':
                        pnl = (exit_price - entry_p) * qty
                    else:
                        pnl = (entry_p - exit_price) * qty
                    self.running_balance += pnl
                    self.total_realized_pnl += pnl
                    self.position_sizer.update_balance(self.running_balance)
                    pnl_sign = '+' if pnl >= 0 else ''
                    logger.info(
                        f"[{symbol}] EXIT: {exit_result['reason']} | "
                        f"Entry={entry_p:.2f} Exit={exit_price:.2f} | "
                        f"P&L={pnl_sign}{pnl:.2f} USDT | "
                        f"{self._get_equity_summary()} | TotalRealized={self.total_realized_pnl:+.2f} USDT"
                    )
                    del self.current_positions[symbol]
                    if symbol in self.position_entry_prices:
                        del self.position_entry_prices[symbol]
                    if symbol in self.position_quantities:
                        del self.position_quantities[symbol]
            
            status = self.survival_rules.check_can_trade(current_vol_percentile=vol_percentile)
            
            if not status.is_trading_allowed:
                logger.warning(f"  [{symbol}] {status.reason}")
                return
            
            if signal == self.last_signals[symbol] and signal != 'HOLD':
                return
            
            # Phase 3: Multi-Timeframe trend filter for multi-coin
            if Config.MULTI_TF_ENABLED and signal in ['BUY', 'SELL']:
                trend_candles = self.client.get_klines(
                    symbol=symbol,
                    interval=str(Config.TREND_TF),
                    limit=100,
                )
                if trend_candles:
                    higher_tf_trend = self.strategies[symbol].get_trend(trend_candles)
                    logger.info(f"  [{symbol}] MTF Trend ({Config.TREND_TF}m): {higher_tf_trend}")
                    if signal == 'BUY' and higher_tf_trend != 'UP':
                        logger.info(f"  [{symbol}] [MTF BLOCK] BUY blocked: trend is {higher_tf_trend}")
                        signal = 'HOLD'
                    elif signal == 'SELL' and higher_tf_trend != 'DOWN':
                        logger.info(f"  [{symbol}] [MTF BLOCK] SELL blocked: trend is {higher_tf_trend}")
                        signal = 'HOLD'
            
            # Phase 1: Only allow new entry if no position is open for this symbol
            if symbol not in self.current_positions and signal in ['BUY', 'SELL']:
                self._execute_trade_symbol(symbol, signal, current_price, atr)
                self.last_signals[symbol] = signal
        
        except Exception as e:
            logger.error(f"[{symbol}] Error analyzing: {str(e)}")
    
    def _execute_trade_symbol(self, symbol: str, signal: str, current_price: float, atr: Optional[float]) -> None:
        """Execute trade for a symbol."""
        # Spot mode: short selling not supported, skip SELL signals
        if Config.TRADE_MODE == 'spot' and signal == 'SELL':
            logger.info(f"  [{symbol}] [SPOT MODE] SELL signal skipped — spot doesn't support short selling")
            return
        try:
            if atr and atr > 0:
                position_size = self.position_sizer.calculate_quantity_atr(
                    entry_price=current_price, atr=atr
                )
            else:
                position_size = self.running_balance * Config.RISK_PERCENT / 100 / current_price
            
            qty_val = position_size.quantity if hasattr(position_size, 'quantity') else position_size
            notional = qty_val * current_price
            sl_price = current_price * (1 - Config.STOP_LOSS_PERCENT/100) if signal == 'BUY' else current_price * (1 + Config.STOP_LOSS_PERCENT/100)
            tp_price = current_price * (1 + Config.TAKE_PROFIT_PERCENT/100) if signal == 'BUY' else current_price * (1 - Config.TAKE_PROFIT_PERCENT/100)
            risk_usd = abs(current_price - sl_price) * qty_val
            target_usd = abs(tp_price - current_price) * qty_val
            
            logger.info(
                f"[OK] [{symbol}] {signal} | "
                f"Qty={qty_val:.6f} | Notional={notional:.2f} USDT | "
                f"Risk=-{risk_usd:.2f} | Target=+{target_usd:.2f} | "
                f"{self._get_equity_summary()}"
            )
            
            # Phase 1: Track open position for re-entry logic
            self.current_positions[symbol] = signal
            self.position_entry_prices[symbol] = current_price
            self.position_quantities[symbol] = qty_val
            
            self.analytics.record_trade_open(
                symbol=symbol,
                signal_type=signal,
                entry_price=current_price,
                quantity=position_size,
                leverage=Config.MAX_LEVERAGE,
                stop_loss=current_price * (1 - Config.STOP_LOSS_PERCENT/100) if signal == 'BUY' else current_price * (1 + Config.STOP_LOSS_PERCENT/100),
                take_profit=current_price * (1 + Config.TAKE_PROFIT_PERCENT/100) if signal == 'BUY' else current_price * (1 - Config.TAKE_PROFIT_PERCENT/100),
            )
        except Exception as e:
            logger.error(f"[{symbol}] Order failed: {str(e)}")
    
    def fetch_candles(self, limit: int = 100, symbol: Optional[str] = None) -> Optional[list]:
        """Override to support symbol parameter."""
        if not symbol:
            symbol = self.symbols[0]
        return super().fetch_candles(limit)
    
    def print_dashboard(self) -> None:
        """Print dashboard for multi-coin."""
        logger.info("\n" + "="*70)
        status = self.survival_rules.get_status()
        logger.info(f"Status: {status['reason']}")
        
        daily = status['daily']
        logger.info(
            f"Today: {daily['trades']} trades | "
            f"WR {daily['win_rate']:.1f}% | "
            f"PNL {daily['pnl_usd']:+.2f}$"
        )
        
        logger.info("Per-Coin Status:")
        for symbol in self.symbols:
            signal = self.last_signals.get(symbol, 'HOLD')
            price = self.last_prices.get(symbol, 'N/A')
            logger.info(f"  [{symbol}] Signal={signal} | Price={price}")
        
        logger.info("="*70 + "\n")
