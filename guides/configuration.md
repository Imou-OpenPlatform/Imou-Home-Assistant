# Configure reference / 配置项参考

**[English](#english)** | **[简体中文](#zh-hans)**

---

<a id="english"></a>

## English

Everything on this page lives under **Settings → Devices & services → Imou Life → Configure**.

Each page saves when you submit it and returns to the menu, so changing two things does not mean opening **Configure** twice. **Done** closes the dialog. The line at the top of the menu reports what is currently on, so no page has to be opened just to check.

### Step 0 — Set the Home Assistant URL first

Two features depend on this one Home Assistant setting, and without it both fail quietly:

| Feature | Who connects to whom | Needs |
| --- | --- | --- |
| Alarm push | Imou cloud → your Home Assistant | An address reachable from the internet |
| Alarm pictures in phone notifications | Your phone → your Home Assistant | An address reachable from wherever the phone is |

The phone and the Imou cloud both fetch these addresses themselves, so a LAN address such as `http://192.168.1.5:8123` can never work from outside your home.

1. Open **Settings → System → Network**.
2. Under **Home Assistant URL → Internet**, enter the address that reaches this instance from outside, including scheme and port — for example `https://ha.example.com` or `https://ha.example.com:8123`. No trailing slash and no path. If you use Home Assistant Cloud (Nabu Casa), let the cloud option provide it instead.
3. **Local network** can stay on automatic detection.
4. Save.
5. Check it from the phone: turn WiFi off, open that address in the phone browser. The Home Assistant login page means it works.
6. Reopen **Configure → Alarm push and notifications**. **Callback URL** is prefilled from this setting. If the page opens with a bold warning that the address is only reachable on your local network, step 2 has not taken effect.

Two things worth knowing:

- **Self-signed certificates.** A phone that does not trust the certificate can refuse to download the alarm picture even though the notification itself arrives. Use a certificate the phone trusts.
- **Reverse proxy on a different hostname, port, or path.** Leave the network setting alone and type the address your proxy exposes into **Callback URL**; that field always wins over the generated one.

### How data is updated

Two separate paths — do not read one as the other:

| Path | What it carries | Timing |
| --- | --- | --- |
| **Alarm push** (webhook) | Motion, calls, capability alarms, online/offline, and anything driven by them (notifications, alarm pictures, record on alarm) | Arrives as soon as the Imou cloud POSTs; the polling interval has no effect |
| **Status polling** | Switch / select / sensor values that are not pushed | Every polling interval (default 300 s). A change made in the Imou app can take up to one interval to appear here |

### Polling and cameras

| Option | What it does | Default |
| --- | --- | --- |
| Enable status polling | Periodically refresh device state from the cloud. Off means entity states can go stale; setup and reload still fetch the device list once. Does not stop alarm push. | On |
| Polling interval | Seconds between refreshes, 30–900. Ignored while polling is off. Does not delay alarms. | 300 |

**Camera defaults** on the same page:

| Option | What it does | Default |
| --- | --- | --- |
| Sleep control retry wait | When status is **Sleep** and a control fails, how long to wait before sending the same command once more. Range 5–60. | 5 |
| Snapshot wait time | How long to wait after asking a camera for a snapshot, since the camera has to take and upload it first. Raise it if snapshots come back stale or empty. A still already fetched is reused for 30 seconds. Range 1–9. | 3 |
| Video resolution | `HD` or `SD`, used by the Live camera entity. | HD |

Live streams always use `https`. There is no protocol choice: on an HTTPS Home Assistant a plain `http` stream URL is blocked by browsers as mixed content.

### Alarm push and notifications

| Option | What it does | Default |
| --- | --- | --- |
| Enable event push | Registers this Home Assistant's webhook with the Imou cloud. Everything alarm-driven — notifications, alarm pictures, record on alarm — runs off this. Alarms still reach the Imou Life app either way. | Off |
| Callback URL | Where the Imou cloud POSTs alarms. Prefilled from **Step 0**; must be reachable from the internet. Only change the hostname and port unless a proxy also rewrites the path. | generated |
| Subscribe to | Which cloud messages Home Assistant should receive: **Device capability events** (alarms, motion, calls, smart-lock and sensor events, and instant state updates) and **Device online/offline**. None are selected by default. After upgrading from 1.4.x, reopen this page, check **Device capability events**, and save so the cloud callback matches 2.x. | none selected |
| Notification targets | Registered notify services to message on an alarm, one message per alarm. Leave empty to drive everything from automations instead. Add `notify.persistent_notification` to also get the alarm in the Home Assistant web notification drawer. | empty |
| Clip duration (seconds) | How long **Record on alarm** keeps the cloud live stream after an alarm. Range 15–180. Uses live-stream quota. Each camera's switch is on its device page. A clip is saved only while alarm push is on. | 60 |

A device page also has a **Notify on alarm** switch, so one noisy camera can be silenced without touching this page. Companion App notifications are grouped per device, and urgent alerts (incoming calls, lock hijack/forced/jammed, safety alarms) use high-priority / time-sensitive delivery.

### Alarm pictures

Alarm pictures arrive encrypted. Home Assistant downloads the ciphertext itself and decrypts it on this Home Assistant, so no Open API quota is spent. Every alarm picture is decrypted; there is no switch for it. The picture password is read when Imou Life loads. If you change that password in the Imou app, reload this integration before pictures use the new one. A picture that still cannot be opened is tried with the device serial.

Prerequisites:

- **linux x86-64 only.** The integration does not ship the native libraries; download the official Demo package yourself. China: [ImageDecrpt](https://openapi.lechange.cn/openweb/getPublicResourceUrl?resourceType=ImageDecrpt). International: [HTTPInterfaceCallDemo](https://openapi.easy4ip.com/openweb/getPublicResourceUrl?resourceType=HTTPInterfaceCallDemo). Each link returns a JSON response — open `data.url` inside it to download the archive. After extracting, copy both `libLCOpenApiClient.so` and `libLCOpenSDK.so` from `Open-PicDecode/src/main/resources/linux-x86-64` into `/config/imou_life/native/`. `libLCOpenSDK.so` does the decrypting and `libLCOpenApiClient.so` supplies the OpenSSL symbols it links against, so one alone will not load.
- **An internet-reachable Home Assistant URL** (Step 0), or phones off the LAN cannot load the picture.

Pictures are written to `/local/imou_life/thumbs/` and served **without authentication** for roughly 24 hours, so anyone holding the URL can view them. If `/config/www` did not exist before, restart Home Assistant once after the first picture is written. Many motion pushes carry no picture URL at all; those notifications stay text-only.

Each camera also gets an **Alarm picture** entity with the last still this Home Assistant decrypted. Pin it on a dashboard, or trigger automations from it when you need the decrypted image (alarm events themselves fire immediately without waiting for decryption). It uses the same decrypt path as notifications (not a live snapshot). The entity is unavailable while event push (**Device capability events**) is off, and empty until a push includes a picture that decrypts.

On iOS an unexpanded notification shows a small thumbnail — long-press or pull it down to see the full-size picture. Alarm stills come from the cloud at the resolution it chose, commonly 640×480.

<a id="record-on-alarm"></a>

### Record on alarm

When an Imou **alarm** is pushed, cameras whose **Record on alarm** switch is on save a short MP4 from the **cloud live stream**. The integration does this itself — you do not write an automation. This is post-event recording, not an NVR. Dual-lens devices have one switch per channel. Each clip consumes **Open Platform live-view quota**.

Clip length is set under **Configure → Alarm push and notifications** (default 60 seconds, range 15–180). Clips are saved under Media and shown in the media browser under **Record on alarm**. On each camera device page, turn on **Record on alarm** (configuration section) for the lenses you want. Default is off so one alarm does not start pulling live streams for every device. A clip is saved only while alarm push is on.

Wait until the camera entity is not `unavailable`.

Not supported: reliable pre-roll, 24/7 NVR-style recording, writing the switch back to the Imou cloud, downloading Imou **cloud** history clips, or local camera RTSP (live view is a cloud stream). Overlapping alarms on the same camera are skipped until the current clip duration elapses, and benign closing/record events (such as door closed or lock closed) do not start a recording.

| Symptom | What to do |
| --- | --- |
| Switch on but no file | Confirm event push and **Device capability events**; confirm the camera switch is on. |
| Camera unavailable | Wait until the camera state is not `unavailable` after restart. |
| Empty / failed MP4 | Stream URL expired, network issue, or quota; retry; check logs around stream / ffmpeg. On Home Assistant Core, if logs say Stream is not set up, add `stream:` to `configuration.yaml` and restart. |

<a id="media-browser"></a>

### Media browser (recordings)

Open **Media**, pick your **Imou Life** account, then a camera channel. You get these trees:

| Tree | When it appears |
| --- | --- |
| Cloud recordings | When the channel has cloud storage history |
| Local recordings | When the device reports local recording file access |
| Record on alarm | Clips this Home Assistant saved under Media after an alarm |

Drill down by month → days with clips → individual segments. Playback uses **HLS** for every client, including Safari and the iOS app. This Home Assistant remuxes the clip into an HLS playlist on first play; the result is cached. If nothing plays, check integration logs.

### AI Insight workbench

**AI Insight** (smart search and daily briefings) needs the channel on an **AI Insight** or **cloud storage** plan. Check **AI Insight**, **AI Insight cloud storage**, and **Cloud storage** on the camera device page (sensors can show **Paused**).

Per account (integration device page):

| Item | What it does |
| --- | --- |
| **AI Insight device** | Choose which camera channel search and briefing use |
| **AI Insight search** | Markdown text updated by **`imou_life.search_ai_alarms`** |
| **AI Insight briefing** | Markdown text updated by **`imou_life.refresh_ai_insight_briefing`** |
| **AI Insight trial** | Opens a persistent notification with how plans are opened (not in-app purchase). Default contact text follows the platform where the app was created (China or International); **Configure → AI Insight workbench** can add an extra link. |

| Service | Fields | Default window |
| --- | --- | --- |
| `imou_life.search_ai_alarms` | `keyword` (required), `begin_date`, `end_date` (`YYYY-MM-DD`), `days`, `page` (`next` only) | 00:00:00 on the start date through 23:59:59 on the end date. With no dates, the last 7 calendar days |
| `imou_life.refresh_ai_insight_briefing` | `end_date` (`YYYY-MM-DD`, defaults to today) | that day, 00:00:00 through 23:59:59 |

The sidebar gains **AI Insight**, with **AI Briefing**, **Smart Messages**, and **Request a trial**. Picking a date on **AI Briefing** refreshes that day, from 00:00:00 through 23:59:59. **Smart Messages** uses **Start date** and **End date** the same way: 00:00:00 on the start date through 23:59:59 on the end date. Each match names who was seen, with an icon, and shows a 10-step risk bar. **Next** pages forward only (the cloud search API does not support going back). With more than one account, the account and camera sit on the same card. **Request a trial** explains that adding the official WeChat or WhatsApp starts a trial.

| Option | What it does |
| --- | --- |
| **Trial** | The sidebar page explains that adding the official WeChat or WhatsApp starts a trial. |

Alarm notifications include detected targets and a picture description when the alarm carries them.

### Capture and detect

| Service | What it does |
| --- | --- |
| `imou_life.device_snap_detect` | Takes a picture on the targeted camera and runs person / vehicle / pet detection. The notification drawer and signed-in phone apps always get the picture. A box and the detection result are included only when the result is at least 85% sure. |

### Devices

| Page | What it does |
| --- | --- |
| Polling and cameras | Unchecked devices do not appear in the Home Assistant device list. The page still lists every device on the account so you can check one later. |
| Bind a new device | Adds a device by serial number, plus a binding code if the device requires one. |

### What depends on what

| To get this | You need |
| --- | --- |
| Any alarm notification, picture, recording, or your own automation | **Enable event push** on, with a Callback URL the Imou cloud can reach |
| A picture in a phone notification | Event push, both `.so` files, and an internet-reachable Home Assistant URL. The picture password is read when Imou Life loads |
| A picture in the web notification drawer | The same, plus `notify.persistent_notification` among the notification targets |
| A clip after an alarm | Event push and the per-camera switch on. Open it under **Record on alarm** in the media browser |

### Related

- [README](../README.md#english) — installation and features

---

<a id="zh-hans"></a>

## 简体中文

本页所有内容都在 **设置 → 设备与服务 → Imou Life → 配置** 下。

每一页提交后即保存并回到菜单，要改两处设置不用进两次 **配置**；关闭由 **完成** 这一项负责。菜单顶部那行会报告当前哪些功能是开着的，不必逐页点进去看。

### 第 0 步 —— 先配好 Home Assistant 地址

有两个功能依赖 Home Assistant 的这一个设置，而不配的话两个都会静默失效：

| 功能 | 谁访问谁 | 需要 |
| --- | --- | --- |
| 告警推送 | Imou 云 → 你的 Home Assistant | 一个公网可达的地址 |
| 手机通知里的告警图片 | 你的手机 → 你的 Home Assistant | 一个在手机所处网络下可达的地址 |

手机和 Imou 云都是**自己去访问**这个地址的，所以像 `http://192.168.1.5:8123` 这种局域网地址，出了家门就永远访问不到。

1. 打开 **设置 → 系统 → 网络**。
2. 在 **Home Assistant URL → 互联网** 里填从外部能访问到本实例的地址，**要带协议和端口**，例如 `https://ha.example.com` 或 `https://ha.example.com:8123`。末尾不要加斜杠，也不要带路径。如果你用 Home Assistant Cloud（Nabu Casa），交给云端选项提供即可。
3. **本地网络** 保持自动探测就行。
4. 保存。
5. 用手机验证：关掉 WiFi，在手机浏览器里打开这个地址。能看到 Home Assistant 登录页就说明通了。
6. 回到 **配置 → 告警推送与通知**。**回调地址** 会用这个设置预填。如果这一页打开时顶部有一条加粗提示说该地址只能在局域网访问，说明第 2 步没生效。

两点值得注意：

- **自签证书。** 手机不信任证书时，通知本身能到，但图片可能拒绝下载。请使用手机信任的证书。
- **反向代理的主机名、端口或路径不同。** 网络设置照原样放着，把代理对外暴露的地址直接填进 **回调地址**，这个字段永远优先于自动生成的地址。

### 数据如何更新

两条路径，不要混读：

| 路径 | 带什么 | 时机 |
| --- | --- | --- |
| **告警推送**（Webhook） | 移动侦测、来电、能力告警、上下线，以及由其驱动的通知、告警图片、告警时录像 | Imou 云一 POST 就到；与轮询间隔无关 |
| **状态轮询** | 未被推送的开关 / 选择 / 传感器数值 | 按轮询间隔（默认 300 秒）。在乐橙 App 里改的设置最多等一轮才出现在 HA |

### 轮询与摄像头

| 选项 | 作用 | 默认 |
| --- | --- | --- |
| 启用状态轮询 | 定期从云端刷新设备状态。关闭后实体状态可能过期；但初始化和重新加载仍会拉取一次设备列表。不会停止告警推送。 | 开 |
| 轮询间隔 | 两次刷新之间的秒数，30–900。轮询关闭时此项无效。不会推迟告警。 | 300 |

同一页里的 **摄像头默认**：

| 选项 | 作用 | 默认 |
| --- | --- | --- |
| 休眠控制重试等待 | 状态为 **休眠** 且控制失败时，再次发送同一命令前的等待秒数，5–60。 | 5 |
| 抓图等待时间 | 向摄像头请求抓图后等待多久再去取——因为摄像头要先拍好并上传。取回的图偏旧或为空时调大。已经取到的静止画面会留 30 秒。范围 1–9。 | 3 |
| 视频分辨率 | `HD` 或 `SD`，用于「直播」摄像头实体。 | HD |

直播固定使用 `https`，不提供协议选择：HA 本身跑在 HTTPS 上时，`http` 的流地址会被浏览器按混合内容拦掉。

### 告警推送与通知

| 选项 | 作用 | 默认 |
| --- | --- | --- |
| 启用事件推送 | 把本实例的 Webhook 注册到 Imou 云。所有由告警驱动的功能——通知、图片解密、告警时录像——都跑在这条链路上。无论开关如何，告警都会同步到乐橙 App。 | 关 |
| 回调地址 | Imou 云向哪个地址推送告警。由 **第 0 步** 预填，必须公网可达。除非代理也改写了路径，否则只改主机名和端口。 | 自动生成 |
| 订阅类型 | 选择要接收的云端消息类型：**设备能力事件**（告警、动态侦测、呼叫、门锁等能力事件与状态即时上报）与 **设备上下线**。默认不勾选。从 1.4.x 升级到 2.x 后请重新打开本页，勾选 **设备能力事件** 并保存，以更新云端回调。 | 默认不勾选 |
| 通知目标 | 告警时要通知的 notify 服务，每条告警发一条消息。留空则完全交给自动化。想在 Home Assistant 网页通知栏也看到告警，把 `notify.persistent_notification` 加进来。 | 空 |
| 片段时长（秒） | **告警时录像** 在告警后从云端直播录多少秒，15–180。消耗直播配额。各摄像头的开关在设备页。只在告警推送开启时才会录。 | 60 |

设备页上还有一个 **告警时通知** 开关，可以单独静音某个吵闹的摄像头，不用动这一页。Companion App 通知按设备分组折叠，呼叫、门锁劫持/防撬/受阻及安全类紧急告警采用高优先级 / 时效性提醒。

### 告警图片

告警图片是加密下发的。Home Assistant 自己下载密文再在本机解密，不消耗开放平台配额。带图的告警都会解密，没有单独的开关。图片密码在 Imou Life 加载时读取。在乐橙 App 里改了密码后，重新加载本集成，图片才会用新密码。仍解不开的图片会再试设备序列号。

前置条件：

- **仅 linux x86-64。** 集成不附带原生库，现阶段请自行下载官方 Demo 包。中国：[ImageDecrpt](https://openapi.lechange.cn/openweb/getPublicResourceUrl?resourceType=ImageDecrpt)。国际：[HTTPInterfaceCallDemo](https://openapi.easy4ip.com/openweb/getPublicResourceUrl?resourceType=HTTPInterfaceCallDemo)。打开链接后会返回 JSON，打开其中的 `data.url` 即可下载压缩包；解压后从 `Open-PicDecode/src/main/resources/linux-x86-64` 把 `libLCOpenApiClient.so` 和 `libLCOpenSDK.so` 都复制到 `/config/imou_life/native/`。`libLCOpenSDK.so` 负责解密，`libLCOpenApiClient.so` 提供它链接的 OpenSSL 符号，只放一个加载不起来。
- **一个公网可达的 Home Assistant 地址**（第 0 步），否则不在局域网的手机加载不出图片。

图片写在 `/local/imou_life/thumbs/`，**不做身份验证**，保留约 24 小时，也就是说拿到 URL 的人都能查看。如果 `/config/www` 原先不存在，首次生成图片后需要重启一次 Home Assistant。很多移动侦测推送根本不带图片 URL，这类通知仍是纯文本。

每路镜头还有一个 **告警图片** 实体，显示本机最近解密成功的那一张，可以钉在仪表盘，也可在需要用解密图片触发自动化时监听该实体（告警事件本身会立即触发，不等待解密完成）。和通知用同一套解密，不会去拍直播快照。未开事件推送（**设备能力事件**）时实体不可用；要等一次带图且解密成功的推送才会有画面。

iOS 上未展开的通知只显示小缩略图，**长按或下拉展开才是原图**。告警图由云端按它选定的清晰度下发，常见是 640×480。

<a id="record-on-alarm-zh"></a>

### 告警时录像

乐橙**告警**推送到 Home Assistant 后，打开了 **告警时录像** 开关的摄像头会从**云端直播流**保存一段短 MP4。集成自己完成，不用写自动化。这是事后短视频，不是 NVR。双目设备按通道各有一个开关。每次录制消耗开放平台**直播配额**。

片段时长在 **配置 → 告警推送与通知** 里设置（默认 60 秒，范围 15–180）。片段保存在媒体目录，在媒体浏览器的 **告警时录像** 里查看。在各摄像头设备页打开 **告警时录像**（配置区），只给需要的镜头打开。默认关闭，避免一次告警把账号下所有设备都拉去直播。只在告警推送开启时才会录。

等相机实体不是 `unavailable` 再测。

不支持：可靠预录、7×24 NVR 式录像、把开关写回乐橙云、下载乐橙**云端历史**录像、局域网摄像头 RTSP（当前直播为云端拉流）。同一摄像头在当前片段时长内的重复告警会被跳过；关门、上锁等非安防记录类事件不会触发录像。

| 现象 | 处理 |
| --- | --- |
| 开关已开但没有文件 | 确认已启用事件推送且勾选 **设备能力事件**；确认该路镜头开关已开。 |
| 相机不可用 | 重启后等待相机状态非 `unavailable`。 |
| MP4 为空或失败 | 流地址过期、网络或配额问题；重试；查看 stream / ffmpeg 相关日志。Home Assistant Core 若日志说 Stream 未启用，在 `configuration.yaml` 增加 `stream:` 后重启。 |

<a id="media-browser-zh"></a>

### 媒体浏览器（录像）

打开 **媒体**，进入 **Imou Life** 账号，再选摄像头通道。会出现这些目录：

| 目录 | 何时出现 |
| --- | --- |
| 云录像 | 该通道有云存储历史时 |
| 本地录像 | 设备上报本地录像文件能力时 |
| 告警时录像 | 本机在告警后保存到媒体目录的片段 |

按 月 → 有录像的日期 → 片段逐级进入。播放统一使用 **HLS**（含 Safari 与 iOS App）。首次播放时由这台 Home Assistant 把片段转封装成播放列表并缓存。播不出来时查看集成日志。

<a id="ai-insight-zh"></a>

### 智见工作台

**智见**（智能搜索与每日简报）需要该通道已开通 **AI智见** 或 **云存储**。可在摄像头设备页看 **AI智见**、**AI智见云存储**、**云存储** 传感器（可显示 **暂停中**）。

每个账号（集成设备页）：

| 项目 | 作用 |
| --- | --- |
| **智见设备** | 选择搜索与简报针对哪路镜头 |
| **智见搜索** | 由 **`imou_life.search_ai_alarms`** 写入的 Markdown 文本 |
| **智见简报** | 由 **`imou_life.refresh_ai_insight_briefing`** 写入的 Markdown 文本 |
| **AI智见试用** | 弹出持久通知，说明如何人工开通（非应用内购买）；默认联系文案随应用所在平台（中国或国际）不同，**配置 → 智见工作台** 可再附自定义链接。 |

| 服务 | 字段 | 默认时间范围 |
| --- | --- | --- |
| `imou_life.search_ai_alarms` | `keyword`（必填）、`begin_date`、`end_date`（`YYYY-MM-DD`）、`days`、`page`（仅 `next` 下一页） | 开始日 00:00:00 到结束日 23:59:59。未选日期时为最近 7 个自然日 |
| `imou_life.refresh_ai_insight_briefing` | `end_date`（`YYYY-MM-DD`，默认当天） | 当天 00:00:00 到 23:59:59 |

侧边栏会出现 **AI 智见**，页签是 **AI简报**、**智慧消息**、**申请试用**。在 **AI简报** 里选定日期后，按当天 00:00:00 到 23:59:59 自动重算。**智慧消息** 选定 **开始日期** 和 **结束日期** 后，从开始日 00:00:00 查到结束日 23:59:59。每条结果会标出识别到的对象，并用 10 格标出风险等级。一次显示一页，只能用 **下一页** 继续向后翻（云端搜索不支持回翻）。多账号时账号与摄像头在同一张卡上。**申请试用** 页写明添加官方微信或 WhatsApp 即可获取试用。

| 选项 | 作用 |
| --- | --- |
| **试用** | 侧边栏这一页写明添加官方微信或 WhatsApp 即可获取试用。 |

告警带识别结果时，告警通知会显示检测到的对象和画面描述。

<a id="snap-detect-zh"></a>

### 抓图检测

| 服务 | 作用 |
| --- | --- |
| `imou_life.device_snap_detect` | 对目标摄像头抓取当前画面并做人 / 车 / 宠检测。通知栏和已登录的手机会收到图片。把握达到 85% 时才画框并写出检测结果。 |

### 设备

| 页面 | 作用 |
| --- | --- |
| 轮询与摄像头 | 没勾选的设备不会出现在 Home Assistant 的设备列表里。这一页仍列出账号下的全部设备，方便以后再勾上。 |
| 绑定新设备 | 用序列号添加设备，设备需要时再填绑定码。 |

### 依赖关系一览

| 想要 | 需要 |
| --- | --- |
| 告警通知、图片、录像，或你自己写的自动化 | 开启 **启用事件推送**，且回调地址 Imou 云能访问到 |
| 手机通知里带图 | 事件推送、两个 `.so` 文件，以及一个公网可达的 Home Assistant 地址。图片密码在 Imou Life 加载时读取 |
| 网页通知栏里带图 | 同上，另外把 `notify.persistent_notification` 加进通知目标 |
| 告警后有录像片段 | 事件推送，以及该摄像头的开关已打开。在媒体浏览器的 **告警时录像** 里查看 |

### 相关文档

- [README](../README.md#zh-hans) —— 安装与功能
