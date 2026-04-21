"""
Binance API Client - Exchange Layer.
Implements the same interface as BybitClient.
Supports: Spot and USDT-M Futures (testnet and live).
"""

import time
import requests
from typing import Any, Dict, List, Optional
from binance.client import Client
from binance.exceptions import BinanceAPIException
from utils.logger import setup_logger
from config import Config


logger = setup_logger(__name__)


class BinanceClient:
    """
    Binance API client wrapper.
    Implements the same interface as BybitClient so bot.py needs minimal changes.
    
    Kline format returned matches Bybit: [timestamp, open, high, low, close, volume]
    """

    # Binance kline interval mapping from minutes (int) to Binance string
    _INTERVAL_MAP = {
        1: Client.KLINE_INTERVAL_1MINUTE,
        3: Client.KLINE_INTERVAL_3MINUTE,
        5: Client.KLINE_INTERVAL_5MINUTE,
        15: Client.KLINE_INTERVAL_15MINUTE,
        30: Client.KLINE_INTERVAL_30MINUTE,
        60: Client.KLINE_INTERVAL_1HOUR,
        120: Client.KLINE_INTERVAL_2HOUR,
        240: Client.KLINE_INTERVAL_4HOUR,
        360: Client.KLINE_INTERVAL_6HOUR,
        720: Client.KLINE_INTERVAL_12HOUR,
        1440: Client.KLINE_INTERVAL_1DAY,
    }

    def __init__(self, testnet: bool = False):
        """
        Initialize Binance API client.

        Args:
            testnet (bool): Whether to use testnet.

        Raises:
            ValueError: If API credentials are missing.
        """
        if not Config.BINANCE_API_KEY or not Config.BINANCE_API_SECRET:
            raise ValueError(
                "Binance API key and secret required. Set BINANCE_API_KEY and "
                "BINANCE_API_SECRET in .env file"
            )

        self.testnet = testnet
        self.max_retries = Config.MAX_RETRIES
        self.retry_delay = Config.RETRY_DELAY
        self.is_futures = Config.TRADE_MODE == "futures"

        # For futures testnet, python-binance testnet=True only changes spot URL.
        # Futures needs a separate key from testnet.binancefuture.com.
        # We init without testnet flag for futures, then manually override the URL.
        if testnet and self.is_futures:
            self.client = Client(
                api_key=Config.BINANCE_API_KEY,
                api_secret=Config.BINANCE_API_SECRET,
                testnet=False,  # Don't set testnet here — wrong URL for futures
            )
            # Override futures endpoints to futures testnet
            self.client.FUTURES_URL = "https://testnet.binancefuture.com/fapi"
            self.client.FUTURES_DATA_URL = "https://testnet.binancefuture.com/futures/data"
            self.client.FUTURES_COIN_URL = "https://testnet.binancefuture.com/dapi"
        else:
            self.client = Client(
                api_key=Config.BINANCE_API_KEY,
                api_secret=Config.BINANCE_API_SECRET,
                testnet=testnet,  # Correct for spot testnet (testnet.binance.vision)
            )

        logger.info(
            f"Binance {'Futures' if self.is_futures else 'Spot'} client ready "
            f"({'testnet' if testnet else 'live'})"
        )

    # ------------------------------------------------------------------
    # Internal helpers
    # ------------------------------------------------------------------

    def _retry_on_failure(self, func, *args, **kwargs) -> Any:
        """Execute function with retry logic."""
        for attempt in range(self.max_retries):
            try:
                return func(*args, **kwargs)
            except (requests.ConnectionError, requests.Timeout) as e:
                if attempt < self.max_retries - 1:
                    wait_time = self.retry_delay * (2 ** attempt)
                    logger.warning(
                        f"API error (attempt {attempt + 1}/{self.max_retries}): "
                        f"{str(e)}. Retrying in {wait_time}s..."
                    )
                    time.sleep(wait_time)
                else:
                    logger.error(f"Max retries exceeded: {str(e)}")
                    raise
            except BinanceAPIException as e:
                logger.error(f"API error: {str(e)}")
                raise
            except Exception as e:
                logger.error(f"Unexpected error: {str(e)}")
                raise

    def _map_interval(self, interval: str) -> str:
        """
        Convert interval (minutes as string or Bybit-style) to Binance constant.
        e.g. '5' -> '5m', '60' -> '1h'
        """
        try:
            minutes = int(interval)
            if minutes in self._INTERVAL_MAP:
                return self._INTERVAL_MAP[minutes]
            # Fallback: return as-is (may be valid Binance string already)
            return f"{minutes}m"
        except ValueError:
            # Already a Binance-style string like '1h', '4h'
            return interval

    def _get_lot_step(self, symbol: str) -> float:
        """Get the LOT_SIZE stepSize for a symbol."""
        try:
            if self.is_futures:
                info = self.client.futures_exchange_info()
            else:
                info = self.client.get_exchange_info()
            for s in info.get("symbols", []):
                if s["symbol"] == symbol:
                    for f in s.get("filters", []):
                        if f["filterType"] == "LOT_SIZE":
                            return float(f["stepSize"])
        except Exception as e:
            logger.warning(f"Could not fetch lot step for {symbol}: {e}")
        return 0.001  # safe fallback

    def _round_qty(self, qty: float, symbol: str) -> float:
        """Round qty to the exchange's required step size."""
        step = self._get_lot_step(symbol)
        if step <= 0:
            return round(qty, 6)
        precision = len(str(step).rstrip("0").split(".")[-1]) if "." in str(step) else 0
        return round(round(qty / step) * step, precision)

    # ------------------------------------------------------------------
    # Public API — same interface as BybitClient
    # ------------------------------------------------------------------

    def get_klines(
        self,
        symbol: str,
        interval: str,
        limit: int = 200,
        start_time: Optional[int] = None,
    ) -> List[List]:
        """
        Fetch historical kline data.
        Returns data in Bybit-compatible format:
        [[timestamp, open, high, low, close, volume], ...]
        """
        def _fetch():
            binance_interval = self._map_interval(interval)
            kwargs = {
                "symbol": symbol,
                "interval": binance_interval,
                "limit": min(limit, 1000),
            }
            if start_time:
                kwargs["startTime"] = start_time

            if self.is_futures:
                raw = self.client.futures_klines(**kwargs)
            else:
                raw = self.client.get_klines(**kwargs)

            # Binance kline: [openTime, open, high, low, close, volume, ...]
            # Bybit kline:   [timestamp, open, high, low, close, volume]
            # Return same shape so strategy layer works unchanged
            result = []
            for k in raw:
                result.append([
                    str(k[0]),   # timestamp (ms)
                    str(k[1]),   # open
                    str(k[2]),   # high
                    str(k[3]),   # low
                    str(k[4]),   # close
                    str(k[5]),   # volume
                ])
            # Binance returns oldest-first; reverse to match Bybit (newest-first)
            result.reverse()
            return result

        try:
            data = self._retry_on_failure(_fetch)
            logger.debug(f"Fetched {len(data)} candles for {symbol}")
            return data
        except Exception as e:
            logger.error(f"Failed to fetch klines for {symbol}: {str(e)}")
            raise

    def get_ticker(self, symbol: str) -> Dict[str, Any]:
        """
        Get current ticker information.
        Returns dict with 'lastPrice' key (same as Bybit response).
        """
        def _fetch():
            if self.is_futures:
                ticker = self.client.futures_symbol_ticker(symbol=symbol)
            else:
                ticker = self.client.get_symbol_ticker(symbol=symbol)
            # Binance returns {'symbol': 'BTCUSDT', 'price': '75000.0'}
            # Normalise to Bybit shape: {'lastPrice': '75000.0'}
            return {"lastPrice": ticker["price"], "symbol": ticker["symbol"]}

        try:
            return self._retry_on_failure(_fetch)
        except Exception as e:
            logger.error(f"Failed to fetch ticker for {symbol}: {str(e)}")
            raise

    def place_order(
        self,
        symbol: str,
        side: str,
        order_type: str,
        qty: float,
        price: Optional[float] = None,
        stop_loss: Optional[float] = None,
        take_profit: Optional[float] = None,
    ) -> Dict[str, Any]:
        """
        Place a market/limit order on Binance.
        side: 'Buy' or 'Sell' (Bybit style — converted internally)
        order_type: 'Market' or 'Limit'
        SL/TP placed as separate OCO/stop orders for spot; inline for futures.
        """
        def _place():
            b_side = "BUY" if side.upper() == "BUY" else "SELL"
            b_type = "MARKET" if order_type.upper() == "MARKET" else "LIMIT"
            rounded_qty = self._round_qty(qty, symbol)

            params: Dict[str, Any] = {
                "symbol": symbol,
                "side": b_side,
                "type": b_type,
                "quantity": rounded_qty,
            }
            if b_type == "LIMIT":
                if not price:
                    raise ValueError("Price required for LIMIT orders")
                params["price"] = str(price)
                params["timeInForce"] = "GTC"

            if self.is_futures:
                response = self.client.futures_create_order(**params)
                order_id = response.get("orderId")

                # Place SL and TP as separate futures stop orders
                if stop_loss:
                    sl_side = "BUY" if b_side == "SELL" else "SELL"
                    try:
                        self.client.futures_create_order(
                            symbol=symbol,
                            side=sl_side,
                            type="STOP_MARKET",
                            quantity=rounded_qty,
                            stopPrice=round(stop_loss, 2),
                            reduceOnly=True,
                        )
                    except Exception as e:
                        logger.warning(f"SL order failed (non-fatal): {e}")

                if take_profit:
                    tp_side = "BUY" if b_side == "SELL" else "SELL"
                    try:
                        self.client.futures_create_order(
                            symbol=symbol,
                            side=tp_side,
                            type="TAKE_PROFIT_MARKET",
                            quantity=rounded_qty,
                            stopPrice=round(take_profit, 2),
                            reduceOnly=True,
                        )
                    except Exception as e:
                        logger.warning(f"TP order failed (non-fatal): {e}")
            else:
                # Spot: market order only (SL/TP manual via exit logic)
                response = self.client.create_order(**params)
                order_id = response.get("orderId")

            return {"orderId": order_id, "raw": response}

        try:
            result = self._retry_on_failure(_place)
            logger.info(f"Order placed: {side} {qty} {symbol} (Order ID: {result.get('orderId')})")
            return result
        except Exception as e:
            logger.error(f"Failed to place order: {str(e)}")
            raise

    def get_open_positions(self, symbol: Optional[str] = None) -> List[Dict[str, Any]]:
        """
        Get open positions (futures only).
        Spot has no positions — returns empty list.
        """
        if not self.is_futures:
            return []

        def _fetch():
            if symbol:
                positions = self.client.futures_position_information(symbol=symbol)
            else:
                positions = self.client.futures_position_information()
            # Filter positions with non-zero size
            return [
                {"symbol": p["symbol"], "side": "Buy" if float(p["positionAmt"]) > 0 else "Sell", "size": abs(float(p["positionAmt"]))}
                for p in positions
                if float(p.get("positionAmt", 0)) != 0
            ]

        try:
            return self._retry_on_failure(_fetch)
        except Exception as e:
            logger.error(f"Failed to fetch positions: {str(e)}")
            return []

    def cancel_order(self, symbol: str, order_id: str) -> Dict[str, Any]:
        """Cancel an open order."""
        def _cancel():
            if self.is_futures:
                return self.client.futures_cancel_order(symbol=symbol, orderId=order_id)
            return self.client.cancel_order(symbol=symbol, orderId=order_id)

        try:
            result = self._retry_on_failure(_cancel)
            logger.info(f"Order cancelled: {order_id}")
            return result
        except Exception as e:
            logger.error(f"Failed to cancel order {order_id}: {str(e)}")
            raise

    def get_usdt_balance(self) -> float:
        """Get available USDT balance from spot or futures wallet."""
        def _fetch():
            if self.is_futures:
                balances = self.client.futures_account_balance()
                for item in balances:
                    if item.get("asset") == "USDT":
                        return float(item.get("availableBalance", 0) or 0)
                return 0.0

            account = self.client.get_account()
            for item in account.get("balances", []):
                if item.get("asset") == "USDT":
                    return float(item.get("free", 0) or 0)
            return 0.0

        try:
            balance = self._retry_on_failure(_fetch)
            logger.info(f"Fetched Binance USDT balance: {balance:.2f}")
            return balance
        except Exception as e:
            logger.error(f"Failed to fetch Binance USDT balance: {str(e)}")
            raise
