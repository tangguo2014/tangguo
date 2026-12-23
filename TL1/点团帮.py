#!/usr/bin/env python3
# -*- coding: utf-8 -*-
# =====================================================================
#  vx小程序：点团帮 
#  自动任务（会员积分任务 / 新人福利 / 签到）
#  ---------------------------------------------------------------
#  ★ 变量：dtb_gpt = 备注#token      （多账号用 & 或换行）
#     例：dtb_gpt = 老号#eyJhbGciOi...
#     抓包https://gateway.shangbangshichiguan.com/域名下token
#
#  ★ 定时： cron 27 8 * * *  
#    （脚本会自查：视频任务已满、签到已签、奖励已领都会跳过，重复跑安全）
#
#  ★ 每次跑完自动推送（QYWX_KEY 企微机器人；没配就打日志）：
#      · 今日完成：新人福利 / 视频任务 / 美团红包 / 档位奖励 / 签到
#      · 积分 与 本次 +积分、成长值
#      · 我的收益（余额）
#
#  签名：getSignSecret （RSA）拿 sign_re → HMAC-SHA256(排序参数串)
# =====================================================================
import argparse
import base64
import hashlib
import hmac
import http.client
import importlib.util
import json
import os
import random
import re
import shutil
import ssl
import stat
import string
import subprocess
import sys
import time
import unicodedata
import urllib.error
import urllib.parse
import urllib.request
import uuid

__version__ = '1.0.2'

# 更新源：全仓固定，不由脚本自定义
UPDATE_REPO = 'Doraemon-6/doraemon-ql'
UPDATE_BRANCH = 'main'
REPO_WEB_URL = 'https://github.com/{}.git'.format(UPDATE_REPO)
RAW_BASE = 'https://raw.githubusercontent.com/{}/{}/'.format(UPDATE_REPO, UPDATE_BRANCH)
VERSION_URL = RAW_BASE + 'version.json'
NOTICE_URL = RAW_BASE + 'notice.json'


def script_name_from_path(path):
    """从脚本路径取注册表节点名；兼容青龙编辑器的 .swap 临时运行文件。"""
    stem = os.path.splitext(os.path.basename(path))[0]
    if stem.endswith('.swap'):
        stem = stem[:-5]
    return stem


SCRIPT_PATH = os.path.abspath(__file__)
SCRIPT_DIR = os.path.dirname(SCRIPT_PATH)
SCRIPT_NAME = script_name_from_path(SCRIPT_PATH)
NOTICE_FLAG = os.path.join(SCRIPT_DIR, '.notice_version')
VERSION_RE = re.compile(r"^__version__\s*=\s*['\"]([^'\"]+)['\"]", re.M)


def _env_int(name, default):
    try:
        return int(str(os.getenv(name, '')).strip())
    except (TypeError, ValueError):
        return default


def _env_float(name, default):
    try:
        return float(str(os.getenv(name, '')).strip())
    except (TypeError, ValueError):
        return default


API_BASE = 'https://gateway.shangbangshichiguan.com'
TIMEOUT = max(1, _env_int('DTB_TIMEOUT', 20))
DELAY_MIN = max(0.0, _env_float('DTB_DELAY_MIN', 0.3))
DELAY_MAX = max(DELAY_MIN, _env_float('DTB_DELAY_MAX', 0.8))
REQUIRED_DEPS = {'cryptography': 'cryptography'}
OPTIONAL_DEPS = {}

HERE = SCRIPT_DIR
DEFAULT_STATE = os.path.join(HERE, 'session.local.json')
DEFAULT_INVITE_CODE = '473447'

WELFARE_DETAIL = '/user/fresh/welfare/v2/detail'
WELFARE_TASK = '/user/fresh/welfare/v2/task'
PARTNER_ENDPOINT = '/user/platform/lucky/money'
VIP_CENTER = '/member/vip/center'
VIP_CARD = '/member/vip/card'
VIP_HANDLE = '/member/vip/handle'
SIGN_CALENDAR = '/member/vip/sign/calendar'
SIGN_CLAIM = '/member/vip/sign/claim'
INVITE_BIND = '/user/user/invite/binding'
USER_INFO = '/user/info/getInfo'

WELFARE_AUTO = (22, 23, 24)
WELFARE_TITLE = {22: '看视频教程', 23: '看完引导图', 24: '完成答题'}
POINTS_AUTO = ('VIDEO', 'MT_CPS', 'GEAR_TASK_1')


# ---------------------------------------------------------------------------
# 输出原语（遵循脚本编写规范第九节）
# ---------------------------------------------------------------------------

def _detect_width():
    raw = os.getenv('SDJ_WIDTH') or os.getenv('COLUMNS')
    if raw:
        try:
            return max(24, min(120, int(raw)))
        except ValueError:
            pass
    try:
        cols = shutil.get_terminal_size((80, 24)).columns or 80
    except Exception:
        cols = 80
    return max(24, min(120, cols))


WIDTH = _detect_width()


def say(text=''):
    print(' ' + str(text), flush=True)


def paint(text, code):
    if sys.stdout.isatty() and not os.getenv('NO_COLOR'):
        return '\033[{}m{}\033[0m'.format(code, text)
    return text


def _char_width(ch):
    if unicodedata.combining(ch):
        return 0
    return 2 if unicodedata.east_asian_width(ch) in ('W', 'F') else 1


def dwidth(text):
    return sum(_char_width(ch) for ch in str(text))


def cut(text, width):
    limit = int(width)
    if limit <= 0:
        return ''
    out, used = [], 0
    for ch in str(text):
        cw = _char_width(ch)
        if used + cw > limit:
            break
        out.append(ch)
        used += cw
    return ''.join(out)


def fit(text, width):
    s = cut(text, width)
    return s + ' ' * max(0, int(width) - dwidth(s))


def pad(text, width):
    return fit(text, width)


def rule():
    say(paint('─' * max(12, min(WIDTH - 1, 24)), '2'))


def mask_account(value):
    s = re.sub(r'\s+', '', str(value or ''))
    if len(s) >= 11:
        return s[:3] + '****' + s[-4:]
    if len(s) >= 3:
        return s[0] + '*' * (len(s) - 2) + s[-1]
    if len(s) == 2:
        return s[0] + '*'
    return s or ''


def mask_nickname(value):
    s = str(value or '').strip()
    if len(s) >= 3:
        return s[0] + '***' + s[-1]
    if len(s) == 2:
        return s[0] + '*'
    if len(s) == 1:
        return '*'
    return ''


def account_name(info):
    """账号显示名：手机号 > 昵称/会员名/用户名；先脱敏再返回。"""
    info = info or {}
    phone = re.sub(r'\s+', '', str(info.get('phone') or ''))
    if phone:
        return mask_account(phone)
    for key in ('nickName', 'weChatName', 'userName', 'name'):
        value = str(info.get(key) or '').strip()
        if value:
            return mask_nickname(value)
    return ''


# ---------------------------------------------------------------------------
# 依赖自检
# ---------------------------------------------------------------------------

def ensure_deps():
    missing = [mod for mod in REQUIRED_DEPS if importlib.util.find_spec(mod) is None]
    if not missing:
        return True
    for mod in missing:
        pkg = REQUIRED_DEPS[mod]
        say('… 正在安装依赖 {}'.format(pkg))
        ok = False
        for cmd in ([sys.executable, '-m', 'pip', 'install', pkg],
                    [sys.executable, '-m', 'pip', 'install', '--user', pkg]):
            try:
                subprocess.run(cmd, check=True, timeout=180)
            except Exception:
                continue
            if importlib.util.find_spec(mod) is not None:
                ok = True
                break
        if not ok:
            say('✗ 依赖 {} 安装失败，请手动安装后重试'.format(pkg))
            return False
    return True


# ---------------------------------------------------------------------------
# 自更新与公告
# ---------------------------------------------------------------------------

def parse_version(value):
    s = str(value).strip()
    if not re.match(r'^\d+\.\d+\.\d+$', s):
        raise ValueError('非法版本号：{}'.format(s))
    return tuple(int(x) for x in s.split('.'))


def extract_version(text):
    m = VERSION_RE.search(text or '')
    return m.group(1) if m else None


def _cache_bust(url):
    sep = '&' if '?' in url else '?'
    return '{}{}t={}'.format(url, sep, int(time.time() * 1000))


def fetch_text_url(url):
    """轻量文本请求；Range 断点续传，避免半包。"""
    request_url = _cache_bust(url)
    base_headers = {'User-Agent': 'Mozilla/5.0', 'Cache-Control': 'no-cache', 'Accept-Encoding': 'identity'}
    parts, received, expected, last_error = [], 0, None, None
    for attempt in range(15):
        before = received
        headers = dict(base_headers)
        if received:
            headers['Range'] = 'bytes={}-'.format(received)
        req = urllib.request.Request(request_url, headers=headers)
        try:
            with urllib.request.urlopen(req, timeout=TIMEOUT) as resp:
                status = resp.getcode()
                skip = 0
                if status == 200:
                    if received:
                        parts, received = [], 0
                    cl = resp.headers.get('Content-Length')
                    expected = int(cl) if cl and cl.isdigit() else None
                elif status == 206:
                    m = re.match(r'bytes\s+(\d+)-(\d+)/(\d+)', resp.headers.get('Content-Range') or '')
                    if m:
                        start, expected = int(m.group(1)), int(m.group(3))
                        if start > received:
                            raise IOError('续传起点异常：{} > {}'.format(start, received))
                        skip = max(0, received - start)
                while True:
                    chunk = resp.read(65536)
                    if not chunk:
                        break
                    if skip:
                        if len(chunk) <= skip:
                            skip -= len(chunk)
                            continue
                        chunk, skip = chunk[skip:], 0
                    parts.append(chunk)
                    received += len(chunk)
            if expected is None or received >= expected:
                return b''.join(parts).decode('utf-8')
            last_error = IOError('下载不完整：{}/{} 字节'.format(received, expected))
        except urllib.error.HTTPError as e:
            if e.code == 416 and received:
                return b''.join(parts).decode('utf-8')
            last_error = e
        except http.client.IncompleteRead as e:
            if e.partial:
                parts.append(e.partial)
                received += len(e.partial)
            last_error = e
        except Exception as e:
            last_error = e
        if attempt < 14:
            time.sleep(0.2 if received > before else min(2, attempt + 1) * 0.5)
    raise last_error or IOError('下载失败')


def check_update(write=True, force=False):
    say(fit('检查更新：{}'.format(REPO_WEB_URL), WIDTH - 1))
    try:
        remote_registry = json.loads(fetch_text_url(VERSION_URL))
        if not isinstance(remote_registry, dict):
            raise ValueError('version.json 不是对象')
        node = remote_registry.get(SCRIPT_NAME)
        if not isinstance(node, dict):
            raise ValueError('version.json 缺少脚本节点 {}'.format(SCRIPT_NAME))
        remote_version = str(node.get('version', ''))
        remote_url = node.get('url', '')
        remote_tuple, local_tuple = parse_version(remote_version), parse_version(__version__)
    except Exception as e:
        say('✗ 更新源不可用：{}'.format(cut(str(e), WIDTH - 1)))
        return 2

    if remote_tuple <= local_tuple and not force:
        say('✓ 已是最新版本 {}'.format(__version__))
        return 0
    if remote_tuple > local_tuple:
        say('↑ 发现新版本：{} → {}'.format(__version__, remote_version))
    else:
        say('… 强制覆盖：{} → {}'.format(__version__, remote_version))
    if not write:
        say('… 仅检查，不写入（使用 --update 更新）')
        return 0
    if not isinstance(remote_url, str) or not remote_url.startswith(('http://', 'https://')):
        say('✗ 更新源不可用：version.json 的 url 异常')
        return 2

    remote_script, downloaded_version = '', None
    for attempt in range(3):
        try:
            remote_script = fetch_text_url(remote_url)
        except Exception as e:
            say('✗ 更新源不可用：下载失败 {}'.format(cut(str(e), WIDTH - 1)))
            return 2
        downloaded_version = extract_version(remote_script)
        if downloaded_version == remote_version:
            break
        if attempt < 2:
            time.sleep(1.0)
    if downloaded_version != remote_version:
        say('✗ 下载文件版本标记与 version.json 不一致，保留原文件')
        return 1

    tmp_path, bak_path, replaced = SCRIPT_PATH + '.tmp', SCRIPT_PATH + '.bak', False
    try:
        with open(tmp_path, 'w', encoding='utf-8', newline='\n') as f:
            f.write(remote_script)
        shutil.copy2(SCRIPT_PATH, bak_path)
        os.replace(tmp_path, SCRIPT_PATH)
        replaced = True
        mode = stat.S_IMODE(os.stat(SCRIPT_PATH).st_mode)
        os.chmod(SCRIPT_PATH, mode | stat.S_IXUSR | stat.S_IXGRP | stat.S_IXOTH)
        say('✓ 更新完成：{}'.format(remote_version))
        return 0
    except Exception as e:
        if os.path.exists(tmp_path):
            try:
                os.remove(tmp_path)
            except OSError:
                pass
        if replaced and os.path.exists(bak_path):
            try:
                shutil.copy2(bak_path, SCRIPT_PATH)
            except OSError:
                pass
        say('✗ 写入更新失败：{}，已保留原文件'.format(cut(str(e), WIDTH - 1)))
        return 1


def render_notice_line(line):
    s = str(line).strip()
    if not s:
        return ''
    s = re.sub(r'^#{1,6}\s*', '', s)
    s = re.sub(r'^[-*+]\s+', '· ', s)
    s = re.sub(r'\[([^\]]+)\]\(([^)]+)\)', r'\1 (\2)', s)
    return s.replace('**', '').replace('__', '')


def show_notice():
    try:
        obj = json.loads(fetch_text_url(NOTICE_URL))
        if not isinstance(obj, dict):
            return False
        content, version = obj.get('content'), obj.get('version')
        if not isinstance(content, str) or not content.strip() or version in (None, ''):
            return False
        version = str(version)
        try:
            with open(NOTICE_FLAG, 'r', encoding='utf-8') as f:
                if f.read().strip() == version:
                    return False
        except Exception:
            pass
    except Exception:
        return False

    rule()
    say('公告')
    rule()
    last_blank = False
    for raw in content.splitlines():
        line = render_notice_line(raw)
        if not line.strip():
            if not last_blank:
                say('')
            last_blank = True
            continue
        last_blank = False
        say('   ' + cut(line, WIDTH - 5))
    try:
        with open(NOTICE_FLAG, 'w', encoding='utf-8') as f:
            f.write(version)
    except Exception:
        pass
    return True


def polite_sleep():
    if DELAY_MAX > 0:
        time.sleep(random.uniform(DELAY_MIN, DELAY_MAX))


if not ensure_deps():
    sys.exit(1)

from cryptography.hazmat.primitives import serialization  # noqa: E402
from cryptography.hazmat.primitives.asymmetric import padding, rsa  # noqa: E402


APP_ID = 'wx9034707b92b7a418'
CLIENT_VERSION = '2.1.28'
SERVER_PUB_B64 = (
    'MIIBIjANBgkqhkiG9w0BAQEFAAOCAQ8AMIIBCgKCAQEAjFjYVTnbVABs75qyz7jjD0W1gTHXz26aCvH0CkGgw83eDfHfEgwCCdsbKC4ek75M40/'
    'RJGwCTynr3A9eAlPP+HQGSWSFGJz5VU1NnlldEHWsEWwICay/UZTeRYBMMIJYB0Y95yVeQsYt5kbN1ZORaprbsMH73CCQ3X85nIDAk2/fg8PyUZCQTdLkLtDdnUySZ8CQ5uZXA2CI7sv/3wg3fIuJOZ/nj1i6Dwbb2WrRTRXnmqKI0wMeTxFvWMzCKD8IdUsUUc8KobnksAKtCZWZGpb3bxttRf9GRMtelcJNb2cmmFsGixIGsUhifn7k7DVsCNmB99RVPBLEnhMD+TX9awIDAQAB'
)
UA_POOL = [
    'Mozilla/5.0 (Windows NT 10.0; Win64; x64) AppleWebKit/537.36 (KHTML, like Gecko) Chrome/144.0.0.0 Safari/537.36 MicroMessenger/7.0.20.1781(0x6700143B) NetType/WIFI MiniProgramEnv/Windows WindowsWechat/WMPF WindowsWechat(0x63090a13) XWEB/26318',
    'Mozilla/5.0 (Windows NT 10.0; Win64; x64) AppleWebKit/537.36 (KHTML, like Gecko) Chrome/142.0.0.0 Safari/537.36 MicroMessenger/7.0.20.1781(0x6700143B) NetType/WIFI MiniProgramEnv/Windows WindowsWechat/WMPF WindowsWechat(0x63090a13) XWEB/25931',
    'Mozilla/5.0 (Windows NT 10.0; Win64; x64) AppleWebKit/537.36 (KHTML, like Gecko) Chrome/140.0.0.0 Safari/537.36 MicroMessenger/7.0.20.1781(0x6700143B) NetType/WIFI MiniProgramEnv/Windows WindowsWechat/WMPF WindowsWechat(0x63090a13) XWEB/25558',
]


def randstr(n):
    return ''.join(random.choice(string.ascii_letters + string.digits) for _ in range(n))


def make_keypair():
    private_key = rsa.generate_private_key(public_exponent=65537, key_size=1024)
    pub_pem = private_key.public_key().public_bytes(
        serialization.Encoding.PEM, serialization.PublicFormat.SubjectPublicKeyInfo
    ).decode()
    pub_b64 = ''.join(line for line in pub_pem.splitlines() if not line.startswith('-----'))
    server_pub = serialization.load_der_public_key(base64.b64decode(SERVER_PUB_B64))
    enc_pub = server_pub.encrypt(pub_b64.encode(), padding.PKCS1v15())
    return private_key, base64.b64encode(enc_pub).decode()


def rsa_decrypt(private_key, b64_cipher):
    return private_key.decrypt(base64.b64decode(b64_cipher), padding.PKCS1v15()).decode()


class DtbClient:
    def __init__(self, token, state_path=None):
        self.token = token
        self.state_path = state_path or DEFAULT_STATE
        self.state = {}
        if os.path.exists(self.state_path):
            try:
                with open(self.state_path, encoding='utf-8') as f:
                    self.state = json.load(f)
            except Exception:
                self.state = {}
        if self.state.get('token') and self.state['token'] != token:
            self.state = {'token': token}
        self.state['token'] = token

    def save(self):
        os.makedirs(os.path.dirname(self.state_path), exist_ok=True)
        with open(self.state_path, 'w', encoding='utf-8') as f:
            json.dump(self.state, f, ensure_ascii=False, indent=2)
        try:
            os.chmod(self.state_path, 0o600)
        except Exception:
            pass

    def _raw(self, method, path, params=None, body=None, content_type='application/json', headers=None, timeout=None):
        if timeout is None:
            try:
                timeout = max(1, int(os.getenv('DTB_TIMEOUT', '20') or 20))
            except ValueError:
                timeout = 20
        url = API_BASE + '/' + path.lstrip('/')
        hdrs = {
            'token': self.token,
            'xweb_xhr': '1',
            'timeout': str(int(timeout * 1000)),
            'deviceType': 'WX_APP',
            'random': randstr(12),
            'User-Agent': random.choice(UA_POOL),
            'Content-Type': 'application/x-www-form-urlencoded' if method.upper() == 'GET' else content_type,
            'version': CLIENT_VERSION,
            'Accept': '*/*',
            'Sec-Fetch-Site': 'cross-site',
            'Sec-Fetch-Mode': 'cors',
            'Sec-Fetch-Dest': 'empty',
            'Referer': 'https://servicewechat.com/{}/33/page-frame.html'.format(APP_ID),
            'Accept-Encoding': 'gzip, deflate, br',
            'Accept-Language': 'zh-CN,zh;q=0.9',
        }
        if headers:
            hdrs.update(headers)
        data = None
        path_query = '/' + path.lstrip('/')
        if method.upper() == 'GET':
            if params:
                path_query += '?' + urllib.parse.urlencode(params)
        else:
            if content_type == 'application/json':
                data = json.dumps(body if body is not None else {}, ensure_ascii=False, separators=(',', ':')).encode('utf-8')
            else:
                data = urllib.parse.urlencode(body or {}, doseq=True).encode('utf-8')
            hdrs['Content-Length'] = str(len(data))
        conn = http.client.HTTPSConnection('gateway.shangbangshichiguan.com', 443, timeout=timeout, context=ssl.create_default_context())
        try:
            conn.putrequest(method.upper(), path_query, skip_accept_encoding=True)
            for k, v in hdrs.items():
                conn.putheader(k, v)
            conn.endheaders(data)
            r = conn.getresponse()
            raw = r.read()
            text = raw.decode('utf-8', 'replace')
            try:
                return r.status, json.loads(text)
            except Exception:
                return r.status, {'raw': text[:1000]}
        finally:
            conn.close()

    @staticmethod
    def _clean_params(params):
        out = {}
        for k, v in (params or {}).items():
            if v is None:
                continue
            if isinstance(v, str) and (v.strip() == '' or v.strip('\u3164\ufeff\u202a\u0000\u2800\u180e\u200c\n\u2028\u2029') == ''):
                continue
            out[k] = v
        return out

    @staticmethod
    def _stringify(v):
        if isinstance(v, list):
            cleaned = []
            for item in v:
                if isinstance(item, dict):
                    item = {k: val for k, val in item.items() if val is not None}
                cleaned.append(item)
            return json.dumps(cleaned, ensure_ascii=False, separators=(',', ':'))
        if isinstance(v, bool):
            return 'true' if v else 'false'
        return str(v)

    @classmethod
    def sign(cls, params, secret, timestamp, noncestr, request_uri):
        merged = dict(params or {})
        merged.update({'timestamp': timestamp, 'noncestr': noncestr, 'requestUri': request_uri})
        cleaned = cls._clean_params(merged)
        qs = '&'.join('{}={}'.format(k, cls._stringify(cleaned[k])) for k in sorted(cleaned.keys()))
        return qs, hmac.new(secret.encode(), qs.encode(), hashlib.sha256).hexdigest()

    def handshake(self):
        private_key, rsa_key = make_keypair()
        status, resp = self._raw('POST', '/user/config/system/getSignSecret', body={'rsaKey': rsa_key})
        if resp.get('code') != 200:
            raise RuntimeError('getSignSecret failed: {}'.format(resp))
        data = resp['data']
        sign_version = rsa_decrypt(private_key, data['userReVe'])
        sign_re = rsa_decrypt(private_key, data['userRe'])
        self.state.update({'token': self.token, 'sign_version': sign_version, 'sign_re': sign_re, 'updated_at': int(time.time())})
        self.save()
        return self.state

    def request(self, method, path, params=None, body=None, content_type='application/json', signed=True, use_state=True):
        params = params or {}
        rel = path.lstrip('/')
        if rel.startswith('user/'):
            rel = rel[len('user/'):]
        elif rel.startswith('member/'):
            rel = rel[len('member/'):]
        uri = '/' + rel.lstrip('/')
        headers = {}
        if signed and use_state:
            secret = self.state.get('sign_re')
            sign_version = self.state.get('sign_version')
            if not secret or not sign_version:
                raise RuntimeError('no sign secret; run handshake first')
            ts = int(time.time() * 1000)
            nonce = randstr(16)
            sign_params = dict(params)
            if method.upper() != 'GET' and isinstance(body, dict) and content_type == 'application/json':
                sign_params.update(body)
            qs, signature = self.sign(sign_params, secret, ts, nonce, uri)
            headers.update({'sign-version': sign_version, 'timestamp': str(ts), 'noncestr': nonce, 'signature': signature})
        return self._raw(method, path, params=params if method.upper() == 'GET' else None, body=body, content_type=content_type, headers=headers)


class Runner:
    def __init__(self, args, token, state_path, index=1):
        self.args = args
        self.label = '账号{}'.format(index)
        self.stage = '初始化'
        self.profile = {}
        self.account = ''
        self.c = DtbClient(token, state_path)
        if args.rehandshake or not self.c.state.get('sign_re') or not self.c.state.get('sign_version'):
            self.c.handshake()

    def sanitize(self, value):
        text = str(value or '').replace('\r', ' ').replace('\n', ' ')
        if getattr(self.c, 'token', None):
            text = text.replace(self.c.token, '<TOKEN>')
        return text

    def api(self, method, path, params=None, body=None):
        status, resp = self.c.request(method, path, params=params, body=body)
        if status != 200 or resp.get('code') != 200:
            raise RuntimeError('HTTP {}，业务码 {}：{}'.format(status, resp.get('code'), resp.get('message')))
        return resp.get('data')

    def load_profile(self):
        if not self.profile:
            self.profile = self.api('GET', USER_INFO) or {}
            self.account = account_name(self.profile) or '(1)'
        return self.profile

    # ---------------- 邀请码绑定 ----------------
    def ensure_invite(self):
        code = '' if self.args.no_invite else str(self.args.invite_code or os.environ.get('DTB_INVITE_CODE') or DEFAULT_INVITE_CODE)
        if not code:
            return 'disabled', '', []
        info = self.load_profile()
        existing = info.get('inviteUserId')
        if existing not in (None, 0, '', '0'):
            return 'already_bound', '', []
        if str(info.get('id')) == code:
            return 'self_code', '', []
        if info.get('permitBindingInvite') is False:
            return 'not_allowed', '', []
        if not self.c.state.get('device_id'):
            self.c.state['device_id'] = uuid.uuid4().hex
            self.c.save()
        try:
            self.api('POST', INVITE_BIND, body={
                'inviteId': code,
                'subjectivity': False,
                'deviceId': self.c.state['device_id'],
            })
        except Exception as e:
            return 'failed', '', ['{} 邀请绑定失败：{}'.format(self.account or '(1)', self.sanitize(e))]
        info2 = self.api('GET', USER_INFO) or {}
        if info2.get('inviteUserId') not in (None, 0, '', '0'):
            return 'bound', '已绑定邀请码 {}'.format(code), []
        return 'unconfirmed', '', ['{} 邀请绑定未确认'.format(self.account or '(1)')]

    # ---------------- 新人福利（22/23/24） ----------------
    def welfare_detail(self):
        return self.api('GET', WELFARE_DETAIL) or {}

    @staticmethod
    def welfare_subtasks(detail):
        for task in detail.get('tasks', []):
            if task.get('targetType') == 11:
                return {t.get('targetType'): t for t in task.get('subTasks', [])}
        return {}

    def run_welfare(self, execute):
        detail = self.welfare_detail()
        tasks = self.welfare_subtasks(detail)
        pending = [tasks[tt] for tt in WELFARE_AUTO if tt in tasks and tasks[tt].get('status') == 0]
        errors = []
        if execute:
            for t in pending:
                tt = t.get('targetType')
                try:
                    self.api('POST', WELFARE_TASK, body={'targetType': int(tt)})
                    polite_sleep()
                except Exception as e:
                    errors.append('{} 福利任务 {} 提交失败：{}'.format(self.account or '(1)', tt, self.sanitize(e)))
            detail = self.welfare_detail()
            tasks = self.welfare_subtasks(detail)
        done = [tt for tt in WELFARE_AUTO if tt in tasks and tasks[tt].get('status') != 0]
        todo = [tt for tt in WELFARE_AUTO if tt not in done]
        done_names = [(tasks.get(tt) or {}).get('title') or WELFARE_TITLE[tt] for tt in done]
        todo_names = [(tasks.get(tt) or {}).get('title') or WELFARE_TITLE[tt] for tt in todo]
        if not todo:
            text = '{} 已完成'.format('、'.join(done_names))
        elif not done:
            text = '{} 待完成'.format('、'.join(todo_names))
        else:
            text = '{} 已完成；{} 待完成'.format('、'.join(done_names), '、'.join(todo_names))
        return detail, text, errors

    # ---------------- 会员积分任务 ----------------
    def vip_center(self):
        return self.api('GET', VIP_CENTER) or {}

    def vip_card(self):
        return self.api('POST', VIP_CARD, body={}) or {}

    def vip_handle(self, task_type, action):
        return self.api('POST', VIP_HANDLE, body={'taskType': task_type, 'action': action})

    def sign_calendar(self):
        return self.api('POST', SIGN_CALENDAR, body={'page': 'HOME'}) or {}

    @staticmethod
    def find_task(center, task_type):
        for t in center.get('dailyTaskList', []) + center.get('gearTaskList', []):
            if t.get('taskType') == task_type:
                return t
        return None

    @staticmethod
    def _num(value):
        try:
            n = float(value)
            return int(n) if n.is_integer() else n
        except Exception:
            return 0 if value in (None, '') else value

    @staticmethod
    def _money(value):
        try:
            return '{:.2f}'.format(float(value or 0))
        except Exception:
            return '0.00'

    @staticmethod
    def new_user_withdraw_tip(profile, detail):
        """新用户新手任务达标时提示去小程序提现；非新用户直接返回空。"""
        if not (profile or {}).get('newUser'):
            return ''
        task11 = next((t for t in (detail or {}).get('tasks', []) if t.get('targetType') == 11), None)
        if not task11 or task11.get('status') not in (1, 4):
            return ''
        amount = task11.get('group2WechatAmount')
        if amount in (None, '', 0, 0.0):
            return ''
        try:
            amount = float(amount)
        except Exception:
            return ''
        return '提现提示：新手任务奖励 {:.2f} 元已达标，请到点团帮小程序「新人福利」页手动提现'.format(amount)

    def run_points(self, execute):
        errors = []
        center = self.vip_center()
        if not execute:
            card = self.vip_card()
            cal = self.sign_calendar()
            return self._points_report(center, card, cal, errors)

        allow_partner = not self.args.skip_partner

        # 1) 激励视频
        for _ in range(10):
            center = self.vip_center()
            video = self.find_task(center, 'VIDEO')
            if not video:
                break
            try:
                if video.get('status') == 2:
                    self.vip_handle('VIDEO', 'CLAIM_TASK')
                    polite_sleep()
                    continue
                if video.get('status') == 1 and int(video.get('completeNum') or 0) < int(video.get('completeNumLimit') or 0):
                    self.vip_handle('VIDEO', 'COMPLETE_TASK')
                    polite_sleep()
                    continue
            except Exception as e:
                errors.append('{} 激励视频任务失败：{}'.format(self.account or '(1)', self.sanitize(e)))
            break

        # 2) 美团红包任务
        center = self.vip_center()
        mt = self.find_task(center, 'MT_CPS')
        if mt:
            if mt.get('status') == 1 and allow_partner:
                try:
                    self.api('GET', PARTNER_ENDPOINT, params={'platformType': 'MEI_TUAN'})
                    polite_sleep()
                    self.vip_handle('MT_CPS', 'COMPLETE_TASK')
                    polite_sleep()
                except Exception as e:
                    errors.append('{} 美团红包任务失败：{}'.format(self.account or '(1)', self.sanitize(e)))
            center = self.vip_center()
            mt = self.find_task(center, 'MT_CPS')
            if mt and mt.get('status') == 2:
                try:
                    self.vip_handle('MT_CPS', 'CLAIM_TASK')
                    polite_sleep()
                except Exception as e:
                    errors.append('{} 美团红包领奖失败：{}'.format(self.account or '(1)', self.sanitize(e)))

        # 3) 已解锁自动积分任务奖励
        for _ in range(10):
            center = self.vip_center()
            claimable = [t for t in center.get('dailyTaskList', []) + center.get('gearTaskList', [])
                         if t.get('taskType') in POINTS_AUTO and t.get('status') == 2]
            if not claimable:
                break
            progressed = False
            for t in claimable:
                try:
                    self.vip_handle(t.get('taskType'), 'CLAIM_TASK')
                    polite_sleep()
                    progressed = True
                except Exception as e:
                    errors.append('{} {} 领奖失败：{}'.format(self.account or '(1)', t.get('taskType'), self.sanitize(e)))
            if not progressed:
                break

        # 4) 签到红包
        cal = self.sign_calendar()
        for day in cal.get('dayList', []):
            if day.get('status') == 'CLAIMABLE' and day.get('signId') is not None:
                try:
                    self.api('POST', SIGN_CLAIM, body={'signId': day.get('signId')})
                    polite_sleep()
                except Exception as e:
                    errors.append('{} 签到红包领取失败：{}'.format(self.account or '(1)', self.sanitize(e)))

        center = self.vip_center()
        card = self.vip_card()
        cal = self.sign_calendar()
        return self._points_report(center, card, cal, errors)

    def _points_report(self, center, card, cal, errors):
        video = self.find_task(center, 'VIDEO') or {}
        mt = self.find_task(center, 'MT_CPS') or {}
        gear1 = self.find_task(center, 'GEAR_TASK_1') or {}
        progress_lines = []

        v_done = int(video.get('completeNum') or 0)
        v_limit = int(video.get('completeNumLimit') or 0)
        if video.get('status') == 3:
            progress_lines.append('观看激励视频：已完成 {}/{} 次'.format(v_done, v_limit))
        elif video.get('status') == 2:
            progress_lines.append('观看激励视频：已完成 {}/{} 次，奖励待领取'.format(v_done, v_limit))
        elif video:
            progress_lines.append('观看激励视频：待完成 {}/{} 次'.format(v_done, v_limit))
        else:
            progress_lines.append('观看激励视频：无此任务')

        m_done = int(mt.get('completeNum') or 0)
        m_limit = int(mt.get('completeNumLimit') or 0)
        if mt.get('status') == 3:
            progress_lines.append('领取美团红包：已完成 {}/{} 次'.format(m_done, m_limit))
        elif mt.get('status') == 2:
            progress_lines.append('领取美团红包：已完成 {}/{} 次，奖励待领取'.format(m_done, m_limit))
        elif mt and self.args.skip_partner:
            progress_lines.append('领取美团红包：已跳过')
        elif mt:
            progress_lines.append('领取美团红包：待完成 {}/{} 次'.format(m_done, m_limit))
        else:
            progress_lines.append('领取美团红包：无此任务')

        if gear1.get('status') == 3:
            progress_lines.append('中级档额外奖励：已领取')
        elif gear1.get('status') == 2:
            progress_lines.append('中级档额外奖励：已完成，奖励待领取')
        else:
            progress_lines.append('中级档额外奖励：未解锁')

        today = next((d for d in cal.get('dayList', []) if d.get('today')), None) or {}
        if cal.get('todaySigned') and today.get('status') == 'CLAIMED':
            sign_text = '已签到，红包 {} 元'.format(today.get('redPacketAmount') or 0)
        elif cal.get('todaySigned') and today.get('status') == 'CLAIMABLE':
            sign_text = '已签到，奖励待领取'
        else:
            sign_text = '今日未签到'
        return center, card, cal, progress_lines, sign_text, errors

    def run_account(self, execute):
        errors = []
        before_info = self.load_profile()
        before_card = self.vip_card()
        before_balance = self._num(before_info.get('balance'))
        before_invite = self._num(before_info.get('inviteBalance'))

        invite_text = ''

        self.stage = '新人福利'
        try:
            welfare_detail, welfare_text, errs = self.run_welfare(execute)
            errors.extend(errs)
        except Exception as e:
            welfare_detail = {}
            welfare_text = '检查失败'
            errors.append('{} 新人福利失败：{}'.format(self.account or '(1)', self.sanitize(e)))

        self.stage = '积分任务'
        try:
            _, after_card, _, progress_lines, sign_text, errs = self.run_points(execute)
            errors.extend(errs)
        except Exception as e:
            after_card = before_card
            progress_lines = ['检查失败']
            sign_text = '检查失败'
            errors.append('{} 积分任务失败：{}'.format(self.account or '(1)', self.sanitize(e)))

        try:
            after_info = self.api('GET', USER_INFO) or {}
            self.profile = after_info
            self.account = account_name(after_info) or self.account or '(1)'
        except Exception:
            after_info = before_info
        after_balance = self._num(after_info.get('balance'))
        after_invite = self._num(after_info.get('inviteBalance'))
        withdraw_tip = self.new_user_withdraw_tip(after_info, welfare_detail)
        if not withdraw_tip and after_info.get('newUser'):
            try:
                reward_info = self.api('GET', '/user/fresh/task/freshWeChatReward') or {}
                if reward_info.get('permitReceive'):
                    withdraw_tip = '提现提示：微信现金奖励已可领取，请到点团帮小程序手动领取'
            except Exception:
                pass
        before_total = self._num(float(before_balance or 0) + float(before_invite or 0))
        after_total = self._num(float(after_balance or 0) + float(after_invite or 0))
        before_points = self._num(before_card.get('integralScore'))
        after_points = self._num(after_card.get('integralScore'))
        before_growth = self._num(before_card.get('vipGrowthScore'))
        after_growth = self._num(after_card.get('vipGrowthScore'))
        points_delta = self._num((float(after_points or 0) - float(before_points or 0)))

        ok = not errors
        head = '✓' if ok else '✗'
        say('{} {} {}：{}'.format(head, self.label, self.account or '(1)', '运行完成' if ok else '部分失败'))
        detail_lines = []
        if invite_text:
            detail_lines.append('邀请：' + invite_text)
        detail_lines.extend((
            '任务：' + welfare_text,
            '积分：当前 {} 积分，本次 +{} 积分'.format(after_points, points_delta),
            '积分任务：',
        ))
        for line in detail_lines:
            say('   · ' + cut(line, max(10, WIDTH - 6)))
        for line in progress_lines:
            say('     ' + cut(line, max(10, WIDTH - 8)))
        tail_lines = [
            '我的收益：{} 元（余额 {} 元，邀请收益 {} 元）'.format(
                self._money(after_total), self._money(after_balance), self._money(after_invite)),
            '签到：' + sign_text,
        ]
        if withdraw_tip:
            tail_lines.append(withdraw_tip)
        for line in tail_lines:
            say('   · ' + cut(line, max(10, WIDTH - 6)))
        for err in errors[:2]:
            say('   ! ' + cut(err, max(10, WIDTH - 6)))

        return {
            'ok': ok,
            'label': self.label,
            'account': self.account or '(1)',
            'before_points': before_points,
            'after_points': after_points,
            'before_growth': before_growth,
            'after_growth': after_growth,
            'before_balance': before_balance,
            'after_balance': after_balance,
            'before_invite': before_invite,
            'after_invite': after_invite,
            'before_total': before_total,
            'after_total': after_total,
            'withdraw_tip': withdraw_tip,
            'errors': errors,
        }


def print_summary(results, elapsed):
    rule()
    say('执行汇总（用时 {:.1f} 秒）'.format(elapsed))
    good = sum(1 for r in results if r.get('ok'))
    bad = len(results) - good
    if WIDTH >= 60:
        widths = (20, 6, 12, 12, 14)
        say('{} {} {} {} {}'.format(
            fit('账号', widths[0]), fit('状态', widths[1]),
            fit('积分', widths[2]), fit('成长值', widths[3]), fit('我的收益', widths[4])))
        for r in results:
            say('{} {} {} {} {}'.format(
                fit('{} {}'.format(r.get('label', '账号1'), r.get('account', '(1)')), widths[0]),
                fit('成功' if r.get('ok') else '失败', widths[1]),
                fit('{} → {}'.format(r.get('before_points', 0), r.get('after_points', 0)), widths[2]),
                fit('{} → {}'.format(r.get('before_growth', 0), r.get('after_growth', 0)), widths[3]),
                fit('{:.2f} → {:.2f}'.format(float(r.get('before_total', 0) or 0), float(r.get('after_total', 0) or 0)), widths[4])))
    else:
        for r in results:
            say('{} {}｜{}'.format(r.get('label', '账号1'), r.get('account', '(1)'), '成功' if r.get('ok') else '失败'))
            say('   积分：{} → {}｜成长：{} → {}'.format(
                r.get('before_points', 0), r.get('after_points', 0),
                r.get('before_growth', 0), r.get('after_growth', 0)))
            say('   我的收益：{:.2f} → {:.2f} 元'.format(
                float(r.get('before_total', 0) or 0), float(r.get('after_total', 0) or 0)))
    say('成功 {} 个，失败 {} 个'.format(good, bad))
    if bad:
        say('失败原因：')
        for r in results:
            if not r.get('ok'):
                for err in (r.get('errors') or ['未知错误'])[:2]:
                    say('   ! ' + cut(err, max(10, WIDTH - 6)))
    return good, bad


def parse_tokens(args):
    """读取令牌列表，支持 @ 与 # 分割；未配置时回退 --state 文件中的 token。"""
    raw = args.token or ''
    out, seen = [], set()
    for part in raw.replace('#', '@').split('@'):
        token = part.strip().strip('"').strip("'")
        if token and token not in seen:
            seen.add(token)
            out.append(token)
    if not out:
        state_path = args.state or DEFAULT_STATE
        try:
            token = json.load(open(state_path, encoding='utf-8')).get('token')
        except Exception:
            token = None
        if token:
            out.append(token)
    return out


def state_path_for(args, token, index, total):
    if total == 1:
        return args.state or DEFAULT_STATE
    base_dir = os.path.dirname(os.path.abspath(args.state or DEFAULT_STATE))
    key = hashlib.sha256(token.encode('utf-8')).hexdigest()[:12]
    return os.path.join(base_dir, 'session_{}.local.json'.format(key))


# =====================================================================
#  ★ 咱们风格的主流程：dtb_gpt 变量 / 战报推送
# =====================================================================
_D = os.path.dirname(os.path.abspath(__file__))
STATE_FILE = os.path.join(_D, 'dtb_session.json')


def parse_dtb_gpt():
    """dtb_gpt 变量：备注#token（多账号用 & 或换行分隔）"""
    raw = (os.environ.get('dtb_gpt') or '').strip()
    out = []
    for line in raw.replace('\r', '').split('\n'):
        for part in line.split('&'):
            part = part.strip()
            if not part:
                continue
            if '#' in part:
                name, tok = part.split('#', 1)
                name = name.strip() or '账号%d' % (len(out) + 1); tok = tok.strip()
            else:
                name, tok = '账号%d' % (len(out) + 1), part
            if tok:
                out.append((name, tok))
    return out


def push_text(title, content):
    """推送：QYWX_KEY 企微机器人 → 同目录 notify.py → 只打印"""
    import urllib.request
    key = os.environ.get('QYWX_KEY', '').strip()
    if key:
        try:
            url = key if key.startswith('http') else 'https://qyapi.weixin.qq.com/cgi-bin/webhook/send?key=' + key
            data = json.dumps({'msgtype': 'text', 'text': {'content': ('【%s】\n%s' % (title, content))[:1990]}}).encode('utf-8')
            req = urllib.request.Request(url, data=data, headers={'Content-Type': 'application/json'})
            r = urllib.request.urlopen(req, timeout=15).read().decode('utf-8', 'ignore')
            if '"errcode":0' in r or '"errcode": 0' in r:
                return True
        except Exception as e:
            print('企微推送失败', e)
    for cand in (os.path.join(_D, 'notify.py'),):
        if os.path.exists(cand):
            try:
                sys.path.insert(0, _D)
                import notify as _n
                _n.send(title, content); return True
            except Exception:
                pass
    print('\n📣 ' + title + '\n' + content)
    return False


class _Args(object):
    execute = False
    rehandshake = False
    skip_partner = False


def run_one(name, token, execute, state_path):
    """跑一个账号；返回 dict（ok/明细/错误）。"""
    args = _Args(); args.execute = execute
    res = {'name': name, 'ok': False, 'err': '', 'lines': [], 'stats': None}
    try:
        runner = Runner(args, token, state_path, 1)
        info = runner.load_profile()
        # 本次开始前的快照
        before_card = runner.vip_card()
        before_points = runner._num(before_card.get('integralScore'))
        before_growth = runner._num(before_card.get('vipGrowthScore'))
        before_info = dict(info or {})
        before_balance = Runner._num(before_info.get('balance'))

        welfare_detail, welfare_text, errs = runner.run_welfare(execute)
        center, after_card, cal, progress_lines, sign_text, errs2 = runner.run_points(execute)
        errors = list(errs) + list(errs2)

        after_info = runner.api('GET', USER_INFO) or before_info
        after_points = Runner._num(after_card.get('integralScore'))
        after_growth = Runner._num(after_card.get('vipGrowthScore'))
        after_balance = Runner._num(after_info.get('balance'))
        delta = (float(after_points or 0) - float(before_points or 0))

        done = []
        for line in progress_lines:
            done.append(line)
        res['lines'] = [
            '· 任务：' + welfare_text,
            '· 积分：%s → %s（今日 +%s）' % (before_points, after_points, int(delta) if delta == int(delta) else delta),
            '· 成长值：%s → %s' % (before_growth, after_growth),
        ] + ['  ' + x for x in done] + [
            '· 签到：' + sign_text,
            '· 余额：%.2f 元' % float(after_balance or 0),
        ]
        res['ok'] = not errors
        res['err'] = '；'.join(errors[:2])
        res['stats'] = {
            'before_points': before_points, 'after_points': after_points,
            'delta': delta, 'before_growth': before_growth, 'after_growth': after_growth,
            'before_balance': before_balance, 'after_balance': after_balance,
            'nickname': info.get('nickName') or '', 'phone': info.get('phone') or '',
        }
    except Exception as e:
        res['err'] = str(e)
    return res


def cmd_status(args, tokens, state_path):
    print('点团帮 · 状态检查')
    for name, token in tokens:
        try:
            r = Runner(_Args(), token, state_path, 1)
            center = r.vip_center(); card = r.vip_card(); cal = r.sign_calendar()
            info = r.load_profile()
            print('  ▶ %s (%s) 积分 %s 成长 %s' % (name, (info.get('nickName') or '')[:18], card.get('integralScore'), card.get('vipGrowthScore')))
            for t in center.get('dailyTaskList', []) + center.get('gearTaskList', []):
                st = {1: '待完成', 2: '可领取', 3: '已完成'}.get(t.get('status'), str(t.get('status')))
                print('     - %-10s %s  %s/%s  %s' % (t.get('name'), st, t.get('completeNum'), t.get('completeNumLimit'), t.get('buttonText') or ''))
        except Exception as e:
            print('  ❌ %s %s' % (name, e))


def main():
    mode = (sys.argv[1] if len(sys.argv) > 1 else '').strip().lower()
    tokens = parse_dtb_gpt()
    if not tokens:
        print('❌ 未配置变量 dtb_gpt，格式: 备注#token  （多账号用 & 或换行）')
        return
    print('=' * 56)
    print('🛍 点团帮 自动任务（福利 / 视频 / 美团红包 / 档位 / 签到）')
    print('=' * 56)
    print('📧 共 %d 个账号' % len(tokens))

    if mode == 'status':
        return cmd_status(None, tokens, STATE_FILE)

    results = []
    for i, (name, token) in enumerate(tokens):
        print('▶ [%d/%d] %s' % (i + 1, len(tokens), name))
        r = run_one(name, token, execute=(mode in ('', 'run', 'exec', 'execute')), state_path=STATE_FILE)
        for line in r['lines']:
            print('   ' + line)
        if r['err']:
            print('   ⚠️ ' + r['err'])
        print('   ' + ('✅ 完成' if r['ok'] else '⚠️ 部分失败'))
        results.append(r)

    ok = sum(1 for r in results if r['ok'])
    lines = ['🧩 点团帮 · 今日战报  ' + time.strftime('%Y-%m-%d %H:%M')]
    for r in results:
        s = r.get('stats') or {}
        lines.append('📍 %s（%s）' % (r['name'], s.get('nickname', '')))
        lines.extend(r['lines'])
        if r['err']:
            lines.append('  ⚠️ ' + r['err'][:80])
    lines.append('━━━━━━━━━━━━')
    lines.append('✅ 成功 %d / %d 个账号' % (ok, len(results)))
    txt = '\n'.join(lines)
    print('\n' + txt)
    push_text('点团帮任务', txt)


if __name__ == '__main__':
    try:
        main()
    except KeyboardInterrupt:
        print('… 已手动中断')
        sys.exit(130)
