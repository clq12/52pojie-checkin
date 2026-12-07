#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""吾爱破解 52pojie.cn 自动签到 —— 独立版（无 Quicker 依赖）

改造要点：
- 配置全部走环境变量：Cookie、签名 JS、代理；本地运行时也可读同目录文件。
- 去掉 Quicker 变量读写，结果统一收集到 stdout，供 Actions / 日志读取。
- 用 urljoin 拼接签到地址，避免原脚本 "域名/ + /path" 产生双斜杠。
- 签到后用一次复查替代原来的 home(True) 递归。
- 退出码：0 成功/已签到，1 签到失败或登录失效，2 配置缺失。

依赖：requests、beautifulsoup4、PyExecJS，且系统需有 Node.js（execjs 运行时）。
"""
import json
import logging
import os
import re
import sys
from pathlib import Path
from urllib.parse import urljoin

import execjs
import requests
import urllib3
from bs4 import BeautifulSoup

urllib3.disable_warnings(urllib3.exceptions.InsecureRequestWarning)

BASE_DIR = Path(__file__).resolve().parent
SITE_URL = "https://www.52pojie.cn/"
WAF_VERIFY_URL = "https://www.52pojie.cn/waf_zw_verify"

HEADERS = {
    "Connection": "keep-alive",
    "Pragma": "no-cache",
    "Cache-Control": "no-cache",
    "Upgrade-Insecure-Requests": "1",
    "User-Agent": (
        "Mozilla/5.0 (Windows NT 10.0; Win64; x64) AppleWebKit/537.36 "
        "(KHTML, like Gecko) Chrome/104.0.0.0 Safari/537.36"
    ),
    "Accept": (
        "text/html,application/xhtml+xml,application/xml;q=0.9,image/avif,"
        "image/webp,image/apng,*/*;q=0.8,application/signed-exchange;v=b3;q=0.9"
    ),
    "Sec-Fetch-Site": "same-origin",
    "Sec-Fetch-Mode": "navigate",
    "Sec-Fetch-User": "?1",
    "Sec-Fetch-Dest": "document",
    "sec-ch-ua": '"Chromium";v="104", " Not A;Brand";v="99", "Google Chrome";v="104"',
    "sec-ch-ua-mobile": "?0",
    "sec-ch-ua-platform": '"Windows"',
    "Referer": SITE_URL,
    "Accept-Encoding": "gzip, deflate, br",
    "Accept-Language": "zh-CN,zh;q=0.9,en;q=0.8",
}

logging.captureWarnings(True)
logging.basicConfig(level=logging.INFO, format="%(asctime)s %(levelname)s %(message)s")
LOG = logging.getLogger("pojie")


class ConfigError(RuntimeError):
    """配置缺失。"""


def read_env(name, default=None, required=True):
    value = os.environ.get(name, default)
    if required and not value:
        raise ConfigError(f"缺少环境变量 {name}")
    return value


PLACEHOLDER = "在这里填"


def load_cookie_file():
    """从同目录 cookie.txt 读取 auth/saltkey；占位符视为未填。"""
    path = BASE_DIR / "cookie.txt"
    if not path.is_file():
        return {}
    found = {}
    aliases = {
        "HTVC_2132_AUTH": "auth",
        "htVC_2132_auth": "auth",
        "auth": "auth",
        "HTVC_2132_SALTKEY": "saltkey",
        "htVC_2132_saltkey": "saltkey",
        "saltkey": "saltkey",
    }
    for line in path.read_text(encoding="utf-8").splitlines():
        line = line.strip()
        if not line or line.startswith("#") or "=" not in line:
            continue
        key, value = line.split("=", 1)
        key, value = key.strip(), value.strip()
        target = aliases.get(key)
        if target and value and PLACEHOLDER not in value:
            found[target] = value
    return found


def load_credentials():
    """环境变量优先，其次 cookie.txt；都缺则报配置错误。"""
    local = load_cookie_file()
    auth = os.environ.get("HTVC_2132_AUTH") or local.get("auth")
    saltkey = os.environ.get("HTVC_2132_SALTKEY") or local.get("saltkey")
    missing = []
    if not auth:
        missing.append("HTVC_2132_AUTH")
    if not saltkey:
        missing.append("HTVC_2132_SALTKEY")
    if missing:
        raise ConfigError(
            "缺少 Cookie: " + " / ".join(missing)
            + "。请在 cookie.txt 中填写，或设置同名环境变量"
        )
    return auth, saltkey


def load_js():
    """签名 JS：优先环境变量 JS_52POJIE，其次脚本同目录 52pojie.js。"""
    inline = os.environ.get("JS_52POJIE", "").strip()
    if inline:
        return inline
    path = BASE_DIR / "52pojie.js"
    if path.is_file():
        return path.read_text(encoding="utf-8")
    raise ConfigError(
        "找不到签名 JS：请设置环境变量 JS_52POJIE，或将 52pojie.js 放到脚本同目录"
    )


def load_proxies():
    """PROXIES 支持 JSON（如 {"http":"http://127.0.0.1:7897","https":...}）或单个 URL。"""
    raw = os.environ.get("PROXIES", "").strip()
    if not raw:
        return None
    try:
        parsed = json.loads(raw)
        if isinstance(parsed, dict):
            return parsed
    except (ValueError, TypeError):
        pass
    return {"http": raw, "https": raw}


class Checker:
    def __init__(self):
        self.session = requests.Session()
        auth, saltkey = load_credentials()
        self.cookies = {
            "htVC_2132_auth": auth,
            "htVC_2132_saltkey": saltkey,
        }
        self.proxies = load_proxies()
        self.js_source = load_js()
        self.messages = []
        self.failed = False

    def say(self, text):
        self.messages.append(text)
        LOG.info(text)

    def _get(self, url):
        return self.session.get(
            url, headers=HEADERS, cookies=self.cookies,
            proxies=self.proxies, verify=False, timeout=30,
        )

    def _post(self, url, data):
        return self.session.post(
            url, headers=HEADERS, cookies=self.cookies,
            proxies=self.proxies, data=data, verify=False, timeout=30,
        )

    def solve_waf(self, url):
        """抓 WAF 挑战页 -> 提取特征 -> execjs 算签名 -> POST 验证。"""
        text = self._get(url).text
        LOG.debug("WAF 页面片段: %s", text[:600])

        m = re.match(r".*='([0-9]{4,})'.*='([0-9]{4,})'.*", text, re.S)
        if not m:
            raise RuntimeError("没找到 WAF 特征数字（页面结构可能已变化）")
        LOG.info("特征数字: %s / %s", m.group(1), m.group(2))

        m2 = re.match(r".*='([a-zA-Z0-9/+]{40,})'.*", text, re.S)
        if not m2:
            raise RuntimeError("没找到 WAF 加密特征")
        LOG.info("加密特征长度: %d", len(m2.group(1)))

        js = (
            f"var LZ='{m.group(1)}',LJ='{m.group(2)}',LE='{m2.group(1)}';"
            + self.js_source
        )
        payload = execjs.compile(js).call("getData")
        LOG.info("签名长度: %d", len(str(payload)))

        resp = self._post(WAF_VERIFY_URL, payload)
        LOG.info("WAF 验证响应: %s %s", resp.status_code, resp.text[:200])

    @staticmethod
    def find_sign_entry(soup):
        """返回 (img 节点, src)。qds.png=未签到，wbs.png=已签到。"""
        for img in soup.select("img.qq_bind"):
            src = img.get("src") or ""
            if src.endswith("qds.png") or src.endswith("wbs.png"):
                return img, src
        return None, None

    @staticmethod
    def login_expired(soup):
        return soup.find("button", class_="pn vm") is not None

    def run(self):
        soup = BeautifulSoup(self._get(SITE_URL).text, "html.parser")
        if self.login_expired(soup):
            self.say("登录失效，请更新 htVC_2132_auth / htVC_2132_saltkey")
            self.failed = True
            return False

        img, src = self.find_sign_entry(soup)
        if img is None:
            self.say("获取签到标志失败（没找到 qds.png / wbs.png）")
            self.failed = True
            return False

        if src.endswith("wbs.png"):
            self.say("已签到，跳过本次执行")
            return True

        self.say("未签到，开始签到…")
        parent = img.parent
        href = parent.get("href") if parent is not None else None
        if not href:
            self.say("签到入口缺少 href，无法继续")
            self.failed = True
            return False

        try:
            self.solve_waf(urljoin(SITE_URL, href))
        except Exception as exc:  # noqa: BLE001 - 签到失败要记录并继续输出汇总
            self.say(f"签到失败: {type(exc).__name__}: {exc}")
            self.failed = True
            return False

        # 一次复查，替代原脚本的 home(True) 递归
        soup2 = BeautifulSoup(self._get(SITE_URL).text, "html.parser")
        _, src2 = self.find_sign_entry(soup2)
        if src2 and src2.endswith("wbs.png"):
            self.say("签到成功（复查: 已签到）")
            return True
        self.say("签到后复查未显示已签到，请手动确认")
        self.failed = True
        return False


def main():
    try:
        checker = Checker()
    except ConfigError as exc:
        LOG.error("配置错误: %s", exc)
        return 2

    ok = checker.run()
    print("\n===== 签到结果 =====")
    for line in checker.messages:
        print(line)
    print("=====================")
    return 0 if ok and not checker.failed else 1


if __name__ == "__main__":
    sys.exit(main())
