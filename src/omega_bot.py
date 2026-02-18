import asyncio
import os
import logging
import itertools
import time
import aiohttp
from web3 import AsyncWeb3
from web3.providers import AsyncHTTPProvider
from dotenv import load_dotenv

# =========================
# LOGGING
# =========================
logging.basicConfig(
    level=logging.INFO,
    format="%(asctime)s | %(levelname)s | %(message)s",
    handlers=[logging.FileHandler("omega.log")]
)

load_dotenv()

# =========================
# CONFIG
# =========================
RPC_URL = os.getenv("RPC_URL")

LOAN_AMOUNT = float(os.getenv("LOAN_AMOUNT", 80))
GAS_SAFETY = float(os.getenv("GAS_SAFETY", 0.12))
SLEEP_TIME = float(os.getenv("SLEEP_TIME", 2.0))
RPC_TIMEOUT = 10
HEARTBEAT_SECONDS = 300

MAX_RETURN_MULTIPLIER = 1.20
MAX_PROFIT_POL = 10.0
MIN_PROFIT_POL = 0.01

TOKENS_RAW = {
    "WMATIC": "0x0d500B1d8E8eF31E21C99d1Db9A6444d3ADf1270",
    "WETH":   "0x7ceB23fD6bC0adD59E62ac25578270cFf1b9f619",
    "WBTC":   "0x1BFD67037B42Cf73acF2047067bd4F2C47D9BfD6",
    "USDT":   "0xc2132D05D31c914a87C6611C10748AEb04B58e8F",
    "USDC_E": "0x2791Bca1f2de4661ED88A30C99A7a9449Aa84174",
}

V3_QUOTERS = {
    "UniswapV3": "0xb27308f9f90d607463bb33ea1bebb41c27ce5ab6",
    "QuickV3":   "0x3d4e44eb1374240ce5f1b871ab261cd16335b76a",
}

V3_FEES = [500, 3000, 10000]

V3_ABI = [{
    "inputs": [
        {"name": "tokenIn", "type": "address"},
        {"name": "tokenOut", "type": "address"},
        {"name": "fee", "type": "uint24"},
        {"name": "amountIn", "type": "uint256"},
        {"name": "sqrtPriceLimitX96", "type": "uint160"},
    ],
    "name": "quoteExactInputSingle",
    "outputs": [{"name": "amountOut", "type": "uint256"}],
    "stateMutability": "nonpayable",
    "type": "function",
}]

class OmegaBotV3Detect:
    def __init__(self):
        self.w3 = AsyncWeb3(AsyncHTTPProvider(RPC_URL))
        self.tokens = {k: self.w3.to_checksum_address(v) for k, v in TOKENS_RAW.items()}
        self.quoters = {
            name: self.w3.eth.contract(
                address=self.w3.to_checksum_address(addr),
                abi=V3_ABI
            )
            for name, addr in V3_QUOTERS.items()
        }

    async def setup(self):
        print(" OMEGA BOT V3 DETECTION INICIADO")

    async def run(self):
        while True:
            await asyncio.sleep(SLEEP_TIME)

async def main():
    bot = OmegaBotV3Detect()
    await bot.setup()
    await bot.run()

if __name__ == "__main__":
    asyncio.run(main())
