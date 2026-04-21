"""
🤖 UNIFIED TRADING BOT - Main Entry Point

Tự động detect Single-Coin hoặc Multi-Coin từ config SYMBOLS.

Cấu hình trong .env:
  TRADING_MODE=testnet    → Bybit testnet (fake money)
  TRADING_MODE=live       → Live trading (REAL MONEY!)

  SYMBOLS=BTCUSDT         → Single coin (TradingBotV2)
  SYMBOLS=BTC,ETH,BNB     → Multi-coin (TradingBotMultiCoin)

Usage:
  python main.py          → Auto-select from .env
  python main.py --testnet → Force testnet mode
  python main.py --live   → Force live mode (REAL MONEY!)

Examples:
  python main.py                              # Run with TRADING_MODE from .env
  python main.py --testnet --cycles 10        # Testnet mode, 10 cycles
  python main.py --testnet --cycles 100       # Testnet, 100 cycles
"""

import sys
from config import Config
from bot import TradingBotV2, TradingBotMultiCoin
from utils.logger import setup_logger

logger = setup_logger("TradingBot-Main")


def main():
    """Main entry point - auto-detects single vs multi coin."""
    try:
        # Parse command-line arguments
        mode = None
        cycles = None
        
        if "--testnet" in sys.argv or "--test" in sys.argv:
            mode = 'testnet'
        elif "--live" in sys.argv:
            mode = 'live'
        
        if "--cycles" in sys.argv:
            try:
                idx = sys.argv.index("--cycles")
                cycles = int(sys.argv[idx + 1])
            except (ValueError, IndexError):
                logger.warning("Invalid --cycles argument, ignoring")
        
        # Determine which bot to use based on config
        symbols = Config.get_trading_symbols()
        
        if len(symbols) == 1:
            logger.info(f"Starting SINGLE-COIN bot for {symbols[0]}")
            bot = TradingBotV2(mode=mode)
        else:
            logger.info(f"Starting MULTI-COIN bot for {', '.join(symbols)}")
            bot = TradingBotMultiCoin(mode=mode)
        
        # Run bot
        bot.run(cycles=cycles)
    
    except ValueError as e:
        logger.error(f"Configuration error: {str(e)}")
        sys.exit(1)
    except KeyboardInterrupt:
        logger.info("Interrupted by user")
        sys.exit(0)
    except Exception as e:
        logger.error(f"Fatal error: {str(e)}", exc_info=True)
        sys.exit(1)


if __name__ == "__main__":
    main()
