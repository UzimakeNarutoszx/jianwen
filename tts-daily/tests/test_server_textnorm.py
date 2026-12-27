#!/usr/bin/env python3
"""Tests for tts-daily/server/textnorm.py (explicitly loaded to avoid shadowing by tts-daily/textnorm.py)."""
import importlib.util
from pathlib import Path
import unittest

_SERVER_TEXTNORM_PATH = Path(__file__).resolve().parent.parent / "server" / "textnorm.py"
_SPEC = importlib.util.spec_from_file_location("server_textnorm", _SERVER_TEXTNORM_PATH)
assert _SPEC and _SPEC.loader
t = importlib.util.module_from_spec(_SPEC)
_SPEC.loader.exec_module(t)


class ServerTextnormFixesTest(unittest.TestCase):
    def test_thousands_ignores_fullwidth_comma_and_converts_big_numbers(self) -> None:
        self.assertEqual(t.normalize("排第1，100人"), "排第一，一百人")
        self.assertEqual(t.normalize("1,260个"), "一千二百六十个")
        self.assertEqual(t.normalize("1,234,567元"), "一百二十三万四千五百六十七元")
        self.assertEqual(t.normalize("-1,234,567元"), "负一百二十三万四千五百六十七元")
        self.assertEqual(t.normalize("1,234.56元"), "一千二百三十四点五六元")
        self.assertEqual(t.normalize("1,000%"), "百分之一千")
        self.assertEqual(t.normalize("1,000-2,000"), "一千到两千")
        self.assertEqual(t.normalize("13800138000"), "一三八零零一三八零零零")

    def test_negative_decimal_and_percent(self) -> None:
        self.assertEqual(t.decimal_to_zh("-0.5"), "负零点五")
        self.assertEqual(t.decimal_to_zh("-12.34"), "负十二点三四")
        self.assertEqual(t.normalize("-5%"), "负百分之五")
        self.assertEqual(t.normalize("-0.5℃"), "负零点五℃")
        self.assertEqual(t.normalize("气温降至-0.5℃"), "气温降至负零点五℃")
        self.assertEqual(t.normalize("-5%~-1%"), "负百分之五到负百分之一")
        # 区间连接符与英文连字符不被误判为负号
        self.assertEqual(t.normalize("3%-5%"), "百分之三到百分之五")
        self.assertEqual(t.normalize("10-20"), "十到二十")
        self.assertEqual(t.normalize("COVID-19"), "COVID-十九")

    def test_two_after_decimal_point_stays_er(self) -> None:
        self.assertEqual(t.normalize("3.2亿"), "三点二亿")
        self.assertEqual(t.normalize("0.2万"), "零点二万")
        self.assertEqual(t.normalize("2亿"), "两亿")
        self.assertEqual(t.normalize("2万"), "两万")

    def test_date_boundaries_and_validation(self) -> None:
        self.assertEqual(t.normalize("2026-11-08"), "二零二六年十一月八日")
        self.assertEqual(t.normalize("11月6日"), "十一月六日")
        self.assertEqual(t.normalize("11月6日9:00"), "十一月六日九点")
        # 边界外多出数字或非法月/日不得按日期解析
        self.assertNotIn("二零二六年", t.normalize("12026-11-08"))
        self.assertNotIn("八日", t.normalize("2026-11-081"))
        self.assertNotIn("十三月", t.normalize("2026-13-01"))
        self.assertNotIn("零月", t.normalize("2026-00-01"))
        self.assertNotIn("三十二日", t.normalize("2026-01-32"))
        self.assertNotIn("十一日", t.normalize("111月6日"))
        self.assertEqual(t.normalize("13月6日"), "十三月六日")
        self.assertEqual(t.normalize("11月32日"), "十一月三十二日")

    def test_clock_validation_and_ratio_guard(self) -> None:
        self.assertEqual(t.normalize("11:06"), "十一点零六分")
        self.assertEqual(t.normalize("9:00"), "九点")
        self.assertEqual(t.normalize("24:00"), "二十四点")
        self.assertEqual(t.normalize("0:05"), "零点零五分")
        # 非法时间与比例不转成「点/分」
        self.assertNotIn("点", t.normalize("25:00"))
        self.assertNotIn("点", t.normalize("24:01"))
        self.assertNotIn("点", t.normalize("12:60"))
        self.assertNotIn("点", t.normalize("比例1:15"))
        self.assertNotIn("点", t.normalize("配比1:20"))
        self.assertNotIn("点", t.normalize("1:15的比例"))

    def test_range_avoids_year_month(self) -> None:
        out = t.normalize("2026-11")
        self.assertNotIn("到", out)
        self.assertNotIn("到", t.normalize("2026-03"))
        self.assertEqual(t.normalize("2024-2026年"), "二零二四到二零二六年")

    def test_idempotent(self) -> None:
        samples = [
            "排第1，100人，总额1,234,567元",
            "同比-5%，气温-0.5℃，规模3.2亿，占比0.2万",
            "2026-11-08 比例1:15 2026-11 24:00 11月6日",
        ]
        for s in samples:
            once = t.normalize(s)
            self.assertEqual(t.normalize(once), once, s)


if __name__ == "__main__":
    unittest.main()
