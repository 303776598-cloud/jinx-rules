# Jinx 只拦广告 · 自动更新仓库

这个仓库解决一件事：**规则会自己更新，你只订阅一次地址。**

每天定时从上游重算「只拦广告」的域名清单，内容有变化才提交；Jinx 的第三方规则支持后台按小时检查更新，于是它会自己拉到新版，不用再手动导文件。

## 目录结构（全部在仓库根目录，方便网页上传）

```
.github/workflows/update-rules.yml   每天 03:17（北京时间）自动生成并提交
build_rules.py                       生成器：拉上游、清洗、重写文件

jinx-ad-only.txt                     完整版主规则（约 870 条，先订阅这个）
jinx-ad-only-lite.txt                精简版（47 条，先试水用）
jinx-ad-only-hosts.txt               hosts 兜底格式
jinx-allowlist.txt                   功能保护白名单（35 条，本地按需启用）

jinx-cn-extra.txt                    可选加强：国内 App 广告长尾域名（约 930 条）
jinx-reward-ads.txt                  可选：穿山甲/巨量激励广告专项（10 条，静态）
jinx-telemetry.txt                   可选：统计/埋点/崩溃上报（236 条，独立开关）
jinx-all.txt                         合并全集（上面四份合并，一条订阅全包）
```

## 订阅地址

**一条链接全包（推荐，只填这个）**：广告 + 国内加强 + 激励广告 + 统计埋点，合并在一个文件里。

```
https://raw.githubusercontent.com/303776598-cloud/jinx-rules/main/jinx-all.txt
```

raw 慢可换 jsDelivr：

```
https://cdn.jsdelivr.net/gh/303776598-cloud/jinx-rules@main/jinx-all.txt
```

> 订阅 `jinx-all.txt` 后，不要再重复订阅下面任意单份，避免条数翻倍。

想分开控制，再按需加单份：

主规则（只拦广告，最稳）：

```
https://raw.githubusercontent.com/303776598-cloud/jinx-rules/main/jinx-ad-only.txt
```

可选加强：

```
https://raw.githubusercontent.com/303776598-cloud/jinx-rules/main/jinx-cn-extra.txt
https://raw.githubusercontent.com/303776598-cloud/jinx-rules/main/jinx-reward-ads.txt
https://raw.githubusercontent.com/303776598-cloud/jinx-rules/main/jinx-telemetry.txt
```

国内直连 raw 慢可把域名换成 jsDelivr（有缓存，见 FAQ）：

```
https://cdn.jsdelivr.net/gh/303776598-cloud/jinx-rules@main/jinx-ad-only.txt
```

打开 Jinx →「规则」→「第三方规则」→ 新增 →「订阅」→ 粘贴地址 → 保存并启用。

> 仓库里的文件名刻意用 ASCII，避免中文名在订阅 URL 里被编码出错。

### 各清单怎么选

| 文件 | 拦什么 | 风险 |
| --- | --- | --- |
| jinx-ad-only.txt | 广告网络、广告 SDK | 最低，只收广告专用域名 |
| jinx-cn-extra.txt | 国内长尾广告域名 | 低，个别 App 异常就把被拦域名加白名单 |
| jinx-reward-ads.txt | 激励视频广告接口 | 拦后激励解锁可能失效，纯广告清理用 |
| jinx-telemetry.txt | 使用统计、行为上报、崩溃日志 | 不影响打开 App；已排除推送/深链/归因 SDK |

## 每天它做了什么

1. 拉 AdGuard `MobileFilter` / `ChineseFilter` 的 `adservers` 段；
2. 解析 `||domain^`，只取域名；
3. 过一遍剔除名单：统计、归因、埋点、推送、共享 CDN、App 主域（见 `EXCLUDE_*`）；
4. 国内清单只留「名字里明确带广告标识」的域名，其余噪声丢弃；
5. 另从 anti-AD 域名清单筛国内广告长尾，生成 `jinx-cn-extra.txt`；
6. 从 Geosite telemetry 分类筛统计/埋点域名，生成 `jinx-telemetry.txt`；
7. 去重排序，重写各规则文件；**内容没变就不写文件、不提交**（比对时忽略日期行）。

## 怎么确认它在工作

- Actions 日志末尾会打印各清单条数与 `已更新：...`；
- 规则文件头部的 `更新 YYYY-MM-DD` 是最后一次**真实变更**的日期，不是每天刷新；
- Jinx 里看该规则组的条数是否与仓库一致。

## 想调整规则

| 目标 | 做法 |
| --- | --- |
| 永久多拦一个域名 | 改 `build_rules.py`，加到 `CANONICAL`，或调整 `EXCLUDE_*` |
| 永久放行某个域名 | 不要改仓库，直接在 Jinx 白名单里加，优先级更高、可控 |
| 换更新频率 | 改 `.github/workflows/update-rules.yml` 里的 `cron`（cron 用 UTC，北京时间减 8 小时） |
| 想只跑精简版 | 订阅 `jinx-ad-only-lite.txt` 即可，规则源是同一次生成 |

## FAQ

**跑完没有提交？** 大概率是 `Settings → Actions → General → Workflow permissions` 还是只读，改成 Read and write 再手动 Run 一次。

**定时不准？** GitHub 的 schedule 是排队执行，延迟几分钟到半小时都正常。仓库连续 60 天没有任何活动，定时任务会被自动暂停，手动 Run 一次即可恢复。

**Jinx 里还是旧规则？** `raw.githubusercontent.com` 有几分钟 CDN 缓存；jsDelivr 对 `@main` 的缓存更久（约 12 小时）。要尽快生效就用 raw 地址。

**上游改版导致规则变少？** 主规则脚本设了 400 条下限，低于它直接失败退出，不会把残缺清单推上去。

**可以用私有仓库吗？** 不行，raw 私有地址需要 token，Jinx 填不了，请保持 Public。

**会不会误拦导致 App 打不开？** 广告规则只收广告专用域名，且剔除了统计/推送/CDN/主域；telemetry 清单单独订阅、已排除推送与跳转 SDK。万一仍出问题，按 `jinx-allowlist.txt` 的做法逐条放行并复测。

## 许可

域名主体来自 AdGuard 过滤器（GPLv3）的广告域名段与 Geosite 分类清单，经清洗与重制；本仓库生成物同样以 GPLv3 提供。
