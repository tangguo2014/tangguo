#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""
草原云阅读抽奖第八期（金币签到 / 积分签到 / 阅读得金币 / 抽奖）
=================================================
 APP：草原云

【变量】cyy_gpt = 手机号#密码
              或备注#手机号#密码[#代理] （不添加代理不影响）
              多账号用 & 或换行分隔
        代理格式通用socks5://1.2.3.4:8080
                  http://user:pwd@1.2.3.4:8080


【可选变量】
  CYY_PROXY_EXTRACT  黑了IP需要加代理
                    可以选择最便宜的品赞三分钟IP模式（本子自动提取IP更换）
                    例如https://service.ipzan.com……
  OCR_SERVER        滑块 OCR 服务地址（默认 https://ddddocr.xzxxn7.live）
                    滑块直接使用雪乃ocr
                    配了就用 OCR 识别滑块（失败自动回退本地 PIL 识别）
  CYY_READ_NUM      每账号最多阅读篇数，默认 10（0=不限）
  CYY_READ_SEC      阅读等待秒数，默认取任务里的 second（一般 60）
  CYY_LOTTERY_MAX   每账号最多抽奖次数，默认不限（抽到次数用尽）
  CYY_ACC_GAP_MIN / CYY_ACC_GAP_MAX  多账号间隔秒数范围，默认 8~20（3个以上 15~35）
  QYWX_KEY          企业微信推送（可选）

【依赖】requests pycryptodome pillow numpy
"""

import base64
import hashlib
import io
import json
import os
import random
import re
import string
import sys
import threading
import time
import uuid
from urllib.parse import quote

try:
    import requests
except ImportError:
    os.system("pip install -q requests -i https://pypi.tuna.tsinghua.edu.cn/simple")
    import requests

try:
    from Crypto.Cipher import AES
except ImportError:
    os.system("pip install -q pycryptodome -i https://pypi.tuna.tsinghua.edu.cn/simple")
    try:
        from Crypto.Cipher import AES
    except ImportError:
        AES = None

try:
    from PIL import Image
    import numpy as np
except ImportError:
    os.system("pip install -q pillow numpy -i https://pypi.tuna.tsinghua.edu.cn/simple")
    try:
        from PIL import Image
        import numpy as np
    except ImportError:
        Image = None
        np = None


# ============================ 常量 ============================

API = os.getenv("CYY_API", "https://ya.iyunxh.com")
BASE = os.getenv("CYY_BASE", "https://cyy.nmgcyy.com.cn")
# static2-ya 在很多环境连不上（连接被重置）→ 默认直接用 ya.iyunxh.com
STATIC = os.getenv("CYY_STATIC", API)
H5 = os.getenv("CYY_H5", "https://nmgrb.y-h5.iyunxh.com")

APP_ID_H5 = "nmgrb"
APPKEY = "c17eb7a4cfa2d9fe5d1b4a078b017117"
T_ID_H5 = "2433"
SITE_CODE = "00000000000000000000000000000000"

APP_UA = "TMProject/4.7.6 (iPhone; iOS 16.3; Scale/3.00)"
UA = ("Mozilla/5.0 (iPhone; CPU iPhone OS 16_3 like Mac OS X) AppleWebKit/605.1.15 "
      "(KHTML, like Gecko) TMAppName/caoyuanyun TMAppName/caoyuanyun tm_language/zh-cn")

PHONE_MODELS = ["M2012K11AC", "M2102K1C", "2201123C", "2211133C", "2304FPN6DC",
                "23127PN0CC", "24031PN0DC", "Redmi Note 12", "SM-G981B", "VOG-AL00"]

# --- 接口 ---
LOGIN_URL = BASE + "/member/login/memberLogin"
TENANT_URL = STATIC + "/api/aosbase/_auth_h5init/nmgrb.json"
DT_URL = API + "/api/aosbase/_auth_dt"
APPUSER_URL = API + "/api/aosbase/_auth_appuserinit"
USER_INFO_URL = API + "/api/aosbase/user_info?infos=1"

CHECKIN_STATUS_URL = BASE + "/tenmacheckin_referral/Api/checkinStatus"
CHECKIN_SUBMIT_URL = BASE + "/tenmacheckin_referral/Api/checkin"

H5_SIGN_TIMES_URL = API + "/api/aossignin/user_times"
H5_SIGN_SUBMIT_URL = API + "/api/aossignin/ac_sub"
H5_LOTTERY_TIMES_URL = API + "/api/aoslottery/ac_lottery_times"
H5_LOTTERY_SUBMIT_URL = API + "/api/aoslottery/ac_sub"
H5_TASK_LIST_URL = API + "/api/aosbasemodule/_task_list"
H5_TASK_CREATE_URL = API + "/api/aosbasemodule/task_create"
H5_TASK_DONE_URL = API + "/api/aosbasemodule/task_done"
H5_OPTIONP_LIST_URL = API + "/api/aoslearnfoot/_optionp_list"
H5_AC_DETAIL_URL = API + "/api/static_3/aoslearnfoot/_ac_detail/%s.json"
H5_CURRENCY_URL = API + "/api/aosbase/currency_record"
APP_POINT_SIGN_URL = BASE + "/member/Member/memberPointSign"
APP_POINT_SIGN_INFO_URL = BASE + "/member/Member/getMemberPointSign"
APP_MEMBER_INFO_URL = BASE + "/member/Member/getMemberInfo"
H5_EVENT_URL = API + "/api/aosstat/_event_sub"
H5_LOTTERY_DETAIL_URL = API + "/api/static_3/aoslottery/_ac_detail/%s.json"
H5_ACT_USER_URL = API + "/api/aoslottery/act_user"

CAPTCHA_GET_URL = API + "/api/basemodule/_captcha_get"
CAPTCHA_CHECK_URL = API + "/api/basemodule/_captcha_check"
CAPTCHA_VERIFY_URL = API + "/api/aosbasemodule/intelverifcode_check"
CAPTCHA_KEY = b"7Pf0cfZPHy1L7PS2PfCfP8r2BGi461LG"
CAPTCHA_IV = b"8RsVKSCH8mQ4l7cu"
CAPTCHA_ALPHA = "twxyz2345678"
CAPTCHA_REFERER = H5 + "/module-study/pass-detail/pass-detail"

# 新闻站（cyy）真实阅读上报
FOOTPRINT_URL = BASE + "/fcpublic/Memberfootprint/addfootprint"
READ_DONE_URL = BASE + "/fcpublic/yundian/complateReading"
INC_NUM_URL = BASE + "/fcinformation/information/incNum"
EDIT_POINT_URL = BASE + "/fcpublic/memberpoint/editPoint"
INFO_FRONT_URL = BASE + "/fcinformation/information/informationInfoFront"

DEFAULT_API_DT = "0712bdbab6336d3dd0e4f8f3f17defec99b8"
OCR_SERVER = os.getenv("OCR_SERVER", "https://ddddocr.xzxxn7.live").rstrip("/")

ALPHABET36 = "abcdefghijklmnopqrstuvwxyz0123456789"
ALPHABET62 = string.digits + string.ascii_lowercase + string.ascii_uppercase

_TLS = threading.local()
_PRINT_LOCK = threading.Lock()


# ============================ 基础工具 ============================

def log(msg):
    tag = getattr(_TLS, "tag", "")
    with _PRINT_LOCK:
        print(f"[{time.strftime('%H:%M:%S')}]{tag} {msg}", flush=True)


def md5(s):
    return hashlib.md5(s.encode("utf-8")).hexdigest()


def b64(s):
    return base64.b64encode(s.encode("utf-8")).decode()


def rand_str(n, alphabet=ALPHABET36):
    return "".join(random.choice(alphabet) for _ in range(n))


def guid32():
    return rand_str(32, ALPHABET62)


def mask_phone(p):
    return p if not (p and len(p) == 11) else p[:3] + "****" + p[7:]


def cut(s, n=80):
    s = str(s or "")
    return s if len(s) <= n else s[:n] + "..."


def aas_key(appkey):
    even = "".join(appkey[i] for i in range(0, len(appkey), 2))
    odd = "".join(appkey[i] for i in range(1, len(appkey), 2))
    return md5(even + odd)


def sign_h5_api():
    """Access-Api-Signature = appid;guid32;ts毫秒;md5(appid+guid+ts+getAASkey(appkey))"""
    g = guid32()
    ts = str(int(time.time() * 1000))
    return f"{APP_ID_H5};{g};{ts};{md5(APP_ID_H5 + g + ts + aas_key(APPKEY))}"


def random_web_ua():
    m = random.choice(PHONE_MODELS)
    a = random.randint(11, 14)
    return (f"Mozilla/5.0 (Linux; Android {a}; {m} Build/TKQ1.220829.002; wv) AppleWebKit/537.36 "
            f"(KHTML, like Gecko) Version/4.0 Chrome/104.0.5112.97 Mobile Safari/537.36 "
            f"TMAppName/caoyuanyun tm_language/zh-cn")


# ---------- 天马 tm_encrypt_data（AES-128-CBC） ----------

def tm_keys():
    ts = str(int(time.time() * 1000))
    rnd = rand_str(16)
    key = md5(b64(md5(ts)) + rnd + rnd)
    return ts, rnd, key


def aes_cbc_encrypt(text, key, iv):
    c = AES.new(key, AES.MODE_CBC, iv)
    pad = 16 - len(text) % 16
    return c.encrypt(text + bytes([pad]) * pad)


def aes_cbc_decrypt(data, key, iv):
    p = AES.new(key, AES.MODE_CBC, iv).decrypt(data)
    n = p[-1] if p else 0
    return p[:-n] if 0 < n <= 16 else p


def tm_encrypt_body(obj, ts, rnd):
    """请求体 {"tm_encrypt_data": base64}"""
    key = md5(b64(ts) + md5(rnd))[:16].encode()
    iv = md5(b64(rnd) + md5(ts))[:16].encode()
    raw = json.dumps(obj, ensure_ascii=False).encode("utf-8")
    return {"tm_encrypt_data": base64.b64encode(aes_cbc_encrypt(raw, key, iv)).decode()}


def tm_decrypt_resp(data, ts, rnd):
    key = md5(b64(ts) + md5(ts))[:16].encode()
    iv = md5(rnd)[:16].encode()
    raw = aes_cbc_decrypt(base64.b64decode(data), key, iv)
    return raw.decode("utf-8", "ignore").rstrip("\x00").rstrip()


def code_of(js):
    try:
        return int(str(js.get("code", "")))
    except Exception:
        return -1


def is_transient_msg(resp):
    """服务端偶发「网络连接异常」等临时性失败 → 可以安全重试。"""
    if not isinstance(resp, dict):
        return False
    msg = str(resp.get("msg") or "")
    return ("网络连接异常" in msg) or ("系统繁忙" in msg) or ("稍后再试" in msg)


def ok(js):
    return isinstance(js, dict) and code_of(js) in (0, 200)


def data_of(js):
    d = (js or {}).get("data")
    return d if isinstance(d, dict) else {}


def parse_json(text):
    try:
        return json.loads(text)
    except Exception:
        return {"code": -1, "msg": "non-json"}


# ============================ 代理 ============================

class ProxyConfig:
    def __init__(self, raw="", host=None, port=0, socks=False, user=None, password=None, error=None):
        self.raw = raw or ""
        self.host = host
        self.port = port
        self.socks = socks
        self.user = user
        self.password = password
        self.error = error

    @staticmethod
    def direct():
        return ProxyConfig()

    def is_direct(self):
        return not self.host

    def label(self):
        if self.is_direct():
            return "直连"
        return f"{'socks5' if self.socks else 'http'}://{self.host}:{self.port}"

    def to_requests(self):
        if self.is_direct():
            return {}
        scheme = "socks5" if self.socks else "http"
        if self.user:
            url = f"{scheme}://{self.user}:{self.password}@{self.host}:{self.port}"
        else:
            url = f"{scheme}://{self.host}:{self.port}"
        return {"http": url, "https": url}

    @staticmethod
    def parse(raw):
        s = (raw or "").strip()
        if not s:
            return ProxyConfig.direct()
        for scheme in ("http://", "https://", "socks5://", "socks://"):
            if s.startswith(scheme):
                s = s[len(scheme):]
                break
        socks = (raw or "").strip().lower().startswith("socks")
        auth = None
        if "@" in s:
            auth, s = s.rsplit("@", 1)
        if ":" not in s:
            return ProxyConfig(raw=raw, error="代理格式错误: " + cut(raw, 30))
        host, port = s.rsplit(":", 1)
        try:
            port = int(port)
        except ValueError:
            return ProxyConfig(raw=raw, error="代理端口错误")
        user, pwd = (auth.split(":", 1) + [""])[:2] if auth else (None, None)
        return ProxyConfig(raw, host, port, socks, user, pwd)


# ============================ 账号客户端 ============================

class Cyy:
    def __init__(self, phone="", password="", proxy=None):
        self.phone = phone
        self.password = password
        self.proxy = proxy if isinstance(proxy, ProxyConfig) else ProxyConfig.direct()
        self._proxy_static = False

        self.member_token = ""      # cyy 原生 token（登录返回）
        self.member_id = 0
        self.access_token = ""      # iyunxh H5 access_token
        self.user_id = 0
        self.tenant = {}
        self.api_dt = DEFAULT_API_DT
        self.device_token = f"{int(time.time() * 1000)}{random.randint(1000000, 9999999)}"
        self.guid = str(uuid.uuid4())
        self.web_ua = UA
        self.last_afs = ""
        self.member_code = ""
        self.lottery_activity_id = os.getenv("CYY_LOTTERY_UUID", "").strip()
        self.lottery_title = ""
        self.study_activity_id = ""
        self.activity_end = 0
        self.sign_activity_id = ""

        self.s = requests.Session()
        # 强制直连：不读环境里的 HTTP_PROXY/HTTPS_PROXY（除非账号段里显式给了代理）
        self.s.trust_env = False
        self.s.headers.update({"Accept-Encoding": "gzip", "User-Agent": UA})
        if not self.proxy.is_direct():
            self.s.proxies = self.proxy.to_requests()

    # ---------- HTTP ----------
    def renew_proxy(self):
        """代理可能已过期（ipzan minute=3）：重新提取一个并换绑到 session。成功返回 True。"""
        if getattr(self, '_proxy_static', None):
            return False   # 手动指定固定代理 → 不能换
        newp = fetch_extract_proxy()
        if not newp or newp.is_direct():
            return False
        self.proxy = newp
        self.s.proxies = newp.to_requests()
        log(f"  🔄 代理已重新提取 {newp.label()}")
        return True

    def _try_get(self, url, headers, timeout):
        r = self.s.get(url, headers=headers or {}, timeout=timeout)
        return r.text

    def _try_post(self, url, headers, body, timeout):
        r = self.s.post(url, data=body.encode("utf-8") if isinstance(body, str) else body,
                        headers=headers or {}, timeout=timeout)
        return r.text

    def http_get(self, url, headers=None, timeout=25, retries=3):
        last = ""
        renewed = False
        attempt = 0
        while attempt < retries or (renewed and attempt < retries + 1):
            attempt += 1
            try:
                text = self._try_get(url, headers, timeout)
            except Exception as e:
                last = f"GET 失败 {cut(url, 60)} {str(e)[:50]}"
                if not renewed and self.renew_proxy():
                    renewed = True
                    attempt = 0
                    continue
                if attempt < retries:
                    time.sleep(1.5 * attempt); continue
                log(last); return ""
            js = parse_json(text)
            if is_transient_msg(js) and attempt < retries:
                time.sleep(1.5 * attempt); continue
            return text
        return ""

    def http_post(self, url, headers=None, body="", timeout=25, retries=3):
        last = ""
        renewed = False
        attempt = 0
        extra = 0
        while attempt < retries or (extra == 0 and renewed):
            attempt += 1
            try:
                text = self._try_post(url, headers, body, timeout)
            except Exception as e:
                last = f"POST 失败 {cut(url, 60)} {str(e)[:50]}"
                if not renewed and self.renew_proxy():      # 代理过期 → 换新 IP 再试一次（不占 retries 名额）
                    renewed = True
                    attempt = 0          # 换 IP 后重置计数，给它一次完整机会
                    continue
                if attempt < retries:
                    time.sleep(1.5 * attempt); continue
                log(last); return ""
            js = parse_json(text)
            if is_transient_msg(js) and attempt < retries:
                time.sleep(1.5 * attempt); continue
            return text
        return ""

    def http_bytes(self, url, headers=None, timeout=25):
        try:
            return self.s.get(url, headers=headers or {}, timeout=timeout).content
        except Exception:
            return b""

    # ---------- 登录 ----------
    def login(self):
        if AES is None:
            raise RuntimeError("缺少 pycryptodome：pip install pycryptodome")
        log(f"🔐 手机号登录 {mask_phone(self.phone)}")
        device = uuid.uuid4().hex[:16]
        mac = ":".join("%02X" % random.randint(0, 255) for _ in range(6))
        payload = {
            "mobile": self.phone,
            "state": 2,
            "site_code": SITE_CODE,
            "code": "",
            "password": self.password,
            "channel_sources": "Default",
            "device_num": device,
            "device_no": device,
            "imei_no": "",
            "mac_no": mac,
        }
        ts, rnd, key = tm_keys()
        headers = {
            "Content-Type": "application/json; charset=utf-8",
            "User-Agent": "okhttp/3.12.13",
            "accept": "*/*",
            "tmencrypt": "1",
            "tmtimestamp": ts, "tmtimestampnew": ts,
            "tmrandomnum": rnd, "tmrandomnumnew": rnd,
            "tmencryptkey": key, "tmencryptkeynew": key,
        }
        body = tm_encrypt_body(payload, ts, rnd)
        resp = parse_json(self.http_post(LOGIN_URL, headers, json.dumps(body, ensure_ascii=False)))
        if str(resp.get("code")) != "200":
            raise RuntimeError(f"登录失败: {resp.get('msg') or resp.get('code')}")
        plain = tm_decrypt_resp(resp.get("data", ""), ts, rnd)
        info = parse_json(plain)
        token = info.get("token", "")
        if not token:
            raise RuntimeError("登录未返回 token")
        mi = info.get("member_info") or {}
        self.member_token = token
        self.member_id = int(mi.get("member_id", 0) or 0)
        self.member_code = str(mi.get("member_code") or "")
        log(f"✅ 登录成功 member_id={self.member_id}")

    # ---------- 租户 / 设备令牌 / H5 登录 ----------
    def load_tenant(self):
        """租户初始化：带重试 + 多入口轮换（ya / static2-ya），避免一两次网络抖动直接失败。"""
        resp = None
        last_err = ""
        hosts = ["https://ya.iyunxh.com", "https://static2-ya.iyunxh.com"]
        if STATIC and STATIC not in hosts:
            hosts.insert(0, STATIC.rstrip("/"))
        for attempt in range(1, 4):
            for host in hosts:
                url = host + "/api/aosbase/_auth_h5init/nmgrb.json"
                try:
                    r = self.s.get(url, headers={"User-Agent": UA}, timeout=25)
                    resp = parse_json(r.text)
                    if ok(resp):
                        break
                    last_err = f"{resp.get('code')} {resp.get('msg')} (HTTP {r.status_code})"
                except Exception as e:
                    last_err = f"{type(e).__name__}: {str(e)[:60]}"
                    resp = None
            if ok(resp):
                break
            log(f"  ⚠️ 租户初始化第{attempt}次失败: {last_err}，重试...")
            time.sleep(2 * attempt)
        if not ok(resp or {}):
            raise RuntimeError(f"租户初始化失败: {last_err or (resp or {}).get('msg')}")
        data = resp.get("data")
        if isinstance(data, str):
            data = json.loads(base64.b64decode(data).decode("utf-8"))
        self.tenant = data or {}
        log(f"🏢 租户 appid={self.tenant.get('appid')} t_id={self.tenant.get('t_id', 2433)}")

    def load_device_token(self):
        resp = parse_json(self.http_get(DT_URL, {
            "Access-T-Id": T_ID_H5, "Access-T-Id-In": T_ID_H5,
            "Access-Api-Unique-Token": "1", "Access-Api-Dt": self.device_token,
            "User-Agent": UA, "Origin": H5, "Referer": H5 + "/",
        }))
        if ok(resp) and len(str(resp.get("data", ""))) >= 68:
            self.api_dt = str(resp["data"])[32:68]
        else:
            self.api_dt = DEFAULT_API_DT

    def h5_headers(self, with_user=True, extra=None):
        h = {
            "Access-T-Id": T_ID_H5,
            "Access-T-Id-In": T_ID_H5,
            "Access-Api-Unique-Token": "1",
            "Access-Wxclient-Type": "wx_app",
            "Access-Api-Signature": sign_h5_api(),
            "Access-Api-Dt": self.api_dt,
            "Content-Type": "application/json",
            "User-Agent": self.web_ua,
            "Origin": H5,
            "Referer": H5 + "/",
        }
        if with_user and self.access_token:
            h["Access-Token"] = self.access_token
            h["Access-User-Id"] = str(self.user_id)
        if extra:
            h.update(extra)
        return h

    def app_user_init(self):
        items = {
            "app_user_token": self.member_token,
            "appid": APP_ID_H5,
            "noncestr": guid32(),
            "phone": "",
            "portrait_url": "/images/default/head.jpg",
            "timestamp": str(int(time.time())),
            "user_id": "0",
            "user_name": "微信用户",
            "wx_openid": "",
            "wx_unionid": "",
        }
        resp = {}
        last_err = ""
        # 多入口轮换：ya.iyunxh.com ↔ static2-ya.iyunxh.com（青龙上出现过单入口被拒 110110）
        hosts = [API.rstrip("/")]
        for h in ("https://ya.iyunxh.com", "https://static2-ya.iyunxh.com"):
            if h not in hosts: hosts.append(h)
        for attempt in range(1, 4):
            items["noncestr"] = guid32()
            items["timestamp"] = str(int(time.time()))
            qs = "&".join(f"{k}={quote(str(items[k]), safe='')}" for k in sorted(items.keys()))
            body = dict(items)
            body["signature"] = md5(qs + "&appkey=" + APPKEY)
            url = hosts[(attempt - 1) % len(hosts)] + "/api/aosbase/_auth_appuserinit"
            resp = parse_json(self.http_post(url, self.h5_headers(False),
                                             json.dumps(body, ensure_ascii=False)))
            if ok(resp):
                break
            last_err = f"{resp.get('code')} {resp.get('msg')}"
            log(f"  ⚠️ appuserinit 第{attempt}次失败: {last_err}（{url.split('//')[1].split('/')[0]}），重试...")
            time.sleep(2 * attempt)
        if not ok(resp):
            raise RuntimeError(f"appuserinit 失败: {last_err}")
        d = data_of(resp)
        self.access_token = d.get("access_token", "") or ""
        inner = d.get("data") or {}
        self.user_id = int(inner.get("user_id", 0) or 0)
        if not self.access_token:
            raise RuntimeError("未识别 access_token")
        log(f"✅ access_token 获取成功 user_id={self.user_id}")

    def prepare(self):
        self.login()
        self.load_tenant()
        self.load_device_token()
        try:
            self.app_user_init()
        except RuntimeError as e:
            # appuserinit 在青龙上偶发 110110 网络连接异常：重新登录拿新 member_token 再试一次
            log(f"  ⚠️ appuserinit 重试仍失败（{e}），重新登录后再试...")
            time.sleep(3)
            self.login()
            self.load_device_token()
            self.app_user_init()

    def h5_get(self, url, params=None, retries=3):
        for attempt in range(1, retries + 1):
            try:
                r = self.s.get(url, params=params, headers=self.h5_headers(), timeout=20)
                js = parse_json(r.text)
            except Exception as e:
                log(f"h5_get 失败 {cut(url, 50)} {str(e)[:40]}")
                js = {}
                if attempt == 1 and self.renew_proxy():
                    continue
            if is_transient_msg(js) and attempt < retries:
                time.sleep(1.5 * attempt); continue
            return js
        return js

    def h5_post(self, url, obj, retries=3):
        payload = json.dumps(obj, ensure_ascii=False)
        for attempt in range(1, retries + 1):
            js = parse_json(self.http_post(url, self.h5_headers(), payload, retries=1))
            if is_transient_msg(js) and attempt < retries:
                time.sleep(1.5 * attempt); continue
            return js
        return js

    # ---------- 金币 ----------
    def get_gold(self):
        js = self.h5_get(USER_INFO_URL)
        if ok(js):
            return int(data_of(js).get("gold", 0) or 0)
        return -1

    # ---------- 活动发现 ----------
    def discover_activity(self):
        """扫描 11106679 附近的活动，找当前有效的阅读活动（标题含阅读、时间有效、有真实关卡）"""
        now = int(time.time())
        base = int(os.getenv("CYY_ACTIVITY_BASE", "11106679"))
        ids = [base] + [base + i for i in range(1, 60)] + [base - i for i in range(1, 15)]
        valid = []
        for aid in ids:
            js = self.h5_get(H5_AC_DETAIL_URL % aid)
            if not ok(js) or not isinstance(js.get("data"), dict):
                continue
            a = js["data"]
            title = str(a.get("title") or "")
            if not re.search(r"阅读领红包|全民阅读|新闻阅读|阅读|读书", title):
                continue
            st = int(a.get("start_time") or 0)
            et = int(a.get("end_time") or 0)
            if st and now < st:
                continue
            if et and now > et:
                continue
            state = int(a.get("state", 1) or 0)
            if state <= 0:
                continue
            valid.append(a)
        chosen = None
        for a in valid:
            opts = self.h5_get(H5_OPTIONP_LIST_URL, {"activity_id": a["id"]})
            for o in (opts.get("data") or []):
                t = str(o.get("title") or "")
                if "测试" in t or "test" in t.lower():
                    continue
                if int(o.get("task_num") or 0) <= 0 or "阅读" not in t:
                    continue
                # 必须真的有任务列表（有的活动关卡 task_num>0 但 _task_list 是空的，是"进行中还没挂题"）
                mid = str(o.get("m_id") or o.get("module_id") or "41603")
                tl = self.h5_get(H5_TASK_LIST_URL, {"offset": 0, "count": 30,
                                                    "module_id": mid, "activity_id": str(o.get("id"))})
                if not (tl.get("data") or []) and ok(tl):
                    continue
                chosen = (a, o, mid)
                break
            if chosen:
                break
        if not chosen:
            log("⚠️ 未发现有效阅读活动")
            return False
        a, opt, mid = chosen
        self.study_activity_id = str(a["id"])
        self.activity_end = int(a.get("end_time") or 0)
        self.module_id = mid
        self.pass_id = str(opt.get("id"))
        # 签到活动 id 从 style 里解析（module-signin...id=xxx），没有就用 10609053
        style = json.dumps(a.get("style") or {}, ensure_ascii=False) + " " + str(a.get("custom_button_link") or "")
        m = re.search(r"module-signin[^\"'\s]*[?&]id=(\d+)", style)
        self.sign_activity_id = m.group(1) if m else os.getenv("CYY_SIGN_ACTIVITY_ID", "10609053")
        # 抽奖 uuid 从 other_set.lottery 解析
        if not self.lottery_activity_id:
            try:
                oset = a.get("other_set")
                if isinstance(oset, str):
                    oset = json.loads(oset)
                lot = (oset or {}).get("lottery") or {}
                if lot.get("open") and lot.get("id"):
                    self.lottery_activity_id = str(lot["id"])
                    self.lottery_title = lot.get("title") or ""
            except Exception:
                pass
        if not self.lottery_activity_id:
            self.lottery_activity_id = "baae103051104c234c7408"
        log(f"✅ 活动: {a.get('title')} (study={self.study_activity_id} pass={self.pass_id} "
            f"sign={self.sign_activity_id} lottery={self.lottery_activity_id})")
        return True

    # ---------- 签到 ----------
    def do_sign(self):
        """iyunxh H5 签到（activity id 10609053）：day_remain>=1 表示今天已签"""
        log("===== 签到 =====")
        js = self.h5_get(H5_SIGN_TIMES_URL, {"activity_id": self.sign_activity_id})
        if not ok(js):
            log(f"❌ 签到状态查询失败: {js.get('msg')}")
            return "签到状态失败"
        d = data_of(js)
        if int(d.get("day_remain") or 0) >= 1:
            log("✅ 今日已签到")
            return "已签到"
        body = {
            "id": str(self.sign_activity_id), "afs_tokenid": "", "collect_info": "",
            "longitude": 0, "latitude": 0, "device_token": self.device_token,
        }
        resp = self.h5_post(H5_SIGN_SUBMIT_URL, body)
        if ok(resp):
            gold = int(data_of(resp).get("gold", 0) or 0)
            log(f"🎉 签到成功 +{gold} 金币")
            return f"签到成功+{gold}"
        msg = str(resp.get("msg", ""))
        if re.search(r"已签|重复", msg):
            log("✅ 今日已签到")
            return "已签到"
        log(f"❌ 签到失败: {msg or resp.get('code')}")
        return f"签到失败:{msg}"

    # ---------- 积分签到（草原云 App 的「金币」签到） ----------
    def _app_headers(self):
        return {"token": self.member_token, "User-Agent": APP_UA,
                "version": "4.7.6", "platform": "ios", "Content-Type": "application/json"}

    def _app_point(self):
        """读会员积分（getMemberInfo.point）"""
        try:
            info = self.s.get(APP_MEMBER_INFO_URL, headers=self._app_headers(), timeout=20).json()
            d = info.get("data") or {}
            if not self.member_code:
                self.member_code = str(d.get("member_code") or "")
            return int(d.get("point") or 0)
        except Exception:
            return -1

    def do_point_sign(self):
        """草原云 App 积分签到（memberPointSign）：奖励积分（10 分），不是金币
        注：getMemberPointSign 的 today_is_sign 不可靠（签过也返回 false），
            所以直接 POST，按「积分有没有涨」判断结果：
              200 签到成功 → 成功；299 签到失败 且积分没涨 → 今天已签过（或失败）"""
        log("===== 积分签到 =====")
        try:
            r = self.s.get(APP_POINT_SIGN_INFO_URL, headers=self._app_headers(), timeout=20).json()
            d = r.get("data") if isinstance(r.get("data"), dict) else {}
            sign_pt = int(d.get("sign") or 10)
            pt_before = self._app_point()
            if not self.member_code:
                log("❌ 缺 member_code")
                return "缺member_code"
            ts, rnd, key = tm_keys()
            body = tm_encrypt_body({"member_code": self.member_code}, ts, rnd)
            h = self._app_headers()
            h.update({"tmencrypt": "1", "tmtimestamp": ts, "tmtimestampnew": ts,
                      "tmrandomnum": rnd, "tmrandomnumnew": rnd,
                      "tmencryptkey": key, "tmencryptkeynew": key})
            resp = self.s.post(APP_POINT_SIGN_URL, data=json.dumps(body).encode("utf-8"),
                               headers=h, timeout=20).json()
            if str(resp.get("code")) == "200":
                log(f"🎉 积分签到成功 +{sign_pt} 积分")
                return f"积分签到成功+{sign_pt}积分"
            msg = str(resp.get("msg") or "")
            pt_after = self._app_point()
            if pt_before >= 0 and pt_after > pt_before:
                log(f"🎉 积分签到成功 +{pt_after - pt_before} 积分（接口说 {msg}）")
                return f"积分签到成功+{pt_after - pt_before}积分"
            # 积分没涨：说明今天确实签过了（或者接口拒了）
            log(f"⏭️ 积分签到未成功: {msg}（积分 {pt_before} 未变 → 今天已签过）")
            return "今日已签到（积分）"
        except Exception as e:
            log(f"❌ 积分签到异常: {str(e)[:60]}")
            return "积分签到异常"

    # ---------- 滑块验证码 ----------
    def solve_captcha(self):
        """取图 → OCR 识别（失败回退本地 PIL）→ _captcha_check → intelverifcode_check → tokenid"""
        if AES is None:
            raise RuntimeError("缺少 pycryptodome")
        ts = int(time.time())
        once = "".join(random.choice(CAPTCHA_ALPHA) for _ in range(10))
        sign_obj = {"once": once, "referer": CAPTCHA_REFERER, "timestamp": ts, "type": "1"}
        sig = base64.b64encode(aes_cbc_encrypt(
            json.dumps(sign_obj, ensure_ascii=False).encode("utf-8"), CAPTCHA_KEY, CAPTCHA_IV)).decode()
        url = (f"{CAPTCHA_GET_URL}?once={quote(once, safe='')}&referer={quote(CAPTCHA_REFERER, safe='')}"
               f"&timestamp={ts}&type=1&signature={quote(sig, safe='')}")
        r = parse_json(self.http_get(url, self.h5_headers()))
        if not ok(r):
            raise RuntimeError(f"获取验证码失败: {r.get('msg')}")
        d = data_of(r)
        token, bg_url, blk_url = d.get("token", ""), d.get("background", ""), d.get("block", "")
        if not (token and bg_url and blk_url):
            raise RuntimeError("验证码数据不完整")
        bg_bytes = self.http_bytes(bg_url, {"User-Agent": APP_UA, "Referer": CAPTCHA_REFERER})
        blk_bytes = self.http_bytes(blk_url, {"User-Agent": APP_UA, "Referer": CAPTCHA_REFERER})

        xs = []
        W = None
        # 1) OCR 服务
        try:
            rr = requests.post(f"{OCR_SERVER}/capcode", json={
                "slidingImage": base64.b64encode(blk_bytes).decode(),
                "backImage": base64.b64encode(bg_bytes).decode(),
            }, timeout=30)
            j = rr.json()
            x = j.get("result", j.get("x", j.get("data")))
            if isinstance(x, dict):
                x = x.get("result", x.get("x"))
            if x is not None and str(x).strip() != "" and not isinstance(x, bool):
                xs.append(("ocr", int(float(x))))
        except Exception as e:
            log(f"  [验证码] OCR 失败: {str(e)[:40]}")
        # 2) 本地 PIL 识别（候选）
        if Image is not None and np is not None:
            try:
                bg = Image.open(io.BytesIO(bg_bytes)).convert("RGB")
                blk = Image.open(io.BytesIO(blk_bytes)).convert("RGBA")
                W, H = bg.size
                w, h = blk.size
                if w <= W:
                    bg_arr = np.asarray(bg, dtype=np.float64)
                    blk_arr = np.asarray(blk, dtype=np.float64)
                    xs += self._locate(bg_arr, blk_arr)
            except Exception as e:
                log(f"  [验证码] 本地识别异常: {str(e)[:40]}")

        if W is None:
            # 没装 PIL 时也得有宽度：用图片头解析 png/jpeg 宽
            try:
                if bg_bytes[:8] == b"\x89PNG\r\n\x1a\n":
                    W = int.from_bytes(bg_bytes[16:20], "big")
                else:
                    W = 384
            except Exception:
                W = 384
        seen = set()
        for name, x in xs:
            if x in seen or x < 0 or x + 10 > W:
                continue
            seen.add(x)
            payload = {"x": x, "width": W, "track": self._build_track(x)}
            enc = base64.b64encode(aes_cbc_encrypt(
                json.dumps(payload, ensure_ascii=False).encode("utf-8"), CAPTCHA_KEY, CAPTCHA_IV)).decode()
            body = {"token": token, "data": enc, "referer": CAPTCHA_REFERER, "type": "1"}
            r2 = self.h5_post(CAPTCHA_CHECK_URL, body)
            d2 = data_of(r2)
            if not ok(r2) or not d2 or d2.get("result") is not True:
                continue
            r3 = self.h5_post(CAPTCHA_VERIFY_URL, {
                "validate": d2.get("token", ""), "verif_type": 3, "afs_uuid": "", "source": "yundian"})
            d3 = data_of(r3)
            tid = d3.get("tokenid") or d3.get("token") or ""
            if ok(r3) and tid:
                log(f"  [验证码] {name} x={x} ✅")
                return tid
        raise RuntimeError("滑块验证失败")

    @staticmethod
    def _locate(bg_arr, blk_arr):
        H, W = bg_arr.shape[0], bg_arr.shape[1]
        w = blk_arr.shape[1]
        alpha = blk_arr[:, :, 3] / 255.0
        mask = alpha > 0.02
        if not mask.any():
            return []
        rows = np.where(mask.any(axis=1))[0]
        y0, y1 = int(rows.min()), min(int(rows.max()), H - 1)
        t_pix = blk_arr[:, :, :3] * alpha[:, :, None]
        t_norm = float((alpha * (blk_arr[:, :, :3] ** 2).sum(axis=2)).sum())
        region = bg_arr[y0:y1 + 1]
        a = alpha[y0:y1 + 1]
        tp = t_pix[y0:y1 + 1]
        scores = []
        for x in range(0, W - w + 1):
            sub = region[:, x:x + w, :]
            d8 = float((a * (sub ** 2).sum(axis=2)).sum())
            d9 = float((a * (sub * tp).sum(axis=2)).sum())
            scores.append(d9 / np.sqrt(d8 * t_norm) if d8 > 0 and t_norm > 0 else 0.0)
        scores = np.array(scores)
        ncc_max_x = int(np.argmax(scores))
        col_mean = bg_arr.sum(axis=2).mean(axis=0)
        win = min(w, 20)
        best_x, best_v = 0, float("inf")
        for x in range(0, max(1, W - win + 1)):
            v = float(col_mean[x:x + win].mean())
            if v < best_v:
                best_v, best_x = v, x
        bright = bg_arr.sum(axis=2) / 3.0
        dark_x, dark_best = 0, -1e9
        for x in range(0, W - w + 1):
            win_b = bright[y0:y1 + 1, x:x + w]
            inside = float((a * win_b).sum()) / max(1e-6, float(a.sum()))
            outside = float(win_b.mean())
            if outside - inside > dark_best:
                dark_best, dark_x = outside - inside, x
        return [("ncc_max", ncc_max_x), ("bright_min", best_x), ("dark_max", dark_x)]

    @staticmethod
    def _build_track(target):
        v = random.uniform(1.4, 1.8)
        total = float(target)
        fast_end = 0.72 * total
        x = 0.0
        track = []
        while x < total - 0.5 and len(track) < 99:
            if x < fast_end:
                x += v + random.uniform(-0.2, 0.2)
            else:
                x += max(0.2, (total - x) * v / (total - fast_end + 1.0)) + random.uniform(-0.15, 0.15)
            track.append({"x": round(x, 1), "y": 0, "time": 100})
        if not track:
            track.append({"x": target, "y": 0, "time": 100})
        else:
            track[-1]["x"] = target
        return track

    # ---------- 阅读任务 ----------
    def fetch_tasks(self):
        js = self.h5_get(H5_TASK_LIST_URL, {
            "offset": 0, "count": 30, "module_id": self.module_id, "activity_id": self.pass_id})
        tasks = []
        for it in (js.get("data") or []):
            try:
                rule = json.loads(it.get("rule") or "{}")
            except Exception:
                rule = {}
            news = rule.get("news_id", "")
            m = re.search(r"ArticleDetail(\d+)", news) or re.search(r"[?&]information_id=(\d+)", news)
            sec = 60
            ms = re.search(r"[?&]second=(\d+)", news)
            if ms:
                sec = int(ms.group(1))
            env_sec = os.getenv("CYY_READ_SEC", "").strip()
            if env_sec:
                sec = int(env_sec)
            tasks.append({
                "id": it.get("id"),
                "title": it.get("title") or "",
                "article_id": m.group(1) if m else "",
                "news": news,
                "second": max(15, min(sec, 90)),
                "user_done": bool(it.get("user_done")),
                "record_id": it.get("task_record_id") or "",
            })
        return tasks

    def read_article(self, article_id, title, second):
        """新闻站真实阅读链路：打开 → 足迹 → incNum → editPoint → 等 second 秒 → complateReading"""
        if not article_id:
            time.sleep(second)
            return False
        headers = {
            "token": self.member_token,
            "User-Agent": APP_UA + " AgentWeb/4.1.3  UCBrowser/11.6.4.950  cyy_caoyuan",
            "guid": str(uuid.uuid4()),
        }
        # 打开文章（拿标题）
        try:
            self.s.get(INFO_FRONT_URL, params={"information_id": article_id, "member_id": self.member_id,
                                               "area_code": 0, "plate_id": 0},
                       headers={"token": self.member_token, "User-Agent": UA}, timeout=15)
        except Exception:
            pass
        # 足迹（form 表单）
        try:
            ts, rnd, key = tm_keys()
            form = {
                "article_id": article_id, "member_id": str(self.member_id), "title": title,
                "intro": title, "app_id": "fcinformation", "native": "1",
                "paramStr": json.dumps({"ext_url": 0, "information_id": 0, "pic_type": 0}),
                "article_type": "1",
            }
            self.s.post(FOOTPRINT_URL, data=form, headers={
                "token": self.member_token, "User-Agent": "okhttp/3.12.13",
                "tmencrypt": "1", "tmtimestamp": ts, "tmtimestampnew": ts,
                "tmrandomnum": rnd, "tmrandomnumnew": rnd,
                "tmencryptkey": key, "tmencryptkeynew": key,
            }, timeout=15)
        except Exception:
            pass
        # 阅读计数
        try:
            self.s.post(INC_NUM_URL, json={"words": "scan_num", "information_id": article_id,
                                           "matrix_id": 0, "member_id": self.member_id},
                        headers={"token": self.member_token, "User-Agent": APP_UA}, timeout=15)
        except Exception:
            pass
        # 积分上报（很多账号会返回已加过，无所谓）
        try:
            self.s.post(EDIT_POINT_URL, json={"from_component": "fcinformation", "article_id": article_id,
                                              "type": 1, "read_time": 0},
                        headers={"token": self.member_token, "User-Agent": APP_UA,
                                 "time": str(int(time.time() * 1000))}, timeout=15)
        except Exception:
            pass
        log(f"   阅读中 {second}s")
        time.sleep(second + random.uniform(0.5, 2))
        # 阅读完成上报
        try:
            r = self.s.post(READ_DONE_URL, json={"content_id": int(article_id), "member_id": self.member_id},
                            headers={"token": self.member_token, "User-Agent": APP_UA,
                                     "guid": str(uuid.uuid4())}, timeout=15)
            j = parse_json(r.text)
            return str(j.get("code")) == "200" or str(j.get("msg")) == "成功"
        except Exception:
            return False

    def task_done(self, record_id, afs_tokenid):
        return self.h5_post(H5_TASK_DONE_URL, {
            "task_record_id": record_id, "collect_info": "",
            "afs_tokenid": afs_tokenid or "", "device_token": self.device_token})

    def do_read(self):
        log("===== 阅读任务 =====")
        if not self.study_activity_id:
            log("⚠️ 无阅读活动")
            return "无活动"
        if self.activity_end and time.time() > self.activity_end:
            log("⏭️ 活动已截止，跳过阅读")
            return "活动已结束"
        tasks = self.fetch_tasks()
        if not tasks:
            log("⚠️ 任务列表为空")
            return "无任务"
        todo = [t for t in tasks if not t["user_done"]]
        done_n = len(tasks) - len(todo)
        log(f"📋 共 {len(tasks)} 篇，已完成 {done_n}，待读 {len(todo)}")
        if not todo:
            return "今日阅读已完成"
        max_num = int(os.getenv("CYY_READ_NUM", "10") or 10)
        if max_num > 0:
            todo = todo[:max_num]

        afs = self.last_afs
        if not afs:
            for _ in range(3):
                try:
                    afs = self.solve_captcha()
                    break
                except Exception as e:
                    log(f"  ⚠️ 滑块失败: {str(e)[:60]}")
        if not afs:
            log("⚠️ 未取得滑块 token，无法做任务")
            return "滑块失败"

        success = fail = 0
        for i, t in enumerate(todo, 1):
            log(f"📖 ({i}/{len(todo)}) {t['id']} {cut(t['title'], 26)}")
            try:
                created = self.h5_post(H5_TASK_CREATE_URL, {"task_id": int(t["id"])})
                rid = data_of(created).get("task_record_id") or t.get("record_id")
                if not rid:
                    log(f"   ❌ 创建任务失败: {created.get('msg')}")
                    fail += 1
                    continue
                self.read_article(t["article_id"], t["title"], t["second"])
                resp = self.task_done(rid, afs)
                msg = str(resp.get("msg") or "")
                if not ok(resp) and re.search(r"验证|token|afs|风控|captcha|安全|失效|过期|无效", msg, re.I):
                    log(f"   ⚠️ task_done: {msg}，重新取滑块")
                    try:
                        afs = self.solve_captcha()
                        resp = self.task_done(rid, afs)
                        msg = str(resp.get("msg") or "")
                    except Exception as e:
                        log(f"   滑块异常: {str(e)[:60]}")
                if ok(resp):
                    success += 1
                    self.last_afs = afs
                    log("   ✅ 完成")
                else:
                    fail += 1
                    log(f"   ❌ task_done: {msg or resp.get('code')}")
                    if fail >= 3 and success == 0:
                        log("⚠️ 连续失败，停止")
                        break
            except Exception as e:
                fail += 1
                log(f"   ❌ 异常: {str(e)[:60]}")
            if i < len(todo):
                time.sleep(random.uniform(2.5, 6))
        log(f"阅读结果: 成功{success} 失败{fail} 已做{done_n}")
        return f"阅读 成功{success}/失败{fail}"

    # ---------- 抽奖 ----------
    def _currency_ids(self):
        try:
            js = parse_json(self.s.get(H5_CURRENCY_URL, params={"type": 2, "offset": 0, "count": 50},
                                       headers=self.h5_headers(), timeout=15).text)
            return {x.get("id") for x in (js.get("data") or []) if isinstance(x, dict)}
        except Exception:
            return set()

    def _act_user_ids(self):
        try:
            js = parse_json(self.s.get(H5_ACT_USER_URL, params={"offset": 0, "count": 20},
                                       headers=self.h5_headers(), timeout=15).text)
            return {x.get("id") for x in (js.get("data") or []) if isinstance(x, dict)}
        except Exception:
            return set()

    def _lottery_meta(self):
        """抽奖活动的 module_id / activity_id / title（埋点用）"""
        if getattr(self, "_lot_meta", None):
            return self._lot_meta
        meta = {"module_id": "40602", "content_id": "10305110", "title": ""}
        try:
            js = self.h5_get(H5_LOTTERY_DETAIL_URL % self.lottery_activity_id)
            d = js.get("data") if isinstance(js.get("data"), dict) else {}
            if d:
                meta["module_id"] = str(d.get("m_id") or d.get("module_id") or meta["module_id"])
                meta["content_id"] = str(d.get("id") or meta["content_id"])
                meta["title"] = str(d.get("title") or "")
        except Exception:
            pass
        self._lot_meta = meta
        return meta

    def _event_sub(self, event, action, brief, need_stat=1):
        """H5 埋点：aosstat/_event_sub（HAR 里抽奖前必有 lotteryClick → lotteryTake）"""
        meta = self._lottery_meta()
        body = {
            "_need_stat": need_stat, "_need_task": 0, "_need_behavior": 1,
            "event": event, "action": action, "brief": brief, "client_type": 2,
            "module_id": meta["module_id"], "content_id": meta["content_id"], "num": 1,
            "duration": 0, "column_id": 0, "column_title": "", "title": meta["title"],
            "device_token": self.device_token, "user_id": self.user_id,
            "user_name": f"{mask_phone(self.phone)}", "phone_num": f"{mask_phone(self.phone)}",
            "page_path": "module-study/pass-detail/pass-detail", "version": "1.0.0",
            "network": "unknown", "client_model": "ios", "system_version": "iOS 16.3",
            "resolution": "", "baidu_longitude": "", "baidu_latitude": "",
            "longitude": 0, "latitude": 0, "province": "", "city": "", "area": "",
            "street": "", "address": "",
        }
        try:
            r = self.h5_post(H5_EVENT_URL, body)
            return ok(r)
        except Exception:
            return False

    def _lottery_times(self):
        js = self.h5_get(H5_LOTTERY_TIMES_URL, {"id": self.lottery_activity_id})
        if not ok(js):
            return -1
        d = data_of(js)
        return int(d.get("show_remain", d.get("day_remain", 0)) or 0)

    def _try_lottery(self, afs):
        resp = self.h5_post(H5_LOTTERY_SUBMIT_URL, {
            "id": str(self.lottery_activity_id), "verif_uuid": "", "verif_code": "",
            "afs_tokenid": afs or "", "collect_info": "", "longitude": 0, "latitude": 0,
            "device_token": self.device_token,
        })
        if ok(resp) and data_of(resp):
            d = data_of(resp)
            gold = int(d.get("value") or 0) or int((re.search(r"\d+", str(d.get("goods_title") or d.get("title") or "")) or [0])[0])
            return {"status": "win", "gold": gold, "title": d.get("title") or d.get("goods_title") or ""}
        msg = str(resp.get("msg") or "")
        if re.search(r"o\s*a?\s*d\s*w", msg, re.I):
            return {"status": "empty"}
        if "none" in msg.lower():
            return {"status": "no_times", "msg": msg}
        if "over" in msg.lower() or "day" in msg.lower():
            return {"status": "limit", "msg": msg + "（当日抽奖次数/中奖次数已到上限）"}
        return {"status": "fail", "msg": msg, "need_captcha": bool(re.search(r"etl|验证|verify|captcha|滑块", msg, re.I))}

    def do_lottery(self):
        log("===== 抽奖 =====")
        if not self.lottery_activity_id:
            return "无抽奖活动"
        max_n = int(os.getenv("CYY_LOTTERY_MAX", "0") or 0)
        afs = self.last_afs or ""
        got = 0
        count = 0
        while True:
            times = self._lottery_times()
            if times <= 0:
                log("✅ 抽奖次数已用完")
                break
            if max_n and count >= max_n:
                break
            before_rec = self._currency_ids()
            before_act = self._act_user_ids()
            # H5 埋点：抽奖页点击(lotteryClick) → 抽奖提交(lotteryTake) → 再 ac_sub
            self._event_sub("lotteryClick", "click", "抽奖浏览", need_stat=1)
            time.sleep(random.uniform(0.4, 1.0))
            self._event_sub("lotteryTake", "take", "抽奖提交", need_stat=0)
            time.sleep(random.uniform(0.3, 0.8))
            r = self._try_lottery(afs)
            if r["status"] == "fail" and r.get("need_captcha"):
                log(f"⚠️ 触发风控({r.get('msg')})，尝试滑块后重试")
                try:
                    afs = self.solve_captcha()
                except Exception as e:
                    log(f"滑块失败: {str(e)[:60]}")
                    break
                r = self._try_lottery(afs)
            if r["status"] == "win":
                count += 1
                got += r["gold"]
                log(f"🎉 抽奖成功: {r['title']} +{r['gold']}金币")
            elif r["status"] == "empty":
                count += 1
                log("🎲 未中奖（谢谢参与）")
            elif r["status"] == "limit":
                # 「over user option day w」= 当日中奖上限已满（每天约 3 次中奖）
                # 用户要求：每天把抽奖机会全部用完（不管中不中奖）→ 继续抽到次数为 0
                count += 1
                log(f"🎲 当日中奖额度已满（{r['msg']}），次数还剩 {max(0, times - 1)} 继续抽完")
                time.sleep(random.uniform(1.5, 3))
                continue
            elif r["status"] == "no_times":
                log(f"⏹️ {r['msg']} (抽了{count}次)")
                break
            else:
                log(f"❌ 抽奖失败: {r.get('msg')}")
                # 抽了但接口报错：核对金币记录是否到账
                time.sleep(1.5)
                if (self._currency_ids() - before_rec) or (self._act_user_ids() - before_act):
                    log("⚠️ 接口报错但记录有新增 → 可能已到账")
                break
            time.sleep(random.uniform(1.5, 3))
        log(f"抽奖结果: {count}次 +{got}金币")
        return f"抽奖{count}次+{got}金币"

    # ---------- 主流程 ----------
    def run(self):
        log("=" * 46)
        self.prepare()
        self.discover_activity()
        gold_before = self.get_gold()
        log(f"💰 金币(前)={gold_before}")
        parts = []
        parts.append("签到:" + self.do_sign())
        parts.append("积分签到:" + self.do_point_sign())
        parts.append("阅读:" + self.do_read())
        parts.append("抽奖:" + self.do_lottery())
        gold_after = self.get_gold()
        parts.append(f"金币:{gold_before}→{gold_after}")
        log(f"💰 金币(后)={gold_after}")
        return "\n".join(parts)


# ============================ 入口 ============================

def parse_accounts(raw):
    out = []
    for item in re.split(r"[&\n]", raw):
        item = item.strip()
        if not item:
            continue
        p = [x.strip() for x in item.split("#")]
        if len(p) >= 4:          # 备注#手机号#密码[#代理]
            note, phone, pwd = p[0], p[1], p[2]
            proxy = p[3] if len(p) > 3 else ""
        elif len(p) == 3:        # 手机号#密码#代理
            note, phone, pwd = "", p[0], p[1]
            proxy = p[2]
        elif len(p) == 2:        # 手机号#密码
            note, phone, pwd = "", p[0], p[1]
            proxy = ""
        else:
            log(f"账号格式错误（应为 手机号#密码）: {cut(item, 20)}")
            continue
        if phone and pwd:
            out.append((note or mask_phone(phone), phone, pwd, proxy))
        else:
            log(f"账号密码为空: {cut(phone, 12)}")
    return out


def notify(title, content):
    with _PRINT_LOCK:
        print(f"\n📢 {title}\n{content}\n")
    key = os.getenv("QYWX_KEY", "").strip()
    if key:
        try:
            requests.post("https://qyapi.weixin.qq.com/cgi-bin/webhook/send?key=" + key,
                          json={"msgtype": "text", "text": {"content": f"{title}\n{content}"}}, timeout=15)
        except Exception:
            pass


def fetch_extract_proxy():
    """从 CYY_PROXY_EXTRACT（ipzan 等提取链接）现场提取 1 个 IP，返回 ProxyConfig。
    支持返回：txt（ip:port / ip:port:user:pass / user:pass@ip:port）、json。失败返回 None。"""
    url = os.getenv("CYY_PROXY_EXTRACT", "").strip()
    if not url:
        return None
    try:
        r = requests.get(url, timeout=30)
        text = (r.text or "").strip()
    except Exception as e:
        log(f"  ⚠️ 代理提取请求失败: {str(e)[:60]}")
        return None
    if not text:
        return None
    raw = ""
    try:
        j = json.loads(text)
        if isinstance(j, dict):
            data = j.get("data")
            if isinstance(data, list) and data:
                it = data[0]
                if isinstance(it, dict):
                    ip = it.get("ip") or it.get("host") or ""
                    port = it.get("port") or ""
                    raw = f"{ip}:{port}"
                else:
                    raw = str(it)
            elif isinstance(data, dict):
                raw = f"{data.get('ip','')}:{data.get('port','')}"
            if not raw and j.get("code") not in (0, 200, "0", "200"):
                log(f"  ⚠️ 代理提取返回: {str(j.get('message') or j.get('msg') or j)[:80]}")
                return None
    except Exception:
        # txt 格式
        first = text.split()[0].strip()
        raw = first
    if not raw:
        return None
    if not re.match(r"^[a-z0-9]+://", raw, re.I):
        raw = "http://" + raw
    pc = ProxyConfig.parse(raw)
    if pc.error:
        log(f"  ⚠️ 代理解析失败: {pc.error}")
        return None
    return pc


def run_account(idx, total, note, phone, pwd, own_proxy):
    _TLS.tag = f" [{mask_phone(phone)}]"
    log(f"▶ 账号 {idx}/{total} 开始")
    try:
        if own_proxy:
            if own_proxy.startswith("http") and ("extract" in own_proxy.lower()) and ("?" in own_proxy):
                # 第4段直接写提取链接也可以：现场提取 1 个 IP
                os.environ["CYY_PROXY_EXTRACT"] = own_proxy
                proxy = fetch_extract_proxy() or ProxyConfig.direct()
            else:
                proxy = ProxyConfig.parse(own_proxy)
        else:
            proxy = fetch_extract_proxy() or ProxyConfig.direct()
        if proxy.error:
            raise RuntimeError(proxy.error)
        if not proxy.is_direct():
            log(f"  🌐 使用代理 {proxy.label()}")
        c = Cyy(phone, pwd, proxy)
        c._proxy_static = bool(own_proxy) and not (own_proxy.startswith("http") and "extract" in own_proxy.lower() and "?" in own_proxy)
        c.web_ua = random_web_ua()
        summary = c.run()
        log("✅ 账号完成")
        return True, f"✅ {mask_phone(phone)}\n{summary}"
    except Exception as e:
        log(f"❌ 账号失败: {e}")
        return False, f"❌ {mask_phone(phone)} {e}"
    finally:
        _TLS.tag = ""


def main():
    with _PRINT_LOCK:
        print("=" * 56)
        print("🌾 草原云 自动任务（签到 / 阅读 / 抽奖）")
        print("=" * 56)

    raw = os.getenv("cyy_gpt", "").strip() or os.getenv("CYY", "").strip()
    if not raw:
        print("❌ 未配置变量 cyy_gpt，格式: 备注#手机号#密码  （多账号用 & 分隔）")
        return
    accounts = parse_accounts(raw)
    if not accounts:
        print("❌ 没有有效账号")
        return

    log(f"📧 共 {len(accounts)} 个账号")
    results = []
    for i, (note, phone, pwd, proxy) in enumerate(accounts):
        results.append(run_account(i + 1, len(accounts), note, phone, pwd, proxy))
        if i < len(accounts) - 1:
            lo = int(os.getenv("CYY_ACC_GAP_MIN", "8") or 8)
            hi = int(os.getenv("CYY_ACC_GAP_MAX", "20") or 20)
            time.sleep(random.uniform(lo, max(lo, hi)))
    success = sum(1 for r in results if r[0])
    lines = "\n".join(r[1] for r in results)
    with _PRINT_LOCK:
        print(f"\n{'=' * 56}\n📊 完成 {success}/{len(accounts)} 个账号\n{'=' * 56}")
    notify("草原云任务完成", f"成功 {success}/{len(accounts)}\n{lines}")


if __name__ == "__main__":
    main()
