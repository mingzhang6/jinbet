#!/usr/bin/env python3
"""从网易竞彩页面抓取所有玩法赔率（胜平负/让球/比分/总进球/半全场），转换格式后写入独立的 odds_data.js 和 odds_data.json。"""

import re, json, html, sys, os, argparse, datetime, tempfile, urllib.request
sys.stdout.reconfigure(encoding='utf-8', errors='replace')

# ── 配置 ──────────────────────────────────
LOG_FILE     = os.path.join(os.path.dirname(os.path.abspath(__file__)), 'odds_update.log')
ODDS_JSON    = os.path.join(os.path.dirname(os.path.abspath(__file__)), 'odds_data.json')
ODDS_JS      = os.path.join(os.path.dirname(os.path.abspath(__file__)), 'odds_data.js')
# ────────────────────────────────────────────

def log(msg):
    ts = datetime.datetime.now().strftime('%Y-%m-%d %H:%M:%S')
    line = f"[{ts}] {msg}"
    print(line)
    try:
        with open(LOG_FILE, 'a', encoding='utf-8') as f:
            f.write(line + '\n')
    except Exception:
        pass

# ── 网易数据解析 ──────────────────────────

def nparse(val):
    """递归解析网易 [tag, data] 格式"""
    if isinstance(val, list) and len(val) == 2:
        tag, data = val
        if tag == 0:
            return data
        if tag == 1 and isinstance(data, list):
            return [nparse(i) for i in data]
    if isinstance(val, dict):
        return {k: nparse(v) for k, v in val.items()}
    if isinstance(val, list):
        return [nparse(i) for i in val]
    return val

def nget(obj, key):
    if not isinstance(obj, dict):
        return None
    raw = obj.get(key)
    return nparse(raw) if raw is not None else None

def parse_play_items(play_item_list):
    items = {}
    parsed = nparse(play_item_list)
    if not isinstance(parsed, list):
        return items
    for item in parsed:
        if not isinstance(item, dict):
            continue
        name = nget(item, 'playItemName')
        odds = nget(item, 'odds')
        if name and odds is not None:
            items[name] = str(odds)
    return items

def fetch_163():
    url = "https://sports.163.com/caipiao/bet/football"
    headers = {
        'User-Agent': 'Mozilla/5.0 (Macintosh; Intel Mac OS X 10_15_7) AppleWebKit/537.36',
        'Accept': 'text/html,application/xhtml+xml',
        'Accept-Language': 'zh-CN,zh;q=0.9',
        'Referer': 'https://sports.163.com/',
    }
    log(f"抓取: {url}")
    req = urllib.request.Request(url, headers=headers)
    with urllib.request.urlopen(req, timeout=30) as resp:
        return resp.read().decode('utf-8')

def extract_matches(html_content):
    """从网易页面 HTML 提取所有比赛数据"""
    m = re.search(
        r'<astro-island[^>]+component-url="[^"]*PageSports[^"]*"[^>]*props="([^"]*)"',
        html_content, re.DOTALL)
    if not m:
        raise ValueError("未找到 PageSports props 数据")

    props_str = html.unescape(m.group(1))
    log(f"props 数据长度: {len(props_str)} 字符")
    props = json.loads(props_str)

    init_list = nparse(nget(props, 'initList'))
    if not isinstance(init_list, list):
        raise ValueError("initList 格式异常")

    matches = []
    for group in init_list:
        if not isinstance(group, dict):
            continue
        match_list = nparse(nget(group, 'matchList'))
        if not isinstance(match_list, list):
            continue
        for raw in match_list:
            if not isinstance(raw, dict):
                continue
            home  = nget(raw, 'homeTeam')
            guest = nget(raw, 'guestTeam')
            if not home or not guest:
                continue

            plays = {}
            play_map = nget(raw, 'playMap')
            if isinstance(play_map, dict):
                for code, pval in play_map.items():
                    if not isinstance(pval, dict):
                        continue
                    plays[code] = {
                        'play_name': nget(pval, 'playName'),
                        'concede':   nget(pval, 'concede'),
                        'items':     parse_play_items(nget(pval, 'playItemList')),
                    }

            matches.append({
                'jc_num':    nget(raw, 'jcNum'),
                'home':      nget(home, 'teamName'),
                'guest':     nget(guest, 'teamName'),
                'match_time': nget(raw, 'matchTime'),
                'plays':     plays,
            })
    return matches

# ── 转换为本地 oddsData 格式 ──────────────


# ── 赛程表（需与 index.html 同步）──────────────
SCHEDULE = {
    '2026-06-24': [
        { 'home': '葡萄牙', 'away': '乌兹别克斯坦' },
        { 'home': '英格兰', 'away': '加纳' },
        { 'home': '巴拿马', 'away': '克罗地亚' },
        { 'home': '哥伦比亚', 'away': '刚果（金）' },
    ],
    '2026-06-25': [
        { 'home': '瑞士', 'away': '加拿大' },
        { 'home': '波黑', 'away': '卡塔尔' },
        { 'home': '苏格兰', 'away': '巴西' },
        { 'home': '摩洛哥', 'away': '海地' },
        { 'home': '捷克', 'away': '墨西哥' },
        { 'home': '南非', 'away': '韩国' },
    ],
    '2026-06-26': [
        { 'home': '厄瓜多尔', 'away': '德国' },
        { 'home': '库拉索', 'away': '科特迪瓦' },
        { 'home': '突尼斯', 'away': '荷兰' },
        { 'home': '日本', 'away': '瑞典' },
        { 'home': '土耳其', 'away': '美国' },
        { 'home': '巴拉圭', 'away': '澳大利亚' },
    ],
    '2026-06-27': [
        { 'home': '挪威', 'away': '法国' },
        { 'home': '塞内加尔', 'away': '伊拉克' },
        { 'home': '乌拉圭', 'away': '西班牙' },
        { 'home': '佛得角', 'away': '沙特阿拉伯' },
        { 'home': '新西兰', 'away': '比利时' },
        { 'home': '埃及', 'away': '伊朗' },
    ],
    '2026-06-28': [
        { 'home': '巴拿马', 'away': '英格兰' },
        { 'home': '克罗地亚', 'away': '加纳' },
        { 'home': '哥伦比亚', 'away': '葡萄牙' },
        { 'home': '刚果（金）', 'away': '乌兹别克斯坦' },
        { 'home': '约旦', 'away': '阿根廷' },
        { 'home': '阿尔及利亚', 'away': '奥地利' },
    ],
    '2026-06-29': [
        { 'home': '南非', 'away': '加拿大' },
    ],
    '2026-06-30': [
        { 'home': '巴西', 'away': '日本' },
        { 'home': '德国', 'away': '巴拉圭' },
        { 'home': '荷兰', 'away': '摩洛哥' },
    ],
    '2026-07-01': [
        { 'home': '科特迪瓦', 'away': '挪威' },
        { 'home': '法国', 'away': '瑞典' },
        { 'home': '墨西哥', 'away': '厄瓜多尔' },
    ],
    '2026-07-02': [
        { 'home': '英格兰', 'away': '刚果（金）' },
        { 'home': '比利时', 'away': '塞内加尔' },
        { 'home': '美国', 'away': '波黑' },
    ],
    '2026-07-03': [
        { 'home': '西班牙', 'away': '奥地利' },
        { 'home': '葡萄牙', 'away': '克罗地亚' },
        { 'home': '瑞士', 'away': '阿尔及利亚' },
    ],
    '2026-07-04': [
        { 'home': '澳大利亚', 'away': '埃及' },
        { 'home': '阿根廷', 'away': '佛得角' },
        { 'home': '哥伦比亚', 'away': '加纳' },
    ],
    '2026-07-05': [
        { 'home': '加拿大', 'away': '摩洛哥' },
        { 'home': '巴拉圭', 'away': '法国' },
    ],
    '2026-07-06': [
        { 'home': '巴西', 'away': '挪威' },
        { 'home': '墨西哥', 'away': '英格兰' },
    ],
    '2026-07-07': [
        { 'home': '葡萄牙', 'away': '西班牙' },
        { 'home': '美国', 'away': '比利时' },
    ],
}

EXTRA_VS_TO_DATE = {
    '佛得角 vs 沙特': '2026-06-27',
    '民主刚果 vs 乌兹别克': '2026-06-28',
    '阿尔及利 vs 奥地利': '2026-06-28',
    '南非 vs 加拿大': '2026-06-29',
}

# 球队名别名映射：网易返回的名字 -> SCHEDULE 中的标准名字
TEAM_ALIAS = {
    '民主刚果': '刚果（金）',
    '刚果金': '刚果（金）',
    '刚果(金)': '刚果（金）',
    '乌兹别克': '乌兹别克斯坦',
    '阿尔及利': '阿尔及利亚',
    '阿尔及利亚': '阿尔及利亚',
    '沙特': '沙特阿拉伯',
}

LEAGUE_TEAMS = {
    '瑞超': ['赫根', '佐加顿斯', '布鲁马波', '盖斯', '马尔默', '埃夫斯堡', '哈马比', '哥德堡', '北雪平', '奥雷布洛'],
}

JC_NUM_LEAGUE = {
    '0': '国际赛',
    '1': '日职',
    '2': '瑞超',
    '3': '德乙',
}

def detect_league(home, guest, jc_num=''):
    if jc_num and len(jc_num) >= 3:
        prefix = jc_num[0]
        if prefix in JC_NUM_LEAGUE:
            return JC_NUM_LEAGUE[prefix]
    for league, teams in LEAGUE_TEAMS.items():
        if home in teams or guest in teams:
            return league
    return '国际赛'

def normalize_team(name):
    """将网易球队名映射为 SCHEDULE 中的标准名字"""
    if not name:
        return name
    return TEAM_ALIAS.get(name, name)

def vs_to_date_key(vs_key):
    if ' vs ' in vs_key:
        h, g = vs_key.split(' vs ', 1)
        h_norm = normalize_team(h)
        g_norm = normalize_team(g)
        norm_key = f"{h_norm} vs {g_norm}"
    else:
        norm_key = vs_key

    for date, games in SCHEDULE.items():
        for g in games:
            std = g['home'] + ' vs ' + g['away']
            if std == norm_key or std == vs_key:
                return date + '_' + g['home'] + '_' + g['away']
    if vs_key in EXTRA_VS_TO_DATE:
        d = EXTRA_VS_TO_DATE[vs_key]
        h, g = vs_key.split(' vs ', 1)
        return d + '_' + normalize_team(h) + '_' + normalize_team(g)
    if norm_key != vs_key:
        # 用标准化后的 vs_key 再查一次 EXTRA
        if norm_key in EXTRA_VS_TO_DATE:
            d = EXTRA_VS_TO_DATE[norm_key]
            h, g = norm_key.split(' vs ', 1)
            return d + '_' + h + '_' + g
    return None

def convert_to_odds_data(matches_163):
    """同时构建 JS 日期键和原 JSON 对阵键。"""
    odds_data = {}
    legacy_odds_data = {}

    for m in matches_163:
        h = m['home']
        g = m['guest']
        if not h or not g:
            continue
        match_time = m.get('match_time')
        if isinstance(match_time, str) and re.fullmatch(r'\d{4}-\d{2}-\d{2}', match_time[:10]):
            date_key = f"{match_time[:10]}_{normalize_team(h)}_{normalize_team(g)}"
        else:
            date_key = vs_to_date_key(f"{h} vs {g}")
            if date_key is None:
                log(f"无法确定比赛日期，跳过: {h} vs {g}")
                continue

        plays = m['plays']
        league = detect_league(h, g, m.get('jc_num', ''))

        entry = {
            '胜': '', '平': '', '负': '',
            '让球': [],
            '比分': {},
            '总进球': {},
            '半全场': {},
            'league': league,
        }

        # 胜平负（HDA，concede=0 为标准胜平负）
        hda = plays.get('HDA', {})
        if hda.get('concede') == '0':
            for name, odds in hda.get('items', {}).items():
                if name == '主胜': entry['胜'] = odds
                elif name == '平':   entry['平'] = odds
                elif name == '客胜': entry['负'] = odds

        # 让球（HHDA，concede≠0）
        hhda = plays.get('HHDA', {})
        if hhda:
            c = hhda.get('concede', '0')
            item_map = {}
            for name, odds in hhda.get('items', {}).items():
                if name == '主胜': item_map['胜'] = odds
                elif name == '平':   item_map['平'] = odds
                elif name == '客胜': item_map['负'] = odds
            if item_map:
                entry['让球'] = [{'handicap': c, **item_map}]

        # 比分（FBF）
        fbf = plays.get('FBF', {})
        score_items = fbf.get('items', {})
        for name, odds in score_items.items():
            entry['比分'][name] = odds

        # 总进球（FJQ）
        fjq = plays.get('FJQ', {})
        for name, odds in fjq.get('items', {}).items():
            entry['总进球'][name] = odds

        # 半全场（FBQC）
        fbqc = plays.get('FBQC', {})
        for name, odds in fbqc.get('items', {}).items():
            entry['半全场'][name] = odds

        odds_data[date_key] = entry
        legacy_odds_data[f"{h} vs {g}"] = {**entry, 'date_key': date_key}

    return odds_data, legacy_odds_data


ODDS_JS_PREFIX = 'globalThis.JINBET_ODDS = '


def read_odds_js():
    try:
        with open(ODDS_JS, encoding='utf-8-sig') as file:
            content = file.read().strip()
    except FileNotFoundError:
        return {}

    if not content.startswith(ODDS_JS_PREFIX) or not content.endswith(';'):
        raise ValueError("odds_data.js 格式无效")
    snapshot = json.loads(content[len(ODDS_JS_PREFIX):-1])
    if not isinstance(snapshot, dict) or not isinstance(snapshot.get('data'), dict):
        raise ValueError("odds_data.js 缺少赔率数据")
    return snapshot['data']


def write_odds_files(odds_data, legacy_odds_data):
    if not odds_data:
        raise ValueError("没有可写入的比赛赔率")

    updated = datetime.datetime.now().strftime('%Y-%m-%d %H:%M')
    legacy_payload = json.dumps(
        {'updated': updated, 'count': len(legacy_odds_data), 'data': legacy_odds_data},
        ensure_ascii=False, indent=2
    )
    merged_odds = {**read_odds_js(), **odds_data}
    js_payload = json.dumps(
        {'updated': updated, 'count': len(merged_odds), 'data': merged_odds},
        ensure_ascii=False, indent=2
    )

    write_odds_file(ODDS_JSON, legacy_payload)
    write_odds_file(ODDS_JS, f"{ODDS_JS_PREFIX}{js_payload};\n")


def write_odds_file(path, content):
    temp_path = None
    try:
        with tempfile.NamedTemporaryFile(
            mode='w', encoding='utf-8', dir=os.path.dirname(path),
            prefix='odds_data.', suffix='.tmp', delete=False
        ) as temp_file:
            temp_path = temp_file.name
            temp_file.write(content)
        os.replace(temp_path, path)
        temp_path = None
    finally:
        if temp_path is not None:
            os.unlink(temp_path)

    log(f"已写入 {path}")


# ── 定时任务配置 ─────────────────────────

def setup_cron():
    script_path = os.path.abspath(__file__)
    python_path = sys.executable or '/usr/bin/python3'

    log("=" * 50)
    log("定时任务配置说明")
    log("=" * 50)
    log("")
    log("【方案A】crontab（每分钟执行一次）:")
    log(f"  (1) 运行: crontab -e")
    log(f"  (2) 添加一行:")
    log(f"      0 * * * * {python_path} {script_path} >> {LOG_FILE} 2>&1")
    log("")
    log("【方案B】直接运行以下命令配置 cron（需要 sudo）:")
    log(f"  echo '0 * * * * {python_path} {script_path} >> {LOG_FILE} 2>&1' | crontab -")
    log("")
    log(f"日志文件: {LOG_FILE}")
    log(f"查看日志: tail -f {LOG_FILE}")

# ── Main ──────────────────────────────────

def main():
    parser = argparse.ArgumentParser(description='网易竞彩足球赔率自动更新')
    parser.add_argument('--cron', action='store_true', help='显示定时任务配置说明')
    parser.add_argument('--test', action='store_true', help='测试抓取和转换，不写入赔率文件')
    args = parser.parse_args()

    if args.cron:
        setup_cron()
        return

    log("=" * 50)
    log("网易竞彩足球赔率自动更新 - 开始执行")
    log("=" * 50)

    try:
        # ① 抓取网易页面
        log("① 抓取网易页面...")
        html_content = fetch_163()
        log(f"  ✅ 页面大小: {len(html_content)} bytes")

        # ② 解析比赛数据
        log("② 解析比赛数据...")
        matches = extract_matches(html_content)
        log(f"  ✅ 解析到 {len(matches)} 场比赛")

        odds_data, legacy_odds_data = convert_to_odds_data(matches)
        log(f"转换完成: {len(odds_data)} 场")

        if args.test:
            for date_key, entry in list(odds_data.items())[:5]:
                log(f"  {date_key} 联赛:{entry['league']}")
            return

        write_odds_files(odds_data, legacy_odds_data)

    except Exception as e:
        log(f"❌ 执行失败: {e}")
        import traceback
        traceback.print_exc()
        sys.exit(1)

if __name__ == '__main__':
    main()
