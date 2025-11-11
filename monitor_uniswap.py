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

# 步骤2: ETH价格（备用；DAI/USDT ≈1 USD）
def get_eth_price():
    try:
        url = "https://api.coingecko.com/api/v3/simple/price?ids=ethereum&vs_currencies=usd"
        response = requests.get(url)
        response.raise_for_status()
        data = response.json()
        eth_price = data['ethereum']['usd']
        logging.info(f"ETH价格获取成功: ${eth_price}")
        return eth_price
    except Exception as e:
        logging.error(f"价格API出错: {e}，用备用$2000")
        return 2000

# 步骤3: Telegram
async def send_telegram_message(message):
    try:
        bot = Bot(token=config['telegram']['bot_token'])
        await bot.send_message(chat_id=config['telegram']['chat_id'], text=message)
        logging.info("Telegram消息发送成功！")
    except Exception as e:
        logging.error(f"Telegram出错: {e}")

# 步骤4: 连接链
def connect_blockchain():
    try:
        rpc_url = config['rpc_url']
        w3 = Web3(Web3.HTTPProvider(rpc_url))
        if not w3.is_connected():
            raise Exception("RPC连接失败！")
        current_block = w3.eth.block_number
        logging.info(f"区块链连接成功！当前块高: {current_block}")
        return w3, current_block
    except Exception as e:
        logging.error(f"区块链连接出错: {e}")
        return None, None

# 新步骤5: Uniswap V3 事件 ABI（Etherscan 完整，Burn + Swap）
EVENT_ABIS = [
    {  # Burn: 赎回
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
    {  # Swap: 交换/转账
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

# 步骤6: 监控事件（多事件支持）
def monitor_events(w3, from_block, to_block):
    try:
        pool = config['pools'][0]  # 第一池
        pool_address = Web3.to_checksum_address(pool['address'])
        contract = w3.eth.contract(address=pool_address, abi=EVENT_ABIS)
        all_events = []
        for event_name in pool['events']:
            event_filter = contract.events[event_name].create_filter(from_block=from_block, to_block=to_block)
            events = event_filter.get_all_entries()
            logging.info(f"捕获 {len(events)} 个 {event_name} 事件从块 {from_block} 到 {to_block}")
            all_events.extend(events)
        return all_events
    except Exception as e:
        logging.error(f"事件过滤出错: {e}")
        return []

# 步骤7: 解析事件（DAI/USDT ≈1 USD）
def process_event(event, eth_price):
    try:
        event_name = event['event']
        args = event['args']
        if event_name == "Burn":
            amount0 = abs(args['amount0']) / 1e18  # DAI 18位
            amount1 = abs(args['amount1']) / 1e6   # USDT 6位
            total_usd = amount0 + amount1  # ≈ USD
        elif event_name == "Swap":
            amount0 = abs(args['amount0']) / 1e18
            amount1 = abs(args['amount1']) / 1e6
            total_usd = amount0 + amount1
        logging.info(f"{event_name} 解析: 总金额 {total_usd:.2f} USD")
        return total_usd
    except Exception as e:
        logging.error(f"事件解析出错: {e}")
        return 0

# 测试部分
if __name__ == "__main__":
    eth_price = get_eth_price()
    print(f"当前ETH价格: ${eth_price}")
    test_msg = f"🚨 Uniswap V3 测试！ETH${eth_price}。"
    asyncio.run(send_telegram_message(test_msg))

    w3, current_block = connect_blockchain()
    if not w3:
        exit(1)

    # 测试历史事件（小范围 -100 块，Uniswap 高频）
    test_from_block = current_block - 100
    test_to_block = current_block
    events = monitor_events(w3, test_from_block, test_to_block)

    pool = config['pools'][0]
    threshold = pool['threshold_usd']
    for event in events:
        total_usd = process_event(event, eth_price)
        if total_usd > threshold:
            event_name = event['event']
            alert_msg = f"🚨 {event_name} 警报！金额: {total_usd:.2f} USD\n块高: {event['blockNumber']}\nTx: {event['transactionHash'].hex()}"
            asyncio.run(send_telegram_message(alert_msg))
            logging.info(f"警报发送: {alert_msg}")

    # 循环（Day6 加实时）
    logging.info("开始循环监控...")
    last_block = current_block
    while True:
        try:
            check_interval = config['check_interval']
            current_price = get_eth_price()
            _, new_block = connect_blockchain()
            logging.info(f"检查中... ETH: ${current_price}, 块高: {new_block}, 间隔: {check_interval}s")
            time.sleep(check_interval)
        except KeyboardInterrupt:
            logging.info("监控停止。")
            break
        except Exception as e:
            logging.error(f"循环出错: {e}")
            time.sleep(60)