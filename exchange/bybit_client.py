"""
Bybit V5 API Client - Exchange Layer.
Handles all communication with Bybit API.
"""

import time
import requests
from typing import Any, Dict, List, Optional
from pybit.unified_trading import HTTP
from utils.logger import setup_logger
from config import Config


logger = setup_logger(__name__)


class BybitClient:
    """
    Bybit V5 API client wrapper.
    Manages API calls with retry logic and error handling.
    """
    
    def __init__(self, testnet: bool = False):
        """
        Initialize Bybit API client.
        
        Args:
            testnet (bool): Whether to use testnet (default: False).
            
        Raises:
            ValueError: If API credentials are missing.
        """
        if not Config.BYBIT_API_KEY or not Config.BYBIT_API_SECRET:
            raise ValueError(
                "API key and secret required. Set BYBIT_API_KEY and "
                "BYBIT_API_SECRET in .env file"
            )
        
        self.testnet = testnet
        self.max_retries = Config.MAX_RETRIES
        self.retry_delay = Config.RETRY_DELAY
        
        # Determine API category from TRADE_MODE
        self.category = "spot" if Config.TRADE_MODE == "spot" else "linear"
        
        # Initialize HTTP client
        self.client = HTTP(
            testnet=testnet,
            api_key=Config.BYBIT_API_KEY,
            api_secret=Config.BYBIT_API_SECRET,
        )
        
        logger.info(
            f"Bybit client initialized (testnet={testnet}, category={self.category})"
        )
    
    def _retry_on_failure(self, func, *args, **kwargs) -> Any:
        """
        Execute function with retry logic.
        
        Args:
            func: Function to execute.
            *args: Function arguments.
            **kwargs: Function keyword arguments.
            
        Returns:
            Function result on success.
            
        Raises:
            Exception: After max retries exceeded.
        """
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
            except Exception as e:
                logger.error(f"API error: {str(e)}")
                raise
    
    def get_klines(
        self,
        symbol: str,
        interval: str,
        limit: int = 200,
        start_time: Optional[int] = None,
    ) -> List[Dict[str, Any]]:
        """
        Fetch historical kline data.
        
        Args:
            symbol (str): Trading pair (e.g., 'BTCUSDT').
            interval (str): Kline interval (e.g., '60' for 1h, 'D' for daily).
            limit (int): Number of candles to fetch (max 200).
            start_time (int, optional): Start timestamp in milliseconds.
            
        Returns:
            List[Dict]: List of kline data.
            
        Raises:
            Exception: On API failure after retries.
        """
        def _fetch():
            params = {
                "category": self.category,
                "symbol": symbol,
                "interval": interval,
                "limit": min(limit, 200),
            }
            if start_time:
                params["start"] = start_time
            
            response = self.client.get_kline(**params)
            
            if response["retCode"] != 0:
                raise Exception(
                    f"Bybit API error: {response.get('retMsg', 'Unknown error')}"
                )
            
            return response.get("result", {}).get("list", [])
        
        try:
            data = self._retry_on_failure(_fetch)
            logger.debug(f"Fetched {len(data)} candles for {symbol}")
            return data
        except Exception as e:
            logger.error(f"Failed to fetch klines for {symbol}: {str(e)}")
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
        Place a market/limit order.
        
        Args:
            symbol (str): Trading pair.
            side (str): 'Buy' or 'Sell'.
            order_type (str): 'Market' or 'Limit'.
            qty (float): Order quantity.
            price (float, optional): Order price (required for Limit orders).
            stop_loss (float, optional): Stop loss price.
            take_profit (float, optional): Take profit price.
            
        Returns:
            Dict: Order response with order_id.
            
        Raises:
            Exception: On API failure after retries.
        """
        def _place():
            params = {
                "category": self.category,
                "symbol": symbol,
                "side": side,
                "orderType": order_type,
                "qty": str(qty),
                "timeInForce": "GTC",  # Good-Till-Cancel
            }
            
            if order_type == "Limit" and price:
                params["price"] = str(price)
            
            # SL/TP only supported for futures (linear/inverse), not spot
            if self.category != "spot":
                if stop_loss:
                    params["stopLoss"] = str(stop_loss)
                if take_profit:
                    params["takeProfit"] = str(take_profit)
            
            response = self.client.place_order(**params)
            
            if response["retCode"] != 0:
                raise Exception(
                    f"Bybit API error: {response.get('retMsg', 'Unknown error')}"
                )
            
            return response.get("result", {})
        
        try:
            result = self._retry_on_failure(_place)
            logger.info(
                f"Order placed: {side} {qty} {symbol} "
                f"(Order ID: {result.get('orderId')})"
            )
            return result
        except Exception as e:
            logger.error(f"Failed to place order: {str(e)}")
            raise
    
    def get_open_positions(self, symbol: Optional[str] = None) -> List[Dict[str, Any]]:
        """
        Get open positions.
        
        Args:
            symbol (str, optional): Filter by symbol.
            
        Returns:
            List[Dict]: List of open positions.
            
        Raises:
            Exception: On API failure after retries.
        """
        def _fetch():
            params = {
                "category": self.category,
            }
            if symbol:
                params["symbol"] = symbol
            
            response = self.client.get_positions(**params)
            
            if response["retCode"] != 0:
                raise Exception(
                    f"Bybit API error: {response.get('retMsg', 'Unknown error')}"
                )
            
            positions = response.get("result", {}).get("list", [])
            # Filter only open positions
            return [p for p in positions if float(p.get("size", 0)) > 0]
        
        try:
            positions = self._retry_on_failure(_fetch)
            logger.debug(f"Fetched {len(positions)} open positions")
            return positions
        except Exception as e:
            logger.error(f"Failed to fetch positions: {str(e)}")
            raise
    
    def get_ticker(self, symbol: str) -> Dict[str, Any]:
        """
        Get current ticker information.
        
        Args:
            symbol (str): Trading pair.
            
        Returns:
            Dict: Ticker data with current price.
            
        Raises:
            Exception: On API failure after retries.
        """
        def _fetch():
            response = self.client.get_tickers(
                category=self.category,
                symbol=symbol
            )
            
            if response["retCode"] != 0:
                raise Exception(
                    f"Bybit API error: {response.get('retMsg', 'Unknown error')}"
                )
            
            return response.get("result", {}).get("list", [{}])[0]
        
        try:
            ticker = self._retry_on_failure(_fetch)
            return ticker
        except Exception as e:
            logger.error(f"Failed to fetch ticker for {symbol}: {str(e)}")
            raise
    
    def cancel_order(self, symbol: str, order_id: str) -> Dict[str, Any]:
        """
        Cancel an open order.
        
        Args:
            symbol (str): Trading pair.
            order_id (str): Order ID to cancel.
            
        Returns:
            Dict: Cancel response.
            
        Raises:
            Exception: On API failure after retries.
        """
        def _cancel():
            response = self.client.cancel_order(
                category=self.category,
                symbol=symbol,
                orderId=order_id,
            )
            
            if response["retCode"] != 0:
                raise Exception(
                    f"Bybit API error: {response.get('retMsg', 'Unknown error')}"
                )
            
            return response.get("result", {})
        
        try:
            result = self._retry_on_failure(_cancel)
            logger.info(f"Order cancelled: {order_id}")
            return result
        except Exception as e:
            logger.error(f"Failed to cancel order {order_id}: {str(e)}")
            raise

    def get_usdt_balance(self) -> float:
        """Get available USDT balance from spot or derivatives wallet."""
        def _fetch():
            account_type = "UNIFIED"
            if self.category == "spot":
                account_type = "UNIFIED"

            response = self.client.get_wallet_balance(
                accountType=account_type,
                coin="USDT",
            )

            if response["retCode"] != 0:
                raise Exception(
                    f"Bybit API error: {response.get('retMsg', 'Unknown error')}"
                )

            account_list = response.get("result", {}).get("list", [])
            for account in account_list:
                for coin_data in account.get("coin", []):
                    if coin_data.get("coin") == "USDT":
                        available = (
                            coin_data.get("availableToWithdraw") or
                            coin_data.get("walletBalance") or
                            0
                        )
                        return float(available)
            return 0.0

        try:
            balance = self._retry_on_failure(_fetch)
            logger.info(f"Fetched Bybit USDT balance: {balance:.2f}")
            return balance
        except Exception as e:
            logger.error(f"Failed to fetch Bybit USDT balance: {str(e)}")
            raise
