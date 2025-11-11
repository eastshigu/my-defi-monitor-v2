import json          # 导入JSON库，像借工具
import time          # 导入时间库
import logging       # 导入日志库

# 设置日志：打印带时间的消息，像日记
logging.basicConfig(level=logging.INFO, format='%(asctime)s - %(levelname)s - %(message)s')

# 步骤1: 读配置文件
try:  # try: 试运行，except: 抓错
    with open('config.json', 'r') as f:  # 打开文件读（r=read）
        config = json.load(f)  # 加载成Python字典（像{key: value}）
    logging.info("配置文件加载成功！")  # 日志打印
except Exception as e:  # 如果错（e=错误对象）
    logging.error(f"读配置出错: {e}")  # 打印错
    exit(1)  # 退出脚本

# 步骤2: 无限循环（模拟监控）
logging.info("开始循环监控... 按Ctrl+C停止")
while True:  # while True: 永远循环
    try:
        # 这里未来放区块链检查
        check_interval = config['check_interval']  # 从配置读间隔
        threshold = config['threshold_usd']
        logging.info(f"检查中... 阈值: ${threshold}, 间隔: {check_interval}s")

        time.sleep(check_interval)  # 暂停30秒，像等信号
    except KeyboardInterrupt:  # 用户按Ctrl+C时优雅停
        logging.info("监控停止。")
        break
    except Exception as e:
        logging.error(f"循环出错: {e}")
        time.sleep(60)  # 错后等1分钟重试