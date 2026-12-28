# Imou Life Home Assistant Integration

**[English](#english)** | **[简体中文](#zh-hans)**

**Guides / 文档:** [Configure reference / 配置项参考](guides/configuration.md)

[![Home Assistant Marketplace][marketplace-badge]][release-url]
[![GitHub Release][release-badge]][release-url]
[![Downloads][downloads-badge]][release-url]
[![Active Installs][installs-badge]][analytics-url]

<a id="english"></a>

## Introduction

This integration connects Home Assistant to Imou cameras and smart devices through the Imou Open Platform API: live video, device control, and status. You can extend it with automations and additional features.

Requires Home Assistant **2025.4** or later.

> **Open Platform portal:** [open.imoulife.com](https://open.imoulife.com/) — for the China platform (open.imou.com), see [简体中文](#zh-hans).

## Documentation

README covers install and a feature list. Options live in the [Configure reference](guides/configuration.md): every **Configure** page, Home Assistant URL, decrypt libraries, **Record on alarm**, **Media browser**, **AI Insight workbench**, and what depends on what.

## Installation

Register on the **international** Open Platform, then install from **Marketplace** (formerly HACS).

### 1–2. Register & create AppId / AppSecret

| | |
| --- | --- |
| Portal | [open.imoulife.com](https://open.imoulife.com/) |
| Console | [My App](https://open.imoulife.com/consoleNew/myApp/appInfo) |
| Server region (HA login) | Imou Life (default) / Singapore / Europe / North America / China (see [API domains](https://open.imoulife.com/book/http/develop.html)) |
| API domain doc | [develop.html](https://open.imoulife.com/book/http/develop.html) |
| My Resources | [Resource manage](https://open.imoulife.com/consoleNew/resourceManage/myResource) |

Register on [open.imoulife.com](https://open.imoulife.com/), then open **My App** in the console to create an application and obtain **AppId** and **AppSecret**.

<img src="assets/images/appMsg.png" width="70%" alt="Imou Open Platform — create AppId and AppSecret">

### 3. Install from Marketplace

<b>Open Marketplace (formerly HACS), search for `Imou Life`, and install the integration.</b> On the login page, enter your App ID and App secret, and pick the **server region** that matches your Open Platform app (**Imou Life (default)** for most accounts on [open.imoulife.com](https://open.imoulife.com/), or **Singapore / Europe / North America / China** when your console uses a regional endpoint).

<img src="assets/images/login_new.png" width="70%" alt="Imou Life login — App ID, App Secret, and server region">

Then select which devices to add. Unchecked devices do not appear in Home Assistant. The list still shows every device on the account so you can check one later.

### 4. Done

Devices under your Imou account should appear in Home Assistant.

<img src="assets/images/integration_overview.png" width="70%" alt="Imou Life integration entry and entities">

Use **Configure** on the integration entry. The menu is **Polling and cameras**, **Alarm push and notifications**, and **Bind a new device**. Each page saves and returns to the menu; **Done** closes it. Which devices to poll is on **Polling and cameras**. Alarm pictures are decrypted on this Home Assistant. Clip length for **Record on alarm** is on **Alarm push and notifications**.

Page-by-page options, including the **Settings → System → Network** steps that alarm push and alarm pictures need, and **Record on alarm**: [Configure reference](guides/configuration.md#english).

>Note: <br>
>The integration uses the Imou Open Platform for cloud-based remote device access. <br>
>Cloud API calls and video playback consume the resource quota of your AppId account — check **My Resources** in the [international console](https://open.imoulife.com/consoleNew/resourceManage/myResource).

### Obtain the official decrypt libraries

The integration does not ship the native libraries that decrypt alarm pictures. **For now, download them yourself.** linux x86-64 only.

| Region | Download |
| --- | --- |
| China | [openapi.lechange.cn … resourceType=ImageDecrpt](https://openapi.lechange.cn/openweb/getPublicResourceUrl?resourceType=ImageDecrpt) |
| International | [openapi.easy4ip.com … resourceType=HTTPInterfaceCallDemo](https://openapi.easy4ip.com/openweb/getPublicResourceUrl?resourceType=HTTPInterfaceCallDemo) |

Each link returns a JSON response — open the `data.url` address inside it to download the archive. After you extract it, the two libraries are under `Open-PicDecode/src/main/resources/linux-x86-64`. Copy **both** `libLCOpenApiClient.so` and `libLCOpenSDK.so` into `/config/imou_life/native/`. One file alone will not load.

## Features
* **Integration & account**
  - Bind devices to your open-platform account from **Configure → Bind a new device** (device serial + binding code); setup no longer aborts when the account has no devices yet (bind now or finish with an empty selection)
  - Device selection at setup and in **Configure → Polling and cameras**. Unchecked devices do not appear in the Home Assistant device list. The page still lists every device on the account.
  - **Configure** menu: **Polling and cameras**, **Alarm push and notifications**, and **Bind a new device**; each section saves independently and hands you back to the menu, which shows what is currently on. Alarm pictures are decrypted on this Home Assistant. Clip length for **Record on alarm** is on **Alarm push and notifications**
  - Login aligned with Home Assistant Core: **server region** dropdown (Imou Life default, Singapore, Europe, North America, China)
  - UI available in English, Simplified Chinese, German, French, and Italian (follows Home Assistant language)
  - Built on [pyimouapi2](https://pypi.org/project/pyimouapi2/) 2.0.3 for Open Platform API access
* **Event push & automations**
  - Alarms arrive over the webhook as soon as the cloud POSTs; status polling only refreshes switch/sensor values and does not delay alarms. Details: [Configure reference — How data is updated](guides/configuration.md#english)
  - Optional webhook callback for real-time messages from Imou cloud (requires public HA URL or manual callback URL)
  - **Configure → Alarm push and notifications** — callback URL (suggested URL; replace hostname and port if it is not public), message types, and phone notify.
  - Home Assistant events: `imou_life_event` (all accepted pushes), `imou_life_alarm` (alarm-type only). Both include a normalized `event_category` field (`motion`, `person`, `vehicle`, `pet`, `loitering`, `sound`, `call`, `unlock`, `lock`, and more) and fire immediately without waiting for picture decryption (use the **Alarm picture** entity when an automation needs the decrypted still)
  - Optional alarm notifications: pick Companion App or other notify targets under **Configure → Alarm push and notifications** (defaults to the web notification drawer and Companion App services so phones are not messaged twice). Silence one device with **Notify on alarm** on its device page (default on). Companion App notifications are grouped per device, tap opens that device's Home Assistant page, and urgent alerts (calls, lock hijack/jammed/forced, safety alarms) use high-priority / time-sensitive delivery
  - Alarm pictures are decrypted on this Home Assistant (**linux x86-64 only**). [Download the official libraries](#obtain-the-official-decrypt-libraries) and place both `.so` files in `/config/imou_life/native/`. Many motion pushes have no picture URL; those stay text-only. Full setup: [Configure reference](guides/configuration.md#english)
  - Choose push message types (**Device capability events** and **Device online/offline**). With **Device capability events** checked, smart plugs, bulbs, and sensors update from real-time state push instead of interval polling; messages also sync to the Imou Life app
  - **Record on alarm** — built-in: per-camera switch (default off), duration under **Configure → Alarm push and notifications**. Clips are saved under Media and shown in the media browser. No YAML automation. Setup: [Configure reference](guides/configuration.md#record-on-alarm)
* **Camera**
  - Status (name, online, storage, battery, …) — entities appear only for features that device reports
  - **Live** — owner cameras use cloud HLS; shared cameras use cloud RTSP. The last still is reused for 30 seconds
  - PTZ (direction buttons)
  - **Collection points** — **Go to collection point** lists points from the device / Imou Life app; choose one to move the camera (current position is not read back)
  - Detection: picture change, human, pet, PIR
  - **PIR detection** — configuration switch on cameras that support PIR; matches the PIR Detection toggle in the Imou Life app
  - **Motion** — on cameras that support picture change or human detection. Shows **Detected** when the camera reports motion, then **Clear** after about 15 seconds, or right away when PIR clears. Pet and vehicle alarms do not change it. Needs **Enable event push** with **Device capability events**; if push is off the entity stays but is unavailable. Distinct from the **Picture change** / **Human detection** switches (those turn detection on or off)
  - **Detection** (`event`) — per-camera detection event entity listing the types that channel supports (`motion`, `person`, `vehicle`, `pet`, `loitering`, `sound`) so UI automations can pick a detection type directly. Needs **Enable event push** with **Device capability events**; if push is off the entity stays but is unavailable
  - **Call** — an event on a channel that can receive a call. An incoming call fires it; unanswered calls do not. Needs **Enable event push** with **Device capability events**; if push is off the entity stays but is unavailable
  - **Alarm picture** (`image`) — last decrypted alarm still for that lens. Pin it on a dashboard. Needs **Enable event push** with **Device capability events**; if push is off the entity stays but is unavailable. Empty until a push includes a picture this Home Assistant can decrypt. Does not take a live snapshot
  - Privacy mode, **Night vision mode** (including **Starlight full-color night vision** where supported), **Volume** (Level 1–5 or Mute / Low / Medium / High, depending on the device), flip image, wide dynamic range (`select`), smart tracking
  - **White light** (`light`) on cameras that have a floodlight; on or off only
  - Color bulbs appear as one **Light**: on/off, brightness, color temperature or color, and scenes, plus a countdown. Adjusting color temperature switches the bulb to white light. White brightness and color brightness stay independent. Color bulbs do not show **Notify on alarm**
  - Alarm-linked white light, alarm-linked siren (configuration switches)
  - Manual siren via `siren` entity (`siren.turn_on` / `siren.turn_off`) on supported devices; does not require event push for manual control. Entity state auto-clears after about 15 seconds, or immediately when a siren-cleared push arrives
  - Audio recording, prompt sound, abnormal sound alarm
  - **Restart** when the device can be restarted
  - **Media browser** — **Cloud recordings**, **Local recordings**, and **Record on alarm** per channel under **Media**; playback is **HLS** on this Home Assistant for web, Android, and iOS ([details](guides/configuration.md#media-browser))
  - **AI Insight** — **AI Insight**, **AI Insight cloud storage**, and **Cloud storage** sensors (can show **Paused**); detected-object and picture descriptions in alarm notifications; sidebar **AI Briefing** / **Smart Messages** / **Request a trial** (**Start date** / **End date**, page forward with **Next** only); multi-account puts the account and camera on the same card; [`device_snap_detect`](guides/configuration.md#capture-and-detect) (**Capture and detect**) ([details](guides/configuration.md#ai-insight-workbench))
* **Alarm sensors**
  - Status (name, online, battery, …)
  - Arming — `alarm_control_panel` (home / away / disarm)
  - Alarm volume
  - One-tap mute
  - Indicator light
  - Temperature and humidity
  - Restart device
* **Energy devices**
  - Status (name, energy use, online)
  - Plug switch and countdown (`number`, minutes; remaining counts down here, even with status polling off)
  - Plug indicator light
  - Overcharge protection (`switch`)

## Troubleshooting

- **Add integration fails with “Invalid handler specified”** — Home Assistant could not load Imou Life because its support library (`pyimouapi2`) is missing or out of date. From **2.0.3**, Imou Life Official uses its own standalone support library (`pyimouapi2`), separate from the built-in **Imou** integration. Reinstall **Imou Life Official** from **Marketplace** (formerly HACS), restart Home Assistant, then add or reload **Imou Life Official** again. **Settings → System → Repairs** shows detailed steps when this happens. (Avoid sharing the same App ID between built-in **Imou** and **Imou Life Official** at the same time.)
- **What does this option do / how do I set it?** — See [Configure reference](guides/configuration.md#english) for every option page by page, and for the **Settings → System → Network** steps that alarm push and alarm pictures both depend on.
- **Cannot enable alarm pictures / decrypt libraries missing** — Open the official Demo package link ([China](https://openapi.lechange.cn/openweb/getPublicResourceUrl?resourceType=ImageDecrpt) / [International](https://openapi.easy4ip.com/openweb/getPublicResourceUrl?resourceType=HTTPInterfaceCallDemo)), open `data.url` from the JSON response to download the archive, extract it, and copy both `.so` files from `Open-PicDecode/src/main/resources/linux-x86-64` into `/config/imou_life/native/`. See [Obtain the official decrypt libraries](#obtain-the-official-decrypt-libraries).
- **Invalid App ID / App secret** — Home Assistant opens a **re-authentication** flow; enter a new App secret under **Settings → Devices & services → Imou Life** (notification or three-dot menu → **Re-authenticate**).
- **Everything unavailable / Open Platform calls used up** — A failed status refresh now keeps the last state; switches stay usable. When this App ID has no monthly calls left, **Settings → System → Repairs** explains. Check **My Resources** in the [international](https://open.imoulife.com/consoleNew/resourceManage/myResource) or [China](https://open.imou.com/consoleNew/resourceManage/myResource) console, then reload the integration. A device that is actually offline, or no longer on the account, stays unavailable.
- **Event push not working** — Open **Configure → Alarm push and notifications**. Confirm **Enable event push** is on. **Callback URL** comes prefilled with the generated address; change its hostname and port if that address is not reachable from the internet. Also check **Settings → System → Network → Home Assistant URL**. Review repair issues under **Settings → System → Repairs**.
  - Automations can trigger from **Motion**, **Detection**, **Call**, **Lock**, and **Alarm picture** entities, or listen to `imou_life_event` (all accepted pushes) and `imou_life_alarm` (security alarms only). Both bus events include a normalized `event_category` field (such as `person`, `vehicle`, `pet`, `call`, `unlock`, `lock`) so triggers do not depend on raw cloud message names, and fire immediately without waiting for alarm picture decryption.
  - **After upgrading to 2.0.x** — reopen **Configure → Alarm push and notifications**, turn on **Enable event push**, and under **Subscribe to** check **Device capability events** (and **Device online/offline** if you need it). Save so the cloud callback is updated. Doorbell calls and smart-lock unlock/lock pushes remain supported automatically; for event-bus automations, prefer matching `event_category` (for example `unlock`, `call`, `person`) rather than legacy `msg_type` strings.
  - To see whether callbacks reach Home Assistant: trigger the device once (unlock the lock, walk past motion, and so on), then **Download diagnostics** and open `event_push`. If `recent_msg_type_counts` or `last_msg_type` changes, posts are arriving. If counts stay empty, check **Callback URL**, **Settings → System → Network**, repairs, and that the device is not excluded under **Configure → Polling and cameras**.
  - If nothing fires on the bus, read `arrived_unhandled`, `arrived_unhandled_last_reason`, and `arrived_unhandled_last_msg_type`: **unselected_device** / **excluded_device** — include the device under polling/push selection; **no_ha_device** — the push did not match a device on this integration; **capability_not_allowed** — the device’s capability list does not list that event (attach diagnostics in an issue); **type_not_accepted** — the cloud sent a message type Home Assistant 2.x no longer forwards (common after upgrading from 1.x; the type appears in `arrived_unhandled_last_msg_type`, not in `recent_msg_type_counts`).
  - **Motion** missing on cameras: confirm picture change / human detection on the device; empty `recent_msg_type_counts` after motion usually means the cloud did not push, not a wrong classification. Pushes that do not match a Home Assistant device are discarded (still HTTP 200).
  - Confirm event push is enabled in **Configure** and **Subscribe to** includes **Device capability events**.
  - If you do not see **Call**: this channel cannot receive a call. If the entity is **unavailable**: turn on event push and check **Device capability events**. Picture change and human detection are a different entity (**Motion**).
  - If you do not see **Alarm picture**: that device is not a camera. If the entity is **unavailable**: turn on event push and check **Device capability events**. If it is available but empty: the last alarm had no picture, or decrypt did not succeed. The entity does not take a live snapshot.
  - If you do not see **Motion**: that camera does not support picture change or human detection. If the entity is **unavailable**: turn on event push and check **Device capability events**. If it stays **Clear**, the camera has not reported motion. Vehicle and pet alarms do not change it.
  - If smart-plug, bulb, or sensor states stop updating after a reload: confirm event push is on and **Device capability events** is checked, or uncheck **Device capability events** to resume interval polling.
- **Automations after upgrade** — v1.3.0 removes custom `imou_life.turn_on` / `turn_off` / `select` services; use standard `switch.turn_on`, `select.select_option`, and `button.press`. v1.4.0 replaces `select.select_option` on `select.*_mode` with `alarm_control_panel.alarm_arm_home` / `alarm_arm_away` / `alarm_disarm`, and `button.siren_start` / `siren_stop` with `siren.turn_on` / `siren.turn_off`. v1.4.1 replaces `text.set_value` on plug countdown with `number.set_value`, and `switch.turn_on` / `turn_off` on camera white light with `light.turn_on` / `light.turn_off`. v2.0.0 turns **Wide dynamic** into a `select`, plug **Overcharge protection** into a `switch`, and **Doorbell** into **Call**; event push **Subscribe to** is only **Device capability events** and **Device online/offline** — reopen **Configure → Alarm push and notifications** after upgrading. Leftover registry rows from older versions are removed on setup.
- **Multi-lens cameras, NVRs, and gateway accessories** — each lens or NVR channel is its own device, shown under a page for the whole device; that page carries no entities of its own. An accessory is shown under the gateway it is paired to. Deleting the whole device's page stops polling it; deleting a single channel is refused, since exclusion only works per device. On Home Assistant **2026.9** or later, after you update this integration to **1.4.2** or newer, reload the integration if a lens is missing **Live** or **Alarm picture**.
- **PTZ collection points** — use `select.select_option` on `select.<device>_collection_point` with the collection point name (as shown in the Imou Life app). The select shows **Select a collection point…** when the camera is not at a known position.
- **PTZ absolute position** — for PTZ cameras without collection points, call `imou_life.control_location_ptz` on the camera entity with `horizontal` (-1 to 1), `vertical` (-1 to 1), and `zoom` (0 to 1). Omitted fields are sent as 0. The action is offered on every camera; a camera that does not support it returns an error.
- **Diagnostics** — Download redacted diagnostics from the integration's **Download diagnostics** (three-dot menu on the config entry).
- **Record on alarm — no file** — confirm event push and the per-camera switch. Clips are under **Record on alarm** in the media browser: [Configure reference](guides/configuration.md#record-on-alarm).

## Contributing

Contributions are welcome. Please read [CONTRIBUTING.md](CONTRIBUTING.md) before opening a pull request.

- Development setup: `script/setup`
- Lint: `script/lint-check`
- Tests: `script/test`

## Statistics

| Metric | Source | Notes |
| --- | --- | --- |
| **Active installs** | [Home Assistant Analytics](https://analytics.home-assistant.io/custom_integrations.json) | Live HA instances reporting `imou_life` (opt-in analytics only) |
| **Downloads** | GitHub Releases | Total downloads of `imou_life.zip` (Marketplace install + update) |

---

<a id="zh-hans"></a>

## 简介

本集成通过 Imou 开放平台 API，把乐橙摄像头和智能设备接入 Home Assistant：直播、控制与状态查看，也可在此基础上做自动化和扩展。

需要 Home Assistant **2025.4** 或更高版本。

> **开放平台入口：** [open.imou.com](https://open.imou.com/) — 国际平台（open.imoulife.com）请参阅 [English](#english)。

## 文档

README 只写安装和功能列表。选项说明在 [配置项参考](guides/configuration.md#zh-hans)：每一个 **配置** 页、Home Assistant 地址、解密库、**告警时录像**，以及依赖关系。

## 安装

在 **Imou 中国开放平台** 注册并创建应用，再通过 **Marketplace**（原 HACS）安装。

### 1–2. 注册并创建 AppId / AppSecret

| | |
| --- | --- |
| 平台入口 | [open.imou.com](https://open.imou.com/) |
| 控制台 | [我的应用](https://open.imou.com/consoleNew/myApp/appInfo) |
| 服务器区域（HA 登录） | Imou Life（默认）/ 新加坡 / 欧洲 / 北美 / 中国（见 [接口域名](https://open.imou.com/book/http/develop.html)） |
| API 域名文档 | [develop.html](https://open.imou.com/book/http/develop.html) |
| 我的资源 | [资源管理](https://open.imou.com/consoleNew/resourceManage/myResource) |

在 [open.imou.com](https://open.imou.com/) 注册账号，进入控制台 **我的应用**，创建应用并获取 **AppId** 与 **AppSecret**。

<img src="assets/images/appMsg.png" width="70%" alt="Imou 开放平台 — 创建 AppId 与 AppSecret">

### 3. 通过 Marketplace 安装

<b>在 Marketplace（原 HACS）中搜索 `Imou Life` 并安装集成。</b> 在登录页填写 App ID、App secret，**服务器区域** 须与创建应用时一致（在 [open.imou.com](https://open.imou.com/) 创建的应用选 **中国**；在 open.imoulife.com 创建的应用多数选 **Imou Life（默认）**，控制台标明区域接入点时再选新加坡、欧洲或北美）。

<img src="assets/images/login_new.png" width="70%" alt="Imou Life 登录 — App ID、App Secret 与服务器区域">

然后选择要添加的设备。没勾选的不会出现在 Home Assistant 里。这一页仍列出账号下的全部设备，方便以后再勾上。

### 4. 完成

你的乐橙账号下的设备应已出现在 Home Assistant 中。

<img src="assets/images/integration_overview.png" width="70%" alt="Imou Life 集成条目与实体">

在集成条目上点 **配置**。菜单是 **轮询与摄像头**、**告警推送与通知**、**绑定新设备**。每一页提交即保存并回到菜单；点 **完成** 关闭。要轮询哪些设备在 **轮询与摄像头** 里勾选。告警图片在本机解密。**告警时录像** 的时长在 **告警推送与通知** 里设置。

逐页说明，以及告警推送和告警图片都要用的 **设置 → 系统 → 网络**，还有 **告警时录像**、**媒体浏览器**、侧边栏的 **AI 智见**：见 [配置项参考](guides/configuration.md#zh-hans)。

>说明：<br>
>本集成通过 Imou 开放平台进行云端远程访问。<br>
>云端 API 调用与视频播放会消耗 AppId 账号的资源配额 — 请在 [中国控制台](https://open.imou.com/consoleNew/resourceManage/myResource) 的 **我的资源** 中查看。

### 获取官方解密库

集成**不附带**告警图解密用的原生库。**现阶段请自行下载。** 仅 linux x86-64。

| 区域 | 下载地址 |
| --- | --- |
| 中国 | [openapi.lechange.cn … resourceType=ImageDecrpt](https://openapi.lechange.cn/openweb/getPublicResourceUrl?resourceType=ImageDecrpt) |
| 国际 | [openapi.easy4ip.com … resourceType=HTTPInterfaceCallDemo](https://openapi.easy4ip.com/openweb/getPublicResourceUrl?resourceType=HTTPInterfaceCallDemo) |

打开地址后会返回一段 JSON，复制其中的 `data.url` 在浏览器打开即可下载压缩包。解压后，两个 `.so` 在 `Open-PicDecode/src/main/resources/linux-x86-64`。把 **`libLCOpenApiClient.so` 和 `libLCOpenSDK.so` 都** 复制到 `/config/imou_life/native/`，只放一个加载不起来。

## 功能

* **集成与账号**
  - 在 **配置 → 绑定新设备** 中将设备绑定到开放平台账号（设备序列号 + 绑定码）；账号下尚无设备时安装流程不再中止（可立即绑定或暂不选择设备完成配置）
  - 安装时及 **配置 → 轮询与摄像头** 中选择设备。没勾选的不会出现在 Home Assistant 的设备列表里。这一页仍列出账号下的全部设备。
  - **配置** 菜单：**轮询与摄像头**、**告警推送与通知**、**绑定新设备**；每一项可独立保存并回到菜单，菜单会显示当前哪些已开启。告警图片在本机解密。**告警时录像** 的时长在 **告警推送与通知** 里设置
  - 登录界面与 Home Assistant Core 对齐：**服务器区域**（Imou Life 默认、新加坡、欧洲、北美、中国）
  - 界面支持英语、简体中文、德语、法语、意大利语（跟随 Home Assistant 语言设置）
  - 基于 [pyimouapi2](https://pypi.org/project/pyimouapi2/) 2.0.3 访问开放平台 API
* **事件推送与自动化**
  - 可选 Webhook 回调接收 Imou 云端实时消息（需公网可访问的 HA 地址或手动填写回调 URL）
  - **配置 → 告警推送与通知** — 回调地址（建议地址；不可达时改主机名和端口）、消息类型、手机通知。
  - Home Assistant 事件：`imou_life_event`（所有已接受推送）、`imou_life_alarm`（仅告警类）。两者均附带统一的 `event_category` 字段（如 `motion`、`person`、`vehicle`、`pet`、`loitering`、`sound`、`call`、`unlock`、`lock` 等），且收到推送后立即触发，不等待告警图解密（需要用解密图片触发自动化时请监听 **告警图片** 实体）
  - 可选告警通知：在 **配置 → 告警推送与通知** 中选择 Companion App 等通知目标（默认网页通知栏与 Companion App 服务，手机不会收到两条）；某台不想推可在设备页关掉 **告警时通知**（默认开）。Companion App 通知按设备分组折叠，点通知直达该设备的 Home Assistant 页面；呼叫、门锁劫持/防撬/受阻及安全类紧急告警采用高优先级 / 时效性提醒
  - 告警图片在本机解密（**仅 linux x86-64**）。[自行下载官方库](#获取官方解密库)，把两个 `.so` 放到 `/config/imou_life/native/`。许多移动侦测推送没有图片 URL，此时仍为纯文本。完整步骤：[配置项参考](guides/configuration.md#zh-hans)
  - 告警经 Webhook 即时到达；状态轮询只刷新开关/传感器数值，不会推迟告警。说明见 [配置项参考 — 数据如何更新](guides/configuration.md#zh-hans)
  - 可选择推送消息类型（**设备能力事件** 与 **设备上下线**）。勾选 **设备能力事件** 时，智能插座、灯泡、传感器等通过实时状态推送即时更新，不再按轮询间隔拉取；消息也会同步到乐橙 App
  - **告警时录像** — 内置：每路镜头一个开关（默认关），时长在 **配置 → 告警推送与通知**。片段保存在媒体目录，在媒体浏览器查看。不用写 YAML 自动化。完整步骤：[配置项参考](guides/configuration.md#record-on-alarm-zh)
* **摄像头**
  - 状态（名称、在线、存储、电量等）— 只为该设备上报支持的功能创建实体
  - **直播** — 自有设备用云端 HLS，分享设备用云端 RTSP；最近一张静止画面保留 30 秒
  - 云台（方向按钮，按一次转动 500 毫秒）
  - **收藏点** — **转到收藏点** 列出设备 / 乐橙 App 中的收藏点，选择后跳转（无法读取当前是否在某一收藏点）
  - 检测：画面变化、人形、宠物、PIR
  - **PIR 检测** — 支持 PIR 的摄像头在配置区提供开关，与乐橙 App 中的 PIR 检测一致
  - **动态侦测** — 支持画面变化或人形检测的通道上出现。摄像头上报移动时显示 **检测到**，约 15 秒后回到 **清除**，PIR 清除会立刻回到 **清除**。宠物和车辆告警不会改变它。需 **启用事件推送** 且勾选 **设备能力事件**；关掉推送时实体仍在，但是不可用。和 **画面变化**、**人形检测** 开关不同（开关是开不开检测）
  - **侦测事件**（`event`）— 按摄像头支持的能力列出对应的侦测类型（`motion`、`person`、`vehicle`、`pet`、`loitering`、`sound`），可在自动化界面直接点选触发条件。需 **启用事件推送** 且勾选 **设备能力事件**；关掉推送时实体仍在，但是不可用
  - **呼叫** — 能接呼叫的通道上的事件。有来电时触发，未接听不会。需 **启用事件推送** 且勾选 **设备能力事件**；关掉推送时实体仍在，但是不可用
  - **告警图片**（`image`）— 该镜头最近一张已解密的告警图，可钉在仪表盘。需 **启用事件推送** 且勾选 **设备能力事件**；关掉时实体仍在，但是不可用。要等一次带图且本机解密成功的推送才会有画面。不会去拍直播快照
  - 隐私模式、**夜视模式**（支持时含 **黑光全彩夜视**）、**音量**（按设备为档 1～档 5，或静音 / 低 / 中 / 高）、画面翻转、宽动态（选择框）、智能追踪
  - **白光灯**（`light`），仅在有补光灯的摄像头上出现，只能开关
  - 彩色灯泡显示为一盏 **灯**：可开关、调节亮度、选择色温或颜色、选择场景，灯泡上还有倒计时。调节色温会切到白光。白光亮度和彩光亮度互不影响。彩色灯泡不显示 **告警时通知**
  - 告警联动白光灯、告警联动警笛（配置区开关）
  - 支持警笛的设备提供 `siren` 实体（`siren.turn_on` / `siren.turn_off`）；手动开关**不依赖**事件推送。实体状态约 15 秒后自动复位，收到警笛解除推送时会立即复位
  - 音频录制、设备提示音、异常音告警
  - 设备可重启时提供 **重启**
  - **媒体浏览器** — 在 **媒体** 中按通道浏览 **云录像**、**本地录像**、**告警时录像**；网页 / Android / iOS 统一本机 **HLS** 播放（[说明](guides/configuration.md#media-browser-zh)）
  - **智见** — **AI智见**、**AI智见云存储**、**云存储** 传感器（可显示 **暂停中**）；告警通知中的识别对象与画面描述；侧边栏 **AI简报** / **智慧消息** / **申请试用**（**开始日期** / **结束日期**，仅 **下一页** 向后翻）；多账号时账号与摄像头同一张卡；[`device_snap_detect`](guides/configuration.md#snap-detect-zh)（**抓图检测**）（[说明](guides/configuration.md#ai-insight-zh)）
* **告警传感器**
  - 状态（名称、在线、电量等）
  - 布防 — `alarm_control_panel`（在家 / 离家 / 撤防）
  - 告警音量
  - 一键消音
  - 指示灯
  - 温湿度
  - 重启设备
* **能源设备**
  - 状态（名称、用电、在线）
  - 插座开关与倒计时（`number`，分钟；剩余时间在本机倒数，关掉状态轮询也会走）
  - 插座指示灯
  - 过充保护（`switch`）

## 故障排查

- **添加集成时报 “Invalid handler specified”** — Home Assistant 未能加载 Imou Life，通常是因为缺少或未更新其配套库（`pyimouapi2`）。从 **2.0.3** 起，Imou Life Official 使用独立配套库（`pyimouapi2`），不再与内置 **Imou** 集成发生库冲突。请通过 **Marketplace**（原 HACS）重新安装 **Imou Life Official**，重启 Home Assistant 后再添加或重载。出现此问题时 **设置 → 系统 → 修复** 会给出完整说明。（请勿让内置 **Imou** 与 **Imou Life Official** 同时使用同一个 App ID。）
- **某个选项是干什么的 / 该怎么填？** — 见 [配置项参考](guides/configuration.md#zh-hans)，逐页说明每个选项，并给出告警推送和告警图片共同依赖的 **设置 → 系统 → 网络** 配置步骤。
- **告警图片开不了 / 提示缺少解密库** — 现阶段需自行下载官方 Demo 压缩包（打开 [中国](https://openapi.lechange.cn/openweb/getPublicResourceUrl?resourceType=ImageDecrpt) / [国际](https://openapi.easy4ip.com/openweb/getPublicResourceUrl?resourceType=HTTPInterfaceCallDemo) 链接，从返回的 JSON 中打开 `data.url` 下载），解压后把 `Open-PicDecode/src/main/resources/linux-x86-64` 下的两个 `.so` 复制到 `/config/imou_life/native/`。见 [获取官方解密库](#获取官方解密库)。
- **App ID / App secret 无效** — Home Assistant 会打开**重新认证**流程；在 **设置 → 设备与服务 → Imou Life** 中输入新的 App secret（通知或三点菜单 → **重新认证**）。
- **全部不可用 / 开放平台次数用完** — 状态刷新失败会保留上次状态，开关仍可点。这个 App ID 本月调用次数用完时，**设置 → 系统 → 修复** 会说明。到 [中国](https://open.imou.com/consoleNew/resourceManage/myResource) 或 [国际](https://open.imoulife.com/consoleNew/resourceManage/myResource) 控制台的 **我的资源** 查看，然后重新加载集成。设备本身离线，或不在账号里了，才会保持不可用。
- **事件推送不工作** — 打开 **配置 → 告警推送与通知**。确认 **启用事件推送** 已开启。**回调地址** 已预填生成的地址，若该地址公网不可达，就把主机名和端口改掉。同时检查 **设置 → 系统 → 网络 → Home Assistant URL**。在 **设置 → 系统 → 修复** 中查看 repair 提示。
  - 自动化可直接用 **动态侦测**、**侦测事件**、**呼叫**、**门锁**、**告警图片** 实体触发，也可监听 `imou_life_event`（所有已接受推送）与 `imou_life_alarm`（仅安防告警）。两个总线事件均带统一的 `event_category` 字段（如 `person`、`vehicle`、`pet`、`call`、`unlock`、`lock`），且立即触发不等待告警图解密。
  - **升级到 2.0.x 之后** — 请重新打开 **配置 → 告警推送与通知**，开启 **启用事件推送**，并在 **订阅类型** 中勾选 **设备能力事件**（需要上下线时再勾选 **设备在/离线**）。保存后云端回调才会按新选项更新。门铃呼叫与智能门锁开/关锁推送会自动保持兼容；写事件总线自动化时建议优先匹配 `event_category`（如 `unlock`、`call`、`person`），避免依赖具体原始消息名。
  - 判断回调是否到达本机：先操作设备一次（开锁、触发移动等），再 **下载诊断**，查看 `event_push`。若 `recent_msg_type_counts` 或 `last_msg_type` 有变化，说明云端已在 POST。若始终为空，请检查 **回调地址**、**设置 → 系统 → 网络**、修复项，以及 **配置 → 轮询与摄像头** 里是否排除了该设备。
  - 若总线仍无事件，请查看 `arrived_unhandled`、`arrived_unhandled_last_reason` 与 `arrived_unhandled_last_msg_type`：**unselected_device** / **excluded_device** — 把设备纳入轮询/推送范围；**no_ha_device** — 推送对不上本集成下的设备；**capability_not_allowed** — 设备能力列表不包含该事件（可到 issue 附带诊断）；**type_not_accepted** — 云端消息类型 2.x 已不再转发（从 1.x 升级后较常见；类型在 `arrived_unhandled_last_msg_type`，不会进入 `recent_msg_type_counts`）。
  - 摄像头 **动态侦测** 无数据：确认已开画面变化/人形检测；触发后 `recent_msg_type_counts` 仍为空通常表示云端未推送，而非分类错误。对不上 Home Assistant 设备的推送会被丢弃（仍返回 HTTP 200）。
  - 确认 **配置** 中已启用事件推送且 **订阅类型** 勾选了 **设备能力事件**。
  - **呼叫** 没有实体：这个通道不能接呼叫。实体在但是不可用：打开事件推送并勾选 **设备能力事件**。画面变化和人形检测是另一实体（**动态侦测**）。
  - **告警图片** 没有实体：那不是摄像头。实体在但是不可用：打开事件推送并勾选 **设备能力事件**。实体可用但没有画面：上次告警没有图，或解密没成功。该实体不会去拍直播快照。
  - **动态侦测** 没有实体：这台摄像头不支持画面变化或人形检测。实体在但是不可用：打开事件推送并勾选 **设备能力事件**。一直是 **清除**：摄像头还没有上报移动。车辆和宠物告警不会改变它。
  - 智能插座、灯泡或传感器状态重载后不再变化：确认已开启事件推送并勾选 **设备能力事件**；或取消勾选 **设备能力事件** 以恢复间隔轮询。
- **升级后自动化** — v1.3.0 起移除自定义 `imou_life.turn_on` / `turn_off` / `select` 服务；请使用标准 `switch.turn_on`、`select.select_option`、`button.press`。v1.4.0 起 `select.*_mode` 的 `select.select_option` 改为 `alarm_control_panel.alarm_arm_home` / `alarm_arm_away` / `alarm_disarm`；`button.siren_start` / `siren_stop` 改为 `siren.turn_on` / `siren.turn_off`。v1.4.1 起插座倒计时的 `text.set_value` 改为 `number.set_value`，摄像头白光灯的 `switch.turn_on` / `turn_off` 改为 `light.turn_on` / `light.turn_off`。v2.0.0 起 **宽动态** 改为 `select`，插座 **过充保护** 改为 `switch`，**门铃** 改为 **呼叫**；事件推送 **订阅类型** 仅 **设备能力事件** 与 **设备在/离线** — 升级后请重新打开 **配置 → 告警推送与通知**。旧版本遗留的注册表行会在加载时移除。
- **多目摄像头、NVR 与网关配件** — 每路镜头或 NVR 通道都是独立设备，挂在整台设备的页面下；那个页面本身不带实体。配件挂在它配对的网关下。删除整台设备的页面即停止轮询这台设备；单独删除一路通道会被拒绝，因为排除只能按设备来。Home Assistant **2026.9** 及以上、集成已更新到 **1.4.2** 或更新版本后，若某路镜头缺少 **直播** 或 **告警图片**，请重新加载集成。
- **云台收藏点** — 对 `select.<设备>_collection_point` 使用 `select.select_option`，选项填乐橙 App 中的收藏点名称。当前位置未知时，下拉框显示 **选择收藏点…**。
- **云台绝对位置** — 不支持收藏点的云台摄像头，可对摄像头实体调用 `imou_life.control_location_ptz`，参数为 `horizontal`（-1 到 1）、`vertical`（-1 到 1）、`zoom`（0 到 1）。未填写的参数按 0 发送。所有摄像头都提供该动作；不支持的摄像头调用时会返回错误。
- **诊断** — 在集成条目的三点菜单中 **下载诊断**（已脱敏）。
- **告警时录像没有文件** — 确认已开事件推送和该路镜头开关。片段在媒体浏览器的 **告警时录像** 里：见 [配置项参考](guides/configuration.md#record-on-alarm-zh)。

## 贡献

欢迎贡献代码。提交 Pull Request 前请先阅读 [CONTRIBUTING.md](CONTRIBUTING.md)。

- 开发环境：`script/setup`
- 代码检查：`script/lint-check`
- 测试：`script/test`

## 统计

| 指标 | 来源 | 说明 |
| --- | --- | --- |
| **活跃安装量** | [Home Assistant Analytics](https://analytics.home-assistant.io/custom_integrations.json) | 上报 `imou_life` 的 HA 实例（仅参与统计的实例） |
| **下载量** | GitHub Releases | `imou_life.zip` 累计下载（Marketplace 安装与更新） |

<!-- Badge references -->
[marketplace-badge]: https://img.shields.io/badge/Home%20Assistant-Marketplace-41BDF5.svg?logo=home-assistant&logoColor=white&style=flat-square
[release-badge]: https://img.shields.io/github/v/release/Imou-OpenPlatform/Imou-Home-Assistant?style=flat-square&label=Release
[downloads-badge]: https://img.shields.io/github/downloads/Imou-OpenPlatform/Imou-Home-Assistant/total.svg?style=flat-square&label=Downloads
[installs-badge]: https://img.shields.io/badge/dynamic/json?color=41BDF5&logo=home-assistant&label=Active%20installs&suffix=%20installs&cacheSeconds=21600&url=https://analytics.home-assistant.io/custom_integrations.json&query=$.imou_life.total
[release-url]: https://github.com/Imou-OpenPlatform/Imou-Home-Assistant/releases
[analytics-url]: https://analytics.home-assistant.io/custom_integrations.json
