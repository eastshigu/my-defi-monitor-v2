import json  
import time  
import logging  
import requests  
from telegram import Bot  
import asyncio  
from web3 import Web3  # 新增：区块链库  

logging.basicConfig(level=logging.INFO, format='%(asctime)s - %(levelname)s - %(message)s')  

# 步骤1: 读配置（同前）  
try:  
    with open('config.json', 'r') as f:  
        config = json.load(f)  
    logging.info("配置文件加载成功！")  
except Exception as e:  
    logging.error(f"读配置出错: {e}")  
    exit(1)  

# 步骤2: ETH价格（同Day3）  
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

# 步骤3: Telegram消息（同Day3）  
async def send_telegram_message(message):  
    try:  
        bot = Bot(token=config['telegram']['bot_token'])  
        await bot.send_message(chat_id=config['telegram']['chat_id'], text=message)  
        logging.info("Telegram消息发送成功！")  
    except Exception as e:  
        logging.error(f"Telegram出错: {e}")  

# 新增步骤4: 连接Ethereum + 查块高  
def connect_blockchain():  
    try:  
        rpc_url = config['rpc_url']  
        w3 = Web3(Web3.HTTPProvider(rpc_url))  # 连接RPC，像拨号上网  
        if not w3.is_connected():  # 检查连通  
            raise Exception("RPC连接失败！")  
        current_block = w3.eth.block_number  # 查当前块高  
        logging.info(f"区块链连接成功！当前块高: {current_block}")  
        return w3, current_block  
    except Exception as e:  
        logging.error(f"区块链连接出错: {e}")  
        return None, None  

# 新增步骤5: 简单合约交互（查Curve 3pool余额，ETH单位）  
def get_curve_balance(w3):  
    try:  
        # Curve 3pool地址  
        pool_address = "0xbEbc44782C7dB0a1A60Cb6fe97d0b483032FF1C7"  
        # 简单ABI（只读余额，简化版；完整从Etherscan）  
        contract_abi = [{"constant": True, "inputs": [{"name": "i", "type": "uint256"}], "name": "balances", "outputs": [{"name": "", "type": "uint256"}], "type": "function"}]  
        contract = w3.eth.contract(address=Web3.to_checksum_address(pool_address), abi=contract_abi)  
        balances = contract.functions.balances(0).call()  # 查第一个代币（DAI）余额  
        logging.info(f"Curve池余额示例 (DAI): {balances / 1e18:.0f}")  # /1e18转可读  
        return balances  
    except Exception as e:  
        logging.error(f"合约查询出错: {e}")  
        return 0  

# 测试部分（__main__）  
if __name__ == "__main__":  
    # 测试价格 + 通知（同Day3）  
    eth_price = get_eth_price()  
    print(f"当前ETH价格: ${eth_price}")  
    test_msg = f"🚨 Day4测试！ETH${eth_price}。"  
    asyncio.run(send_telegram_message(test_msg))  

    # 新增：测试区块链  
    w3, current_block = connect_blockchain()  
    if w3:  
        get_curve_balance(w3)  # 查余额  

    # 循环（加块高打印）  
    logging.info("开始循环监控...")  
    last_block = current_block if current_block else 0  # 记录上次块，未来用  
    while True:  
        try:  
            check_interval = config['check_interval']  
            threshold = config['threshold_usd']  
            current_price = get_eth_price()  
            _, new_block = connect_blockchain()  # 每轮查块  
            logging.info(f"检查中... 阈值: ${threshold}, ETH: ${current_price}, 块高: {new_block}, 间隔: {check_interval}s")  

            time.sleep(check_interval)  
        except KeyboardInterrupt:  
            logging.info("监控停止。")  
            break  
        except Exception as e:  
            logging.error(f"循环出错: {e}")  
            time.sleep(60)  