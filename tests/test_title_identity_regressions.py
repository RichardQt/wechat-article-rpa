"""标题身份回归：拼音声调丢失、短标题不因长度被漏采、同名短标题按互动数区分。"""

from __future__ import annotations

import unittest
from types import SimpleNamespace
from unittest.mock import patch

from PIL import Image

import wechat_visual_rpa as rpa
from wechat_profile_ocr import WeChatProfileOCR


def ocr_row(text: str, left: float, top: float, right: float, bottom: float) -> dict[str, object]:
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


class PinyinToneTitleTests(unittest.TestCase):
    def test_card_without_tone_marks_matches_article_with_tone_marks(self) -> None:
        # 列表 OCR 把 “jú / jié” 读成 “ju / jie”，正文标题保留声调。
        card_title = '"橘（ju）子"是"桔 (ju)子"，那么"桔（jie）梗"是谁？'
        article_title = "“橘（jú）子”是“桔（jú）子”，那么“桔（jié）梗”是谁？"
        self.assertTrue(rpa.titles_match(card_title, article_title))

    def test_tone_marks_do_not_merge_different_titles(self) -> None:
        self.assertFalse(rpa.titles_match("橘子的季节到了吗", "桔梗种植技术与病虫害防治"))


class ShortTitleOcrDetectionTests(unittest.TestCase):
    def inspect(self, rows: list[dict[str, object]]) -> dict:
        detector = WeChatProfileOCR()
        with patch.object(detector, "_rows", return_value=rows):
            return detector.inspect_profile_feed(Image.new("RGB", (1000, 1600), "white"))

    def test_short_title_above_metrics_is_detected(self) -> None:
        feed = self.inspect([
            ocr_row("今天", 100, 200, 160, 230),
            ocr_row("好消息", 260, 610, 340, 640),
            ocr_row("阅读1739 赞4", 260, 660, 470, 690),
        ])
        self.assertEqual([item["title"] for item in feed["articles"]], ["好消息"])
        self.assertEqual(feed["articles"][0]["list_read_count"], 1739)

    def test_long_title_still_wins_over_short_badge_text(self) -> None:
        # 指标上方既有长标题又有“原创”角标时，标题不能被角标污染。
        feed = self.inspect([
            ocr_row("江宁能滑雪啦！室外雪场元旦开滑", 260, 560, 620, 590),
            ocr_row("原创", 260, 615, 310, 640),
            ocr_row("阅读1739 赞4", 260, 660, 470, 690),
        ])
        self.assertEqual([item["title"] for item in feed["articles"]], ["江宁能滑雪啦！室外雪场元旦开滑"])

    def test_short_text_without_metrics_is_not_a_title(self) -> None:
        # 没有“阅读/赞”锚点时仍走自由文本回退，短文本（多为封面文案）不当标题。
        feed = self.inspect([ocr_row("今天", 100, 200, 160, 230), ocr_row("好消息", 260, 610, 340, 640)])
        self.assertEqual(feed["articles"], [])


class ShortTitleLocateTests(unittest.TestCase):
    rect = SimpleNamespace(left=0, top=0, width=1000, height=1000)

    def feed(self, *cards: tuple) -> dict:
        articles = []
        for index, card in enumerate(cards):
            title, read, like = (card, None, None) if isinstance(card, str) else card
            articles.append({"title": title, "center_x_1000": 500, "center_y_1000": 300 + index * 200,
                             "list_read_count": read, "list_like_count": like})
        return {"time_labels": [{"text": "昨天", "center_y_1000": 100}], "articles": articles}

    def test_four_character_title_is_located_by_exact_match(self) -> None:
        feed = self.feed('不期而"遇”')
        self.assertEqual(rpa.locate_ocr_card(feed, '不期而"遇"', "昨天", self.rect), (500, 300))

    def test_three_character_title_is_located(self) -> None:
        self.assertEqual(rpa.locate_ocr_card(self.feed("好消息"), "好消息", "昨天", self.rect), (500, 300))

    def test_two_character_title_is_located(self) -> None:
        self.assertEqual(rpa.locate_ocr_card(self.feed("通知"), "通知", "昨天", self.rect), (500, 300))

    def test_short_title_requires_exact_match(self) -> None:
        # 去标点后只差一个字，短标题不允许相似度或前缀匹配。
        self.assertIsNone(rpa.locate_ocr_card(self.feed("不期而至"), "不期而遇", "昨天", self.rect))
        self.assertIsNone(rpa.locate_ocr_card(self.feed("通知公告"), "通知", "昨天", self.rect))

    def test_same_short_title_is_disambiguated_by_metrics(self) -> None:
        feed = self.feed(("通知", 120, 3), ("通知", 980, 11))
        self.assertEqual(rpa.locate_ocr_card(feed, "通知", "昨天", self.rect, 980, 11), (500, 500))
        self.assertEqual(rpa.locate_ocr_card(feed, "通知", "昨天", self.rect, 120, 3), (500, 300))

    def test_same_short_title_without_metrics_still_refuses_to_guess(self) -> None:
        feed = self.feed("通知", "通知")
        with self.assertRaises(RuntimeError):
            rpa.locate_ocr_card(feed, "通知", "昨天", self.rect)


class ShortTitleDedupTests(unittest.TestCase):
    def test_short_titles_with_different_metrics_are_distinct_cards(self) -> None:
        first = rpa.build_card_title_signature("今天", {"title": "通知", "list_read_count": 120, "list_like_count": 3})
        second = rpa.build_card_title_signature("今天", {"title": "通知", "list_read_count": 980, "list_like_count": 11})
        self.assertNotEqual(first, second)

    def test_long_title_signature_ignores_metrics(self) -> None:
        signature = rpa.build_card_title_signature(
            "今天", {"title": "江宁能滑雪啦！室外雪场元旦开滑", "list_read_count": 1, "list_like_count": 0})
        self.assertEqual(signature, ("今天", "江宁能滑雪啦室外雪场元旦开滑"))

    def test_ocr_gap_merge_keeps_short_title_cards(self) -> None:
        primary = {"time_labels": [], "articles": [
            {"title": "通知", "center_y_1000": 100, "list_read_count": 120, "list_like_count": 3}]}
        extra = {"time_labels": [], "articles": [
            {"title": "通知", "center_y_1000": 110, "center_x_1000": 400, "list_read_count": 120, "list_like_count": 3},
            {"title": "通知", "center_y_1000": 500, "center_x_1000": 400, "list_read_count": 980, "list_like_count": 11},
            {"title": "好消息", "center_y_1000": 800, "center_x_1000": 400},
        ]}
        merged = rpa.merge_unrecognized_profile_cards(primary, extra, rpa.Rect(0, 0, 1000, 1000))
        self.assertEqual(
            [(a["title"], a.get("list_read_count")) for a in merged["articles"]],
            [("通知", 120), ("通知", 980), ("好消息", None)],
        )


if __name__ == "__main__":
    unittest.main()
