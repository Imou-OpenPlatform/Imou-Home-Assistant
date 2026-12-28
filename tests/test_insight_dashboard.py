"""Sidebar dashboard layout for AI Insight."""

from types import SimpleNamespace
from unittest.mock import MagicMock

from custom_components.imou_life.insight_dashboard import (
    _COPY_DEFAULTS,
    InsightDashboardAccount,
    account_option_labels,
    build_insight_dashboard,
)
from custom_components.imou_life.insight_workbench import _search_keyword
from homeassistant.core import ServiceCall


def _config() -> dict:
    account = InsightDashboardAccount(
        title="海外",
        select_entity="select.cam",
        briefing_entity="sensor.brief",
        search_entity="sensor.search",
        trial_entity="button.trial",
        trial_note="📱 **WhatsApp**: WhatsApp +86 19106884129",
    )
    copy = {
        **_COPY_DEFAULTS,
        "view_briefing": "AI简报",
        "view_search": "智慧消息",
        "view_trial": "申请试用",
        "trial_markdown": "✨ pick a date and the briefing appears",
    }
    return build_insight_dashboard(
        [account],
        date_entity="input_datetime.imou_insight_briefing_end",
        keyword_entity="input_text.imou_insight_search_keyword",
        search_begin_entity="input_datetime.imou_insight_search_begin",
        search_end_entity="input_datetime.imou_insight_search_end",
        copy=copy,
    )


def test_briefing_follows_the_date_without_a_refresh_button() -> None:
    """Changing the date is the refresh. The briefing page has no refresh button."""
    config = _config()
    briefing = config["views"][0]
    assert briefing["path"] == "briefing"
    assert briefing["title"] == "AI简报"
    assert briefing["type"] == "sections"
    rendered = str(briefing)
    assert "input_datetime.imou_insight_briefing_end" in rendered
    assert "refresh_ai_insight_briefing" not in rendered
    assert "button.trial" not in rendered


def test_trial_page_shows_the_dialog_copy_without_a_button() -> None:
    """Trial sits beside Briefing and Search, with the carousel card on the page."""
    config = _config()
    trial = config["views"][2]
    assert [view["path"] for view in config["views"]] == [
        "briefing",
        "search",
        "trial",
    ]
    assert trial["title"] == "申请试用"
    assert len(trial["cards"]) == 1
    card = trial["cards"][0]
    assert card["type"] == "custom:imou-life-insight-trial-card"
    assert card["whatsapp"] == "+86 19106884129"
    assert card["wechat"] == "17799860785"
    search_view = config["views"][1]
    assert search_view["type"] == "sections"
    assert search_view["max_columns"] == 1
    sections = search_view["sections"]
    assert len(sections) == 1
    workbench = sections[0]
    assert workbench["type"] == "grid"
    search_cards = workbench["cards"]
    assert search_cards[-1]["type"] == "custom:imou-life-insight-search-card"
    actions = [
        button["tap_action"]
        for card in search_cards
        if card["type"] == "horizontal-stack"
        for button in card["cards"]
    ]
    assert [action["data"] for action in actions] == [
        {},
        {"page": "next"},
    ]
    assert search_cards[0]["entities"][-4:] == [
        {"type": "section", "label": "Start date"},
        {"entity": "input_datetime.imou_insight_search_begin", "name": " "},
        {"type": "section", "label": "End date"},
        {"entity": "input_datetime.imou_insight_search_end", "name": " "},
    ]
    rendered = str(search_view)
    assert "input_datetime.imou_insight_search_begin" in rendered
    assert "input_datetime.imou_insight_search_end" in rendered
    assert {action["service"] for action in actions} == {"imou_life.search_ai_alarms"}


def _account(title: str, suffix: str, entry_id: str = "") -> InsightDashboardAccount:
    return InsightDashboardAccount(
        title=title,
        select_entity=f"select.{suffix}",
        briefing_entity=f"sensor.brief_{suffix}",
        search_entity=f"sensor.search_{suffix}",
        trial_entity=None,
        entry_id=entry_id,
    )


def test_several_accounts_pick_the_account_before_the_camera() -> None:
    """Account and camera share one card; buttons and results follow the account."""
    copy = {**_COPY_DEFAULTS, "account": "账号", "view_search": "智慧消息"}
    config = build_insight_dashboard(
        [
            _account("Imou Life Official", "sg", "lc27d061aaaa"),
            _account("Imou Life Official", "cn", "lc1e8f13bbbb"),
        ],
        date_entity="input_datetime.imou_insight_briefing_end",
        keyword_entity="input_text.imou_insight_search_keyword",
        search_begin_entity="input_datetime.imou_insight_search_begin",
        search_end_entity="input_datetime.imou_insight_search_end",
        copy=copy,
        account_entity="input_select.imou_insight_account",
    )
    search = config["views"][1]
    assert search["type"] == "sections"
    assert search["max_columns"] == 1
    workbench = search["sections"][0]["cards"]
    shared = workbench[0]["entities"]
    assert shared[0:2] == [
        {"type": "section", "label": "账号"},
        {"entity": "input_select.imou_insight_account", "name": " "},
    ]
    assert shared[2] == {"type": "section", "label": "Camera"}
    assert [row["type"] for row in shared[3:5]] == ["conditional", "conditional"]
    assert shared[3]["row"] == {"entity": "select.sg", "name": " "}
    assert shared[4]["row"] == {"entity": "select.cn", "name": " "}
    assert [row.get("entity") for row in shared[5:] if "entity" in row] == [
        "input_text.imou_insight_search_keyword",
        "input_datetime.imou_insight_search_begin",
        "input_datetime.imou_insight_search_end",
    ]
    assert [row["label"] for row in shared[5:] if row.get("type") == "section"] == [
        "Search text",
        "Start date",
        "End date",
    ]
    switches = [
        card
        for card in workbench
        if card["type"] == "conditional" and "search_ai_alarms" in str(card)
    ]
    results = [
        card
        for card in workbench
        if card["type"] == "conditional" and "insight-search-card" in str(card)
    ]
    assert [card["conditions"][0]["state"] for card in switches] == [
        "Imou Life Official (lc27d0)",
        "Imou Life Official (lc1e8f)",
    ]
    first_actions = switches[0]["card"]["cards"]
    assert [button["name"] for button in first_actions] == [
        "Search",
        "Next",
    ]
    assert first_actions[1]["tap_action"]["target"] == {"entity_id": "select.sg"}
    assert "sensor.search_sg" in str(results[0])
    assert "sensor.search_cn" not in str(results[0])
    briefing = config["views"][0]
    assert briefing["type"] == "sections"
    assert briefing["max_columns"] == 1
    briefing_rows = briefing["sections"][0]["cards"][0]["entities"]
    assert briefing_rows[0:2] == [
        {"type": "section", "label": "账号"},
        {"entity": "input_select.imou_insight_account", "name": " "},
    ]
    assert briefing_rows[2] == {"type": "section", "label": "Camera"}
    assert briefing_rows[3]["type"] == "conditional"
    assert briefing_rows[3]["row"]["entity"] == "select.sg"
    assert briefing_rows[-2:] == [
        {"type": "section", "label": "Date"},
        {"entity": "input_datetime.imou_insight_briefing_end", "name": " "},
    ]


def test_repeated_account_titles_stay_distinct() -> None:
    """Two accounts with the same name need different picker options."""
    accounts = [
        _account("Imou Life", "a", "abcdef123456"),
        _account("Imou Life", "b", "123456abcdef"),
    ]
    assert account_option_labels(accounts) == [
        "Imou Life (abcdef)",
        "Imou Life (123456)",
    ]


def test_search_reads_the_text_box_when_keyword_is_omitted() -> None:
    """The search button does not template the text box, so the service reads it."""
    hass = MagicMock()
    hass.data = {}
    hass.states.get.return_value = SimpleNamespace(state="有人经过")
    call = ServiceCall(hass, "imou_life", "search_ai_alarms", {"days": 7})
    assert _search_keyword(hass, call) == "有人经过"


def test_search_keeps_an_explicit_keyword() -> None:
    """Automations that pass keyword still win over the text box."""
    hass = MagicMock()
    hass.data = {}
    call = ServiceCall(hass, "imou_life", "search_ai_alarms", {"keyword": "  车辆  "})
    assert _search_keyword(hass, call) == "车辆"
    hass.states.get.assert_not_called()


async def test_dashboard_listener_tracks_custom_date_and_rebinds_on_rename(
    hass,
) -> None:
    """Listener follows the stored date helper and entity-registry renames."""
    from unittest.mock import AsyncMock, patch

    from custom_components.imou_life.const import (
        DOMAIN,
        PARAM_INSIGHT_WORKBENCH_DEVICE,
    )
    from custom_components.imou_life.insight_dashboard import (
        _DATE_ENTITY_KEY,
        _LISTENER_FLAG,
        _REGISTRY_LISTENER_FLAG,
        _ensure_listener,
        async_unload_insight_dashboard,
    )
    from homeassistant.helpers import entity_registry as er
    from pytest_homeassistant_custom_component.common import MockConfigEntry

    entry = MockConfigEntry(domain=DOMAIN, entry_id="entry-1", data={})
    entry.add_to_hass(hass)
    registry = er.async_get(hass)
    reg_entry = registry.async_get_or_create(
        "select",
        DOMAIN,
        f"{entry.entry_id}${PARAM_INSIGHT_WORKBENCH_DEVICE}",
        config_entry=entry,
    )
    custom_date = "input_datetime.briefing_date"
    hass.data.setdefault(DOMAIN, {})[_DATE_ENTITY_KEY] = custom_date
    hass.states.async_set(custom_date, "2026-12-21")
    hass.states.async_set(reg_entry.entity_id, "Cam A")
    hass.states.async_set("sensor.unrelated", "1")

    with (
        patch(
            "custom_components.imou_life.insight_dashboard._refresh_loaded",
            new_callable=AsyncMock,
        ) as refresh_loaded,
        patch(
            "custom_components.imou_life.insight_dashboard._refresh_select",
            new_callable=AsyncMock,
        ) as refresh_select,
    ):
        await _ensure_listener(hass)

        # Unrelated entity changes are ignored.
        hass.states.async_set("sensor.unrelated", "2")
        await hass.async_block_till_done()
        refresh_loaded.assert_not_awaited()
        refresh_select.assert_not_awaited()

        # Stored custom date helper triggers a loaded-account refresh.
        hass.states.async_set(custom_date, "2026-12-22")
        await hass.async_block_till_done()
        refresh_loaded.assert_awaited_once_with(hass, "2026-12-22")

        # Renaming the workbench select rebinds tracking to the new entity_id.
        renamed = registry.async_update_entity(
            reg_entry.entity_id, new_entity_id="select.renamed_workbench_cam"
        )
        await hass.async_block_till_done()
        hass.states.async_set(renamed.entity_id, "Cam A")
        await hass.async_block_till_done()
        hass.states.async_set(renamed.entity_id, "Cam B")
        await hass.async_block_till_done()
        refresh_select.assert_awaited_once_with(hass, renamed.entity_id, "2026-12-22")

    await async_unload_insight_dashboard(hass, entry)
    assert _LISTENER_FLAG not in hass.data.get(DOMAIN, {})
    assert _REGISTRY_LISTENER_FLAG not in hass.data.get(DOMAIN, {})
