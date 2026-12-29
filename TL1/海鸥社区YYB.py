#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""
海鸥（Hollister 微信小程序）· 社区点赞领海鸥币

只做社区点赞 每个 +3 海鸥币

环境变量：
  yyb_gpt  http://host:port#ref （前面也可加备注）
       例：http://192.68.0.1:18000#1
       多账号换行/& 多账号）
       
  HCO_MAX_LIKE       每次最多点赞数（默认按 6）
  QYWX_KEY           企微机器人（可选，跑完推送）
  HCO_DRYRUN=1       只查不点

定时
   cron: 30 9 * * *

 token有效期三天，默认读取缓存，失效yyb重新取码

"""
import os, sys, json, time, random, traceback
from datetime import datetime
from pathlib import Path
import requests

API = "https://api.hollisterco.cn/graphql/"
UA = ("Mozilla/5.0 (iPhone; CPU iPhone OS 16_3 like Mac OS X) AppleWebKit/605.1.15 "
      "(KHTML, like Gecko) Mobile/15E148 MicroMessenger/8.0.40 NetType/WIFI Language/zh_CN")
TOKEN_CACHE = "./hco_token_cache.json"
YYB_GO_URL = (os.environ.get("YYB_GO_URL") or "").strip().rstrip("/")
# 海鸥（Hollister）微信小程序 appid —— 从 12-29 抓包的 Referer
# servicewechat.com/wx3594aefaec506843/278/page-frame.html 里拿到
HCO_APPID = (os.environ.get("HCO_APPID") or "wx3594aefaec506843").strip()


HCO_STR = (os.environ.get("yyb_gpt") or os.environ.get("YYB_GPT")
           or os.environ.get("hco_gpt") or "").strip()
MAX_LIKE = int(os.environ.get("HCO_MAX_LIKE") or 0)
DRYRUN = os.environ.get("HCO_DRYRUN") == "1"

_CUR = {"tag": ""}
_RESULTS = []


def log(msg):
    ts = datetime.now().strftime("%H:%M:%S")
    print(f"[{ts}][{_CUR['tag']}] {msg}" if _CUR["tag"] else f"[{ts}] {msg}", flush=True)


def mask(s, h=4, t=4):
    s = str(s or "")
    return s if len(s) <= h + t else s[:h] + "***" + s[-t:]


# ---------------------------------------------------------------- 缓存
def read_cache():
    p = Path(TOKEN_CACHE)
    try:
        return json.loads(p.read_text("utf-8")) if p.exists() else {}
    except Exception:
        return {}


def save_token(ref, token, mobile=""):
    c = read_cache()
    c[ref] = {"token": token, "mobile": mobile,
              "updatedAt": datetime.now().strftime("%Y-%m-%d %H:%M:%S")}
    try:
        Path(TOKEN_CACHE).write_text(json.dumps(c, ensure_ascii=False, indent=2), "utf-8")
    except Exception as e:
        log(f"⚠️ 缓存写入失败 {e}")


def cached_token(ref):
    return (read_cache().get(ref) or {}).get("token", "")


# ---------------------------------------------------------------- GraphQL
def gql(token, op, query, variables=None, timeout=20):
    """发 GraphQL 请求；返回 (ok, data_or_error)
    ok=False 且 err 含「凭证」/401 → token 失效"""
    try:
        r = requests.post(
            API + op,
            headers={"content-type": "application/json", "token": token or "",
                     "user-agent": UA},
            json={"operationName": op, "variables": variables or {}, "query": query},
            timeout=timeout,
        )
    except Exception as e:
        return False, f"网络异常 {e}"
    if r.status_code == 401:
        return False, "TOKEN_INVALID(401)"
    try:
        j = r.json()
    except Exception:
        return False, f"非 JSON 响应 HTTP {r.status_code}"
    if j.get("errors"):
        msg = (j["errors"][0] or {}).get("message") or ""
        code = (j["errors"][0] or {}).get("code") or ""
        if "凭证" in msg or "token" in msg.lower() or code == "00510104":
            return False, f"TOKEN_INVALID({msg})"
        return False, f"{msg} {code}"
    return True, (j.get("data") or {})


Q_MEMBER = """query crmMemberInfo {
  customer { crmMemberInfoSimple { point levelName mobile } __typename }
}"""

Q_TASK = """query rewardTaskActivity($arg: TaskActivityInput!) {
  rewardTaskActivity(arg: $arg) {
    code title description type subType
    activity { id completed limit __typename }
    __typename
  }
}"""

Q_SEARCH = """query postCardSearch($pageInput: PostCardPageInput!) {
  postCard {
    postCardSearch(pageInput: $pageInput) {
      total
      postCardDetailList { id accountNo accountName likeCount currentUserLike __typename }
      __typename
    }
    __typename
  }
}"""

Q_UPVOTE = """query upvotePost($input: PostUpvoteInput!) {
  postCard {
    upvotePost2(input: $input) { status rewardType point name __typename }
    __typename
  }
}"""

Q_LOGIN = """mutation userLogin($input: UserLoginInput!) {
  userLogin(userLoginInput: $input) {
    token
    customer { openId unionId isVisitor mobile __typename }
    __typename
  }
}"""


def get_member(token):
    """校验 token 并读会员信息 → (ok, dict|err)"""
    ok, d = gql(token, "crmMemberInfo", Q_MEMBER)
    if not ok:
        return False, d
    m = ((d.get("customer") or {}).get("crmMemberInfoSimple") or {})
    return True, {"point": m.get("point"), "level": m.get("levelName"),
                  "mobile": m.get("mobile")}


def get_task_progress(token):
    """点赞任务进度 → (completed, limit)"""
    ok, d = gql(token, "rewardTaskActivity", Q_TASK,
                {"arg": {"page": "taskList", "subType": "postUpvote"}})
    if not ok:
        return None
    for t in d.get("rewardTaskActivity") or []:
        if t.get("subType") == "postUpvote" or t.get("code") == "dianzan":
            acts = t.get("activity") or []
            if acts:
                return int(acts[0].get("completed") or 0), int(acts[0].get("limit") or 0)
    return None


def search_posts(token, offset=0, size=12):
    ok, d = gql(token, "postCardSearch", Q_SEARCH, {"pageInput": {
        "needTotalElements": True, "offset": offset, "size": size, "sortType": 0,
        "postCardStatus": "ENABLE", "activityCodes": [], "labelIds": [],
        "keyword": None, "timeEnum": None, "productNo": None}})
    if not ok:
        return [], d
    lst = (((d.get("postCard") or {}).get("postCardSearch") or {})
           .get("postCardDetailList") or [])
    return lst, ""


def upvote(token, post_id, creator_no):
    ok, d = gql(token, "upvotePost", Q_UPVOTE, {"input": {
        "postId": int(post_id), "postCreatorAccountNo": str(creator_no),
        "postUpvote": "UPVOTE"}})
    if not ok:
        return False, d
    up = ((d.get("postCard") or {}).get("upvotePost2") or {})
    return True, up


# ---------------------------------------------------------------- YYB
def yyb_code(ref, base):
    """YYB 取微信 code。返回 (code, err_msg)
    兼容结构：{"code":0,"data":{"result":{"code":"0a1..."}}} / {"result":{"code":...}} / 顶层 code"""
    base = (base or YYB_GO_URL).rstrip("/")
    if not HCO_APPID:
        return None, "未配置 HCO_APPID（海鸥小程序 appid）"
    try:
        r = requests.post(f"{base}/wxapp/getCode",
                          json={"app_id": HCO_APPID, "ref": ref},
                          headers={"Content-Type": "application/json"}, timeout=20)
    except Exception as e:
        return None, f"YYB 连接异常 {str(e)[:100]}"
    body = (r.text or "")[:300]
    if r.status_code != 200:
        return None, f"YYB HTTP {r.status_code}: {body}"
    try:
        j = r.json()
    except Exception:
        return None, f"YYB 非 JSON: {body}"

    # 业务错误（code 是数字非 0）
    bc = j.get("code")
    if isinstance(bc, int) and bc not in (0,):
        return None, f"YYB 返回失败 code={bc} msg={j.get('msg') or body}"

    def pick(o):
        """按常见路径取微信 code（16+ 字符字符串）"""
        cands = []
        def add(v):
            if isinstance(v, str) and len(v) > 12:
                cands.append(v)
        if isinstance(o, dict):
            for key in ("result", "data"):
                sub = o.get(key)
                if isinstance(sub, dict):
                    add(sub.get("code"))
                    for k2 in ("result", "data"):
                        s2 = sub.get(k2)
                        if isinstance(s2, dict):
                            add(s2.get("code"))
            add(o.get("code")) if isinstance(o.get("code"), str) else None
        return cands[0] if cands else None

    code = pick(j)
    if code:
        return code, ""
    # 兜底：深度遍历（跳过数字 0 这类业务码）
    def deep(o, d=0):
        if d > 6 or o is None:
            return None
        if isinstance(o, dict):
            for k, v in o.items():
                if k == "code":
                    if isinstance(v, str) and len(v) > 12:
                        return v
                    continue
                r2 = deep(v, d + 1)
                if r2:
                    return r2
        elif isinstance(o, list):
            for v in o:
                r2 = deep(v, d + 1)
                if r2:
                    return r2
        return None
    c2 = deep(j)
    if c2:
        return c2, ""
    return None, f"YYB 未返回 code: {json.dumps(j, ensure_ascii=False)[:200]}"




def login_by_code(code):
    """wx code → token"""
    ok, d = gql("", "userLogin", Q_LOGIN, {"input": {
        "loginType": "THIRDPARTY_LOGIN",
        "thirdPartyLoginInput": {"authCode": code, "thirdPartType": "WX_MINI"}}})
    if not ok:
        return None, d
    u = d.get("userLogin") or {}
    if not u.get("token"):
        c = u.get("customer") or {}
        return None, f"需要绑定手机号（openid={mask(c.get('openId',''),6,4)}），请先在 App 里登录一次"
    return u.get("token"), (u.get("customer") or {})


class TokenInvalid(Exception):
    pass


# ---------------------------------------------------------------- 主流程
def run_account(note, ref, base="", token=""):
    _CUR["tag"] = note or ref
    log("================" + " 开始 " + "================")

    token = token or cached_token(ref)
    member = None
    if token:
        ok, info = get_member(token)
        if ok:
            member = info
            log(f"🍪 缓存 token 有效 ｜ 海鸥币 {info['point']} ｜ {info['level']}")
        else:
            log(f"🍪 token 失效（{info}）→ 走 YYB 取码")
            token = ""

    if not token:
        if not ref.isdigit():   # 直接给的是 token
            token, member = ref, None
            ok, info = get_member(token)
            if not ok:
                log(f"❌ token 无效：{info}")
                _RESULTS.append({"note": _CUR["tag"], "ok": False, "why": info})
                return
            member = info
            log(f"🔑 token 有效 ｜ 海鸥币 {info['point']}")
        else:
            code, err = yyb_code(ref, base)
            if not code:
                log(f"❌ YYB 取码失败：{err}")
                _RESULTS.append({"note": _CUR["tag"], "ok": False, "why": "取码失败"})
                return
            log(f"🎫 取码 {mask(code,6,6)}")
            token, cust = login_by_code(code)
            if not token:
                log(f"❌ 登录失败：{cust}")
                _RESULTS.append({"note": _CUR["tag"], "ok": False, "why": "登录失败"})
                return
            save_token(ref, token, (cust or {}).get("mobile") or "")
            log(f"🔑 登录成功 {mask((cust or {}).get('mobile',''),3,4)}")
            ok, info = get_member(token)
            member = info if ok else {}
            if ok:
                log(f"💰 海鸥币 {info['point']}")

    point0 = (member or {}).get("point")

    # 任务进度
    prog = get_task_progress(token)
    if prog:
        done, limit = prog
        log(f"📋 点赞任务进度 {done}/{limit}")
    else:
        done, limit = 0, MAX_LIKE or 6
    left = max(0, (limit or 6) - (done or 0))
    if MAX_LIKE:
        left = min(left, MAX_LIKE)
    if left <= 0:
        log("📋 今日点赞已达上限，跳过")
        _RESULTS.append({"note": _CUR["tag"], "ok": True, "point0": point0,
                         "point1": point0, "liked": 0, "limit": limit})
        return

    log(f"👍 开始点赞（剩余 {left} 次）")
    liked, gained = 0, 0
    posts, err = search_posts(token)
    if not posts:
        log(f"❌ 取帖子失败：{err}")
    tried = set()
    offset = 0
    while liked < left and offset < 60:
        if not posts:
            break
        for p in posts:
            if liked >= left:
                break
            pid = p.get("id")
            if not pid or pid in tried or p.get("currentUserLike"):
                continue
            tried.add(pid)
            if DRYRUN:
                log(f"   [dry] 会点赞 {pid}")
                liked += 1
                continue
            ok, up = upvote(token, pid, p.get("accountNo"))
            if ok and str(up.get("status")) == "1":
                pts = int(up.get("point") or 0)
                liked += 1
                gained += pts
                log(f"   ✅ {p.get('accountName') or pid} +{pts}")
            elif ok:
                log(f"   ⚠️ {p.get('accountName') or pid} 未计分（status={up.get('status')}）")
            else:
                log(f"   ❌ {p.get('accountName') or pid} 失败：{up}")
                if "TOKEN_INVALID" in str(up):
                    raise TokenInvalid(up)
            time.sleep(random.uniform(1.2, 2.6))
        offset += 12
        if liked < left:
            posts, _ = search_posts(token, offset=offset)

    ok, info = get_member(token)
    point1 = info.get("point") if ok else None
    gained = (point1 - point0) if (point1 is not None and point0 is not None) else gained
    log(f"💰 海鸥币 {point0} → {point1}（+{gained}）｜ 点赞 {liked} 次")
    _RESULTS.append({"note": _CUR["tag"], "ok": True, "point0": point0,
                     "point1": point1, "gain": gained, "liked": liked, "limit": limit})


def parse_accounts(raw):
    """备注#http://host:port#ref   或   备注#<token>"""
    out = []
    for line in raw.replace("\r", "\n").split("\n"):
        for part in line.split("&"):
            p = part.strip()
            if not p:
                continue
            note, base, ref = "", "", p
            if "#" in p:
                head, _, rest = p.partition("#")
                if "://" not in head and "eyJ" not in head:
                    note, p = head.strip(), rest.strip()
            if "://" in p:                      # base#ref
                base, _, ref = p.partition("#")
                base, ref = base.strip().rstrip("/"), ref.strip()
            else:
                ref = p
            if ref:
                out.append((note, base, ref))
    return out


def report():
    if not _RESULTS:
        return
    lines = ["海鸥社区点赞", ""]
    for r in _RESULTS:
        if not r.get("ok"):
            lines.append(f"❌ {r['note']}：{r.get('why')}")
        else:
            lines.append(f"✅ {r['note']}：点赞{r.get('liked',0)}次（上限{r.get('limit')}）"
                         f" ｜ 海鸥币 {r.get('point0')}→{r.get('point1')}（+{r.get('gain',0)}）")
    txt = "\n".join(lines)
    print("\n" + "-" * 30)
    print(txt)
    key = (os.environ.get("QYWX_KEY") or "").strip()
    if key and not DRYRUN:
        try:
            url = key if key.startswith("http") else \
                "https://qyapi.weixin.qq.com/cgi-bin/webhook/send?key=" + key
            requests.post(url, json={"msgtype": "text",
                                     "text": {"content": txt[:1990]}}, timeout=15)
            log("📣 推送成功")
        except Exception as e:
            log(f"📣 推送失败 {e}")


def main():
    print("=" * 56)
    print("🕊 海鸥（Hollister）· 社区点赞领币")
    print("=" * 56)
    accounts = parse_accounts(HCO_STR)
    if not accounts:
        print("❌ 未配置变量 yyb_gpt")
        print("   格式：备注#http://host:port#ref    或    备注#<token>")
        return
    print(f"账号数：{len(accounts)}")
    print("=" * 56)
    for i, (note, base, ref) in enumerate(accounts, 1):
        _CUR["tag"] = note or ref
        try:
            run_account(note, ref, base)
        except TokenInvalid as e:
            log(f"❌ token 中途失效：{e}")
            _RESULTS.append({"note": _CUR["tag"], "ok": False, "why": "token 失效"})
        except Exception as e:
            log(f"❌ 异常：{e}")
            traceback.print_exc()
            _RESULTS.append({"note": _CUR["tag"], "ok": False, "why": str(e)[:60]})
        if i < len(accounts):
            time.sleep(random.uniform(3, 6))
    report()


if __name__ == "__main__":
    main()
