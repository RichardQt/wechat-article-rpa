"""新版微信公众号主页把“全部/贴图/文章/视频号”暴露为文档内 TabItem。

这些控件必须作为主页证据，不得被当成浏览器标签（否则导航器会 Select()“视频号”）。
"""

import unittest
from unittest.mock import MagicMock

import wechat_window_probe as probe
from browser_navigation import page_from_probe, tab_signature


def _profile_doc(page_tabs: list[str], rows: list[str]) -> dict:
    return {
        "id": [42, 7],
        "name": "江宁发布",
        "rows": [{"text": text, "type": 50020, "rect": [0, 0, 10, 10], "offscreen": False}
                 for text in rows],
        "tabs": page_tabs,
    }


NEW_PROFILE_ROWS = ["搜索", "视频号 : 江宁发布", "587篇原创内容", "1个朋友关注", "关注", "置顶", "今天"]


class ProfileRoleTests(unittest.TestCase):
    def test_in_document_tabs_identify_profile(self):
        data = {"ok": True, "hwnd": 1, "tabs": [],
                "documents": [_profile_doc(["全部", "贴图", "文章", "视频号"], NEW_PROFILE_ROWS)]}
        page = page_from_probe(data, "江宁发布")
        self.assertEqual(page.role, "profile")
        self.assertEqual(page.name, "江宁发布")

    def test_legacy_text_navigation_still_identifies_profile(self):
        doc = _profile_doc([], ["全部", "文章", "视频", "已关注"])
        page = page_from_probe({"ok": True, "hwnd": 1, "documents": [doc]}, "江宁发布")
        self.assertEqual(page.role, "profile")

    def test_page_tabs_without_follow_control_are_not_profile(self):
        doc = _profile_doc(["全部", "文章"], ["江宁发布", "2026年12月6日"])
        page = page_from_probe({"ok": True, "hwnd": 1, "documents": [doc]}, "江宁发布")
        self.assertNotEqual(page.role, "profile")

    def test_profile_name_must_match_target_account(self):
        data = {"ok": True, "hwnd": 1,
                "documents": [_profile_doc(["全部", "文章"], NEW_PROFILE_ROWS)]}
        self.assertNotEqual(page_from_probe(data, "鼓楼微讯").role, "profile")

    def test_page_tabs_do_not_enter_browser_tab_signature(self):
        data = {"ok": True, "hwnd": 1, "tabs": [], "tab_probe_mode": "custom-unverified",
                "custom_tabs": [{"id": [1], "name": ""}, {"id": [2], "name": ""}],
                "documents": [_profile_doc(["全部", "贴图", "文章", "视频号"], NEW_PROFILE_ROWS)]}
        self.assertEqual(len(tab_signature(data)), 2)


def _element(runtime_id: tuple, name: str = "") -> MagicMock:
    element = MagicMock()
    element.GetRuntimeId.return_value = runtime_id
    element.CurrentName = name
    return element


def _collection(elements: list) -> MagicMock:
    collection = MagicMock()
    collection.Length = len(elements)
    collection.GetElement.side_effect = lambda index: elements[index]
    return collection


class BrowserTabFilterTests(unittest.TestCase):
    def test_document_tab_items_are_excluded_from_browser_tabs(self):
        browser_tab = _element((1, 1), "搜一搜")
        page_tabs = [_element((9, n), label) for n, label in enumerate(["全部", "贴图", "文章", "视频号"])]
        document = MagicMock()
        document.FindAll.return_value = _collection(page_tabs)

        automation = MagicMock()
        automation.CreatePropertyCondition.side_effect = lambda prop, value: (prop, value)
        root = MagicMock()

        def find_all(_scope, condition):
            if condition == (30003, probe.UIA_DOCUMENT):
                return _collection([document])
            if condition == (30003, probe.UIA_TAB_ITEM):
                return _collection([browser_tab, *page_tabs])
            raise AssertionError(condition)

        root.FindAll.side_effect = find_all
        self.assertEqual(probe._browser_tab_elements(automation, root), [browser_tab])


if __name__ == "__main__":
    unittest.main()
