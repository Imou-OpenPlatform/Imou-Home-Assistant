# CHANGELOG

## English

### [2.0.5]

#### Added

- **PTZ absolute position**: New `imou_life.control_location_ptz` action on camera entities moves a PTZ camera to a `horizontal` (-1 to 1), `vertical` (-1 to 1), and `zoom` (0 to 1) position. It is meant for PTZ cameras that cannot save collection points, such as the Ranger 2 (#131). Omitted fields are sent as 0; cameras that do not support it return an error. Requires `pyimouapi2` 2.0.5 (installed automatically with this integration).

- **Smart lock settings**: Supported locks now expose **Prompt volume**, **Ringer do not disturb**, **Night vision**, **Detection distance**, and a separate **Lock battery** sensor next to the camera battery. Working mode value `5` on locks is shown as **Long battery life**; cameras keep **High performance**.

#### Changed

- **Smart lock control**: Remote lock, unlock, and the **Remote unlock** switch are removed until the Imou platform supports them. The old `lock.*` entity and these controls are removed on reload. Lock open/closed status is hidden for now because the platform does not return it yet.

#### Fixed

- Options flow now validates the callback URL scheme and asks you to sign in again when Imou rejects the App ID or App Secret.
- Lock alarm pushes no longer update sibling channels; white-light auto-off no longer leaves the light stuck on after a cloud error; idle plug countdowns no longer arm a write guard.
- Playback cache pruning works again, `curl` media fallback has a hard timeout, and HLS refresh cancellation no longer leaves a task running.
- Snapshot AI detection without an active plan now also posts a notification, and switch, select, number, and binary sensor states no longer raise when a capability disappears.

### [2.0.4]

#### Added

- **Smart lock support**: Supported Imou smart locks now expose a native Home Assistant **Lock** entity for remote unlock/lock, live lock status and jammed state updates, and a **Remote unlock** switch. Requires `pyimouapi2` 2.0.4 (installed automatically with this integration).
- **Working mode**: Supported battery cameras and smart locks now expose a **Working mode** select under device configuration.
- **Custom account name**: Adding an account now accepts an optional **Account name** so multiple Imou accounts are easy to distinguish in Home Assistant.

#### Fixed

- Upgrading from 1.4.x with **Event push** enabled now automatically enables **Device capability events** on your Imou cloud callback subscription once during setup, so alarms, motion updates, and notifications continue working without manual reconfiguration.
- Upgrading from 1.4.x now cleans up legacy entities that moved to new entity types (wide dynamic switch, overcharge protection number, and white-light trigger buttons) so they no longer stay behind as `unavailable`.
- PIR battery cameras now create the **Motion** binary sensor when PIR detection is supported (#129).

#### Changed

- **Download diagnostics** for a device now includes its reported capability list to make troubleshooting multi-lens and battery cameras faster (#123).
- Updated **Marketplace** (formerly HACS) wording in documentation and repair prompts, and clarified that the official alarm-picture decrypt package link returns a JSON response containing the archive download URL (`data.url`) (#117).

### [2.0.3]

#### Fixed

- **Standalone support library (`pyimouapi2`)**: Imou Life Official now installs its own support library separate from Home Assistant's built-in **Imou** integration, eliminating startup and add-integration failures (`Invalid handler specified`) caused by library version conflicts (#117, #121, #125). **Settings → System → Repairs** still surfaces recovery steps if the library is missing or mismatched.
- Privacy and other switches on a **sleeping** battery camera retry once after the sleep-control wait when the cloud returns `21201` (#119).
- **Download diagnostics** now keeps the last cloud-confirmed `event_push.subscribed` types after saving **Alarm push and notifications** and reloading the integration, and smart-lock / door-sensor capability events (such as `control.lock.unlockEvent`, `detection.door.opened`, and `detection.door.closed`) now show localized notification labels (#124).
- Eliminates light platform deprecation warnings on newer Home Assistant releases, and improves reliability of recording playback across reloads, alarm clip browsing, snapshot detection downloads, and integration unload cleanup.

#### Changed

- Requires **pyimouapi2 2.0.3**, installed automatically with this integration.
- **Configure** now shows a clearer **Polling and cameras** summary with device counts, and legacy alarm push subscriptions migrate cleanly on upgrade.

### [2.0.2]

#### Changed

- Requires **pyimouapi 2.0.2**, installed automatically with this integration.
- **AI Briefing** and **Smart Messages** use richer result cards: risk summary, hourly breakdown, and alarm bars on the briefing; search hits with thumbnails, labels, and a 10-step risk bar. Tap a thumbnail to open a larger picture. A quiet day shows only the status line—not empty charts.
- Docs clarify that **alarm push** arrives as soon as the cloud posts; **status polling** only refreshes switch/sensor values and does not delay alarms.

#### Fixed

- Choosing a scene on a color bulb applies the same look as the Imou Life app, including animated scenes such as Party and Christmas (#120).

### [2.0.0]

#### Breaking

- **Wide dynamic** is now a **select** (off / on / adaptive where supported) instead of a switch.
- Plug **Overcharge protection** is now a **switch** instead of a wattage number. Leftover `number.*` rows for it are removed on setup.
- **Call** replaces **Doorbell**. A channel that can receive a call shows **Call**, and an incoming call fires it. The old doorbell entity is removed on setup.
- Under **Configure → Alarm push and notifications**, **Subscribe to** now offers **Device capability events** and **Device online/offline**. Reopen that page after upgrading and select **Device capability events** if you rely on alarm notifications, **Motion**, **Call**, **Alarm picture**, or **Record on alarm**.

#### Added

- **Media browser** — browse **Cloud recordings**, **Local recordings** (when the device supports local recording access), and **Record on alarm** clips per camera channel under **Media**. Playback uses **HLS** on this Home Assistant for web, Android, and iOS (including Safari). The first play remuxes the clip into a playlist and segments that are then cached; local clips remux as Imou produces them. The player can stop, seek, and ends the clip instead of restarting it.
- **AI Insight** on camera channels — diagnostic **AI Insight**, **AI Insight cloud storage**, and **Cloud storage** sensors. **AI Insight** / **AI Insight cloud storage** can show **Paused** when the plan is paused. Alarm notifications show who was detected and a picture description when the alarm includes them.
- **AI Insight** sidebar (**AI Briefing**, **Smart Messages**, and **Request a trial**) plus services **`search_ai_alarms`** and **`refresh_ai_insight_briefing`**. **AI Briefing** picks a day (00:00:00–23:59:59) and shows risk periods, the hourly breakdown, and alarm counts (**person**, **vehicle**, **pet**, **package**, and **total**). **Smart Messages** uses **Start date** and **End date** (00:00:00 on the start date through 23:59:59 on the end date), names who was seen with an icon, and shows a 10-step risk bar; results page forward with **Next** only (the cloud search API does not support going back). With more than one Imou Life account, the account and camera sit on the same card. Cameras stay in the pickers when **AI Insight** or **AI Insight cloud storage** is active or paused, including when the channel is offline. **Request a trial** explains how to start a trial via the official WeChat or WhatsApp. Example dashboard: [`guides/dashboard-ai-insight.yaml`](guides/dashboard-ai-insight.yaml).
- Service **`device_snap_detect`** (**Capture and detect**) — captures a cloud snapshot on the targeted camera, runs person / vehicle / pet detection, always posts the picture to the notification drawer and signed-in Companion Apps, and draws a box only when the result is at least 85% sure. Detection names and icons match **Smart Messages**, alarm notifications, and the daily briefing chart.
- Login **server region** adds **Imou Life (default)**, preselected for new setups.

#### Changed

- Requires **pyimouapi 2.0.1**, installed automatically with this integration.
- Entities are created only for features each device reports on your account (same rule for cameras, plugs, bulbs, and sensors).
- Unchecked devices under **Configure → Polling and cameras** do not appear in the Home Assistant device list. That page still lists every device on the account so you can check one again later.
- **Night vision mode** includes **Starlight full-color night vision** on devices that support it.
- **Volume** follows the device: five-level models show **Level 1**–**Level 5**; other models keep **Mute** / **Low** / **Medium** / **High**.
- Alarm pictures are decrypted on this Home Assistant whenever an alarm includes one. **Configure** no longer has a separate Alarm pictures page. The picture password is read when Imou Life loads; if you change it in the Imou app, reload this integration before pictures use the new password. A picture that still cannot be opened is tried with the device serial.
- Clip length for **Record on alarm** is set under **Configure → Alarm push and notifications**. Each camera's switch stays on its device page.
- Default alarm notify targets are the Home Assistant web notification drawer and Companion App services, so phones are not messaged twice.
- **Sleep control retry wait** is set under **Configure → Polling and cameras → Camera defaults**.
- **Motion** shows **Detected** when the camera reports motion, then **Clear** after about 15 seconds, or right away when PIR clears.
- When the two official `.so` libraries for alarm pictures are missing, **Settings → System → Repairs** explains where to download and place them. A host that is not linux x86-64 gets a repair noting that pictures stay encrypted.
- **Live** for owner cameras uses cloud HLS. Shared cameras still use the cloud RTSP address.
- **Restart** appears when the device can be restarted.

#### Fixed

- The **Live** camera reuses the last still for 30 seconds. Opening it again in that window shows the same picture without spending another snapshot call.
- **Live** preview and a downloaded snapshot show the whole picture.
- A camera that cannot list which days have recordings shows a folder for each day, through today in the current month. Open a day to load that day's clips.
- **Clip covers** in the media browser ask the cloud for a freshly signed cover URL when the first download is refused, so fewer clip tiles show an empty cover.
- **Cloud recordings** clip tiles show only the start and end time, like **Local recordings**, so the title fits the tile. The day header already shows the date.
- Expired cloud segment tokens are fetched again while remux runs. A clip whose audio track is shorter than the video, or has gaps where the camera sent no audio, gets a continuous audio timeline padded with silence so playback does not stop early.
- Recording day listings and cover retries share work so Open Platform calls are not repeated for every blank tile.
- Open Platform calls from this Home Assistant send `Client-Type: HomeAssistant` (including AI Briefing, Smart Messages, and Capture and detect).

### [1.4.4]

#### Added

- Color bulbs appear as one **Light**. You can turn it on or off, set brightness, choose a color temperature or a color, and pick a scene (daylight, night light, movie, and the other scenes from the Imou Life app). The bulb also has a countdown. Adjusting color temperature switches the bulb to white light. White brightness and color brightness stay independent. On the color wheel, moving the dot sets the color and its saturation; brightness stays on the brightness control (#97)

#### Changed

- Color bulbs do not show **Notify on alarm**
- Sleep control retry wait defaults to 5 seconds. Change it under **Configure → Polling and cameras** (range 5–60s)
- Requires pyimouapi 1.4.4, installed automatically with this integration

#### Fixed

- A cloud read that fails no longer turns a switch off, shows the battery as empty, or clears night vision
- Deleting one device while every device is included no longer freezes the rest of the account. Devices you bind later still show up
- The siren only offers the actions that device has, and its state is shown as assumed
- The countdown no longer jumps back up on each status refresh
- An alarm that arrives while the integration is still starting is delivered once the devices are ready

### [1.4.3]

#### Added

- Cameras that support PIR detection get a **PIR detection** switch under device configuration. It follows the PIR Detection toggle in the Imou Life app.
- When the device status is **Sleep**, a failed control is **waited on and retried once** automatically (no separate wake step in Home Assistant). Wait time is under **Configure → Polling and cameras** (default 10s, range 5–60s). Helps automations such as privacy mode on battery cameras (#101).

#### Fixed

- On Home Assistant **2026.9+**, alarm push and notifications match the correct camera again when resolving devices from the registry (follow-up to #102).

#### Changed

- Requires pyimouapi 1.4.3, installed automatically with this integration

### [1.4.2]

#### Fixed

- Dual-lens and other nested devices get **Live** and **Alarm picture** entities again on Home Assistant 2026.9+, which rejects the deprecated device parent link we used when adding entities (#102)
- Choosing **Europe** or **North America** during setup now uses the correct regional server (#99)

### [1.4.1]

#### Breaking

- Plug **Countdown timer** and **Max power** are `number` entities. Automations must use `number.set_value` instead of `text.set_value`. Countdown remaining minutes count down on this Home Assistant, including when status polling is off. Leftover `text.*` entities for these are removed on setup
- Camera **White light** is a `light` entity. Automations must use `light.turn_on` / `light.turn_off` instead of `switch.turn_on` / `switch.turn_off`. Leftover `switch.*` rows for this are removed on setup

#### Added

- The UI and alarm notifications follow your Home Assistant language. German, French, and Italian are available in addition to English and Simplified Chinese
- Live view uses a cloud stream that works for the account owner and for people the device is shared with. If nobody is watching for about 10 seconds, the next open fetches a new address
- Camera **Doorbell** event (`device_class: doorbell`) on cameras that support calling. A press or incoming call from event push fires `ring` so automations can use the device. Needs event push with type **alarm**; if push is off the entity stays but is unavailable. Unanswered calls and other alarms stay on notify + `imou_life_alarm`
- Camera **Alarm picture** (`image`) — the last decrypted alarm still for that lens. Pin it on a dashboard. Needs event push with type **alarm** and **Show the picture in alarm notifications**; if either is off the entity stays but is unavailable. Empty until a push includes a picture that this Home Assistant can decrypt. Does not take a live snapshot
- When the Open Platform monthly call limit is used up, a repair appears under **Settings → System → Repairs**. Add quota or wait for the monthly reset, then reload the integration
- A camera with more than one lens, an NVR, and a gateway with accessories now nest on the device pages: each channel sits under the device it belongs to, and each accessory under the gateway it is paired to. The whole device also has a page of its own (that page has no entities). Deleting that page stops polling the whole device; deleting one channel is still refused

#### Changed

- Requires pyimouapi 1.4.1, installed automatically with this integration
- **Motion** is created only on cameras that support picture-change or human detection, not on every camera channel. Leftover **Motion** entities from 1.4.0 on cameras that do not support those are removed on setup. Leftover **Doorbell** entities on cameras that do not support calling are removed on setup. If event push is off (or types omit **alarm**), **Motion** and **Doorbell** are unavailable rather than stuck off
- Invalid App ID or App secret during polling or while operating a device (switch, light, number, button, camera, and so on) opens **Re-authenticate** instead of only showing a generic error

#### Fixed

- A failed status refresh keeps the last known state instead of marking every entity unavailable. Switches stay usable; a tap the cloud refuses still reports the error (#68)
- `camera.enable_motion_detection` / `camera.disable_motion_detection` now turn picture-change or human detection on this camera on or off. Turning off clears both when the camera has both
- Open Platform quota exhaustion no longer clears the **Repairs** notice when every selected device has all entities disabled

### [1.4.0]

#### Breaking

- `select.*_mode` has been replaced by `alarm_control_panel`. Automations must switch from `select.select_option` (`home`/`away`/`disarm`) to `alarm_control_panel.alarm_arm_home`, `alarm_control_panel.alarm_arm_away`, and `alarm_control_panel.alarm_disarm`. Leftover `select` entities for this are removed on setup
- `button.siren_start` / `button.siren_stop` are replaced by a `siren` entity. Use `siren.turn_on` / `siren.turn_off` instead; leftover siren buttons are removed on setup

#### Added

- Config switches for pet detection, flip image, wide dynamic range, smart tracking, prompt sound, alarm-linked siren, and alarm-linked white light (shown when the device supports them; pet detection is IoT-only)
- Per-device **Notify on alarm** (default on). Turning it off silences phone notifications for that device; `imou_life_alarm` and recording on alarm are unchanged
- **Record on alarm**: per-camera switch (default off) plus a shared save folder and clip duration under **Configure → Record on alarm**. On an alarm, Home Assistant saves a short cloud live-stream clip (no pre-roll; uses live-stream quota; the folder must be in `allowlist_external_dirs`)
- Arming panel (home / away / disarm) on devices that support it. No PIN; an alarm does not set the panel to triggered
- `siren` entity for manual on/off on devices that support a siren. Event push is not required. State turns off after about 15 seconds, or immediately when the device reports that the siren has stopped
- Camera **Motion** binary sensor (`device_class: motion`) from event-push picture-change / human / PIR / person-in-area / line-crossing / area intrusion. It stays on for about 15 seconds, or turns off when PIR clears. Pet / fire / gas / vehicle stay on notify + `imou_life_alarm`. Needs event push with type **alarm**; the entity remains if push is off, but stays `off`
- With event push on and **IoT device messages** selected, thing-model switches, sensors, and arming update from the push instead of waiting for the next poll. That is not an alarm and is not gated by **Notify on alarm**. Uncheck IoT device messages or turn push off to poll properties again
- **Show the picture in alarm notifications** (default off). Home Assistant downloads the alarm picture and decrypts it locally with the official Demo libraries; **linux x86-64 only**, place `libLCOpenApiClient.so` and `libLCOpenSDK.so` in `/config/imou_life/native/`. Some devices also need their Imou Life device password. The page reports whether this host can decrypt, and names the missing files only while something is missing
- **Configure → Alarm pictures** holds the switch, an optional default password, and a password field for each device that needs one (labelled with the device name). Devices that do not need a password are not listed. Saved passwords are filled back in (masked). To delete one, use **Remove stored passwords** / **Clear default device password**. Passwords stay on this Home Assistant and are used only to decrypt
- Diagnostics include whether the native libraries are present and which devices have a stored password (serials only; password values are never included)
- New [Configure reference](guides/configuration.md) documents every option page by page, with the **Settings → System → Network** steps that alarm push and alarm pictures both depend on, and a table of what depends on what

#### Changed

- Requires `pyimouapi==1.4.0` (installed automatically with this integration)
- Enabling event push requires a public **Callback URL**. Notify targets are a `notify.*` multi-select; an empty list means automations only. A previously saved comma-separated string is still read
- Push notification titles use `Imou Life · {alarm_type}` in both English and Simplified Chinese
- Companion App alarm notifications include the Home Assistant area and labels (when set) and a local date-time. Tapping the notification opens that device in Home Assistant
- English and Simplified Chinese copy aligned with the UI (entity names, event push, collection-point name **Go to collection point** / **转到收藏点**, placeholder **Select a collection point…** / **选择收藏点…**)
- When alarm pictures are on, the native libraries load, and the push includes a picture, Companion notifications can show the decrypted still. The image URL uses Home Assistant's **external URL** so phones off the LAN can load it. Many motion pushes have no picture; those stay text-only
- Pick **`notify.persistent_notification`** as a notify target to show the same still in the Home Assistant web notification drawer, one entry per device replaced by each new alarm. Alarms with no decrypted still fall through to the target as before. `imou_life_alarm` includes `thumbnail_path`
- The alarm picture download retries for a few seconds when the push arrives before the camera has finished uploading the still
- Pictures are decrypted on this Home Assistant. Only the two official `.so` files are required
- The smaller thumbnail is used first when the push includes one
- A total status-poll failure is reported as a failed refresh instead of leaving stale values marked current
- Same-camera picture decrypts wait in line so the later alarm still gets a still
- Simplified Chinese alarm titles use event names (区域入侵, 烟感报警, 有人或车出现) rather than feature-style 「检测」 wording
- The **Configure** menu is reorganised so each entry is one job: **Alarm push and notifications**, **Alarm pictures**, **Record on alarm**, **Choose devices to poll**, **Bind a new device**. Each page saves on submit and returns to the menu; **Done** closes it
- The Configure menu leads with a one-line status — alarm push, alarm pictures, record on alarm, and status polling (with a device count only while polling is on)
- **Alarm pictures** and **Record on alarm** both say so when event push is off. Both need event push
- **Show the picture in alarm notifications** cannot be switched on where the native libraries are missing; the form says why
- The **Callback URL** field is prefilled with the address Home Assistant generates. A saved address still wins. If the generated one is not reachable from the internet, change the hostname and port as before
- Periodic rediscovery no longer repeats a full IoT detail fetch for every already-known device. Status polling shares online and IoT detail reads across every Home Assistant channel of the same physical device, so an NVR no longer multiplies those calls by its channel count
- Saving Configure options that only affect alarm pictures, passwords, notify targets, camera defaults, or recording updates the live runtime and does **not** reload the entry. Changing polling, selected devices, or event-push registration still reloads as before
- Camera defaults are expanded rather than collapsed, and the snapshot wait time explains what is being waited for
- **Alarm pictures** lists devices that need a password by name. The switch is **Show the picture in alarm notifications**. Saved option keys are unchanged

#### Fixed

- The Configure menu no longer reports a device-poll count next to **Status polling: off**
- Enabling event push no longer saves as success when Imou rejects the callback URL. The options form stays open and shows the API error
- A push that does not match a Home Assistant device is discarded, so unmatched cloud devices do not fire events or notifications
- Product-model events such as storage-empty are no longer treated as alarms or sent twice
- **Notify on alarm** stays on when the switch is `unavailable` or `unknown` (only an explicit off silences the device)
- Accessory events resolve to the accessory, not the parent camera, when both are registered
- **Alarm push and notifications** warns when the callback address is only reachable on the LAN. The field stays editable, since a reverse proxy may expose a different hostname, port, or path
- Alarm pictures show on iOS again
- A missing external URL no longer fails silently. Falling back to a LAN address logs a warning naming the address used and what to set
- Live streams honour the **Video resolution** default. The camera used to fall back to `SD` while the options page defaulted to `HD`

#### Removed

- The **Video protocol** camera default is gone; live streams always request `https`. Plain `http` stream URLs are blocked as mixed content by browsers on an HTTPS Home Assistant. A stored protocol value is ignored

### [1.3.4]

#### Breaking

- Home Assistant 2025.4 or newer is required. Cores below that no longer see this integration in HACS
- Select option states use friendly keys (`home`/`away`/`disarm`, `mute`/`low`/`medium`/`high`, night-vision string keys) matching pyimouapi 1.3.4. Automations calling `select.select_option` with the old numeric values (`"0"`, `"1"`, …) must be updated

#### Added

- Bind devices to the open-platform account from Configure → Manage devices (serial + verification code); setup no longer aborts when the account has zero devices (bind now or finish with an empty selection)
- **Enable status polling** option in Configure → General; disable to stop background status refreshes and save Open API quota (#15)

#### Changed

- Default status polling interval is 300 seconds (5 minutes), was 60 seconds. Existing entries keep the interval already saved in options
- Options flow: top-level menu for General, Event push, and Manage devices; each section saves on Submit without changing the other sections. Bind a new device lives under Manage devices
- Config / options flows surface Imou Open API `code`/`msg` in the UI (e.g. `OP1013` quota exceeded) instead of a generic “request failed” (#67)
- All entity writes (switch, select, button, text) use optimistic local updates and no longer trigger an immediate full cloud poll
- Errors raised while operating a device are translated, so the UI shows them in your language instead of the raw English message from the API
- Listing the account now runs on its own ten minute clock rather than on every status poll. Status still refreshes at the interval you configured; only the check for devices added to or removed from the account slowed down, which is where most of the Open API quota was going. A device added in the Imou Life app appears within ten minutes
- Settings that configure a device (detection switches, volume, night vision, thresholds, timers, restart) are filed under the device's configuration section instead of sitting among its primary controls. Entities in that section are hidden from auto-generated dashboards and are not exposed to Assist by default; the entities themselves are unchanged, so anything referring to them by entity id keeps working
- Invalid credentials now end the polling and ask you to sign in again, rather than retrying a secret the integration already knows is refused
- Setting up an account that holds no devices stores an empty device list. A device bound later from the Imou Life app is not polled until you select it under Configure → Manage devices — same as when the account already had cameras at setup
- Depend on `pyimouapi==1.3.5`, which brings concurrent status reads, a per-host connection cap so snapshot downloads cannot stall status polling, credentials kept out of debug logs, and several connection-leak and paging fixes
- A camera that cannot produce a snapshot reports why, in your language, instead of showing a blank tile
- One unreadable accessory no longer leaves the whole account showing as unavailable
- Less log noise: the device filter, and devices that are asleep, are logged at debug rather than info
- Issue templates: expand Feature request and Question forms; use `feature` label aligned with `[Feature]` titles

#### Fixed

- On IPC-K7C (product_id `FKX9UYL4`), `motion_detect` skips advertised but unusable refs `14800` and `305000` and binds `108800`, so `switch.turn_on` / `turn_off` no longer returns `40999` (#77). The switch remains
- Saving options with **Continue without binding** when the account has no devices replaces the old device selection with an empty list (including one stored from setup in entry data). Previously the previous ids were written back, so devices deleted in the Imou Life app kept showing after save
- Submitting **General** or **Event push** does not write a device whitelist. A list is stored only when you submit **Manage devices** (or bind there). The old options wizard always ended on the device list, which could snapshot the account and filter out a camera bound later from the Imou Life app
- After a reload, the first account listing detaches Home Assistant devices that are no longer on the account. Unload leaves registry entries alone by design; the next setup used to skip cleanup when starting from an empty map, so deleted devices stayed visible with their last status. Deselecting a device in options only stops polling — it does not remove the Home Assistant device
- Refusing to delete a multi-channel camera/NVR channel raises a clear error in the UI instead of a silent rejection that the frontend showed as `[object Object]`. Devices already gone from the account can be removed from Home Assistant again
- Device **Download diagnostics** now includes that device's ids, model, status, and entity summaries (secrets still redacted). Previously only account-level diagnostics existed, so the device-page download had almost nothing useful for a single camera
- The `webhook` component is declared in the manifest. Event push registers a webhook and the config flow generates its URL, so on an installation that did not already load `webhook` for another reason this could fail
- The API session and the webhook registration are released when setup fails or is retried, instead of leaking across the retry
- `control_move_ptz` accepts a target entity and its `duration` limit matches what the service actually allows
- A rotated or revoked App Secret is noticed on the next status poll and opens the re-authentication prompt. Because listing the account moved to a ten minute clock, and because the library logged credential errors rather than reporting them, this could otherwise go unnoticed for ten minutes — or indefinitely with status polling turned off — while every entity kept showing its last known value as current
- Turning event push off in the options now tells the Imou cloud to stop pushing. The new setting was already saved by the time the integration reloaded, so it concluded push had never been on and left the cloud callback registered, spending Open API quota on messages that were then discarded
- The options can be saved when the device list cannot be fetched. Listing the account was the last step and had no way past it, so a quota-exceeded or unreachable account discarded every change — including the polling interval and event push settings you would want to change in exactly that situation
- A device removed from the account no longer breaks the update for the remaining entities. Its select and text entities raised while Home Assistant collected their attributes, which happens before availability is checked
- Re-authenticating successfully shows a confirmation instead of a blank message
- Deleting one camera of an NVR, or one lens of a multi-lens camera, no longer removes the others. Those arrive from the account as one device carrying several channels, and each channel becomes its own device here; the exclusion recorded on deletion is per account device, so it took the siblings with it along with any names, areas, and automations attached to them. Deleting a single channel is now refused with an explanation in the log — deselect the device in the options to stop polling it, or disable the channel's entities to hide it

### [1.3.3]

#### Added

- `select.collection_point` for PTZ preset query and goto (#53, #71) — lists presets from the cloud/device; placeholder **Select a preset…** / **选择收藏点…** when current position is unknown; use standard `select.select_option` in automations
- `button.siren_start` and `button.siren_stop` for devices with Siren capability or IoT refs `25500`/`22200`

#### Changed

- Depend on `pyimouapi==1.3.3`
- Select and switch commands no longer trigger an immediate full cloud poll; UI updates from optimistic local state (saves API quota)

### [1.3.2]

#### Changed

- Options flow: split Configure into General, Event push, and Devices steps; group event push settings (callback URL, message types, notifications)
- Config flow login step aligned with Core imou (region dropdown, shared error keys)
- Sensor, select, and switch platforms use EntityDescription whitelists aligned with Core

### [1.3.1]

#### Changed

- Event push always syncs to the Imou Life app (`basePush=1`); removed the Base push option from Configure
- Webhook `msg_type` uses top-level `msgType` only; still expose `product_id` (`pid`) and `outputData`; treat `iotEvent` / `sirenOn` / `sirenOff` as alarms
- Webhook: resolve numeric / `iotEvent` push types to product-model event identifiers via pyimouapi 1.3.2 (alarm classification still uses top-level `msgType`)
- Depend on `pyimouapi==1.3.2`

#### Fixed

- Webhook: treat privacy-mask and other status/ops msgTypes (`openCamera`, `closeCamera`, `electricity`, …) as non-alarm (`imou_life_event` only); expose recent push msgType counts in diagnostics (#66)
- Preserve empty `selected_devices` (do not treat `[]` as unset); close Open API client on unload; persist device removal into `selected_devices` so poll does not re-add it
- Webhook notify/events prefer HA device registry name (`device_name`) over push `cname`/`dname`
- Webhook ACKs HTTP 200 before identifier resolve/notify; refuse device removal when the coordinator map cannot safely materialize an allow-list

### [1.3.0]

#### Added

- Reauth flow when App Secret expires
- Repair issues for event push URL and callback registration failures
- Config entry diagnostics (redacted secrets)
- `integration_type: hub` and `quality_scale.yaml`

#### Changed

- Webhook runtime data isolated per config entry; config entry v2 migration adds missing `webhook_id`
- Config entry titles show readable integration name; abort when device list is empty or unavailable
- Switch/select/text writes trigger coordinator refresh; switch types whitelisted
- All platforms declare `PARALLEL_UPDATES = 0`

#### Fixed

- Unload no longer bulk-removes device registry entries
- Removed unreliable camera `is_recording` / `is_streaming` properties
- `async_get_cached_translations()` signature compatibility (from v1.2.9 follow-up)

#### Breaking

- Removed custom entity services `imou_life.turn_on`, `turn_off`, `select`, and `restart_device`. Use standard `switch.turn_on`, `select.select_option`, and `button.press` instead.

### [1.2.9]

#### Added

- pyimouapi 1.2.9 dependency for API encapsulation (no direct OpenAPI paths in integration code)
- Full i18n: no Chinese in Python; translations for webhook messages and config flow strings
- Coordinator `devices_by_key` and dynamic device hot-load when device lists change
- `ImouRuntimeData` replaces `hass.data` for event push wiring

#### Changed

- Refactor aligned with Home Assistant best practices; no breaking changes for existing users
- README features section updated (device selection, event push, translations)

### [1.2.10]

#### Added

- Add setup/options device selection so users can choose which Imou devices to include
- Add webhook alarm push support with Home Assistant events and notifications
- Add tests for device selection and webhook edge cases

#### Changed

- Treat non-alarm push types such as iotProperty as generic events to avoid alarm notification spam

### [1.2.8]

#### Changed

- Bump pyimouapi to 1.2.8 (batch property polling via getIotDeviceDetailInfo)

### [1.2.7]

#### Added

- Contributor governance: PR template, CI (lint/test/hassfest/HACS), CODEOWNERS, and CONTRIBUTING guide
- Issue automation: stale label and auto-close after maintainer reply; simplified new-issue auto-reply

#### Changed

- Bump pyimouapi to 1.2.7
- Default device polling interval changed from 60s to 120s
- GitHub Actions dependencies updated

### [1.2.0]

#### Added

- Support the access of smart sockets

#### Changed

- Fixed some bugs
- Optimize the operation logic of IoT devices

### [1.1.0]

#### Added

- Support for Imou home security device integration
- Support for multiple lens camera integration
- Support for integrated option configuration
- Support for binary sensor entity type
- Support for Chinese translation of entity status

#### Changed

- Fixed some bugs
- Optimized interaction logic with the platform, offline devices will no longer request updates
- Other code optimizations

### [1.0.1]

#### Added

- Test case
- Github action
- Pre-commit hook

#### Changed

- Code optimization

### [1.0.0]

#### Added

- First release

---

## 中文

### [2.0.5]

#### 新增

- **云台绝对位置**：摄像头实体新增 `imou_life.control_location_ptz` 动作，可将云台移动到指定的 `horizontal`（-1 到 1）、`vertical`（-1 到 1）和 `zoom`（0 到 1）位置，适用于 Ranger 2 等无法保存收藏点的云台摄像头（#131）。未填写的参数按 0 发送；不支持的摄像头调用时会返回错误。依赖 `pyimouapi2` 2.0.5（随集成自动安装）。

- **门锁设置**：支持的门锁新增 **提示音音量**、**铃声免打扰**、**夜视开关**、**检测距离** 以及独立的 **门锁电池电量**（与摄像机电池分开显示）。门锁工作模式值 `5` 显示为 **长续航模式**，摄像头仍显示 **高性能**。

#### 变更

- **门锁控制**：乐橙平台暂不支持远程开关锁，本版本先移除远程开门/关锁控制及 **远程开门** 开关；重新加载后自动移除旧的 `lock.*` 实体及这些控制项。平台暂未返回门锁开关状态，门锁状态暂不显示。

#### 修复

- 选项流校验回调地址协议；乐橙拒绝 App ID 或 App Secret 时提示重新登录。
- 门锁告警推送不再误更新同设备其他通道；白光灯自动关闭遇到云端错误时不再一直显示开启；空闲插座倒计时不再误加写入保护。
- 录像播放缓存清理恢复生效；`curl` 媒体回退增加超时；HLS 刷新取消时不再残留后台任务。
- 未开通截图 AI 检测时同时发出通知；能力消失时开关、下拉、数值与二值传感器不再报错。

### [2.0.4]

#### 新增

- **智能门锁支持**：支持的乐橙智能门锁现会创建 Home Assistant 原生 **门锁（Lock）** 实体，支持远程开门/关锁、实时开关锁与锁舌卡住状态更新，并在配置项中提供 **远程开门** 开关。依赖 `pyimouapi2` 2.0.4（随集成自动安装）。
- **工作模式**：支持的电池摄像头与智能门锁现会在设备配置项中提供 **工作模式** 下拉选择。
- **自定义账号名称**：添加账号时可填写可选的 **账号名称**，方便在 Home Assistant 中区分多个乐橙账号。

#### 修复

- 从 1.4.x 升级且已开启 **事件推送** 时，首次加载会自动向云端回调订阅补开 **设备能力事件**，无需手动重新保存即可持续接收告警、移动侦测与通知。
- 从 1.4.x 升级时自动清理已迁移到新实体类型的旧实体（宽动态开关、过充保护数值实体、白光触发按钮），避免设备页残留 `unavailable`。
- 支持 PIR 人体感应的电池摄像头现会正确创建 **移动侦测（Motion）** 二元传感器（#129）。

#### 变更

- 设备级 **下载诊断** 新增能力列表信息，便于排查多目镜头与电池摄像头的实体支持情况（#123）。
- 将文档与修复提示中的商店名称更新为 **Marketplace**（原 HACS），并补充说明打开官方告警图解密包链接后会返回 JSON，需打开其中的 `data.url` 下载压缩包（#117）。

### [2.0.3]

#### 修复

- **独立配套库（`pyimouapi2`）**：Imou Life Official 改为安装独立配套库，不再与 Home Assistant 内置 **Imou** 集成争抢同一份库，彻底解决添加集成或启动时报 `Invalid handler specified` 的冲突问题（#117、#121、#125）。若本机缺少或未更新该库，**设置 → 系统 → 修复** 仍会给出处理步骤。
- **休眠** 电池摄像头在云端返回 `21201` 时，隐私等开关会在「休眠控制重试等待」后自动再试一次（#119）。
- 保存 **告警推送与通知** 并重载后，**下载诊断** 中的 `event_push.subscribed` 不再清空为 `[]`；同时为智能门锁与门磁等新版能力事件（如 `control.lock.unlockEvent`、`detection.door.opened`、`detection.door.closed`）补齐了告警通知多语言文案（#124）。
- 消除新版 Home Assistant 下的灯光实体弃用警告，并加固了重载期间录像回放、告警录像浏览、抓拍检测下载与卸载资源清理的稳定性。

#### 变更

- 需要 **pyimouapi2 2.0.3**，随本集成自动安装。
- **配置** 主菜单的 **轮询与摄像头** 摘要更清晰地展示设备数量，升级时自动平滑迁移旧版告警推送订阅。

### [2.0.2]

#### 变更

- 需要 **pyimouapi 2.0.2**，随本集成自动安装。
- **AI简报** 与 **智慧消息** 使用更丰富的结果卡：简报含风险摘要、分时段统计与告警条；搜索结果带缩略图、标签与 10 格风险条。点缩略图可看大图。当天无告警时只显示状态，不再铺空图表。
- 文档说明 **告警推送** 随云端到达；**状态轮询** 只刷新开关/传感器数值，不会推迟告警。

#### 修复

- 彩灯选择场景后，灯光效果与乐橙 App 一致，含 Party、Christmas 等动态场景（#120）。

### [2.0.0]

#### 破坏性变更

- **宽动态** 改为 **选择框**（关 / 开 / 自适应，以设备支持为准），不再是开关。
- 插座 **过充保护** 改为 **开关**，不再是功率数值；旧的 `number.*` 实体会在加载时移除。
- **呼叫** 取代 **门铃**。能接呼叫的通道显示 **呼叫**，有来电时触发；旧的门铃实体会在加载时删除。
- **配置 → 告警推送与通知** 中的 **订阅类型** 现提供 **设备能力事件** 与 **设备上下线**。升级后若使用告警通知、**动态侦测**、**呼叫**、**告警图片** 或 **告警时录像**，请重新打开该页勾选 **设备能力事件**。

#### 新增

- **媒体浏览器** — 在 **媒体** 中按摄像头通道浏览 **云录像**、**本地录像**（设备支持本地录像访问时显示）和 **告警时录像**。网页、Android 与 iOS（含 Safari）统一用本机 **HLS** 播放；首次播放时由这台 Home Assistant 转封装成播放列表并缓存，本地录像边生成边转封装；可停止、拖动进度条，播到结尾会正常结束。
- **智见**（摄像头通道）— 诊断用 **AI智见**、**AI智见云存储**、**云存储** 传感器。套餐暂停时 **AI智见** / **AI智见云存储** 可显示 **暂停中**。告警附带识别信息时，通知会显示检测到的对象与画面描述。
- **AI 智见** 侧边栏（**AI简报**、**智慧消息**、**申请试用**）及服务 **`search_ai_alarms`**、**`refresh_ai_insight_briefing`**。**AI简报** 选定一天（00:00:00～23:59:59）后显示风险时段、分时段统计与告警数量（**人**、**车**、**宠物**、**包裹**、**全部**）。**智慧消息** 使用 **开始日期** 与 **结束日期**（开始日 00:00:00 到结束日 23:59:59），每条结果标出识别对象与 10 格风险条；只能用 **下一页** 继续向后翻（云端搜索不支持回翻）。多账号时账号与摄像头在同一张卡上。**AI智见** 或 **AI智见云存储** 为已开通或暂停中时，离线通道也会出现在选择列表里。**申请试用** 说明如何通过官方微信或 WhatsApp 开通试用。仪表盘示例：[`guides/dashboard-ai-insight.yaml`](guides/dashboard-ai-insight.yaml)。
- 服务 **`device_snap_detect`**（**抓图检测**）— 对指定摄像头云端抓图并做人 / 车 / 宠检测；图片总会发到通知栏与已登录的 Companion App，把握达到 85% 才画框。检测名称与图标与 **智慧消息**、告警通知、每日简报图表一致。
- 登录 **服务器区域** 新增 **Imou Life（默认）**，新安装时预选。

#### 变更

- 需要 **pyimouapi 2.0.1**，随本集成自动安装。
- 仅根据账号下每台设备实际支持的功能创建实体（摄像头、插座、灯泡与传感器使用同一规则）。
- **配置 → 轮询与摄像头** 里没勾选的设备，不会出现在 Home Assistant 的设备列表里。这一页仍列出账号下的全部设备，重新勾选后会再出现。
- **夜视模式** 在支持的设备上包含 **黑光全彩夜视**。
- **音量** 按设备能力显示：五档机型为 **档 1**～**档 5**；其他机型仍为 **静音** / **低** / **中** / **高**。
- 告警图片只要推送里带图就会在本机解密，**配置** 里不再单独设「告警图片」页。图片密码在 Imou Life 加载时读取；在乐橙 App 里修改密码后，重新加载本集成才会使用新密码。仍解不开的图片会尝试设备序列号。
- **告警时录像** 的片段时长改在 **配置 → 告警推送与通知** 里设置，各摄像头的开关仍在设备页。
- 告警通知的默认目标是网页通知栏与 Companion App 服务，手机不会收到两条。
- **休眠控制重试等待** 改在 **配置 → 轮询与摄像头 → 摄像头默认** 里设置。
- **动态侦测** 在摄像头上报移动时显示 **检测到**，约 15 秒后回到 **清除**，PIR 清除会立刻回到 **清除**。
- 告警图片缺少两个官方 `.so` 库时，**设置 → 系统 → 修复** 会说明下载地址与放置目录；非 linux x86-64 主机会提示图片保持加密。
- **直播**：自有设备使用云端 HLS；分享设备仍用云端 RTSP。
- **重启** 在设备可以重启时出现。

#### 修复

- **直播** 会将最近一张静止画面保留 30 秒，这段时间内再次打开直接复用，不会重复请求云端抓图。
- **直播** 的预览和下载的抓图显示完整画面。
- 不能按月列出有录像的日期时，每一天都有一个文件夹，当前月只到今天。点进某一天再加载当天的片段。
- **录像封面**：云端拒绝第一次签名地址时会重新获取新地址再下载，媒体库里的空白封面更少。
- **云录像**片段的标题和**本地录像**一样只显示起止时间，标题不再被日期挤断；日期在当天的文件夹标题上。
- 云录像转封装过程中过期的分片令牌会自动重新获取；音频轨比视频短、或中间有摄像头没发音频的空档时，会补齐为连续的音频轨并补静音，避免播到音轨结尾提前停下。
- 按日列出录像与封面重试会共用结果，不再为每张空白封面重复调用开放平台。
- 本 Home Assistant 发出的开放平台请求会带上 `Client-Type: HomeAssistant`（含 AI 简报、智能消息、抓图检测）。

### [1.4.4]

#### 新增

- 彩色灯泡会显示为一盏 **灯**。可以开关、调节亮度、选择色温或颜色，并选择场景（日光、夜灯、观影等，与乐橙 App 里的灯光场景一致）。灯泡上还有倒计时。调节色温会把灯泡切到白光。白光亮度和彩光亮度互不影响。色盘上移动圆点会同时改颜色和饱和度，亮度仍用亮度控件（#97）

#### 变更

- 彩色灯泡不显示 **告警时通知**
- 休眠时控制失败后的重试等待默认为 5 秒。可在 **配置 → 轮询与摄像头** 里修改（范围 5–60 秒）
- 需要 pyimouapi 1.4.4，随本集成自动安装

#### 修复

- 云端暂时读失败时，开关不会被关掉，电量不会变成空，夜视模式也不会被清空
- 在包含全部设备时删掉一台，不会把当时的设备冻成固定名单。之后新绑定的设备仍会出现
- 警笛只提供这台设备实际有的开或关，状态显示为假定
- 倒计时不再在每次刷新时往回跳
- 集成还在启动时收到的告警，会在设备准备好之后补上

### [1.4.3]

#### 新增

- 支持 PIR 检测的摄像头会在设备配置里出现 **PIR 检测** 开关，对应乐橙 App 里的 PIR Detection。
- 设备状态为 **休眠** 时若控制下发失败，集成会 **等待片刻后自动重试一次**（不会在 Home Assistant 里先单独唤醒）。等待时间在 **配置 → 轮询与摄像头** 中设置（默认 10 秒，范围 5–60 秒）。便于电池摄像头配合自动化切换隐私模式等场景（#101）。

#### 修复

- Home Assistant **2026.9** 及以上：告警推送与通知在按设备匹配注册表时再次能正确对应到摄像头（#102 后续）。

#### 变更

- 需要 pyimouapi 1.4.3，随本集成自动安装

### [1.4.2]

#### 修复

- Home Assistant 2026.9 及以上会拒绝旧的设备父子链接写法；修复后双目等嵌套设备会重新出现 **直播** 与 **告警图片** 实体（#102）
- 添加集成时选择 **欧洲** 或 **北美** 会连到正确的区域服务器（#99）

### [1.4.1]

#### 破坏性变更

- 插座 **开关倒计时** 和 **最大功率** 改为 `number`。自动化请用 `number.set_value`，不要再用 `text.set_value`。倒计时剩余分钟在本机倒数，关掉状态轮询也会走。遗留的 `text.*` 会在加载时删除
- 摄像头 **白光灯** 改为 `light`。自动化请用 `light.turn_on` / `light.turn_off`，不要再用 `switch.turn_on` / `switch.turn_off`。遗留的 `switch.*` 会在加载时删除

#### 新增

- 界面和告警通知跟随 Home Assistant 语言。除英语、简体中文外，现支持德语、法语、意大利语
- 直播画面使用云端拉流，设备分享给他人后也能看。约 10 秒没人看之后，下次打开会重新获取地址
- 摄像头 **门铃** 事件（`device_class: doorbell`），仅在支持呼叫的摄像头上出现。事件推送里的按铃或来电会触发 `ring`，可在设备页写自动化。需开启事件推送且类型含 **alarm**；关掉推送时实体还在，但是不可用。未接听和其他告警仍走通知和 `imou_life_alarm`
- 摄像头 **告警图片**（`image`）— 该镜头最近一张已解密的告警图，可钉在仪表盘。需开启事件推送且类型含 **alarm**，并打开 **在告警通知中显示图片**；关掉其中任一项时实体还在，但是不可用。要等一次带图且本机解密成功的推送才会有画面。不会去拍直播快照
- 开放平台本月调用次数用完时，会在 **设置 → 系统 → 修复** 出现一条说明。补充配额或等到下月重置后，再重新加载集成
- 双目及多目摄像头、NVR、以及带配件的网关，现在按层级显示：各路通道挂在所属设备下，配件挂在它配对的网关下。整台设备会多出一个自己的设备页（该页不带实体）。删除该页即停止轮询整台设备；单独删除一路通道仍会被拒绝

#### 变更

- 需要 pyimouapi 1.4.1，随本集成自动安装
- **动态侦测** 仅在支持画面变化或人形检测的摄像头上出现，不是每路镜头都有。1.4.0 留在不支持这些能力的摄像头上的 **动态侦测** 会在加载时删除。不支持呼叫的摄像头上遗留的 **门铃** 也会在加载时删除。未开事件推送（或类型不含 **alarm**）时，**动态侦测** 和 **门铃** 为不可用，而不是一直显示关
- 轮询或操作设备（开关、灯光、数值、按钮、摄像头等）时若 App ID 或 App secret 无效，会弹出 **重新认证**，而不只是报一条通用错误

#### 修复

- 状态刷新失败时保留上次状态，不会把所有实体打成不可用。开关仍可操作；若云端拒绝那一次操作，仍会报错（#68）
- `camera.enable_motion_detection` / `camera.disable_motion_detection` 现在会开关该镜头的画面变化或人形检测。关掉时若两者都有，会一并关掉
- 所选设备的所有实体都被禁用时，开放平台配额用尽的 **修复** 说明不会再被误清掉

### [1.4.0]

#### 破坏性变更

- `select.*_mode` 已替换为 `alarm_control_panel`。自动化需从 `select.select_option`（`home`/`away`/`disarm`）改为 `alarm_control_panel.alarm_arm_home`、`alarm_control_panel.alarm_arm_away`、`alarm_control_panel.alarm_disarm`。遗留的 select 实体会在加载时删除
- `button.siren_start` / `button.siren_stop` 已替换为 `siren` 实体。请改用 `siren.turn_on` / `siren.turn_off`；遗留的警笛按钮会在加载时删除

#### 新增

- 配置区开关：宠物检测、画面翻转、宽动态、智能追踪、设备提示音、告警联动警笛、告警联动白光灯（设备支持时出现；宠物检测仅物模型）
- 每台设备一个 **告警时通知**（默认开）。关掉后只静音该设备的手机通知，不影响 `imou_life_alarm` 和告警时录像
- **告警时录像**：每路镜头一个开关（默认关），账号共用保存目录和片段时长在 **配置 → 告警时录像**。收到告警后保存一段云端直播短视频（无预录、消耗直播配额、目录须加入 `allowlist_external_dirs`）
- 支持布防的设备提供布防面板（在家 / 离家 / 撤防）。无密码，告警不会把面板打成 triggered
- 支持警笛的设备提供 `siren` 实体手动开/关（不依赖事件推送）。状态约 15 秒后复位；若已开事件推送，设备上报警笛停止时会立即关
- 摄像头 **动态侦测** binary sensor（`device_class: motion`），由事件推送的画面变化 / 人形 / PIR / 区域人形 / 越线 / 区域入侵置位，约 15 秒后关，PIR 清除立即关。宠物 / 火警 / 燃气 / 车辆仍走通知和 `imou_life_alarm`。需开启事件推送且类型含 **alarm**；关掉推送时实体还在，只是一直 `off`
- 启用事件推送且订阅 **物模型设备消息** 时，物模型开关 / 传感器 / 布防随推送更新，不必等下一次轮询。这不是告警，也不受 **告警时通知** 约束。取消勾选物模型设备消息或关掉推送则属性重新轮询
- **在告警通知中显示图片**（默认关）：由 Home Assistant 下载告警图片并在本机解密；**仅 linux x86-64**，将 `libLCOpenApiClient.so` 与 `libLCOpenSDK.so` 放到 `/config/imou_life/native/`。部分设备还需要乐橙设备密码。该页会写明本机能否解密；只有缺文件时才提示要放哪两个 `.so`
- **配置 → 告警图片** 一页管理开关、可选默认密码，以及每台需要密码的设备（用设备名标注）。不需要密码的设备不会列出。已存密码会回填（掩码显示）；删除用 **删除已存密码** / **清除默认设备密码**。密码保存在本机，仅用于解密
- 诊断信息包含原生库是否可用，以及哪些设备存了密码（仅序列号，不含密码值）
- 新增 [配置项参考](guides/configuration.md) 文档，逐页说明每个选项，给出告警推送与告警图片共同依赖的 **设置 → 系统 → 网络** 配置步骤，并附依赖关系一览表

#### 变更

- 需要 `pyimouapi==1.4.0`（随本集成自动安装）
- 启用事件推送必须填写公网 **回调地址**。通知目标改为 `notify.*` 多选；留空则只走自动化。以前保存的逗号分隔字符串仍能读
- 推送通知标题中英均为 `Imou Life · {alarm_type}`
- Companion App 告警通知会带上 Home Assistant 区域、标签（若有）和本地日期时间。点通知打开该设备的 Home Assistant 设备页
- 中英文界面文案对齐（实体名称、事件推送、收藏点名称 **转到收藏点** / **Go to collection point**、占位 **选择收藏点…** / **Select a collection point…**）
- 开启告警图片且推送带图时，Companion 告警通知可显示解密后的画面。图片地址使用 Home Assistant **外网 URL**，手机不在局域网也能加载。许多移动侦测推送没有图，此时仍为纯文本
- 把 **`notify.persistent_notification`** 加进通知目标，可在 Home Assistant 网页通知栏看到同一张图：每台设备一条，新告警覆盖旧的。没有解密图的告警仍照常走该目标。`imou_life_alarm` 事件带 `thumbnail_path`
- 告警图片下载会短时重试（推送有时比图片先到）
- 图片在本机解密，只需两个官方 `.so` 文件
- 推送带缩略图时优先使用较小的那张
- 整账号状态轮询全部失败时标为刷新失败，而不再把过期值当成当前状态
- 同一摄像头上重叠的告警图解密会排队，后到的仍会带图
- 简体中文告警标题改为区域入侵、烟感报警、有人或车出现等事件名
- **配置** 菜单重新整理，每一项只做一件事：**告警推送与通知**、**告警图片**、**告警时录像**、**选择要轮询的设备**、**绑定新设备**。每一页提交后保存并回到菜单，关闭改由 **完成**
- 配置菜单开头给出一行状态：告警推送、告警图片、告警时录像、状态轮询（仅在轮询开启时带设备数）
- **告警图片** 和 **告警时录像** 在事件推送未开启时会明确提示。这两项都依赖事件推送
- 本机缺少原生库时，**在告警通知中显示图片** 不允许打开，表单会说明原因
- **回调地址** 输入框会预填 Home Assistant 生成的地址。已保存的地址优先。生成的地址若公网不可达，照旧只改主机名和端口
- 周期性重新发现不再对每台已有物模型设备再拉一遍详情。状态轮询在同一物理设备的多个 Home Assistant 通道之间共享在线状态与物模型详情，NVR 不再按通道数倍增这两类调用
- 只改告警图片、密码、通知目标、摄像头默认或录像相关选项时，会就地更新运行时，**不会**卸载重载集成。改轮询、所选设备或事件推送注册仍会重载
- 摄像头默认改为展开而不是折叠，抓图等待时间的说明写清在等什么
- **告警图片** 按设备名列出需要密码的设备，开关名为 **在告警通知中显示图片**。选项存储键未变，已保存的设置照常生效

#### 修复

- 状态轮询关闭时，配置菜单不再显示轮询设备数
- 启用事件推送时，若开放平台拒绝回调地址，不再当作成功保存。选项表单会留在当前页并显示接口错误
- 对不上 Home Assistant 设备的推送会被丢弃，避免未接入的云端设备触发事件或通知
- 存储空间不足等产品事件不再当告警、也不再双发
- **告警时通知** 在开关为 `unavailable` / `unknown` 时仍视为开（只有显式关掉才静音）
- 配件事件会打到配件，而不是父摄像头
- **告警推送与通知** 会在回调地址只能局域网访问时明确提示。输入框仍可编辑，因为反向代理对外的主机名、端口甚至路径都可能不同
- iOS 上告警图片可正常显示
- 没配外网地址不再静默失败。退化到局域网地址时会打一条告警，写明用了哪个地址、该去配什么
- 直播按 **视频分辨率** 的默认值走。此前实际常为标清，配置页却显示高清

#### 移除

- 去掉摄像头默认里的 **视频协议**，直播固定用 `https`。Home Assistant 本身跑在 HTTPS 上时，`http` 的流地址会被浏览器按混合内容拦掉。已存的协议值会被忽略

### [1.3.4]

#### 破坏性变更

- 需要 Home Assistant 2025.4 或更新版本。更低版本的 Core 在 HACS 中将看不到本集成
- Select 选项状态改为友好键（`home`/`away`/`disarm`、`mute`/`low`/`medium`/`high`、夜视字符串键），与 pyimouapi 1.3.4 一致。仍用旧数字值（`"0"`、`"1"`…）调用 `select.select_option` 的自动化需更新

#### 新增

- 可在「配置 → 管理设备」用序列号 + 验证码将设备绑定到开放平台账号；账号暂无设备时安装流程不再中止（可立即绑定或暂不选择设备完成配置）
- 「配置 → 常规」增加 **启用状态轮询**；关闭后停止后台状态刷新以节省 Open API 配额（#15）

#### 变更

- 状态轮询默认间隔改为 300 秒（5 分钟），原先为 60 秒。已保存过间隔的条目仍用原来的值
- 选项流程：顶层菜单分为常规、事件推送、管理设备；每一项点提交即保存且不影响其他分区。绑定新设备放在管理设备页内
- 配置/选项流程在界面展示开放平台 `code`/`msg`（如 `OP1013` 配额超限），而不再只显示笼统的「请求失败」（#67）
- 所有实体写入（switch、select、button、text）改为乐观本地更新，不再立即触发整次云端轮询
- 操作设备时的错误会走翻译，界面按你的语言显示，而不再是 API 原始英文
- 账号设备列表改为约十分钟一次，而不再每次状态轮询都拉。状态仍按你配置的间隔刷新；仅「账号增删设备」的检查变慢（原先最耗配额）。在 App 新加的设备约十分钟内会出现
- 配置类设置（侦测开关、音量、夜视、阈值、定时、重启）归入设备「配置」分区，而不再与主控件混在一起。该分区实体默认不出现在自动生成仪表盘、也不暴露给 Assist；实体本身未改，按 entity id 引用的自动化仍可用
- 凭证无效时会结束轮询并要求重新登录，而不再反复重试已知被拒绝的密钥
- 账号暂无设备时安装会写入空的设备列表。之后在 App 绑定的设备不会自动轮询，需到「配置 → 管理设备」勾选——与安装时账号里已有摄像头的路径一致
- 依赖 `pyimouapi==1.3.5`：并发状态读取、按主机连接上限（抓图不会拖死状态轮询）、debug 日志不含凭证，以及多处连接泄漏与分页修复
- 无法抓图的摄像头会用你的语言说明原因，而不再只显示空白图块
- 单个配件读失败不再导致整账号显示不可用
- 减少日志噪音：设备过滤与休眠设备改为 debug 而非 info
- Issue 模板：扩展功能请求与提问表单；`feature` 标签与 `[Feature]` 标题对齐

#### 修复

- IPC-K7C（产品 `FKX9UYL4`）的 `motion_detect` 会跳过宣称但不可用的 refs `14800`、`305000`，改绑 `108800`，开关 `turn_on`/`turn_off` 不再返回 `40999`（#77）。开关本身还在
- 账号无设备时用 **不绑定并保存** 会把旧的设备选择换成空列表（含初次配置写在 entry data 中的名单）。原先会写回旧 id，App 已删设备保存后仍显示
- 提交 **常规** 或 **事件推送** 不会写入设备白名单。只有在 **管理设备** 提交（或在该页绑定）时才保存名单。旧版选项向导总是以设备列表收尾，可能把当时账号快照写成过滤，之后在 App 绑定的设备会被滤掉
- 重新加载后，首次拉取账号列表会卸掉账号上已不存在的 Home Assistant 设备。卸载故意保留注册表条目；下次 setup 若从空 map 起步会跳过清理，已删设备仍以最后状态显示。在选项中取消勾选只停止轮询，不会从 Home Assistant 设备注册表移除该设备
- 拒绝删除多通道/NVR 某一通道时，在界面抛出可读错误，而不再是前端显示成 `[object Object]` 的静默拒绝。账号上已不存在的设备也可以再次从 Home Assistant 中删除
- 设备页 **下载诊断信息** 现包含该设备的 ID、型号、状态与实体摘要（密钥仍脱敏）。原先只有账号级诊断，设备页下载对单台相机几乎没用
- manifest 声明 `webhook` 组件。事件推送会注册 webhook 且配置流程会生成 URL；若安装尚未因其他原因加载 `webhook`，此前可能失败
- setup 失败或重试时会释放 API session 与 webhook 注册，而不再泄漏到下一次重试
- `control_move_ptz` 接受目标实体，且 `duration` 上限与服务实际允许范围一致
- 轮换或吊销的 App Secret 会在下一次状态轮询被发现并弹出重新认证。因账号列举改为约十分钟一次，且库原先只记日志不上报，否则可能十分钟内（关闭状态轮询时甚至一直）察觉不到，实体仍把最后已知值当成当前
- 在选项中关闭事件推送会通知乐橙云停止推送。原先设置已在 reload 前保存，集成误以为推送从未开启，云端回调仍注册，浪费配额接收随后被丢弃的消息
- 无法拉取设备列表时仍可保存其他选项。列举账号曾是最后一步且无法跳过，配额超限或账号不可达时会丢掉全部更改——包括此时最该改的轮询间隔与事件推送
- 账号移除设备不再打断其余实体的更新。其 select/text 在 HA 收集属性时抛错（早于可用性检查）
- 重新认证成功会显示确认，而不再是空白提示
- 删除 NVR 的某一路摄像头或多镜头相机的某一镜头，不再带走其余通道。账号侧是一台多通道设备，此处每通道各自成设备；删除时按账号设备记排除，会连同兄弟通道及其名称、区域、自动化一起去掉。现拒绝删除单通道并在日志说明——要停止轮询请在选项中取消勾选整机，要隐藏该通道请禁用其实体

### [1.3.3]

#### 新增

- `select.collection_point` 用于云台预置位查询与调用（#53、#71）— 从云端/设备列出预置位；当前位置未知时占位为 **Select a preset…** / **选择收藏点…**；自动化使用标准 `select.select_option`
- 具备 Siren 能力或 IoT refs `25500`/`22200` 的设备提供 `button.siren_start` 与 `button.siren_stop`

#### 变更

- 依赖 `pyimouapi==1.3.3`
- Select/switch 指令不再立即触发整次云端轮询；界面靠乐观本地状态更新（节省 API 配额）

### [1.3.2]

#### 变更

- 选项流程：配置拆为常规、事件推送、设备三步；事件推送设置分组（回调 URL、消息类型、通知）
- 配置流程登录步与 Core imou 对齐（区域下拉、共用错误键）
- Sensor、select、switch 平台使用与 Core 对齐的 EntityDescription 白名单

### [1.3.1]

#### 变更

- 事件推送始终同步到乐橙 App（`basePush=1`）；配置中移除「基础推送」选项
- Webhook `msg_type` 仅用顶层 `msgType`；仍暴露 `product_id`（`pid`）与 `outputData`；`iotEvent`/`sirenOn`/`sirenOff` 视为告警
- Webhook：经 pyimouapi 1.3.2 将数字/`iotEvent` 推送类型解析为产品型号事件标识（告警分类仍用顶层 `msgType`）
- 依赖 `pyimouapi==1.3.2`

#### 修复

- Webhook：隐私遮罩及其他状态/操作类 msgType（`openCamera`、`closeCamera`、`electricity` 等）视为非告警（仅 `imou_life_event`）；诊断中暴露近期推送 msgType 计数（#66）
- 保留空的 `selected_devices`（不把 `[]` 当未设置）；卸载时关闭 Open API 客户端；删除设备写入 `selected_devices`，避免轮询再次加回
- Webhook 通知/事件优先用 HA 设备注册表名称（`device_name`），而非推送里的 `cname`/`dname`
- Webhook 在解析标识/通知前先 ACK HTTP 200；coordinator 映射无法安全物化白名单时拒绝删除设备

### [1.3.0]

#### 新增

- App Secret 过期时的重新认证流程
- 事件推送 URL 与回调注册失败的修复建议（repair issues）
- 配置条目诊断（密钥已脱敏）
- `integration_type: hub` 与 `quality_scale.yaml`

#### 变更

- Webhook 运行时数据按配置条目隔离；配置条目 v2 迁移补齐缺失的 `webhook_id`
- 配置条目标题显示可读集成名；设备列表为空或不可用时中止
- Switch/select/text 写入触发 coordinator 刷新；switch 类型白名单化
- 所有平台声明 `PARALLEL_UPDATES = 0`

#### 修复

- 卸载不再批量删除设备注册表条目
- 移除不可靠的 camera `is_recording` / `is_streaming` 属性
- `async_get_cached_translations()` 签名兼容（跟进 v1.2.9）

#### 破坏性变更

- 移除自定义实体服务 `imou_life.turn_on`、`turn_off`、`select`、`restart_device`。请改用标准 `switch.turn_on`、`select.select_option`、`button.press`

### [1.2.9]

#### 新增

- 依赖 pyimouapi 1.2.9 做 API 封装（集成代码不再直接写 OpenAPI 路径）
- 完整国际化：Python 中无中文；webhook 消息与配置流程字符串走翻译
- Coordinator `devices_by_key`，设备列表变化时动态热加载
- 事件推送接线改用 `ImouRuntimeData`，不再用 `hass.data`

#### 变更

- 按 Home Assistant 最佳实践重构；对现有用户无破坏性变更
- 更新 README 功能说明（设备选择、事件推送、翻译）

### [1.2.10]

#### 新增

- 安装/选项增加设备选择，可指定纳入哪些乐橙设备
- 增加 webhook 告警推送，支持 Home Assistant 事件与通知
- 增加设备选择与 webhook 边界用例测试

#### 变更

- 将 iotProperty 等非告警推送类型视为通用事件，避免告警通知刷屏

### [1.2.8]

#### 变更

- 升级 pyimouapi 至 1.2.8（经 getIotDeviceDetailInfo 批量属性轮询）

### [1.2.7]

#### 新增

- 贡献治理：PR 模板、CI（lint/test/hassfest/HACS）、CODEOWNERS、CONTRIBUTING
- Issue 自动化：维护者回复后标记 stale 并自动关闭；简化新 Issue 自动回复

#### 变更

- 升级 pyimouapi 至 1.2.7
- 默认设备轮询间隔由 60s 改为 120s
- 更新 GitHub Actions 依赖

### [1.2.0]

#### 新增

- 支持智能插座接入

#### 变更

- 修复若干问题
- 优化 IoT 设备操作逻辑

### [1.1.0]

#### 新增

- 支持乐橙安防设备接入
- 支持多镜头摄像头接入
- 支持集成选项配置
- 支持 binary sensor 实体类型
- 支持实体状态中文翻译

#### 变更

- 修复若干问题
- 优化与平台交互逻辑，离线设备不再请求更新
- 其他代码优化

### [1.0.1]

#### 新增

- 测试用例
- GitHub Action
- Pre-commit hook

#### 变更

- 代码优化

### [1.0.0]

#### 新增

- 首次发布
