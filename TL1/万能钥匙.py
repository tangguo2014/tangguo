# =====================================================================
#  APP：WiFi万能钥匙 金币全自动脚本  
#  ---------------------------------------------------------------
#  ★ 变量：wnys_gpt = 备注#JWT    多个账号用 & 或换行
#     例：wnys_gpt = 糖果块儿#eyJhbGciOi...
#    
#  ★ 定时  cron：  0 5,11,17,21 * * *   
#         每天四次吃饭打卡
#
#   ★★★ 特别注意★★★
#    ★ 想跑满 kingkong_ad(专享视频金币 20 次 ~30min 冷却) 再加一条：
#      15,45 * * * *   task 万能钥匙.py kk
#     （kk = 只做 kingkong；app 已做完会自动跳过，ad 冷却中会直接退出）
#      一天 4 次把全部任务跑完：
#      05:00 → 每日签到 + 新人签到 + 早餐签到(sub1) + 全部日常任务
#      11:00 → 午餐签到(sub2) + 剩余任务
#      17:00 → 晚餐签到(sub3) + 剩余任务
#      21:00 → 夜宵签到(sub4) + 剩余任务
#    （吃饭签到是定点任务，只有在这 4 个窗口里才能打卡：05-09 / 11-14 / 17-20 / 21-24）
#    其余任务（宝箱/广告/金蛋/抽奖/金刚位等）全天都能做；脚本会跳过已做完/冷却中的。
#
#  ★ 每次跑完自动推送（QYWX_KEY 企微机器人；没配就打日志）：
#      · 今日收益（= tradeList 今日金币入账明细，合计与金币余额一致）
#      · 累计收益（本地 wk_total.json 按天累加，今天/昨天…跨天不丢）
#      · 当前金币余额 / 现金余额
#
#    python3 输出 box|eat|sign|draw_ad|shadow|kk|wheel [60|61]|one
#    环境：WK_MAX_S 默认 300（主循环最长秒数；且会自动在下个定时点前 3 分钟收尾）
# =====================================================================
# =====================================================================
# WiFi万能钥匙 coin-api 客户端（AES-CBC）

import json, time, requests
from Crypto.Cipher import AES
from Crypto.Util.Padding import pad, unpad

KEY = b'KtKnLTic2ymZhOOEZPkLKtBKgFoNombE'
IV  = b'3Ptdk7i3vLnKyjHs'
BASE = 'https://coin-api.y5coin.com/coin'

import os as _os
import os
_D = _os.path.dirname(_os.path.abspath(__file__))


def _parse_wnys(raw):
    """wnys_gpt 变量：备注#JWT（也兼容直接只有 JWT，多账号用 & 或换行分隔）。
    返回 [(备注, 'Bearer xxx'), ...]"""
    out = []
    for line in (raw or '').replace('\r', '').split('\n'):
        for part in line.split('&'):
            part = part.strip()
            if not part: continue
            if '#' in part:
                name, tok = part.split('#', 1)
                name = name.strip() or '账号%d' % (len(out) + 1); tok = tok.strip()
            else:
                name, tok = '账号%d' % (len(out) + 1), part
            if not tok: continue
            if not tok.startswith('Bearer '): tok = 'Bearer ' + tok
            out.append((name, tok))
    return out


_ACCOUNTS = _parse_wnys(_os.environ.get('wnys_gpt') or _os.environ.get('WNYS_GPT') or _os.environ.get('WK_JWT') or '')
if not _ACCOUNTS and _os.path.exists(_os.path.join(_D, 'jwt.txt')):
    _ACCOUNTS = _parse_wnys(open(_os.path.join(_D, 'jwt.txt')).read().strip())
if not _ACCOUNTS:
    _ACCOUNTS = [('默认', None)]
_ACC_NAME, _ACC_IDX = _ACCOUNTS[0][0], 0
JWT = _ACCOUNTS[0][1]

COMMON = {
    "model": "iPhone", "osVerCode": "16.3",
    "oaid": "B9364FF8-AE7D-4B8D-AF00-07A85427F01A",
    "sdkVersion": "6.0.1", "projectCode": "wifi", "verCode": "2612110",
    "bootId": "", "sdkVerCode": "39", "clientTaichis": "V1_LSKEY_158016_B",
    "deviceId": "B9364FF8-AE7D-4B8D-AF00-07A85427F01A",
    "channelId": "appstore", "sim_operator": "2",
    "uid": "741581657323582208", "platform": "ios", "appId": "I0060",
    "manuf": "apple", "net": "g", "dhid": "69gbe8d6az2m2264a1d9ad19020846d9",
    "verName": "3.9.1",
}


def enc(obj):
    c = AES.new(KEY, AES.MODE_CBC, IV)
    return c.encrypt(pad(json.dumps(obj, separators=(',', ':')).encode(), 16))


def dec(b):
    c = AES.new(KEY, AES.MODE_CBC, IV)
    return json.loads(unpad(c.decrypt(b), 16))


def call(ep, body=None, timeout=20, raw=False):
    payload = dict(body or {})
    payload['common'] = dict(COMMON, timestamp=int(time.time() * 1000))
    data = enc(payload)
    r = requests.post(BASE + '/' + ep, data=data, timeout=timeout,
                      headers={'x-project-code': 'wifi', 'x-sdk-version': '39', 'x-platform': 'ios',
                               'x-http-jwt-token': JWT or '',
                               'Content-Type': 'application/json', 'Charset': 'UTF-8',
                               'User-Agent': 'Zeus/2612110 CFNetwork/1404.0.5 Darwin/22.3.0',
                               'Accept': '*/*'})
    if raw:
        return r
    try:
        return dec(r.content)
    except Exception as e:
        return {'_error': str(e), 'status': r.status_code, 'head': r.content[:64].hex()}


# =====================================================================
#  任务层
# =====================================================================
import sys as _sys

def credit():
    r = call('user/credit')
    try:
        it = r['data']['item']; return it.get('coinBalance'), it.get('cashBalance')
    except Exception:
        return None, None


def get_tasks():
    r = call('task/getTasks')
    out = {}
    for g in (r.get('data') or {}).get('list', []) or []:
        for ti in g.get('taskItems', []) or []:
            t = ti['task']; out[t['taskCode']] = (t, ti.get('userTask') or {})
    return out


def report(task_id, extra, step=1, ecpm=0, task_code=None):
    """getTransNo → taskReport 一次上报。返回 server json。"""
    tn = call('task/getTransNo', {'taskId': task_id, 'transType': 0, 'ecpm': ecpm})
    tid = (tn.get('data') or {}).get('transactionId')
    body = {'step': step, 'extraParam': json.dumps(extra, separators=(',', ':')),
            'nextEcpm': 0, 'ecpm': ecpm, 'taskId': task_id}
    if tid: body['transactionId'] = tid
    if task_code: body['taskCode'] = task_code
    return call('task/taskReport', body)


def _c(r): return r.get('code')
def _m(r): return (r.get('message') or '')
def _rw(r): return ((r.get('data') or {}).get('item') or {}).get('rewards')


# ---------- 1. 每日签到 ----------
def do_sign(log=print):
    r = call('task/sign', {})
    log('每日签到:', _c(r), _m(r), '+%s' % ((r.get('data') or {}).get('rewards')))
    return r


# ---------- 2. 新人7天签到 (taskId 15, sceneId 15, subTaskId=第几天) ----------
def do_newuser_sign(log=print):
    t, ut = get_tasks().get('newuser_sign', ({}, {}))
    if not t: return
    ex = ut.get('extraInfo') or {}
    done = ut.get('completedTotal') or 0
    if ex.get('todaySign') == '1' or done >= (t.get('stepLimit') or 7): return
    n = done + 1
    r = report(15, {'sceneId': 15, 'subTaskId': n})
    if _c(r) == 0: log('新人7天签到 第%s天: +%s' % (n, _rw(r)))
    else: log('新人7天签到:', _c(r), _m(r))


# ---------- 3. 抽奖 lucky_wheel (taskId 43, 必须带 taskCode) ----------
def do_wheel(scene=None, log=print):
    """不传 scene 就自动：先 60 免费，完了用 61；10 次满后补报子任务 62。"""
    if scene is not None:
        r = report(43, {'sceneId': scene}, task_code='lucky_wheel')
        log('抽奖 scene%s: %s %s +%s' % (scene, _c(r), _m(r), _rw(r)))
        return r
    t, ut = get_tasks().get('lucky_wheel', ({}, {}))
    done = ut.get('completedTotal') or 0; lim = t.get('stepLimit') or 10
    subs = (ut.get('extraInfo') or {}).get('subTaskIds') or ''
    did = 0
    if done < lim and '1' not in subs.split(','):
        for sc in (60, 61):
            r = report(43, {'sceneId': sc}, task_code='lucky_wheel')
            if _c(r) == 0:
                it = (r.get('data') or {}).get('item') or {}
                log('抽奖 scene%s: +%s (lotteryId %s)' % (sc, it.get('rewards'), ((it.get('userTask') or {}).get('extraInfo') or {}).get('lotteryId')))
                did += 1
                if sc == 60: continue
                break
            log('抽奖:', _c(r), _m(r)); break
    elif done >= lim and '1' not in subs.split(','):
        r = report(43, {'subTaskId': 1, 'sceneId': 62}, task_code='lucky_wheel')
        if _c(r) == 0: log('抽奖子任务(9次): +%s' % _rw(r))
        else: log('抽奖子任务:', _c(r), _m(r))
    return did


# ---------- 4. shadow 任务（弹框激励视频 12/scene 16 ・ 再看一个视频 13/scene 7） ----------
def do_shadow(log=print):
    did = 0
    try:
        items = call('task/shadowTasks').get('data', {}).get('taskItems', [])
    except Exception:
        return 0
    for ti in items:
        t = ti['task']; ut = ti.get('userTask') or {}
        done = ut.get('completedTotal') or 0; lim = t.get('stepLimit') or 1
        if done >= lim: continue
        sc = {'pop_draw_ad': 16, 'inner_draw_ad': 7}.get(t['taskCode'])
        if sc is None: continue
        r = report(t['id'], {'sceneId': sc})
        if _c(r) == 0:
            log('%s: +%s (done %s)' % (t['taskName'], _rw(r), ((r.get('data') or {}).get('item') or {}).get('userTask', {}).get('completedTotal')))
            did += 1
        else:
            log('%s: %s %s' % (t['taskName'], _c(r), _m(r)))
    return did


# ---------- 5. 金刚位 kingkong_app (36/scene 38) / kingkong_ad (37/scene 39) ----------
def do_kingkong(log=print):
    """金刚位 kingkong_app(36/scene38) + kingkong_ad(37/scene39)。
    每个任务 4 个子任务 × subDayLimit=5 次 = 20 次/天。
    奖励 ≈ ecpm × 0.148（400→59, 2000→297, 6000→891）；上限 2500 → 用 ecpm=6000。
    - kingkong_app 无冷却 → 一轮里连续打满 20 次
    - kingkong_ad 每次成功后有 ~30 分钟冷却 → 成功 1 次后遇 -215 就停，等下次定时再来
    """
    did = 0
    for tid, code, scene, loop_until_full in ((36, 'kingkong_app', 38, True), (37, 'kingkong_ad', 39, False)):
        try:
            for _round in range(25):
                it = call('task/detail', {'taskCode': code}).get('data', {}).get('item', {})
                t = it.get('task', {}); ut = it.get('userTask', {})
                lims = {c['subId']: int(c['customInfo'].get('subDayLimit', 5)) for c in (t.get('childs') or [])}
                cnts = {s['subId']: s.get('completedCount', 0) for s in json.loads((ut.get('extraInfo') or {}).get('subUserTasks') or '[]')}
                todo = [sid for sid in sorted(lims) if cnts.get(sid, 0) < lims[sid]]
                if not todo: break
                sid = todo[0]
                r = report(tid, {'sceneId': scene, 'subTaskId': sid}, ecpm=6000)
                c = _c(r)
                if c == 0:
                    log('%s sub%s: +%s' % (code, sid, _rw(r))); did += 1
                    if not loop_until_full: break          # kingkong_ad: 成功一次就停（后面 30 分钟冷却）
                    time.sleep(2); continue
                if c == -215 or '冷却' in _m(r):
                    log('%s: %s' % (code, _m(r))); break
                if c == -205 or '频繁' in _m(r):
                    log('%s: %s' % (code, _m(r))); time.sleep(8); continue
                log('%s: %s %s' % (code, c, _m(r))); break
        except Exception as e:
            log('kingkong err', e)
    return did


# ---------- 6. 宝箱(11/scene20) & 看广告(3/scene17) ----------
def do_box(log=print):
    r = report(11, {'sceneId': 20})
    if _c(r) == 0: log('宝箱: +%s (done %s)' % (_rw(r), ((r.get('data') or {}).get('item') or {}).get('userTask', {}).get('completedTotal')))
    else: log('宝箱:', _c(r), _m(r))
    return r

def do_draw_ad(log=print):
    r = report(3, {'sceneId': 17})
    if _c(r) == 0: log('看广告: +%s (done %s)' % (_rw(r), ((r.get('data') or {}).get('item') or {}).get('userTask', {}).get('completedTotal')))
    else: log('看广告:', _c(r), _m(r))
    return r


# ---------- 7. 吃饭签到（定点！4 个时间窗） ----------
EAT_WINDOWS = [  # (subTaskId, sceneId, start_hour, end_hour)  — 以服务端返回的 childs.customInfo 为准
    (1, 11, 5, 9), (2, 12, 11, 14), (3, 13, 17, 20), (4, 14, 21, 24),
]

def eat_now_sub():
    h = time.localtime().tm_hour
    for sid, scene, a, b in EAT_WINDOWS:
        if a <= h < b: return sid, scene
    return None

def do_eat(log=print):
    w = eat_now_sub()
    if not w:
        log('吃饭签到: 现在不在任何窗口（05-09 / 11-14 / 17-20 / 21-24）')
        return None
    sid, scene = w
    t, ut = get_tasks().get('eat', ({}, {}))
    subs = (ut.get('extraInfo') or {}).get('subTaskIds') or ''
    if str(sid) in subs.split(','):
        log('吃饭签到 sub%s: 已签过' % sid); return None
    r = report(14, {'sceneId': scene, 'subTaskId': sid})
    if _c(r) == 0: log('吃饭签到 sub%s: +%s' % (sid, _rw(r)))
    else: log('吃饭签到:', _c(r), _m(r))
    return r


# ---------- 8. 砸金蛋（15 关/轮） ----------
def egg_state():
    return json.loads(call('task/detail', {'taskId': 45})['data']['item']['userTask']['extraInfo']['userEggState'])

def do_egg_round(log=print):
    guard = 0
    while guard < 80:
        guard += 1
        ue = egg_state(); lv = ue['currentLevel']
        if lv > 15:
            call('goldenEgg/claim', {'status': 0}); log('金蛋: 通关 15 关，已领取（lound %s）' % ue.get('currentLound')); return True
        pk = call('goldenEgg/getPrizeInfo', {'current': lv, 'local': 0}).get('data')
        if not pk or not pk.get('list'):
            pk = call('goldenEgg/getPrizeInfo', {'current': lv, 'local': 0}).get('data')
            if not pk or not pk.get('list'):
                log('金蛋: 今日轮次封顶/peek 空（lound %s）' % ue.get('currentLound')); return False
        cand = [x for x in pk['list'] if not x['isBomb'] and x['amount'] > 0]
        if not cand: return False
        pick = max(cand, key=lambda x: x['amount'])
        call('goldenEgg/getPrizeInfo', {'current': lv, 'local': pick['local']})
        ue2 = egg_state()
        if ue2['currentLevel'] == lv and ue2['freePlay'] <= 0:
            log('金蛋: lv%s 无免费复活，停止' % lv); return False
    return False

def do_egg(rounds=1, log=print):
    n = 0
    for i in range(rounds):
        if not do_egg_round(log): break
        n += 1
    if n: log('金蛋: 共 %s 轮' % n)
    return n


# =====================================================================
#  调度层
# =====================================================================
MAX_LOOP_S = int(os.environ.get('WK_MAX_S', '300'))   # 单次运行最长秒数（默认 5 分钟，远小于 6 小时间隔）
_SCHED_HOURS = (5, 11, 17, 21)   # 与 cron 0 5,11,17,21 对齐：在下个点之前必须结束

def _left():
    """返回还剩多少可做的（用来决定循环是否继续）"""
    left = []
    tasks = get_tasks()
    for c, (t, ut) in tasks.items():
        if c in ('box', 'draw_ad', 'lucky_wheel') and (ut.get('completedTotal') or 0) < (t.get('stepLimit') or 1):
            left.append('%s %s/%s' % (c, ut.get('completedTotal'), t.get('stepLimit')))
    try:
        for ti in call('task/shadowTasks').get('data', {}).get('taskItems', []):
            t = ti['task']; ut = ti.get('userTask') or {}
            if (ut.get('completedTotal') or 0) < (t.get('stepLimit') or 1):
                left.append('%s %s/%s' % (t['taskCode'], ut.get('completedTotal'), t.get('stepLimit')))
    except Exception:
        pass
    try:
        for code in ('kingkong_app', 'kingkong_ad'):
            it = call('task/detail', {'taskCode': code}).get('data', {}).get('item', {})
            t = it.get('task', {}); ut = it.get('userTask', {})
            lim = sum(int(c['customInfo'].get('subDayLimit', 5)) for c in (t.get('childs') or []))
            cnt = sum(s.get('completedCount', 0) for s in json.loads((ut.get('extraInfo') or {}).get('subUserTasks') or '[]'))
            if cnt < lim: left.append('%s %s/%s' % (code, cnt, lim))
    except Exception:
        pass
    return left


def once_round(log=print):
    """跑一轮：每个任务尝试一次。返回这一轮是否有进展"""
    did = 0
    tasks = get_tasks()

    # 签到 + 新人7天签到
    t, ut = tasks.get('sign', ({}, {}))
    if (ut.get('completedTotal') or 0) == 0:
        do_sign(log); did += 1
    do_newuser_sign(log)

    # 抽奖
    did += do_wheel(None, log) or 0

    # shadow（两个隐藏视频任务）
    did += do_shadow(log)

    # 金刚位
    did += do_kingkong(log)

    # 宝箱 / 看广告
    for tid, cname in ((11, 'box'), (3, 'draw_ad')):
        t, ut = tasks.get(cname, ({}, {}))
        if (ut.get('completedTotal') or 0) >= (t.get('stepLimit') or 1): continue
        r = do_box(log) if tid == 11 else do_draw_ad(log)
        if _c(r) == 0: did += 1

    # 吃饭签到（只会在时间窗口内打）
    do_eat(log)

    # 金蛋：如果还没到当日轮次上限，跑一轮（一次循环 1 轮，避免一次太久）
    try:
        ue = egg_state()
        pk = call('goldenEgg/getPrizeInfo', {'current': ue['currentLevel'], 'local': 0}).get('data') if ue['currentLevel'] <= 15 else None
        if (pk or {}).get('list'):
            if do_egg_round(log): did += 1
    except Exception as e:
        log('egg err', e)

    return did


def main_loop():
    t0 = time.time()
    log = print
    log('start credit', credit())
    while time.time() - t0 < MAX_LOOP_S:
        once_round(log)
        left = _left()
        log('--- left:', left, 'credit', credit())
        if not left: break
        time.sleep(30)
    log('end credit', credit())


def status():
    print('credit', credit())
    tasks = get_tasks()
    for c in ('sign', 'newuser_sign', 'newuser_video', 'draw_ad', 'box', 'eat', 'lucky_wheel', 'egg', 'idfa', 'invite'):
        if c in tasks:
            t, ut = tasks[c]
            print('%-14s %s/%s status=%s' % (c, ut.get('completedTotal'), t.get('stepLimit'), ut.get('taskStatus')))
    for ti in call('task/shadowTasks').get('data', {}).get('taskItems', []):
        t = ti['task']; ut = ti.get('userTask') or {}
        print('shadow %-12s %s/%s' % (t['taskCode'], ut.get('completedTotal'), t.get('stepLimit')))
    for code in ('kingkong_app', 'kingkong_ad'):
        try:
            it = call('task/detail', {'taskCode': code}).get('data', {}).get('item', {})
            ut = it.get('userTask', {})
            print('%-12s %s' % (code, json.loads((ut.get('extraInfo') or {}).get('subUserTasks') or '[]')))
        except Exception as e:
            print(code, 'err', e)


# =====================================================================
#  收益统计 & 推送
# =====================================================================
def _trade_all():
    seq = 0; rows = []; pages = 0
    while pages < 60:
        r = call('user/tradeList', {'seq': seq, 'tradeType': 0, 'creditType': 0})
        d = r.get('data') or {}
        rows += d.get('list', []); pages += 1; seq = d.get('NextSeq', 0)
        if d.get('IsEnd') or not d.get('list'): break
    return rows


def income_summary():
    """返回 (今日金币, 今日现金? , 明细dict, 当前余额, 现金余额)"""
    rows = _trade_all()
    today = time.strftime('%Y-%m-%d', time.localtime())
    agg = {}
    for x in rows:
        if time.strftime('%Y-%m-%d', time.localtime(x.get('createdAt', 0))) != today: continue
        if x.get('rewardsType') != 1: continue     # 1=金币 2=现金
        if x.get('credit', 0) < 0: continue        # 跨天自动把金币余额兑换成现金（例：-50820）不算"负收益"
        if '跨天转换' in (x.get('tradeDesc') or ''): continue
        agg[x.get('tradeDesc')] = agg.get(x.get('tradeDesc'), 0) + x.get('credit', 0)
    bal, cash = credit()
    return sum(agg.values()), agg, bal, cash


# 总收益：本地持久化（一天内多次跑会累加；存到同目录 wk_total.json）
def _load_total():
    p = _os.path.join(_D, 'wk_total.json')
    try: return json.load(open(p))
    except Exception: return {'days': {}, 'total': 0, 'last_bal': 0}

def bump_total(today_income, bal):
    """把今天的已赚写入持久化，返回（今天, 全部天合计）"""
    st = _load_total()
    today = time.strftime('%Y-%m-%d')
    days = st.get('days', {})
    days[today] = max(int(days.get(today, 0)), int(today_income))
    st['total'] = sum(days.values()); st['days'] = days; st['last_bal'] = bal
    try: json.dump(st, open(_os.path.join(_D, 'wk_total.json'), 'w'))
    except Exception: pass
    return days[today], st['total']


def push_text(title, content):
    """推送：QYWX_KEY 企微机器人 → 同目录 notify.py → 只打印"""
    key = _os.environ.get('QYWX_KEY')
    if key:
        try:
            url = key if key.startswith('http') else 'https://qyapi.weixin.qq.com/cgi-bin/webhook/send?key=' + key
            r = requests.post(url, json={'msgtype': 'text', 'text': {'content': ('【%s】\n%s' % (title, content))[:1990]}}, timeout=15)
            if r.json().get('errcode') == 0: return True
        except Exception as e:
            print('企微推送失败', e)
    for cand in (os.path.join(_D, 'notify.py'),):
        if os.path.exists(cand):
            try:
                sys.path.insert(0, _D)
                import notify as _n
                _n.send(title, content); return True
            except Exception: pass
    print('\n📣 ' + title + '\n' + content)
    return False


def report_push(log=print):
    today, agg, bal, cash = income_summary()
    d_today, d_total = bump_total(today, bal)
    lines = ['🧩 万能钥匙 · 今日战报  ' + time.strftime('%Y-%m-%d %H:%M')]
    for k, v in sorted(agg.items(), key=lambda kv: -kv[1]):
        lines.append('  · %s %s' % (k, v))
    lines.append('━━━━━━━━━━━━')
    lines.append('💰 今日收益：%s 金币（≈%.2f 元）' % (today, today / 33000.0))
    lines.append('📈 累计收益：%s 金币（≈%.2f 元）' % (d_total, d_total / 33000.0))
    lines.append('💼 当前余额：%s 金币（≈%.2f 元） ・ 现金 %.2f 元' % (bal, (bal or 0) / 33000.0, (cash or 0) / 100.0))
    txt = '\n'.join(lines)
    log(txt)
    push_text('万能钥匙金币', txt)
    return today, d_total


def _seconds_to_next_slot():
    """距下个定时点（5/11/17/21 点整）还有几秒；用来保证这次跑不越界。"""
    import datetime
    now = datetime.datetime.now()
    for h in _SCHED_HOURS:
        t = now.replace(hour=h, minute=0, second=0, microsecond=0)
        if t > now: return (t - now).total_seconds()
    t = (now + datetime.timedelta(days=1)).replace(hour=_SCHED_HOURS[0], minute=0, second=0, microsecond=0)
    return (t - now).total_seconds()


def main_loop():
    t0 = time.time()
    log = print
    log('start credit', credit())
    # 留 3 分钟余量给推送/收尾；绝不在下个定时点还把上一次挂在那里
    budget = min(MAX_LOOP_S, max(30, _seconds_to_next_slot() - 180))
    while time.time() - t0 < budget:
        once_round(log)
        left = _left()
        log('--- left:', left, 'credit', credit())
        if not left: break
        time.sleep(30)
    report_push(log)


if __name__ == '__main__':
    cmd = _sys.argv[1] if len(_sys.argv) > 1 else ''
    if cmd == 'status': status()
    elif cmd == 'sign': do_sign()
    elif cmd == 'eat': do_eat()
    elif cmd == 'box': do_box()
    elif cmd == 'draw_ad': do_draw_ad()
    elif cmd == 'shadow': do_shadow()
    elif cmd == 'kk' or cmd == 'kingkong': do_kingkong()
    elif cmd == 'wheel': do_wheel(int(_sys.argv[2]) if len(_sys.argv) > 2 else None)
    elif cmd == 'egg': do_egg(int(_sys.argv[2]) if len(_sys.argv) > 2 else 1)
    elif cmd == 'one': once_round(); print('credit', credit())
    elif cmd == 'push': report_push()
    else: main_loop()
