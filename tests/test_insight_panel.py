"""Structured panel payloads for richer AI Insight cards."""

from custom_components.imou_life.insight_briefing_view import briefing_panel
from custom_components.imou_life.insight_dashboard import (
    _COPY_DEFAULTS,
    InsightDashboardAccount,
    build_insight_dashboard,
)
from custom_components.imou_life.insight_workbench import search_panel
from pyimouapi2.insight.search import InsightAlarmHit
from pyimouapi2.insight.statistics import parse_alarm_message_statistics


def test_briefing_panel_omits_hour_grid_when_day_is_quiet() -> None:
    """Quiet days keep the calm headline and skip empty hour/risk skeletons."""
    briefing = parse_alarm_message_statistics(
        {
            "statistics": [
                {
                    "date": "20261210",
                    "totalcount": 0,
                    "humanAlarm": 0,
                    "carAlarm": 0,
                    "petAlarm": 0,
                    "packageAlarm": 0,
                }
            ]
        }
    )
    panel = briefing_panel(briefing, "zh")
    assert panel["total"] == 0
    assert panel["empty"] is False
    assert panel["hours"] == []
    assert panel["risks"] == []
    assert panel["calm"] is True


def test_briefing_panel_lists_colored_series() -> None:
    briefing = parse_alarm_message_statistics(
        {
            "statistics": [
                {
                    "date": "20261115",
                    "totalcount": 20,
                    "humanAlarm": 12,
                    "carAlarm": 4,
                    "petAlarm": 3,
                    "packageAlarm": 1,
                }
            ]
        }
    )
    panel = briefing_panel(briefing, "zh")
    assert panel["total"] == 20
    assert panel["where"] == "2026-11-15"
    assert panel["empty"] is False
    assert [row["label"] for row in panel["series"]] == [
        "人",
        "车",
        "宠物",
        "包裹",
        "全部",
    ]
    assert [row["count"] for row in panel["series"]] == [12, 4, 3, 1, 20]
    assert panel["series"][0]["color"] == "#03a9f4"


def test_briefing_panel_fills_series_from_hour_buckets() -> None:
    """When category fields are blank, hour buckets still carry the day split."""
    from pyimouapi2.insight.statistics import (
        DailyAlarmRollup,
        InsightBriefing,
        LabelTiming,
    )

    briefing = InsightBriefing(
        daily=(
            DailyAlarmRollup(
                date="20261209",
                total=323,
                human=0,
                vehicle=0,
                pet=0,
                package=0,
                timings=(
                    LabelTiming(
                        "humanAlarm",
                        (),
                        (0, 0, 0, 13, 12, 3, 1, 0, 0, 0, 3, 20),
                    ),
                    LabelTiming(
                        "carAlarm",
                        (),
                        (0, 0, 1, 0, 0, 2, 0, 0, 0, 0, 0, 0),
                    ),
                ),
            ),
        ),
        risk_notes=(),
    )
    panel = briefing_panel(briefing, "en")
    by_key = {row["key"]: row["count"] for row in panel["series"]}
    assert by_key["human"] == 52
    assert by_key["vehicle"] == 3
    assert by_key["total"] == 323
    assert panel["hours"]
    assert panel["hours"][0]["label"] == "Person"
    assert panel["hours"][0]["buckets"][3] == 13


def test_search_panel_builds_event_rows() -> None:
    hit = InsightAlarmHit(
        alarm_id="1",
        begin_time="2026-11-15 14:32:00",
        ai_copywriting="一个穿黑色衣服的人经过门口。",
        security_risk_level=4,
        ai_tags=("human",),
        thumb_url=None,
        alarm_type="llmCloudMsg",
    )
    panel = search_panel(
        "穿黑衣服的人",
        [(hit, "/local/imou/thumbs/1.jpg")],
        page=1,
        labels={
            "tag_person": "人形",
            "risk_low": "低",
            "risk_medium": "中",
            "risk_high": "高",
            "risk_severe": "严重",
        },
    )
    assert panel["keyword"] == "穿黑衣服的人"
    assert panel["page"] == 1
    assert len(panel["items"]) == 1
    item = panel["items"][0]
    assert item["time"] == "14:32"
    assert item["title"] == "一个穿黑色衣服的人经过门口。"
    assert item["image"] == "/local/imou/thumbs/1.jpg"
    assert item["chip"] == "人形"
    assert item["risk_level"] == 4
    assert item["risk_word"] == "中"


def test_dashboard_uses_custom_insight_cards() -> None:
    account = InsightDashboardAccount(
        title="海外",
        select_entity="select.cam",
        briefing_entity="sensor.brief",
        search_entity="sensor.search",
        trial_entity="button.trial",
        trial_note="",
    )
    copy = {
        **_COPY_DEFAULTS,
        "view_briefing": "AI简报",
        "view_search": "智慧消息",
        "view_trial": "申请试用",
        "briefing": "每日简报",
        "results": "结果",
    }
    config = build_insight_dashboard(
        [account],
        date_entity="input_datetime.imou_insight_briefing_end",
        keyword_entity="input_text.imou_insight_search_keyword",
        search_begin_entity="input_datetime.imou_insight_search_begin",
        search_end_entity="input_datetime.imou_insight_search_end",
        copy=copy,
    )
    briefing_cards = str(config["views"][0]["sections"])
    search_cards = str(config["views"][1]["sections"])
    trial = config["views"][2]["cards"][0]
    assert config["views"][0]["type"] == "sections"
    assert "custom:imou-life-insight-briefing-card" in briefing_cards
    assert "sensor.brief" in briefing_cards
    assert "custom:imou-life-insight-search-card" in search_cards
    assert "sensor.search" in search_cards
    assert trial["type"] == "custom:imou-life-insight-trial-card"
    assert trial["wechat"] == "17799860785"
    assert trial["whatsapp"] == "+86 19106884129"
