import json
import time
import logging
import requests
from telegram import Bot
import asyncio
from web3 import Web3

logging.basicConfig(level=logging.INFO, format='%(asctime)s - %(levelname)s - %(message)s')

# 步骤1: 读配置
try:
    with open('config.json', 'r') as f:
        config = json.load(f)
    logging.info("配置文件加载成功！")
except Exception as e:
    logging.error(f"读配置出错: {e}")
    exit(1)

# 步骤2: 价格（ETH/DAI/USDT/MATIC）
def get_price(token_id):
    try:
        url = f"https://api.coingecko.com/api/v3/simple/price?ids={token_id}&vs_currencies=usd"
        response = requests.get(url)
        response.raise_for_status()
        data = response.json()
        price = data[token_id]['usd']
        logging.info(f"{token_id} 价格: ${price}")
        return price
    except Exception as e:
        logging.error(f"价格API出错: {e}，用备用$1")
        return 1

# 步骤3: Telegram
async def send_telegram_message(message):
    try:
        bot = Bot(token=config['telegram']['bot_token'])
        await bot.send_message(chat_id=config['telegram']['chat_id'], text=message)
        logging.info("Telegram消息发送成功！")
    except Exception as e:
        logging.error(f"Telegram出错: {e}")

# 步骤4: 连接链（多链支持）
def connect_blockchain(rpc_url):
    try:
        w3 = Web3(Web3.HTTPProvider(rpc_url))
        if not w3.is_connected():
            raise Exception("RPC连接失败！")
        current_block = w3.eth.block_number
        logging.info(f"链连接成功！当前块高: {current_block} (RPC: {rpc_url[:30]}...)")
        return w3, current_block
    except Exception as e:
        logging.error(f"链连接出错: {e}")
        return None, None

# 步骤5: ABI（完整版）
UNISWAP_V3_ABI = [
    # Burn 事件
    {
        "anonymous": False,
        "inputs": [
            {"indexed": True, "internalType": "address", "name": "owner", "type": "address"},
            {"indexed": True, "internalType": "int24", "name": "tickLower", "type": "int24"},
            {"indexed": True, "internalType": "int24", "name": "tickUpper", "type": "int24"},
            {"indexed": False, "internalType": "uint128", "name": "amount", "type": "uint128"},
            {"indexed": False, "internalType": "uint256", "name": "amount0", "type": "uint256"},
            {"indexed": False, "internalType": "uint256", "name": "amount1", "type": "uint256"}
        ],
        "name": "Burn",
        "type": "event"
    },
    # Swap 事件
    {
        "anonymous": False,
        "inputs": [
            {"indexed": True, "internalType": "address", "name": "sender", "type": "address"},
            {"indexed": True, "internalType": "address", "name": "recipient", "type": "address"},
            {"indexed": False, "internalType": "int256", "name": "amount0", "type": "int256"},
            {"indexed": False, "internalType": "int256", "name": "amount1", "type": "int256"},
            {"indexed": False, "internalType": "uint160", "name": "sqrtPriceX96", "type": "uint160"},
            {"indexed": False, "internalType": "uint128", "name": "liquidity", "type": "uint128"},
            {"indexed": False, "internalType": "int24", "name": "tick", "type": "int24"}
        ],
        "name": "Swap",
        "type": "event"
    }
]

CURVE_ABI = [
    # RemoveLiquidity 事件
    {
        "anonymous": False,
        "inputs": [
            {"indexed": True, "name": "provider", "type": "address"},
            {"indexed": False, "name": "token_amounts", "type": "uint256[3]"},
            {"indexed": False, "name": "fees", "type": "uint256[3]"},
            {"indexed": False, "name": "invariant", "type": "uint256"},
            {"indexed": False, "name": "token_supply", "type": "uint256"}
        ],
        "name": "RemoveLiquidity",
        "type": "event"
    },
    # RemoveLiquidityImbalance（扩展）
    {
        "anonymous": False,
        "inputs": [
            {"indexed": True, "name": "provider", "type": "address"},
            {"indexed": False, "name": "token_amounts", "type": "uint256[3]"},
            {"indexed": False, "name": "fees", "type": "uint256[3]"},
            {"indexed": False, "name": "deltas", "type": "uint256[3]"}
        ],
        "name": "RemoveLiquidityImbalance",
        "type": "event"
    },
    # RemoveLiquidityOne（单币赎回，扩展）
    {
        "anonymous": False,
        "inputs": [
            {"indexed": True, "name": "provider", "type": "address"},
            {"indexed": False, "name": "token_amount", "type": "uint256"},
            {"indexed": False, "name": "coin_amount", "type": "uint256"},
            {"indexed": False, "name": "unused_balance_delta", "type": "uint256"}
        ],
        "name": "RemoveLiquidityOne",
        "type": "event"
    }
]

# 步骤6: 监控事件（多池）
def monitor_events(w3, pool, from_block, to_block):
    try:
        pool_address = Web3.to_checksum_address(pool['address'])
        if pool['abi_type'] == 'uniswap_v3':
            abi = UNISWAP_V3_ABI
        elif pool['abi_type'] == 'curve':
            abi = CURVE_ABI
        contract = w3.eth.contract(address=pool_address, abi=abi)
        all_events = []
        for event_name in pool['events']:
            event_filter = contract.events[event_name].create_filter(from_block=from_block, to_block=to_block)
            events = event_filter.get_all_entries()
            logging.info(f"{pool['name']} 捕获 {len(events)} 个 {event_name}")
            all_events.extend(events)
        return all_events
    except Exception as e:
        logging.error(f"{pool['name']} 事件过滤出错: {e}")
        return []

# 步骤7: 解析事件（池专）
def process_event(event, pool, eth_price):
    try:
        event_name = event['event']
        args = event['args']
        if pool['abi_type'] == 'uniswap_v3':
            if event_name in ['Burn', 'Swap']:
                amount0 = abs(args['amount0']) / (10**pool['decimals0'])
                amount1 = abs(args['amount1']) / (10**pool['decimals1'])
                total_usd = amount0 * pool['price0'] + amount1 * pool['price1']
        elif pool['abi_type'] == 'curve':
            if event_name == 'RemoveLiquidity':
                amounts = args['token_amounts']
                total_usd = sum(a / 1e18 for a in amounts)  # 稳定币 ≈1
            elif event_name == 'RemoveLiquidityImbalance':
                amounts = args['token_amounts']
                total_usd = sum(a / 1e18 for a in amounts)
            elif event_name == 'RemoveLiquidityOne':
                total_usd = args['coin_amount'] / 1e18  # 单币
        logging.info(f"{pool['name']} {event_name} 解析: {total_usd:.2f} USD")
        return total_usd
    except Exception as e:
        logging.error(f"事件解析出错: {e}")
        return 0

# 主程序
if __name__ == "__main__":
    eth_price = get_price('ethereum')
    print(f"当前ETH价格: ${eth_price}")
    test_msg = f"🚨 Day7 多池测试！ETH${eth_price}。"
    asyncio.run(send_telegram_message(test_msg))

    last_blocks = {}  # 多池 last_block 字典
    for pool in config['pools']:
        chain = pool['chain']  # 确保 config 有 chain
        rpc_url = config['rpc_urls'].get(chain, config['rpc_url'])  # 链专 RPC
        w3, current_block = connect_blockchain(rpc_url)  # 独立 w3
        if not w3:
            continue
        last_blocks[pool['name']] = current_block

        # 测试历史（-10 块）
        test_from_block = current_block - 10
        events = monitor_events(w3, pool, test_from_block, current_block)
        threshold = pool['threshold_usd']
        for event in events:
            total_usd = process_event(event, pool, eth_price)
            if total_usd > threshold:
                event_name = event['event']
                alert_msg = f"🚨 {pool['name']} {event_name} 历史警报！金额: {total_usd:.2f} USD\n链: {chain}\nTx: {event['transactionHash'].hex()}"
                asyncio.run(send_telegram_message(alert_msg))
                logging.info(f"历史警报: {alert_msg}")

    # 实时轮询（多池循环）
    logging.info("开始多池实时监控...")
    while True:
        try:
            check_interval = config['check_interval']
            current_eth_price = get_price('ethereum')
            for pool in config['pools']:
                chain = pool['chain']
                rpc_url = config['rpc_urls'].get(chain, config['rpc_url'])
                w3, new_block = connect_blockchain(rpc_url)  # 每个池独立 w3
                last_block = last_blocks.get(pool['name'], 0)
                if new_block > last_block:
                    new_events = monitor_events(w3, pool, last_block + 1, new_block)  # 重点 +1
                    threshold = pool['threshold_usd']
                    for event in new_events:
                        total_usd = process_event(event, pool, current_eth_price)
                        if total_usd > threshold:
                            event_name = event['event']
                            alert_msg = f"🚨 {pool['name']} {event_name} 实时警报！金额: {total_usd:.2f} USD\n链: {chain}\nTx: {event['transactionHash'].hex()}"
                            asyncio.run(send_telegram_message(alert_msg))
                            logging.info(f"实时警报: {alert_msg}")
                    last_blocks[pool['name']] = new_block
            
            logging.info(f"多池检查中... ETH: ${current_eth_price}, 间隔: {check_interval}s")
            time.sleep(check_interval)
        except KeyboardInterrupt:
            logging.info("监控停止。")
            break
        except Exception as e:
            logging.error(f"循环出错: {e}")
            time.sleep(60)