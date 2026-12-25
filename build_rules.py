#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""
Jinx 只拦广告规则生成器

1. 从 AdGuard 过滤器仓库拉取「第三方广告域名」段落；
2. 用固定清洗规则重制：只留广告专用域名，剔除统计/归因/推送/共享 CDN/App 主域；
3. 输出 Jinx 可直接导入/订阅的规则文件；内容没变化时不写文件，避免无意义提交。

设计原则：只做域名级黑名单；宁漏拦不误杀；输出稳定有序，方便 git diff 审阅。
"""

from __future__ import annotations

import datetime as dt
import ipaddress
import re
import sys
import urllib.request
from pathlib import Path

SRC = {
    "world": "https://raw.githubusercontent.com/AdguardTeam/AdguardFilters/master/MobileFilter/sections/adservers.txt",
    "cn": "https://raw.githubusercontent.com/AdguardTeam/AdguardFilters/master/ChineseFilter/sections/adservers.txt",
    # 可选加强源：anti-AD 的纯域名清单（国内 App 广告覆盖更全）
    "extra": "https://anti-ad.net/domains.txt",
    # 可选统计/埋点源：Geosite 分类 telemetry 清单
    "telemetry": "https://raw.githubusercontent.com/GameXG/Geosite2Surge/main/data/category-telemetry",
}

# 推送 / 深链 / 归因 SDK：拦了会断通知、断跳转，不进统计清单
TELEMETRY_DROP = ("onesignal", "pushwoosh", "airship", "getui", "jpush", "hms", "branch.io",
                  "appsflyer", "adjust.com", "singular", "kochava", "braze", "appboy",
                  "moengage", "iterable", "adeven")

# 手工补充的国内埋点/统计域名（上游分类清单未覆盖），已确认非广告、非推送、非主功能
TELEMETRY_EXTRA = ["mon.zijieapi.com", "dig.bdurl.net"]

# 加强源里只保留名字带广告标识的域名，避免把统计/业务域名一起拦掉
EXTRA_MARKER = re.compile(
    r"(^|[.-])(ad|ads|adv|adx|adserver|adserve|adapi|adpush|adspot|adbot|adsdk|adn|"
    r"dsp|rtb|gdt|tanx|mobads|pangle|impdsp|adkwai|csj|gromore|beizi|mintegral)([.-]|$)"
)

ROOT = Path(__file__).resolve().parent
DATE_PLACEHOLDER = "__BUILD_DATE__"

EXCLUDE_EXACT = set(
    """
csi.gstatic.com iadsdk.apple.com httpdns.bilivideo.com dataflow.biliapi.com
h-adashx.ut.taobao.com plugin.mobopay.baidu.com usp1.baidu.com
nbcollect.kugou.com nbcollectretry.kugou.com d.kugou.com serveraddr.service.kugou.com
dm.toutiao.com dm.isnssdk.com
news-cdn.site news-img.site pic-stash.com cdn-image.com gallerieshub.com
cmshow.gtimg.cn data2.doodlemobile.com api.newsfeed.intl.miui.com abtest.mistat.xiaomi.com
bi.yeshen.com agent.tamedia.com.tw activity.browser.intl.miui.com
analytics.scalemonk.com cads.scalemonk.com mmp001.scalemonk.com
api.itpub.cloud mt-api.itpub.cloud mmp-api.itpub.cloud
app.adjust.net.in app.adjust.world skadsdk.appsflyer.com skadnetwork.singular.net i.singular.net
sdk-api-v1.singular.net ad-x.co.uk kochava.com flurry.com flurry.cachefly.net comscore.com
imrworldwide.com scorecardresearch.com leanplum.com appboy-images.com iad.appboy.com dev.appboy.com
config.appjolt.com sessionm.com upsight.com 883.engine.mobileapptracking.com abtest.swrve.com
ad.apsalar.com e.apsalar.com a.line.me appgift.sinaapp.com downloadshi.b-cdn.net
behance.vo.llnwd.net teachscape.vo.llnwd.net tmz.vo.llnwd.net synthes.vo.llnwd.net
videoplus.vo.llnwd.net wdig.vo.llnwd.net abbott.vo.llnwd.net cp.pushwoosh.com ha-api.pushwoosh.com
global-staticplat.cdn.bcebos.com api2.wshareit.com api-v2.shareitgames.com api.usebutton.com
""".split()
)

EXCLUDE_PARENT = (
    "umeng.com", "appsflyer.com", "adjust.com", "singular.net", "braze.com", "appboy.com",
    "kochava.com", "flurry.com", "comscore.com", "imrworldwide.com", "scorecardresearch.com",
    "scalemonk.com", "apptentive.com", "newrelic.com", "bugly.qq.com", "crashlytics.com", "sentry.io",
)

CANONICAL = ["doubleclick.net", "googlesyndication.com", "googleadservices.com", "inmobi.com", "admost.com"]

CN_MARKER = re.compile(
    r"(^|[.-])(ad|ads|adv|adx|adserver|adserve|adapi|adpush|adspot|adbot|adsdk|dsp|rtb|gdt|tanx|mobads|pangle|impdsp|adkwai)([.-]|$)"
)
CN_DROP_SHARED = ("onelink.me", "jstatic.xyz", "justacdn.net", "b-cdn.net", "cloudfront.net", "run.app", "bnq86.com")
CN_BRAND_OK = (
    "holmesmind.com", "etoolads.cn", "dlads.cn", "tagtoo.co", "fancydsp.com",
    "itadapi.ithome.com.tw", "ad.ettoday.net", "adbot.tw", "adbottw.net", "adserve.work", "ad.zui.com",
)

LITE = [
    "doubleclick.net", "googlesyndication.com", "googleadservices.com", "applovin.com",
    "a.applvn.com", "unityads.unity3d.com", "mediation.unity3d.com", "inmobi.com",
    "inmobi.cn", "mintegral.com", "pangle.io", "pangolin-sdk-toutiao.com",
    "pangolin16.isnssdk.com", "tanx.com", "alimama.com", "gdt.qq.com", "e.qq.com",
    "pos.baidu.com", "mobads.baidu.com", "open.e.kuaishou.com", "open.e.kuaishou.cn",
    "adkwai.com", "ad.weibo.com", "ad.youku.com", "cad.youku.com", "ad.tencentmusic.com",
    "startappservice.com", "vungle.com", "chartboost.com", "adcolony.com", "fyber.com",
    "supersonicads.com", "tapjoy.com", "criteo.com", "trc.taboola.com", "adsrvr.org",
    "adform.com", "adition.com", "mobfox.com", "admost.com", "cdn-api.admost.com",
    "anythinktech.com", "toponadss.com", "tradplusad.com", "appnext-a.akamaihd.net",
    "global.appnext.com", "vserv.mobi",
]

ALLOWLIST = """
apple.com icloud.com mzstatic.com weixin.qq.com wechat.com alipay.com unionpay.com
itunes.apple.com apps.apple.com iosapps.itunes.apple.com bag.itunes.apple.com
amp-api.apps.apple.com appstore.com cdn-apple.com aaplimg.com apple-dns.net
alicdn.com hdslb.com bilivideo.com pstatp.com douyinpic.com jd.com tmall.com amap.com
12306.cn icbc.com.cn abchina.com cmbchina.com paypal.com stripe.com wx.qq.com qpic.cn
qlogo.cn myqcloud.com volces.com bdstatic.com
""".split()


def fetch(url: str) -> str:
    req = urllib.request.Request(url, headers={"User-Agent": "jinx-ad-only-rules/1.0"})
    last_err: Exception | None = None
    for _ in range(3):
        try:
            with urllib.request.urlopen(req, timeout=60) as resp:
                return resp.read().decode("utf-8", "ignore")
        except Exception as exc:  # noqa: BLE001
            last_err = exc
    raise SystemExit(f"拉取失败：{url}\n{last_err}")


def parse_adblock(text: str) -> list[str]:
    out: list[str] = []
    for line in text.splitlines():
        line = line.strip()
        if not line.startswith("||"):
            continue
        out.append(line[2:].split("^")[0].strip().lower().rstrip("."))
    return out


def valid(domain: str) -> bool:
    if not domain or any(ch in domain for ch in "/*$_ ") or ".." in domain:
        return False
    if domain.startswith(".") or domain.endswith("."):
        return False
    if len(domain.split(".")) < 2:
        return False
    if not re.fullmatch(r"[a-z0-9.-]+", domain):
        return False
    if re.fullmatch(r"[0-9.]+", domain):
        try:
            ipaddress.ip_address(domain)
            return False
        except ValueError:
            pass
    if domain in EXCLUDE_EXACT:
        return False
    return not any(domain == p or domain.endswith("." + p) for p in EXCLUDE_PARENT)


def keep_cn(domain: str) -> bool:
    if any(domain == s or domain.endswith("." + s) for s in CN_DROP_SHARED):
        return False
    if any(domain.endswith(b) for b in CN_BRAND_OK):
        return True
    return bool(CN_MARKER.search(domain))


def header(count: int, title: str, note: str) -> str:
    return f"""# ============================================================
#  {title}
#  版本 v1.0 ｜ 更新 {DATE_PLACEHOLDER} ｜ 规则 {count} 条
# ------------------------------------------------------------
#  设计目标
#   1. 只拦「第三方广告投放」域名：开屏、插屏、激励视频、信息流广告、Banner；
#   2. 不碰登录、支付、推送、图片/视频 CDN、接口主域，尽量不影响 App 正常使用；
#   3. 纯域名黑名单，不做元素隐藏、不改写响应内容。
#
#  收录标准
#   · 域名只用于广告投放 / 广告素材 / 广告计费，或属于广告 SDK 的专用端点；
#   · 已剔除统计、归因、埋点、崩溃上报类域名；
#   · 已剔除 App 主域与共享基础设施；共享域名下的广告路径见文件末尾「按需开启」。
#
#  Jinx 内建议设置
#   · 规则 → 第三方规则 → 新增/订阅 → 填入本文件的 raw 地址；
#   · 深度拦截 → 拦截范围选「黑名单」（不要选「全局」）；
#   · 深度拦截 → TLS 握手失败、HTTP/2 解析失败 → 选「放行」。
#
#  {note}
# ============================================================

"""


def main() -> int:
    world_all = [d for d in dict.fromkeys(parse_adblock(fetch(SRC["world"]))) if valid(d)]
    cn_raw = [d for d in dict.fromkeys(parse_adblock(fetch(SRC["cn"]))) if valid(d)]
    world = sorted(set(world_all))
    cn = sorted(set(d for d in cn_raw if keep_cn(d)) - set(world) | {
        d for d in ("tanx.com", "alimama.com", "cpro.baidu.com", "gdt.qq.com", "pangolin-sdk-toutiao.com")
        if d not in set(world)})
    block = sorted(set(world) | set(cn) | set(CANONICAL))

    if not 400 <= len(block) <= 4000:
        print(f"规则条数异常：{len(block)}，疑似上游结构变化，终止写入。", file=sys.stderr)
        return 1

    lite = [d for d in dict.fromkeys(LITE) if d in set(block)]
    allow = [d for d in dict.fromkeys(ALLOWLIST)
             if not any(b == d or b.endswith("." + d) for b in block)]

    # 可选加强源：拿不到就跳过，绝不影响主规则生成
    extra: list[str] | None = None
    try:
        raw_extra = fetch(SRC["extra"]).splitlines()
        cand = []
        for line in raw_extra:
            d = line.strip().lower()
            if not d or d.startswith("#") or d.startswith("!") or " " in d:
                continue
            cand.append(d)
        picked = sorted({d for d in cand
                         if valid(d) and EXTRA_MARKER.search(d) and d not in set(block)})
        extra = picked if len(picked) >= 200 else None
        if extra is None:
            print(f"加强源条数异常（{len(picked)}），本次跳过加强清单。", file=sys.stderr)
    except SystemExit:
        print("加强源拉取失败，本次跳过加强清单。", file=sys.stderr)

    # 可选统计/埋点源：同样允许拉取失败而不影响主规则
    telemetry: list[str] | None = None
    try:
        tele_src = fetch(SRC["telemetry"]).splitlines()
        t = set()
        for line in tele_src:
            m = re.match(r"^DOMAIN(?:-SUFFIX)?,([a-z0-9.-]+)", line.strip())
            if not m:
                continue
            d = m.group(1).lower()
            if not valid(d) or any(d == a or d.endswith("." + a) for a in ALLOWLIST):
                continue
            if any(x in d for x in TELEMETRY_DROP):
                continue
            t.add(d)
        t.update(TELEMETRY_EXTRA)
        telemetry = sorted(t) if len(t) >= 100 else None
        if telemetry is None:
            print(f"统计源条数异常（{len(t)}），本次跳过统计清单。", file=sys.stderr)
    except SystemExit:
        print("统计源拉取失败，本次跳过统计清单。", file=sys.stderr)

    full = header(len(block), "Jinx 第三方规则：只拦广告（Ad-Only）",
                  "数据来源：AdGuard MobileFilter / ChineseFilter 广告域名段，清洗重制，遵循 GPLv3。")
    full += "# ------------------------------------------------------------\n# 一、全球广告网络与移动广告 SDK\n# ------------------------------------------------------------\n"
    full += "".join(d + "\n" for d in world)
    full += "\n# ------------------------------------------------------------\n# 二、国内广告联盟与广告 SDK\n# ------------------------------------------------------------\n"
    full += "".join(d + "\n" for d in cn)
    full += """
# ------------------------------------------------------------
# 三、共享域名下的广告路径（默认注释，按需开启）
# ------------------------------------------------------------
# 同一域名既承载正文又承载广告时，域名级拦截会误伤功能。
# 这种情况只拦路径，一次开一条，开完立刻验证对应 App 是否正常。
#
# https://*.example.com/api/ad/*
# https://*.example.com/ad-material/*
# https://ad.example.com/splash/config
"""

    lite_txt = header(len(lite), "Jinx 第三方规则：只拦广告 · 精简版",
                      "只含最高频的主流广告网络，适合先小步试；完整版见 jinx-ad-only.txt。")
    lite_txt += "".join(d + "\n" for d in lite)

    hosts = ("# Jinx 第三方规则（hosts 兜底格式）\n"
             "# 主文件导入后规则数为 0 时改用本文件。\n"
             + "".join(f"0.0.0.0 {d}\n" for d in block))

    allow_txt = f"""# ============================================================
#  Jinx 白名单：功能保护（可选，按需启用）
#  更新 {DATE_PLACEHOLDER} ｜ {len(allow)} 条
# ------------------------------------------------------------
#  白名单优先级高于黑名单，放行一个主域会连带放行该主域下的广告。
#  所以这里只放「与广告无关、误拦后影响明显」的功能域名，请逐条按需启用。
# ============================================================

""" + "".join(d + "\n" for d in allow)

    outputs = {
        ROOT / "jinx-ad-only.txt": full,
        ROOT / "jinx-ad-only-lite.txt": lite_txt,
        ROOT / "jinx-ad-only-hosts.txt": hosts,
        ROOT / "jinx-allowlist.txt": allow_txt,
    }

    if extra is not None:
        extra_txt = f"""# ============================================================
#  Jinx 可选加强清单：国内 App 广告域名（anti-AD 筛选）
#  更新 {DATE_PLACEHOLDER} ｜ {len(extra)} 条
# ------------------------------------------------------------
#  主规则 jinx-ad-only.txt 覆盖不到的长尾国内广告域名，从 anti-AD
#  （112k 域名）里筛「名字带广告标识」的挑出来，不含统计/业务域名。
#
#  用法：单独加一条订阅。装上后广告更少，但个别 App 若出现异常
#        （白屏、图片不显示、登录失败），把它被拦的域名加进白名单即可。
#  不想承担风险就别订阅它，主规则照常工作。
# ============================================================

""" + "".join(d + "\n" for d in extra)
        outputs[ROOT / "jinx-cn-extra.txt"] = extra_txt

    if telemetry is not None:
        tele_txt = f"""# ============================================================
#  Jinx 可选加强清单：统计 / 埋点 / 崩溃上报（Telemetry）
#  更新 {DATE_PLACEHOLDER} ｜ {len(telemetry)} 条
# ------------------------------------------------------------
#  与广告规则分开订阅：这里拦的是「使用统计、行为上报、崩溃日志」，
#  不是广告。拦截后不影响打开 App，但会：
#   · 停止向 SDK 上报使用数据；
#   · 部分 App 的崩溃上报 / 内测反馈功能失效（一般用户无感）。
#
#  已刻意排除：推送 SDK、深链跳转、归因平台（拦了会断通知、断分享）。
#  个别 App 若出现异常（计数错乱、客服反馈通道失效），把被拦域名加白名单。
# ============================================================

""" + "".join(d + "\n" for d in telemetry)
        outputs[ROOT / "jinx-telemetry.txt"] = tele_txt

    # 合并全集：主规则 + 国内加强 + 激励广告 + 统计埋点，一个订阅链接全包
    reward: list[str] = []
    reward_file = ROOT / "jinx-reward-ads.txt"
    if reward_file.exists():
        for line in reward_file.read_text(encoding="utf-8").splitlines():
            d = line.strip().lower()
            if valid(d):
                reward.append(d)
    all_domains = sorted(set(block) | set(extra or []) | set(telemetry or []) | set(reward))
    all_txt = f"""# ============================================================
#  Jinx 合并全集：广告 + 国内加强 + 激励广告 + 统计埋点（All-in-One）
#  更新 {DATE_PLACEHOLDER} ｜ {len(all_domains)} 条
# ------------------------------------------------------------
#  这是一个文件合并了下面几份清单，只想用一条订阅就填本地址：
#   · jinx-ad-only.txt     主广告规则（全球 + 国内广告 SDK）
#   · jinx-cn-extra.txt    国内长尾广告域名
#   · jinx-reward-ads.txt   穿山甲/巨量激励广告接口
#   · jinx-telemetry.txt   统计 / 埋点 / 崩溃上报
#
#  注意：订阅本全集后，不要再重复订阅上面任意单份，避免条数翻倍。
#  若某个 App 出现异常（白屏、不显示图、登录失败、通知收不到），
#  先停用本全集、改用主规则 jinx-ad-only.txt，再逐条把被拦域名加白名单。
# ============================================================

""" + "".join(d + "\n" for d in all_domains)
    outputs[ROOT / "jinx-all.txt"] = all_txt

    today = dt.datetime.now(dt.timezone(dt.timedelta(hours=8))).strftime("%Y-%m-%d")
    changed = []
    for path, body in outputs.items():
        path.parent.mkdir(parents=True, exist_ok=True)
        if path.exists():
            raw = path.read_bytes()
            old = raw.replace(b"\r\n", b"\n").decode("utf-8", "ignore")
            same_text = re.sub(r"更新 \d{4}-\d{2}-\d{2}", "更新 __BUILD_DATE__", old) == body
            # 文本一致且换行仍是 LF 才算真正无变化；CRLF 会触发重写，避免下游 grep/hosts 解析异常
            if same_text and b"\r\n" not in raw:
                print(f"无变化：{path.name}")
                continue
        path.write_text(body.replace(DATE_PLACEHOLDER, today), encoding="utf-8", newline="\n")
        changed.append(path.name)

    print(f"规则 {len(block)} 条（全球 {len(world)} / 国内 {len(cn)}），精简 {len(lite)} 条，白名单 {len(allow)} 条")
    print("已更新：" + ("、".join(changed) if changed else "无"))
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
