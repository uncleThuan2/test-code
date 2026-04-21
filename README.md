# Trading Bot v2.0

EMA trend-following pullback bot with 3-phase strategy. Supports Bybit and Binance (Spot + Futures).  
Auto-detects single-coin or multi-coin mode from `.env`.

---

## Quick Start

```bash
pip install -r requirements.txt
cp .env.example .env
# Edit .env with your API keys and settings
python main.py --testnet
```

---

## Commands

```bash
# Testnet (fake money)
python main.py --testnet

# Testnet, stop after N cycles
python main.py --testnet --cycles 20

# Live trading (REAL MONEY)
python main.py --live

# Monitor logs
Get-Content trading_bot.log -Wait   # PowerShell
tail -f trading_bot.log             # Linux/Mac
```

---

## Configuration (`.env`)

### Exchange

```env
# Choose exchange: bybit or binance
EXCHANGE=binance

# Bybit API
BYBIT_API_KEY=your_key
BYBIT_API_SECRET=your_secret

# Binance API
BINANCE_API_KEY=your_key
BINANCE_API_SECRET=your_secret
```

**Testnet API Sources:**
- Bybit Spot: https://testnet.bybit.com
- Binance Spot: https://testnet.binance.vision
- Binance Futures: https://testnet.binancefuture.com â† separate key required

### Trading Mode

```env
TRADING_MODE=testnet     # testnet or live
TRADE_MODE=futures       # spot or futures
SYMBOLS=BTCUSDT          # single coin
# SYMBOLS=BTCUSDT,ETHUSDT,BNBUSDT  # multi-coin
```

> **Note:** Bybit Futures may be geo-restricted in some regions (e.g. Vietnam).  
> Use `EXCHANGE=binance` + `TRADE_MODE=futures` with a Binance Futures testnet key.

### Risk

```env
RISK_PERCENT=1.0           # % of balance risked per trade
STOP_LOSS_PERCENT=2.0
TAKE_PROFIT_PERCENT=3.0
MAX_LEVERAGE=1.0           # 1.0 = no margin
```

### Strategy

```env
EMA_SHORT=9
EMA_LONG=21
KLINE_INTERVAL=5           # candle interval in minutes
PULLBACK_TOLERANCE_PCT=0.2 # how close price must pull back to EMA zone
MAX_TREND_EXTENSION_PCT=0.35 # skip chasing if price is too far from EMA9

# Phase 2: RSI Filter
RSI_ENABLED=True
RSI_PERIOD=14
RSI_BUY_THRESHOLD=50       # only BUY when RSI > 50
RSI_SELL_THRESHOLD=50      # only SELL when RSI < 50

# Phase 3: Multi-Timeframe
MULTI_TF_ENABLED=True
TREND_TF=60                # higher TF for trend gate (minutes)
```

### Survival Rules

```env
MAX_CONSECUTIVE_LOSSES=3
MAX_DAILY_LOSS_PERCENT=3.0
MAX_DAILY_TRADES=10
VOL_SPIKE_THRESHOLD=0.95   # set to 1.0 to disable on testnet
MAX_SPREAD_BPS=50
```

---

## Strategy: 3 Phases

### Core: EMA(9/21) Trend-Following Pullback
- **BUY**: EMA(9) > EMA(21), trend is rising, price pulls back toward the EMA zone, then closes back strong
- **SELL**: EMA(9) < EMA(21), trend is falling, price pulls back toward the EMA zone, then closes back weak

### Phase 1 - Re-entry Logic
- Tracks open positions, prevents duplicate entries
- Closes position when price closes back through EMA(21) or RSI reaches overbought/oversold

### Phase 2 - RSI Filter
- BUY pullback setups only execute when RSI > 50 (bullish momentum)
- SELL pullback setups only execute when RSI < 50 (bearish momentum)
- Filters out weak trend continuation entries

### Phase 3 - Multi-Timeframe Trend Gate
- Checks 60m trend before entering any trade
- BUY only allowed when 60m trend is UP
- SELL only allowed when 60m trend is DOWN
- Prevents trading against the higher-timeframe trend

---

## Log Output

All logs go to `trading_bot.log` (single file, rotates at 10MB) and console.

```
======================================================================
TRADING BOT | BTCUSDT | TESTNET | Binance Futures
Wallet: 4000.0 USDT | Trade Capital: 2000.0 USDT | Risk: 1.0% | SL/TP: 2.0%/3.0% | EMA(9/21) | RSI(14) ON | MTF(60m) ON
======================================================================

[Cycle 1] Signal=SELL | EMA(9)=75616.02 | EMA(21)=75676.48 | Price=75711.70 | RSI=41.0
  ATR=101.66 | Vol=52.0%
  MTF Trend (60m): DOWN
Signal: SELL
  Entry=75711.70 | SL=77225.93 | TP=73440.35
  Qty=0.013208 | Notional=1000.00 USDT | Risk=-20.00 USDT | Target=+30.00 USDT
  Balance before: 2000.00 USDT
Order placed: Sell 0.01320800 BTCUSDT (Order ID: 13057896145)
  [OK] Order placed

[Cycle 2] Signal=HOLD | ... | Position: Sell @ 75711.70

EXIT: EMA crossover | Entry=75711.70 Exit=75400.00 | P&L=+41.10 USDT | Balance=2041.10 USDT
```

---

## Project Structure

```
â”œâ”€â”€ main.py                  # Entry point
â”œâ”€â”€ bot.py                   # TradingBotV2 (single) + TradingBotMultiCoin
â”œâ”€â”€ config.py                # Config loader from .env
â”œâ”€â”€ .env                     # Your settings (not committed)
â”œâ”€â”€ .env.example             # Template
â”œâ”€â”€ requirements.txt
â”‚
â”œâ”€â”€ exchange/
â”‚   â”œâ”€â”€ bybit_client.py      # Bybit API (spot + futures)
â”‚   â””â”€â”€ binance_client.py    # Binance API (spot + futures)
â”‚
â”œâ”€â”€ strategy/
â”‚   â”œâ”€â”€ ema_strategy.py      # EMA crossover + RSI + MTF (3 phases)
â”‚   â””â”€â”€ indicators.py        # ATR, RSI, volatility
â”‚
â”œâ”€â”€ execution/
â”‚   â”œâ”€â”€ order_executor.py    # Order placement + duplicate prevention
â”‚   â””â”€â”€ analytics.py        # Trade history + performance metrics
â”‚
â”œâ”€â”€ risk/
â”‚   â”œâ”€â”€ position_sizer.py    # ATR-based position sizing
â”‚   â”œâ”€â”€ survival_rules.py    # Capital preservation rules
â”‚   â””â”€â”€ risk_manager.py      # SL/TP calculation
â”‚
â”œâ”€â”€ utils/
â”‚   â”œâ”€â”€ logger.py            # Single root logger
â”‚   â””â”€â”€ helpers.py
â”‚
â”œâ”€â”€ trading_bot.log          # Runtime log (auto-rotates)
â””â”€â”€ trading_analytics.json   # Trade history
```

---

## Survival Rules

Bot stops trading when:

1. **3 consecutive losses** â†’ pauses temporarily
2. **Daily loss > 3%** â†’ stops for the day
3. **Volatility spike** â†’ skips trade
4. **Spread too wide** â†’ skips trade
5. **Daily trade limit reached** â†’ stops for the day

---

## Troubleshooting

| Error | Cause | Fix |
|-------|-------|-----|
| `APIError -2015` | Wrong API key for endpoint | Futures needs key from testnet.binancefuture.com |
| `APIError -1013 LOT_SIZE` | Invalid quantity precision | Fixed automatically via stepSize lookup |
| `SELL skipped (spot mode)` | Spot doesn't support short | Use `TRADE_MODE=futures` or wait for BUY signal |
| `ErrCode 10024` (Bybit) | Geo-restriction on futures | Use `EXCHANGE=binance` with Binance Futures key |
| `No pullback into EMA zone` | Trend is intact but price did not retrace enough | Wait for pullback/retest |

---

## Presets

**Conservative**
```env
RISK_PERCENT=0.5
MAX_LEVERAGE=1.0
MAX_CONSECUTIVE_LOSSES=2
MAX_DAILY_LOSS_PERCENT=2.0
VOL_SPIKE_THRESHOLD=0.8
```

**Moderate (default)**
```env
RISK_PERCENT=1.0
MAX_LEVERAGE=1.0
MAX_DAILY_LOSS_PERCENT=3.0
```

**Aggressive**
```env
RISK_PERCENT=1.5
MAX_LEVERAGE=2.0
MAX_DAILY_LOSS_PERCENT=5.0
```

---

## Warnings

- Never commit `.env` to git (contains API keys)
- Start with testnet before going live
- On testnet, `VOL_SPIKE_THRESHOLD=1.0` (disabled) -- ATR values are abnormally high
- Live trading: monitor logs daily, start with small positions


