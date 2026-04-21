"""
Trading Analytics & Dashboard.
Tracks performance metrics and generates reports.
"""

from typing import Dict, Any, List, Optional
from datetime import datetime, timedelta
import json
from collections import defaultdict
from dataclasses import dataclass, asdict
from utils.logger import setup_logger


logger = setup_logger(__name__)


@dataclass
class TradeRecord:
    """Complete trade record."""
    trade_id: str
    symbol: str
    signal_type: str  # 'BUY' or 'SELL'
    entry_price: float
    exit_price: Optional[float]
    quantity: float
    leverage: float
    entry_time: str  # ISO format
    exit_time: Optional[str]
    stop_loss: float
    take_profit: float
    pnl_usd: Optional[float]
    pnl_percent: Optional[float]
    exit_reason: Optional[str]  # 'TP', 'SL', 'Manual', 'Stopped'
    closed: bool = False
    notes: str = ""


class TradingAnalytics:
    """
    Analytics engine for trading performance tracking.
    """
    
    def __init__(self, data_file: str = "trading_analytics.json"):
        """
        Initialize analytics.
        
        Args:
            data_file (str): File to store trade records.
        """
        self.data_file = data_file
        self.trades: Dict[str, TradeRecord] = {}
        self.daily_stats: Dict[str, Dict[str, Any]] = defaultdict(
            lambda: {
                'trades': 0,
                'wins': 0,
                'losses': 0,
                'pnl': 0.0,
                'max_win': 0.0,
                'max_loss': 0.0,
            }
        )
        
        self._load_trades()
        logger.debug(f"Analytics: {len(self.trades)} historical trades loaded")
    
    def record_trade_open(
        self,
        symbol: str,
        signal_type: str,
        entry_price: float,
        quantity: float,
        leverage: float,
        stop_loss: float,
        take_profit: float,
        notes: str = "",
    ) -> str:
        """
        Record a new trade entry.
        
        Args:
            symbol (str): Trading pair.
            signal_type (str): 'BUY' or 'SELL'.
            entry_price (float): Entry price.
            quantity (float): Quantity.
            leverage (float): Leverage.
            stop_loss (float): Stop loss price.
            take_profit (float): Take profit price.
            notes (str): Additional notes.
            
        Returns:
            str: Trade ID for reference.
        """
        trade_id = f"{symbol}_{datetime.now().isoformat()}"
        
        trade = TradeRecord(
            trade_id=trade_id,
            symbol=symbol,
            signal_type=signal_type,
            entry_price=entry_price,
            exit_price=None,
            quantity=quantity,
            leverage=leverage,
            entry_time=datetime.now().isoformat(),
            exit_time=None,
            stop_loss=stop_loss,
            take_profit=take_profit,
            pnl_usd=None,
            pnl_percent=None,
            exit_reason=None,
            closed=False,
            notes=notes,
        )
        
        self.trades[trade_id] = trade
        
        logger.info(
            f"🔵 Trade opened (#{len(self.trades)}): {signal_type} "
            f"{quantity:.8f} {symbol} @ {entry_price:.2f} | "
            f"SL={stop_loss:.2f}, TP={take_profit:.2f}"
        )
        
        return trade_id
    
    def record_trade_close(
        self,
        trade_id: str,
        exit_price: float,
        exit_reason: str = "Manual",
    ) -> bool:
        """
        Record trade exit.
        
        Args:
            trade_id (str): Trade ID from open.
            exit_price (float): Exit price.
            exit_reason (str): Why closed (TP/SL/Manual).
            
        Returns:
            bool: Success.
        """
        if trade_id not in self.trades:
            logger.warning(f"Trade {trade_id} not found")
            return False
        
        trade = self.trades[trade_id]
        
        # Calculate P&L
        if trade.signal_type == 'BUY':
            pnl = (exit_price - trade.entry_price) * trade.quantity
        else:  # SELL
            pnl = (trade.entry_price - exit_price) * trade.quantity
        
        pnl_percent = (pnl / (trade.entry_price * trade.quantity)) * 100
        
        # Update trade
        trade.exit_price = exit_price
        trade.exit_time = datetime.now().isoformat()
        trade.pnl_usd = pnl
        trade.pnl_percent = pnl_percent
        trade.exit_reason = exit_reason
        trade.closed = True
        
        # Update daily stats
        today = datetime.now().strftime('%Y-%m-%d')
        self.daily_stats[today]['trades'] += 1
        self.daily_stats[today]['pnl'] += pnl
        
        if pnl > 0:
            self.daily_stats[today]['wins'] += 1
            self.daily_stats[today]['max_win'] = max(
                self.daily_stats[today]['max_win'], pnl
            )
        elif pnl < 0:
            self.daily_stats[today]['losses'] += 1
            self.daily_stats[today]['max_loss'] = min(
                self.daily_stats[today]['max_loss'], pnl
            )
        
        logger.info(
            f"🟢 Trade closed: {exit_reason} | PNL={pnl:+.2f}$ ({pnl_percent:+.2f}%) | "
            f"Realized"
        )
        
        self._save_trades()
        
        return True
    
    def get_performance_metrics(self) -> Dict[str, Any]:
        """
        Calculate overall performance metrics.
        
        Returns:
            Dict: Performance metrics.
        """
        closed_trades = [t for t in self.trades.values() if t.closed]
        
        if not closed_trades:
            return {
                'total_trades': 0,
                'closed_trades': 0,
                'open_trades': 0,
                'win_rate': 0,
                'total_pnl': 0,
                'avg_pnl': 0,
                'max_win': 0,
                'max_loss': 0,
                'profit_factor': 0,
            }
        
        wins = [t for t in closed_trades if t.pnl_usd > 0]
        losses = [t for t in closed_trades if t.pnl_usd < 0]
        
        total_wins = sum(t.pnl_usd for t in wins) if wins else 0
        total_losses = abs(sum(t.pnl_usd for t in losses)) if losses else 0
        
        return {
            'total_trades': len(self.trades),
            'closed_trades': len(closed_trades),
            'open_trades': len([t for t in self.trades.values() if not t.closed]),
            'wins': len(wins),
            'losses': len(losses),
            'win_rate': (len(wins) / len(closed_trades) * 100) if closed_trades else 0,
            'total_pnl': sum(t.pnl_usd for t in closed_trades),
            'avg_pnl': sum(t.pnl_usd for t in closed_trades) / len(closed_trades) if closed_trades else 0,
            'max_win': max((t.pnl_usd for t in wins), default=0),
            'max_loss': min((t.pnl_usd for t in losses), default=0),
            'profit_factor': total_wins / total_losses if total_losses > 0 else 0,
            'avg_win': total_wins / len(wins) if wins else 0,
            'avg_loss': total_losses / len(losses) if losses else 0,
        }
    
    def print_dashboard(self) -> None:
        """
        Print trading dashboard.
        """
        metrics = self.get_performance_metrics()
        
        print("\n" + "="*70)
        print(" "*20 + "📊 TRADING DASHBOARD")
        print("="*70)
        
        print(f"\n  Trades: {metrics['closed_trades']} closed | "
              f"{metrics['open_trades']} open | "
              f"{metrics['total_trades']} total")
        
        print(f"\n  Win Rate:       {metrics['win_rate']:.1f}% "
              f"({metrics['wins']}W / {metrics['losses']}L)")
        
        print(f"\n  Profit Factor:  {metrics['profit_factor']:.2f}x")
        
        print(f"\n  Total PNL:      {metrics['total_pnl']:+.2f}$")
        print(f"  Avg PNL/Trade:  {metrics['avg_pnl']:+.2f}$")
        
        print(f"\n  Max Win:        {metrics['max_win']:+.2f}$")
        print(f"  Max Loss:       {metrics['max_loss']:+.2f}$")
        print(f"  Avg Win:        {metrics['avg_win']:+.2f}$")
        print(f"  Avg Loss:       {metrics['avg_loss']:+.2f}$")
        
        # Risk/Reward
        if metrics['avg_loss'] != 0:
            rr = abs(metrics['avg_win'] / metrics['avg_loss'])
            print(f"\n  Risk/Reward:    1:{rr:.2f}")
        
        print("\n" + "="*70 + "\n")
    
    def get_daily_report(self, date: Optional[str] = None) -> Dict[str, Any]:
        """
        Get daily trading report.
        
        Args:
            date (str): YYYY-MM-DD format, or None for today.
            
        Returns:
            Dict: Daily metrics.
        """
        if not date:
            date = datetime.now().strftime('%Y-%m-%d')
        
        return self.daily_stats.get(date, {})
    
    def export_trades_csv(self, filename: str = "trades_export.csv") -> None:
        """
        Export trades to CSV for analysis.
        
        Args:
            filename (str): Output file.
        """
        import csv
        
        try:
            with open(filename, 'w', newline='') as f:
                if not self.trades:
                    logger.warning("No trades to export")
                    return
                
                writer = csv.DictWriter(f, fieldnames=[
                    'trade_id', 'symbol', 'signal_type', 'entry_price', 'exit_price',
                    'quantity', 'leverage', 'entry_time', 'exit_time', 'stop_loss',
                    'take_profit', 'pnl_usd', 'pnl_percent', 'exit_reason', 'closed'
                ])
                
                writer.writeheader()
                
                for trade in self.trades.values():
                    writer.writerow({
                        'trade_id': trade.trade_id,
                        'symbol': trade.symbol,
                        'signal_type': trade.signal_type,
                        'entry_price': trade.entry_price,
                        'exit_price': trade.exit_price,
                        'quantity': trade.quantity,
                        'leverage': trade.leverage,
                        'entry_time': trade.entry_time,
                        'exit_time': trade.exit_time,
                        'stop_loss': trade.stop_loss,
                        'take_profit': trade.take_profit,
                        'pnl_usd': trade.pnl_usd,
                        'pnl_percent': trade.pnl_percent,
                        'exit_reason': trade.exit_reason,
                        'closed': trade.closed,
                    })
            
            logger.info(f"Trades exported to {filename}")
        
        except Exception as e:
            logger.error(f"Failed to export trades: {str(e)}")
    
    def _save_trades(self) -> None:
        """Save trades to file."""
        try:
            data = {
                'timestamp': datetime.now().isoformat(),
                'trades': {
                    k: asdict(v) for k, v in self.trades.items()
                }
            }
            
            with open(self.data_file, 'w') as f:
                json.dump(data, f, indent=2)
        
        except Exception as e:
            logger.error(f"Failed to save trades: {str(e)}")
    
    def _load_trades(self) -> None:
        """Load trades from file."""
        try:
            with open(self.data_file, 'r') as f:
                data = json.load(f)
                
                for trade_id, trade_dict in data.get('trades', {}).items():
                    self.trades[trade_id] = TradeRecord(**trade_dict)
        
        except FileNotFoundError:
            logger.debug(f"No historical trades file found: {self.data_file}")
        except Exception as e:
            logger.error(f"Failed to load trades: {str(e)}")
