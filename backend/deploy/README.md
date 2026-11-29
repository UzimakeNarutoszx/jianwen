# 见闻云服务器部署

2026-11-01 部署到阿里云北京 Ubuntu 22.04，公网 IP：8.147.110.194。

- 网页验收：http://8.147.110.194/jianwen/
- 健康检查：http://8.147.110.194/health
- 项目目录：`/opt/jianwen`
- 后端：`jianwen.service`，专用 `jianwen` 用户、单 worker，监听 `127.0.0.1:8000`。
- MySQL：仅本机访问，数据库 `ENS_Project`，应用账号 `jianwen`。
- Nginx：宿主机 `/etc/nginx/sites-available/jianwen` 已停用（归档）；线上由 1Panel OpenResty 容器代理 API、静态图片及公开视频，见下节。
- 密钥：服务器 `/opt/jianwen/backend/.env`，权限 `640 root:jianwen`，不在代码包内。
- `SEED_CONTENT_ON_STARTUP=false`：保留迁移内容，跳过种子数据重写。
- 应用时区：`Asia/Shanghai`，与原数据库历史时间约定一致。

## 线上实际拓扑（2026-11-22 核实）

对外服务由 1Panel 的 OpenResty 容器 `1Panel-openresty-7PTV`（镜像 `1panel/openresty:1.31.8.1-2-1-noble`）在 80/443 提供，宿主机自带的 `nginx` 服务是 `inactive`，`/etc/nginx/sites-available/jianwen` 已不是线上配置。站点 vhost 在宿主机 `/opt/1panel/jianwen.xin/conf.d/jianwen.xin.conf`，挂载进容器的 `/usr/local/openresty/nginx/conf/conf.d`。

- 改站点配置：编辑 `/opt/1panel/jianwen.xin/conf.d/*.conf`，再 `docker exec 1Panel-openresty-7PTV openresty -t && docker exec 1Panel-openresty-7PTV openresty -s reload`。
- 部署网页静态文件：用仓库脚本 `scripts/deploy-webpage.sh`（默认 dry-run，只允许显式路径；不会把 `webpage/jianwen/` 当成根目录同步）。
- MIME 类型见下节，换机/重建容器后必须重新执行。

## 部署网页（必做）

```bash
# 1) 看差异（md5 + rsync -n），确认清单里没有 webpage/jianwen/* -> /webpage/* 的映射
scripts/deploy-webpage.sh
# 2) 只发布改动的文件；禁止 --delete
scripts/deploy-webpage.sh --only data/weekly-videos.json --apply
# 3) 大体积成片按需同步（默认不同步）
scripts/deploy-webpage.sh --with-media --only assets/weekly-video/2026-W47/ --apply
```

## MIME 类型（部署必做）

`.vtt` 必须返回 `text/vtt`，否则每周视频的 `<track>` 字幕会被当 `application/octet-stream` 拒绝加载。线上 MIME 表是宿主机文件 `/opt/1panel/apps/openresty/openresty/conf/mime.types`（挂载为容器 `conf/mime.types`），重建容器或换机会丢失，因此必须执行仓库里的幂等脚本：

```bash
bash backend/deploy/mime-types-vtt.sh
```

脚本会：检测 `text/vtt vtt;` 是否存在 → 缺失则备份后追加 → 校验容器内挂载副本 → `openresty -t`（失败自动回滚）→ `openresty -s reload` → 用线上 `captions.vtt` 实测 `content-type`。可重复执行。

## 检查和维护

```bash
systemctl status jianwen --no-pager
journalctl -u jianwen -n 100 --no-pager
systemctl restart jianwen
nginx -t
curl -fsS http://127.0.0.1:8000/health
```

Nginx 日志：`/var/log/nginx/jianwen-access.log`、`/var/log/nginx/jianwen-error.log`。

## 每日内容与朗读

今日 5 篇由 `jianwen.service` 里的调度线程在内容日期 06:00 后生成。AI 输出必须正好 5 篇、每篇 3 段 160–300 字，引用只能来自当天或前一天的 gov.cn 素材；不通过会重试 3 轮，每轮把上一轮的具体失败原因（第几篇第几段几个字）回喂模型。

3 轮都不通过时接口回退到上一天或种子池，于是「今天的文章都是之前的」；朗读脚本只接受当天日期的文章，回退期间会跳过全部文章，所以语音也空。手动重生成：

```bash
cd /opt/jianwen/backend
# 打印当天集合每篇的引用日期与校验结果；默认按 06:00 换日规则取今天
sudo -u jianwen env PYTHONPATH=/opt/jianwen/backend .venv/bin/python scripts/regenerate_daily_content.py
# 指定日期 / 强制重做
sudo -u jianwen env PYTHONPATH=/opt/jianwen/backend .venv/bin/python scripts/regenerate_daily_content.py --date 2026-11-29 --force
```

文章生成完再补当天朗读（5 篇 × 2 个声音，几分钟）：

```bash
TZ=Asia/Shanghai /opt/jianwen/tts/run.sh 2026-11-29
tail -f /opt/jianwen/tts/logs/2026-11-29.log
curl -s http://127.0.0.1:8000/api/v1/content/today/audio | head -c 400
```

`jianwen-tts.timer` 每天 06:20/07:00/08:00/09:00/09:30 各跑一次；当天还没有文章时脚本以退出码 2 结束，systemd 显示 failed，这是「等下一班」的正常状态。

## 数据与备份

已导入 31 张表，验收时账号 2、文章 63、收藏 1、浏览历史 13、问问记录 44。正常后台任务可能继续更新文章等内容。

每日北京时间 03:30 由 `jianwen-backup.timer` 执行数据库备份，保存到 `/var/backups/jianwen`。备份仅在同一台服务器上，没有自动删除策略；需要定期检查磁盘、下载备份，后续增加异地备份。原始上传文件在 `/root`。用户上传目录为 `/opt/jianwen/backend/uploads`，数据库定时备份不包含上传文件。

```bash
systemctl list-timers jianwen-backup.timer
systemctl start jianwen-backup.service
ls -lh /var/backups/jianwen
```

## 验收边界

公网 TCP 80 已由用户放行。3306、8000 不应对公网开放。

当前仅 HTTP 验收，尚未配置域名、备案和 HTTPS；账号登录等敏感操作应在 HTTPS 配好后验证。

短信配置已从本机迁移，未实际发送测试短信。AI 已切换到 DeepSeek 官方 `https://api.deepseek.com/v1`，模型 `deepseek-chat`，模型列表及最小聊天请求均返回 HTTP 200；聊天回复为“连接正常”。密钥仅存于服务器配置，不写入源码。每次使用 dotenv 更新配置后，需重新确认文件属组为 `root:jianwen`、权限为 `640`，防止临时文件替换导致属组改变。

节目目录登记了 3 期周视频，另有 1 个宣传视频，均已上传。周视频 Range 请求、封面和字幕检查通过，宣传视频公网 Range 检查通过。

图片改为使用后端 `/static/images/*.jpg` 的压缩封面（约 100–210KB），不再请求网页目录 5–7MB 的原始 PNG。Nginx 为 `.mjs` 显式配置 `application/javascript`，确保周视频列表模块正常执行；浏览器已验证列表、元数据及实际播放。

回滚前备份包括 `/var/backups/jianwen/source-before-service.tar.gz`、`env-before-service` 和启动前 SQL 压缩备份。还原数据库会覆盖运行后的新数据，必须先另行备份和确认。
