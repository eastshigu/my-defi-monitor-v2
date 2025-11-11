import json
import time
import logging
import requests  # 新增：上网库
from telegram import Bot  # 新增：Telegram库
import asyncio     # 新增：异步（但我们先同步用）

logging.basicConfig(level=logging.INFO, format='%(asctime)s - %(levelname)s - %(message)s')

# 步骤1: 读配置（同Day2）
try:
    with open('config.json', 'r') as f:
        config = json.load(f)
    logging.info("配置文件加载成功！")
except Exception as e:
    logging.error(f"读配置出错: {e}")
    exit(1)

# 新增步骤2: 获取ETH价格函数（API调用）
def get_eth_price():
    try:
        # Coingecko免费API：GET请求，像浏览器访问URL
        url = "https://api.coingecko.com/api/v3/simple/price?ids=ethereum&vs_currencies=usd"
        response = requests.get(url)  # 发送请求
        response.raise_for_status()  # 检查HTTP错（e.g., 404）
        data = response.json()       # 转JSON字典
        eth_price = data['ethereum']['usd']
        logging.info(f"ETH价格获取成功: ${eth_price}")
        return eth_price
    except Exception as e:
        logging.error(f"价格API出错: {e}，用备用$2000")
        return 2000  # 备用值，防网络断

# 新增步骤3: 发送Telegram消息函数（异步版，但简单用run）
async def send_telegram_message(message):
    try:
        bot = Bot(token=config['telegram']['bot_token'])
        await bot.send_message(chat_id=config['telegram']['chat_id'], text=message)
        logging.info("Telegram消息发送成功！")
    except Exception as e:
        logging.error(f"Telegram出错: {e}")

# 测试通知（手动调用一次）
if __name__ == "__main__":  # 只在直接跑时执行
    # 先测试价格
    eth_price = get_eth_price()
    print(f"当前ETH价格: ${eth_price}")

    # 再测试通知
    test_msg = f"🚨 测试警报！ETH现在${eth_price}，阈值${config['threshold_usd']}。"
    asyncio.run(send_telegram_message(test_msg))  # 跑异步函数

    # 最后，进入Day2循环（加价格打印）
    logging.info("开始循环监控...")
    while True:
        try:
            check_interval = config['check_interval']
            threshold = config['threshold_usd']
            current_price = get_eth_price()  # 每循环查一次价格
            if current_price * 1000 > threshold:  # 模拟大额：ETH*1000 > 100万
                alert_msg = f"🚨 模拟警报！ETH暴涨到${current_price}，总值超阈值！"
                asyncio.run(send_telegram_message(alert_msg))
            logging.info(f"检查中... 阈值: ${threshold}, 当前ETH: ${current_price}, 间隔: {check_interval}s")

            time.sleep(check_interval)
        except KeyboardInterrupt:
            logging.info("监控停止。")
            break
        except Exception as e:
            logging.error(f"循环出错: {e}")
            time.sleep(60)