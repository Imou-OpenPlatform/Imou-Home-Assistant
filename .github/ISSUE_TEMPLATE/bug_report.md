---
name: Bug report
about: Report something broken in the Imou integration
title: "[Bug] "
labels: bug
---

## What happened?


## Steps to reproduce


## Expected behavior


## Environment

- **Region:** China / International
- **Home Assistant version:**
- **Integration version:**
- **Built-in Imou integration still configured?** Yes / No (Imou Life Official cannot share the same support library with built-in **Imou** on one instance)
- **AppId:**
- **Device SN:**

If setup fails immediately, run this **inside the Home Assistant Core environment** (terminal add-on or `homeassistant` container — not a random host `python3`) and paste the output:

```bash
python3 -c "import pyimouapi, pyimouapi.ha_device as h, pyimouapi.bulb_light as b; print(pyimouapi.__version__, h.__file__, hasattr(h, 'device_is_iot'), hasattr(b, 'BULB_PROP_SWITCH'))"
```

## Logs

Please enable **debug** logging, reproduce the issue once, then paste the relevant log lines as **text** (not only screenshots).

### Enable debug logging

**Option A — temporary (UI)**<br>
1. **Settings → System → Logs**<br>
2. Three-dot menu (⋮) → set log level / enable debug<br>
3. Set these to **debug**:
   - `custom_components.imou_life`
   - `pyimouapi`

**Option B — persistent (`configuration.yaml`)**<br>
Then restart Home Assistant:

```yaml
logger:
  default: info
  logs:
    custom_components.imou_life: debug
    pyimouapi: debug
```

### What to paste

Reproduce the issue once, then search logs for `pyimouapi` / `imou_life` (and for setup failures: `listDeviceDetails`). Prefer lines like `url: ... request body: ... response: ...` that show the API `code` / `msg` (for example `OP1013: Call interface times exceed limit`).

**Also note:** When adding the integration fails, the UI abort/error message should already include the Imou `code`/`msg` (e.g. quota exceeded). Paste that UI text here too if available.

**Redact** `accessToken` / `token` and any secrets before posting. AppId, API host, and result `code`/`msg` can stay visible.

```text
Paste relevant debug logs here
```
