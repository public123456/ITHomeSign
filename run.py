from contextlib import suppress
from datetime import datetime
from os import environ as ENV

import requests


def send_feishu(status: str):
    webhook = ENV.get("FEISHU_WEBHOOK", "").strip()
    if not webhook:
        print("未配置 FEISHU_WEBHOOK，跳过飞书推送")
        return

    icon = "✅" if status == "成功" else "❌"
    message = (
        f"{icon} IT之家签到{status}\n"
        f"检测时间：{datetime.now().strftime('%Y-%m-%d %H:%M:%S')}"
    )
    try:
        response = requests.post(
            webhook,
            json={"msg_type": "text", "content": {"text": message}},
            timeout=10,
        )
        response.raise_for_status()
        result = response.json()
        result_code = result.get("code", result.get("StatusCode", 0))
        if str(result_code) != "0":
            result_message = result.get("msg", result.get("StatusMessage", "未知错误"))
            raise RuntimeError(f"飞书机器人返回失败：{result_code} {result_message}")
        print("飞书推送成功")
    except RuntimeError as e:
        print(f"飞书推送失败：{e}")
    except Exception as e:
        # 推送失败不应改变签到任务本身的成功或失败状态，也不要打印 Webhook。
        print(f"飞书推送失败：{type(e).__name__}")


def getUserHash(username: str, password: str):
    with requests.Session() as session:
        session.trust_env = False
        response = session.post(
            "https://myapi.ruanmei.com/api/user/loginbypassword",
            json={"userName": username, "password": password},
            headers={
                "User-Agent": "Mozilla/5.0 (Windows NT 10.0; Win64; x64) AppleWebKit/537.36 (KHTML, like Gecko) Chrome/71.0.3578.98 Safari/537.36",
                "X-Requested-With": "XMLHttpRequest",
            },
            timeout=10,
        )
    response.raise_for_status()
    result = response.json()
    if not isinstance(result, dict):
        raise ValueError("登录响应格式无效")
    if result.get("success") is not True:
        raise ValueError(f"登录失败：{result.get('message') or '未知错误'}")
    content = result.get("content")
    if not isinstance(content, dict):
        raise ValueError("登录响应中未找到内容")
    user_hash = content.get("userHash")
    if not isinstance(user_hash, str) or not user_hash:
        raise ValueError("登录响应中未找到 UserHash")
    return user_hash


def getSignInfo(user_hash: str):
    with requests.Session() as session:
        session.trust_env = False
        response = session.get(
            "https://napi.ithome.com/api/usersign/getsigninfo",
            params={"userHash": user_hash},
            timeout=10,
        )
    response.raise_for_status()
    info = response.json()
    if not isinstance(info, dict) or info.get("issign") not in (False, True):
        raise ValueError("获取签到状态失败：响应未返回有效的签到状态")
    return bool(info["issign"])


def signWithHash(user_hash: str):
    with requests.Session() as session:
        session.trust_env = False
        response = session.get(
            "https://napi.ithome.com/api/usersign/sign",
            params={"userHash": user_hash},
            timeout=10,
        )
    response.raise_for_status()
    result = response.json()
    if not isinstance(result, dict):
        raise ValueError("签到失败：响应格式无效")
    if result.get("ok") != 1:
        raise ValueError(f"签到失败：{result.get('msg') or '未知错误'}")


def main():
    user_hash = ENV.get("USERHASH")
    if user_hash:
        print("通过 UserHash 签到")
    elif ENV.get("USERNAME") and ENV.get("PASSWORD"):
        print("使用账号密码登录")
        user_hash = getUserHash(ENV["USERNAME"], ENV["PASSWORD"])
        print("登录成功，开始签到")
    else:
        raise ValueError("请配置环境变量 USERNAME 与 PASSWORD，或 USERHASH")

    if ENV.get("GITHUB_ACTIONS") == "true":
        print(f"::add-mask::{user_hash}", flush=True)
    if getSignInfo(user_hash):
        return "已经签到过了"

    with suppress(requests.exceptions.Timeout):
        signWithHash(user_hash)
        return "签到成功"

    print("签到请求超时，查询今日签到状态")
    if getSignInfo(user_hash):
        return "已经签到过了"

    print("今日尚未签到，重试一次")
    signWithHash(user_hash)
    return "签到成功"


if __name__ == "__main__":
    try:
        result = main()
    except Exception as e:
        send_feishu("失败")
        raise
    else:
        print(result)
        send_feishu("成功")
