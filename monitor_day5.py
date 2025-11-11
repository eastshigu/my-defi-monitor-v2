import json  
import time  
import logging  
import requests  
from telegram import Bot  
import asyncio  
from web3 import Web3  

logging.basicConfig(level=logging.INFO, format='%(asctime)s - %(levelname)s - %(message)s')  

# 步骤1-4: 配置/价格/Telegram/连接（同Day4，保持你的版本）  
try:  
    with open('config.json', 'r') as f:  
        config = json.load(f)  
    logging.info("配置文件加载成功！")  
except Exception as e:  
    logging.error(f"读配置出错: {e}")  
    exit(1)  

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

async def send_telegram_message(message):  
    try:  
        bot = Bot(token=config['telegram']['bot_token'])  
        await bot.send_message(chat_id=config['telegram']['chat_id'], text=message)  
        logging.info("Telegram消息发送成功！")  
    except Exception as e:  
        logging.error(f"Telegram出错: {e}")  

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

# 新增步骤5: 事件ABI（Curve RemoveLiquidity，简化；Etherscan完整版）  
EVENT_ABIS = [  
    {  
        "anonymous": False,  
        "inputs": [  
            {"indexed": True, "name": "provider", "type": "address"},  
            {"indexed": False, "name": "token_amounts", "type": "uint256[3]"},  # [DAI, USDC, USDT]  
            {"indexed": False, "name": "fees", "type": "uint256[3]"},  
            {"indexed": False, "name": "invariant", "type": "uint256"},  
            {"indexed": False, "name": "token_supply", "type": "uint256"}  
        ],  
        "name": "RemoveLiquidity",  
        "type": "event"  
    }  
]  

# 新增步骤6: 监控事件函数  
def monitor_events(w3, from_block, to_block):  
    try:  
        pool_address = "0xbEbc44782C7dB0a1A60Cb6fe97d0b483032FF1C7"  
        contract = w3.eth.contract(address=Web3.to_checksum_address(pool_address), abi=EVENT_ABIS)  
        event_filter = contract.events.RemoveLiquidity.create_filter(from_block=from_block, to_block=to_block)
        events = event_filter.get_all_entries()  
        logging.info(f"捕获 {len(events)} 个历史事件从块 {from_block} 到 {to_block}")  
        return events  
    except Exception as e:  
        logging.error(f"事件过滤出错: {e}")  
        return []  

# 新增步骤7: 解析事件 + 阈值（稳定币≈1USD）  
def process_event(event, eth_price):  
    try:  
        amounts = event['args']['token_amounts']  
        total_usd = sum(a / 1e18 for a in amounts)  # 转可读，假设1:1 USD  
        logging.info(f"事件解析: 总金额 {total_usd:.2f} USD")  
        return total_usd  
    except Exception as e:  
        logging.error(f"事件解析出错: {e}")  
        return 0  

# 测试部分（__main__）  
if __name__ == "__main__":  
    eth_price = get_eth_price()  
    print(f"当前ETH价格: ${eth_price}")  
    test_msg = f"🚨 Day5测试！ETH${eth_price}。"  
    asyncio.run(send_telegram_message(test_msg))  

    w3, current_block = connect_blockchain()  
    if not w3:  
        exit(1)  

    # 测试历史事件（过去1000块，~3小时）  
    test_from_block = 23757500
    test_to_block = current_block  
    events = monitor_events(w3, test_from_block, test_to_block)  

    threshold = config['threshold_usd']  
    for event in events:  
        total_usd = process_event(event, eth_price)  
        if total_usd > threshold:  
            alert_msg = f"🚨 大额赎回警报！金额: {total_usd:.2f} USD\n块高: {event['blockNumber']}\nTx: {event['transactionHash'].hex()}"  
            asyncio.run(send_telegram_message(alert_msg))  
            logging.info(f"警报发送: {alert_msg}")  

    # 循环（Day6加实时；现在打印块高）  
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