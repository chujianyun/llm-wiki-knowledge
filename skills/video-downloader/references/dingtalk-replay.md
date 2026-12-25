# 钉钉直播回放下载

适用于 `n.dingtalk.com/dingding/live-room/index.html` 这类带 `roomId`、`liveUuid` 的回放链接。优先在可用浏览器中打开原链接，确认标题、回放状态和时长。页面显示登录、权限不足、回放删除或过期时，按真实状态处理；本流程不绕过访问权限。正在直播的流不按完整回放交付。

## 关键经验

一次实际下载中，网页可正常播放约 23 分钟的回放，直接用 curl/ffmpeg 请求播放器的 m3u8 却返回 403，浏览器资源打包也失败。读取浏览器正常播放时已经收到的 m3u8 响应体后，其中带独立 `auth_key` 的 43 个 TS 分片可以下载，最终无损合并为含 H.264 视频和 AAC 音频的 1080p MP4。

因此，**m3u8 直链 403 不等于回放不可下载**。这只是在该回放中验证的行为，不推断所有钉钉回放都相同，也不把未确认的原因归为 Cookie、Referer、IP 或一次性令牌问题。

## 1. 取得实际播放清单

使用当前环境支持的浏览器工具，先读取该工具的文档。若使用 CUA，所有浏览器操作通过 `mcp__cua_repl` 完成，不另开 Playwright/CDP 客户端。浏览器保持后台，除非需要用户登录或交接。

1. 打开用户的原始页面；Markdown 中转义的 `\&` 还原为 `&`。
2. 检查页面是否已进入回放，记录标题和时长。只读 DOM 中的 `video.currentSrc` 可定位当前清单，但它不保证能在浏览器外重新请求。
3. 直链可以访问时使用正常下载路径；直链返回 403 而页面可播放时，读取**同一次正常播放的 Network 响应体**，避免反复盲试请求头、代理或令牌。
4. 在必要时启用网络记录，再刷新一次页面或触发正常播放。用 `Network.responseReceived` 定位成功的 m3u8 请求及其 `requestId`，读取 `Network.getResponseBody`。保留响应中的所有分片 URL、查询参数和顺序。
5. 将完整响应对象保存为本地临时 JSON，或将解码后的原始文本保存为临时 `.m3u8`。响应体 `base64Encoded: true` 时必须解码；下面的脚本可直接读响应 JSON，无需手抄分片哈希。

CUA 已建立 `tab`、读取 CDP capability 文档后的示例：

```javascript
const cdp = await tab.capabilities.get('cdp');
await cdp.send('Network.enable');
const start = await cdp.readEvents({methods: ['Network.responseReceived']});
await tab.reload();
await tab.getAXState();
let page = await cdp.readEvents({
  afterSequence: start.cursor,
  methods: ['Network.responseReceived'],
  limit: 1000
});
// 对 page.events 按 response.url 中的 .m3u8 和成功状态筛选。
// hasMore 为 true 时以 page.cursor 继续翻页；后续读取也沿用游标。
// truncated 表示旧事件已丢失，必要时重新捕获一次正常播放。
// 仅输出匹配请求的 requestId、URL、状态，避免打印整页网络日志。
const result = await cdp.send('Network.getResponseBody', {
  requestId: '<从实际事件取得的 requestId>'
});
// 用环境支持的文件写入工具完整保存 result 到临时 JSON。
// 不在 CUA 中假设存在未公开的文件系统 API。
```

如果响应被浏览器回收，重新捕获当前播放即可。获取 m3u8 的请求 URL 作为脚本 `--base-url`，用于解析相对分片路径；分片自己的签名必须原样保留，不能拿 m3u8 的签名替换分片签名。清单中没有字幕不代表网页没有字幕，只报告本次来源实际暴露的字幕。

## 2. 下载分片并合并

依赖 Python 3 标准库、`ffmpeg` 和 `ffprobe`；本脚本不依赖 yt-dlp。先用 `command -v ffmpeg ffprobe python3` 检查；缺少时按当前环境的安装授权处理，macOS 可通过 Homebrew 安装 `ffmpeg`。

从 skill 根目录执行（将占位符替换为本次实际值）：

```bash
python3 scripts/download_dingtalk.py /tmp/dingtalk-playlist.json \
  --base-url '<实际 m3u8 请求 URL>' \
  --output "$HOME/Downloads/回放标题_视频ID.mp4"
```

也支持原始 `.m3u8` 文件。用户说“下载目录”时使用 `~/Downloads`；未指定时默认使用 `./downloads/dingtalk`（或环境变量 `VIDEO_DOWNLOADER_OUTPUT_DIR` / 知识库 `docs/agents/wiki-config.md` 中配置的媒体目录）。文件名使用真实标题和短视频 ID，去掉路径分隔符；不要写死本次直播的标题、roomId、liveUuid、签名或私人路径。

脚本会：

- 要求完整的 `EXT-X-ENDLIST` 清单，按 `EXTINF` 计算预期时长。
- 默认 6 路下载，最多 3 次尝试；校验响应长度及 TS 包，拒绝以 HTTP 200 返回的 HTML 错误页。
- 保持清单顺序合并，用 ffmpeg 复制视频和音频流，封装 MP4，不重新编码。
- 用 ffprobe 核对视频轨道、时长和文件大小，打印实际音频轨道信息；无音频时明确提示。
- 在临时目录完成下载和检查，成功后才生成最终文件；不覆盖已有同名文件，失败时不交付残缺 MP4。

该脚本只支持本次验证过的连续、未加密 MPEG-TS 回放。遇到主清单、多轨独立音频、加密、fMP4、字节范围或时间戳不连续，先确认实际格式，使用适合的正常下载工具；不要静默忽略不支持的标签。401/403 时重新取得正常播放的清单；仍无访问权限则报告具体阻塞。不要把 403 自动当成网络代理问题。

## 3. 完成与数据处理

下载完成后核对分片全部成功、时长与页面相符、视频和预期音频轨道存在。向用户返回下载文件的绝对路径链接，以及时长、分辨率、大小。不要仅凭下载进程退出就声称成功，也不要将源分辨率统称为最高画质。

签名 URL、网络响应和实际直播内容仅用于本次本地下载；放在临时文件中，不写入技能仓库、样例、测试夹具或公共日志。提交经验时使用占位符。仅做下载，不额外上传、发布或转录。
