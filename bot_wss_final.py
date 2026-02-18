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
HEARTBEAT_SECONDS = 300  # 5 minutos

# Filtros V3 (ANTI-BASURA)
MAX_RETURN_MULTIPLIER = 1.20   # no aceptamos > +20% en un hop ida+vuelta
MAX_PROFIT_POL = 10.0          # descartamos ganancias irreales
MIN_PROFIT_POL = 0.01          # ruido mínimo

# =========================
# TOKENS (POLYGON)
# =========================
TOKENS_RAW = {
    "WMATIC": "0x0d500B1d8E8eF31E21C99d1Db9A6444d3ADf1270",
    "WETH":   "0x7ceB23fD6bC0adD59E62ac25578270cFf1b9f619",
    "WBTC":   "0x1BFD67037B42Cf73acF2047067bd4F2C47D9BfD6",
    "USDT":   "0xc2132D05D31c914a87C6611C10748AEb04B58e8F",
    "USDC_E": "0x2791Bca1f2de4661ED88A30C99A7a9449Aa84174",
}

# =========================
# V3 QUOTERS (POLYGON)
# =========================
V3_QUOTERS = {
    "UniswapV3": "0xb27308f9f90d607463bb33ea1bebb41c27ce5ab6",
    "QuickV3":   "0x3d4e44eb1374240ce5f1b871ab261cd16335b76a",
}

V3_FEES = [500, 3000, 10000]

# =========================
# V3 ABI (QuoterV2)
# =========================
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

# =========================
# BOT V3 DETECTION (SANITIZED)
# =========================
class OmegaBotV3Detect:

    def __init__(self):
        self.w3 = AsyncWeb3(AsyncHTTPProvider(RPC_URL))
        self.tokens = {
            k: self.w3.to_checksum_address(v)
            for k, v in TOKENS_RAW.items()
        }

        self.quoters = {
            name: self.w3.eth.contract(
                address=self.w3.to_checksum_address(addr),
                abi=V3_ABI
            )
            for name, addr in V3_QUOTERS.items()
        }

        self.session = None
        self.cycles = 0
        self.ms_accum = 0
        self.last_hb = time.time()
        self.best_v3 = 0.0

    async def setup(self):
        self.session = aiohttp.ClientSession()
        print("🚀 OMEGA BOT V3 DETECTION (SANITIZED) INICIADO")
        print(f"✅ Capital analizado: {LOAN_AMOUNT} POL")

    def _is_reasonable(self, back_wei: int, amount_in_wei: int) -> bool:
        # descarta pools inexistentes / quotes absurdos
        if back_wei <= 0:
            return False
        if back_wei > int(amount_in_wei * MAX_RETURN_MULTIPLIER):
            return False
        return True

    async def scan_v3(self):
        amount_in_wei = self.w3.to_wei(LOAN_AMOUNT, "ether")
        self.best_v3 = 0.0

        bases = ["WMATIC", "USDT", "USDC_E", "WETH"]

        for base, mid in itertools.permutations(bases, 2):
            for fee in V3_FEES:
                try:
                    # IDA
                    out = await self.quoters["UniswapV3"].functions.quoteExactInputSingle(
                        self.tokens[base],
                        self.tokens[mid],
                        fee,
                        amount_in_wei,
                        0
                    ).call()

                    if out <= 0:
                        continue

                    # VUELTA
                    back = await self.quoters["UniswapV3"].functions.quoteExactInputSingle(
                        self.tokens[mid],
                        self.tokens["WMATIC"],
                        fee,
                        out,
                        0
                    ).call()

                    if not self._is_reasonable(back, amount_in_wei):
                        continue

                    profit_pol = (back - amount_in_wei) / 1e18 - GAS_SAFETY

                    if profit_pol < MIN_PROFIT_POL or profit_pol > MAX_PROFIT_POL:
                        continue

                    if profit_pol > self.best_v3:
                        self.best_v3 = profit_pol

                except Exception:
                    continue

    async def run(self):
        while True:
            start = time.time()

            await self.scan_v3()

            elapsed = int((time.time() - start) * 1000)
            self.cycles += 1
            self.ms_accum += elapsed

            print(
                f"\r🔍 Escaneando | {elapsed} ms | V3 best: {self.best_v3:.2f} POL   ",
                end="",
                flush=True
            )

            if time.time() - self.last_hb >= HEARTBEAT_SECONDS:
                avg = int(self.ms_accum / max(1, self.cycles))
                msg = (
                    f"🫀 HEARTBEAT | ciclos: {self.cycles} | "
                    f"V3 best: {self.best_v3:.2f} POL | avg: {avg} ms"
                )
                print(f"\n{msg}")
                logging.info(msg)
                self.last_hb = time.time()

            await asyncio.sleep(SLEEP_TIME)

    async def cleanup(self):
        if self.session:
            await self.session.close()

# =========================
# MAIN
# =========================
async def main():
    bot = OmegaBotV3Detect()
    try:
        await bot.setup()
        await bot.run()
    except Exception as e:
        print(f"\n🛑 BOT DETENIDO: {e}")
    finally:
        await bot.cleanup()

if __name__ == "__main__":
    asyncio.run(main())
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
HEARTBEAT_SECONDS = 300  # 5 minutos

# Filtros V3 (ANTI-BASURA)
MAX_RETURN_MULTIPLIER = 1.20   # no aceptamos > +20% en un hop ida+vuelta
MAX_PROFIT_POL = 10.0          # descartamos ganancias irreales
MIN_PROFIT_POL = 0.01          # ruido mínimo

# =========================
# TOKENS (POLYGON)
# =========================
TOKENS_RAW = {
    "WMATIC": "0x0d500B1d8E8eF31E21C99d1Db9A6444d3ADf1270",
    "WETH":   "0x7ceB23fD6bC0adD59E62ac25578270cFf1b9f619",
    "WBTC":   "0x1BFD67037B42Cf73acF2047067bd4F2C47D9BfD6",
    "USDT":   "0xc2132D05D31c914a87C6611C10748AEb04B58e8F",
    "USDC_E": "0x2791Bca1f2de4661ED88A30C99A7a9449Aa84174",
}

# =========================
# V3 QUOTERS (POLYGON)
# =========================
V3_QUOTERS = {
    "UniswapV3": "0xb27308f9f90d607463bb33ea1bebb41c27ce5ab6",
    "QuickV3":   "0x3d4e44eb1374240ce5f1b871ab261cd16335b76a",
}

V3_FEES = [500, 3000, 10000]

# =========================
# V3 ABI (QuoterV2)
# =========================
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

# =========================
# BOT V3 DETECTION (SANITIZED)
# =========================
class OmegaBotV3Detect:

    def __init__(self):
        self.w3 = AsyncWeb3(AsyncHTTPProvider(RPC_URL))
        self.tokens = {
            k: self.w3.to_checksum_address(v)
            for k, v in TOKENS_RAW.items()
        }

        self.quoters = {
            name: self.w3.eth.contract(
                address=self.w3.to_checksum_address(addr),
                abi=V3_ABI
            )
            for name, addr in V3_QUOTERS.items()
        }

        self.session = None
        self.cycles = 0
        self.ms_accum = 0
        self.last_hb = time.time()
        self.best_v3 = 0.0

    async def setup(self):
        self.session = aiohttp.ClientSession()
        print("🚀 OMEGA BOT V3 DETECTION (SANITIZED) INICIADO")
        print(f"✅ Capital analizado: {LOAN_AMOUNT} POL")

    def _is_reasonable(self, back_wei: int, amount_in_wei: int) -> bool:
        # descarta pools inexistentes / quotes absurdos
        if back_wei <= 0:
            return False
        if back_wei > int(amount_in_wei * MAX_RETURN_MULTIPLIER):
            return False
        return True

    async def scan_v3(self):
        amount_in_wei = self.w3.to_wei(LOAN_AMOUNT, "ether")
        self.best_v3 = 0.0

        bases = ["WMATIC", "USDT", "USDC_E", "WETH"]

        for base, mid in itertools.permutations(bases, 2):
            for fee in V3_FEES:
                try:
                    # IDA
                    out = await self.quoters["UniswapV3"].functions.quoteExactInputSingle(
                        self.tokens[base],
                        self.tokens[mid],
                        fee,
                        amount_in_wei,
                        0
                    ).call()

                    if out <= 0:
                        continue

                    # VUELTA
                    back = await self.quoters["UniswapV3"].functions.quoteExactInputSingle(
                        self.tokens[mid],
                        self.tokens["WMATIC"],
                        fee,
                        out,
                        0
                    ).call()

                    if not self._is_reasonable(back, amount_in_wei):
                        continue

                    profit_pol = (back - amount_in_wei) / 1e18 - GAS_SAFETY

                    if profit_pol < MIN_PROFIT_POL or profit_pol > MAX_PROFIT_POL:
                        continue

                    if profit_pol > self.best_v3:
                        self.best_v3 = profit_pol

                except Exception:
                    continue

    async def run(self):
        while True:
            start = time.time()

            await self.scan_v3()

            elapsed = int((time.time() - start) * 1000)
            self.cycles += 1
            self.ms_accum += elapsed

            print(
                f"\r🔍 Escaneando | {elapsed} ms | V3 best: {self.best_v3:.2f} POL   ",
                end="",
                flush=True
            )

            if time.time() - self.last_hb >= HEARTBEAT_SECONDS:
                avg = int(self.ms_accum / max(1, self.cycles))
                msg = (
                    f"🫀 HEARTBEAT | ciclos: {self.cycles} | "
                    f"V3 best: {self.best_v3:.2f} POL | avg: {avg} ms"
                )
                print(f"\n{msg}")
                logging.info(msg)
                self.last_hb = time.time()

            await asyncio.sleep(SLEEP_TIME)

    async def cleanup(self):
        if self.session:
            await self.session.close()

# =========================
# MAIN
# =========================
async def main():
    bot = OmegaBotV3Detect()
    try:
        await bot.setup()
        await bot.run()
    except Exception as e:
        print(f"\n🛑 BOT DETENIDO: {e}")
    finally:
        await bot.cleanup()

if __name__ == "__main__":
    asyncio.run(main())
