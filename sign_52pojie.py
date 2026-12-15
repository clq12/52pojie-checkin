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

    def _get(self, url, headers=None):
        return self.session.get(
            url, headers=headers or HEADERS, cookies=self.cookies,
            proxies=self.proxies, verify=False, timeout=30,
        )

    def _post(self, url, data, headers=None):
        return self.session.post(
            url, headers=headers or HEADERS, cookies=self.cookies,
            proxies=self.proxies, data=data, verify=False, timeout=30,
        )

    @staticmethod
    def _is_waf_page(text):
        return "waf_zw_verify" in text or "WZWS_CONFIRM_PREFIX_LABEL" in text

    @staticmethod
    def _parse_waf(text):
        """解析创宇盾挑战页的 (LZ, LJ, LE, 动态接口, 原目标路径)。

        当前页面形态：wzwsquestion='..',wzwsfactor='..',base64_chars='..',
        dynamicapi='/waf_zw_verify',dynamicurl='/home.php?mod=task'。
        同时保留旧版 LZ/LJ/LE 正则作为兜底。
        """
        mq = re.search(r"wzwsquestion\s*=\s*'([^']+)'", text)
        mf = re.search(r"wzwsfactor\s*=\s*'([^']*)'", text)
        mb = re.search(r"base64_chars\s*=\s*'([^']+)'", text)
        if mq and mf and mb:
            LZ, LJ, LE = mq.group(1), mf.group(1), mb.group(1)
        else:
            old = re.match(r".*='([0-9]{4,})'.*='([0-9]{4,})'.*", text, re.S)
            old_b = re.match(r".*='([a-zA-Z0-9/+]{40,})'.*", text, re.S)
            if not (old and old_b):
                raise RuntimeError("没找到 WAF 特征数字（页面结构可能已变化）")
            LZ, LJ, LE = old.group(1), old.group(2), old_b.group(1)
        if not (LZ.isdigit() and LJ.isdigit()):
            raise RuntimeError("WAF 特征数字格式异常（页面可能已变化）")
        ma = re.search(r"dynamicapi\s*=\s*'([^']+)'", text)
        mu = re.search(r"dynamicurl\s*=\s*'([^']+)'", text)
        api = ma.group(1) if ma else "/waf_zw_verify"
        target = mu.group(1) if mu else None
        return LZ, LJ, LE, api, target

    def solve_waf(self, url):
        """过创宇盾 WAF：抓挑战页 -> execjs 算签名 -> POST 验证 -> 重新请求目标地址。

        注意：验证接口返回 200 "ok" 只代表 WAF 放行并换发 wzws_sid，
        真正执行签到必须再请求一次原目标地址（浏览器里是验证后 location=dynamicurl）。
        """
        headers = dict(HEADERS)
        headers["Referer"] = SITE_URL
        resp = self._get(url, headers=headers)
        if not self._is_waf_page(resp.text):
            # 未触发 WAF，直接返回目标页面
            return resp

        text = resp.text
        LZ, LJ, LE, api, target = self._parse_waf(text)
        LOG.info("特征数字: %s / %s", LZ, LJ)
        LOG.info("加密特征长度: %d", len(LE))

        js = f"var LZ='{LZ}',LJ='{LJ}',LE='{LE}';" + self.js_source
        payload = execjs.compile(js).call("getData")
        LOG.info("签名长度: %d", len(str(payload)))

        verify_url = urljoin(SITE_URL, api)
        verify_headers = dict(HEADERS)
        verify_headers["Referer"] = url
        verify_headers["Origin"] = SITE_URL.rstrip("/")
        verify_headers["Content-Type"] = "text/plain;charset=UTF-8"
        verify_headers["Accept"] = "*/*"
        verify_headers["Sec-Fetch-Mode"] = "cors"
        verify_headers["Sec-Fetch-Dest"] = "empty"
        verify_headers["Sec-Fetch-Site"] = "same-origin"
        verify_headers.pop("Sec-Fetch-User", None)
        verify_headers.pop("Upgrade-Insecure-Requests", None)
        rv = self._post(verify_url, payload, headers=verify_headers)
        body = rv.text.strip()
        LOG.info("WAF 验证响应: %s %s", rv.status_code, body[:200])
        if rv.status_code != 200 or body.lower() != "ok":
            raise RuntimeError(f"WAF 验证未通过: HTTP {rv.status_code} {body[:100]}")

        # 关键步骤：带上新签发的 wzws_sid 重新请求目标地址，让签到真正生效
        resp2 = self._get(url, headers=headers)
        if self._is_waf_page(resp2.text):
            raise RuntimeError("WAF 验证后重新请求仍被拦截（wzws_sid 未生效）")
        LOG.info("已重新请求目标地址: HTTP %s, 长度 %d", resp2.status_code, len(resp2.text))
        return resp2

    def _apply_message(self, body):
        """从任务申请结果页提取可读提示（Discuz 任务提示）。"""
        soup = BeautifulSoup(body, "html.parser")
        text = " ".join(soup.get_text(" ").split())
        for kw in (
            "您已经签到了", "本期您已申请过此任务", "签到成功", "任务已完成",
            "您需要先登录", "您还没有登录", "抱歉，您没有权限", "签到失败",
        ):
            idx = text.find(kw)
            if idx >= 0:
                return text[idx:idx + 60]
        return text[:120]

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

        target = urljoin(SITE_URL, href)
        LOG.info("签到入口: %s", target)
        try:
            resp = self.solve_waf(target)
        except Exception as exc:  # noqa: BLE001 - 签到失败要记录并继续输出汇总
            self.say(f"签到失败: {type(exc).__name__}: {exc}")
            self.failed = True
            return False

        apply_msg = self._apply_message(resp.text)
        if apply_msg:
            LOG.info("任务响应: %s", apply_msg)

        # 一次复查，替代原脚本的 home(True) 递归
        soup2 = BeautifulSoup(self._get(SITE_URL).text, "html.parser")
        _, src2 = self.find_sign_entry(soup2)
        if src2 and src2.endswith("wbs.png"):
            self.say("签到成功（复查: 已签到）")
            return True

        # 复查未变但任务页明确提示已签到/已申请，按成功处理（避免重复触发失败推送）
        if any(k in apply_msg for k in ("您已经签到了", "本期您已申请过此任务", "签到成功", "任务已完成")):
            self.say(f"签到成功（任务响应: {apply_msg}）")
            return True

        if any(k in apply_msg for k in ("需要先登录", "还没有登录")):
            self.say(f"登录失效（任务响应: {apply_msg}），请更新 HTVC_2132_AUTH / HTVC_2132_SALTKEY")
            self.failed = True
            return False

        self.say(f"签到后复查未显示已签到，请手动确认（任务响应: {apply_msg or '空'}）")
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
