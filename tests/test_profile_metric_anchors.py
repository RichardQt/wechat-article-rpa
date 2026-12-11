from __future__ import annotations

import unittest
from unittest.mock import patch

from PIL import Image

from wechat_profile_ocr import WeChatProfileOCR


def row(text: str, left: float, top: float, right: float, bottom: float) -> dict[str, object]:
    return {
        "text": text,
        "normalized": "".join(text.split()),
        "confidence": 0.99,
        "left": left,
        "top": top,
        "right": right,
        "bottom": bottom,
        "center_x": (left + right) / 2,
        "center_y": (top + bottom) / 2,
    }


class ProfileMetricAnchorTests(unittest.TestCase):
    def test_cover_text_is_not_treated_as_article_title(self) -> None:
        screenshot = Image.new("RGB", (1000, 1600), "white")
        rows = [
            row("昨天", 100, 200, 160, 230),
            row("DeepSeek-V4-Pro-Preview", 260, 350, 520, 375),
            row("19. airorb", 260, 390, 390, 415),
            row("Datawhale首次进入全球前25！", 260, 620, 570, 655),
            row("阅读3.7万 赞816", 260, 675, 470, 705),
        ]
        detector = WeChatProfileOCR()
        with patch.object(detector, "_rows", return_value=rows):
            feed = detector.inspect_profile_feed(screenshot)

        self.assertEqual(feed["recognition_method"], "rapidocr-profile-feed-metric-anchored")
        self.assertEqual([item["title"] for item in feed["articles"]], ["Datawhale首次进入全球前25！"])
        self.assertEqual(feed["articles"][0]["list_read_count"], 37000)
        self.assertEqual(feed["articles"][0]["list_like_count"], 816)

    def test_two_column_metrics_keep_titles_in_their_own_cards(self) -> None:
        screenshot = Image.new("RGB", (1000, 1600), "white")
        rows = [
            row("左侧封面噪声", 250, 420, 430, 445),
            row("右侧封面噪声", 560, 420, 740, 445),
            row("左侧真实文章标题", 250, 610, 470, 640),
            row("右侧真实文章标题", 560, 610, 780, 640),
            row("阅读1.2万 赞1121", 250, 660, 470, 690),
            row("阅读2.7万 赞6691", 560, 660, 780, 690),
        ]
        detector = WeChatProfileOCR()
        with patch.object(detector, "_rows", return_value=rows):
            feed = detector.inspect_profile_feed(screenshot)

        self.assertEqual(
            [item["title"] for item in feed["articles"]],
            ["左侧真实文章标题", "右侧真实文章标题"],
        )
        self.assertEqual(
            [item["list_read_count"] for item in feed["articles"]],
            [12000, 27000],
        )

    def test_friend_forward_suffix_remains_a_metric_anchor(self) -> None:
        screenshot = Image.new("RGB", (1000, 1600), "white")
        rows = [
            row("FDE彻底火了！500人报名", 250, 610, 620, 640),
            row("阅读5424 赞77 1个朋友转发", 250, 660, 590, 690),
        ]
        detector = WeChatProfileOCR()
        with patch.object(detector, "_rows", return_value=rows):
            feed = detector.inspect_profile_feed(screenshot)

        self.assertEqual([item["title"] for item in feed["articles"]], ["FDE彻底火了！500人报名"])
        self.assertEqual(feed["articles"][0]["list_read_count"], 5424)
        self.assertEqual(feed["articles"][0]["list_like_count"], 77)

    def test_navigation_tab_is_not_a_sticker_section(self) -> None:
        screenshot = Image.new("RGB", (1000, 1000), "white")
        rows = [
            row("全部", 80, 340, 130, 370),
            row("贴图", 160, 340, 220, 370),
            row("文章", 250, 340, 310, 370),
            row("视频号", 340, 340, 420, 370),
            row("置顶", 80, 430, 130, 460),
            row("昨天", 80, 700, 140, 730),
            row("贴图", 80, 860, 140, 890),
        ]
        detector = WeChatProfileOCR()
        with patch.object(detector, "_rows", return_value=rows):
            feed = detector.inspect_profile_feed(screenshot)

        self.assertEqual([item["text"] for item in feed["time_labels"]], ["置顶", "昨天", "贴图"])

    def test_ocr_truncated_weekday_still_counts_as_time_label(self) -> None:
        # RapidOCR 把「星期一」读成「星期-」「星期」时，日期分组不能丢，
        # 否则 time_labels=0 触发「资料页识别不完整」而放弃整个账号。
        screenshot = Image.new("RGB", (1000, 1600), "white")
        rows = [
            row("昨天", 100, 200, 160, 230),
            row("深化集中整治·守护民生民利", 260, 560, 620, 590),
            row("阅读209 赞6", 260, 610, 470, 640),
            row("星期-", 100, 700, 160, 730),
            row("星期", 100, 1000, 160, 1030),
            row("早安栖霞", 260, 1100, 400, 1130),
            row("阅读3874 赞32", 260, 1140, 470, 1170),
        ]
        detector = WeChatProfileOCR()
        with patch.object(detector, "_rows", return_value=rows):
            feed = detector.inspect_profile_feed(screenshot)

        self.assertIn("星期-", [item["text"] for item in feed["time_labels"]])
        self.assertIn("星期", [item["text"] for item in feed["time_labels"]])
        self.assertEqual([item["title"] for item in feed["articles"]], ["深化集中整治·守护民生民利", "早安栖霞"])

    def test_merged_navigation_label_is_excluded(self) -> None:
        # 导航「贴图文章」被 OCR 并成一行时不能当成文章标题或分区。
        screenshot = Image.new("RGB", (1000, 1000), "white")
        rows = [
            row("全部", 80, 340, 130, 370),
            row("贴图文章", 160, 340, 320, 370),
            row("视频号", 340, 340, 420, 370),
            row("置顶", 80, 430, 130, 460),
            row("昨天", 80, 700, 140, 730),
        ]
        detector = WeChatProfileOCR()
        with patch.object(detector, "_rows", return_value=rows):
            feed = detector.inspect_profile_feed(screenshot)

        self.assertEqual([item["title"] for item in feed["articles"]], [])


if __name__ == "__main__":
    unittest.main()
