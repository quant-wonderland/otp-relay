import unittest

from server.parser import extract_code


class ExtractCodeTests(unittest.TestCase):
    def test_common_keyword_before_code(self):
        self.assertEqual(extract_code("[示例] 验证码 123456, 5分钟内有效"), "123456")

    def test_cjk_dynamic_code(self):
        self.assertEqual(extract_code("您的动态码为: 987654."), "987654")

    def test_code_before_keyword(self):
        self.assertEqual(extract_code("654321 是您的动态码"), "654321")

    def test_english_code(self):
        self.assertEqual(extract_code("Your code is 1234"), "1234")

    def test_no_keyword_returns_none(self):
        self.assertIsNone(extract_code("订单 123456 已发货"))

    def test_empty_text(self):
        self.assertIsNone(extract_code(""))

    def test_leading_zero_is_preserved(self):
        self.assertEqual(extract_code("Your OTP: 012345"), "012345")

    def test_overlength_number_is_not_truncated(self):
        for message in (
            "Your code is 12345678901",
            "12345678901 是您的动态码",
            "Your code is 1234567890５",
        ):
            with self.subTest(message=message):
                self.assertIsNone(extract_code(message))

    def test_unrelated_numbers_are_rejected(self):
        for message in (
            "Delivery postcode 12345",
            "Your code expired. Order 654321 was shipped.",
            "订单 234567, 登录验证码见另一条短信",
        ):
            with self.subTest(message=message):
                self.assertIsNone(extract_code(message))

    def test_common_sms_wordings(self):
        for message in (
            "验证码：123456，5分钟内有效",
            "【示例】123456为您的登录验证码",
            "【示例】123456是您的短信验证码",
            "【示例】123456（登录验证码），请勿泄露",
            "【登录验证码】123456",
            "验证码“123456”",
            "验证码(5分钟内有效)：123456",
            "您的动态密码为123456",
            "动态口令：123456",
            "短信密码 123456",
            "您本次登录的认证码是123456",
            "123456 is your login verification code",
            "Your one-time password is 123456",
        ):
            with self.subTest(message=message):
                self.assertEqual(extract_code(message), "123456")

    def test_code_wins_over_other_numbers(self):
        for message in (
            "654321是您的动态码(1001)",
            "654321是您的验证码 2026-12-30",
            "您于2026-12-30申请的验证码为654321",
            "验证码(654321) 2026",
            "订单 123456 已发货, 验证码 654321",
            "Order 123456 is ready, use code 654321",
        ):
            with self.subTest(message=message):
                self.assertEqual(extract_code(message), "654321")

    def test_other_numbers_near_a_keyword_are_rejected(self):
        for message in (
            "验证码已发送至尾号1234的手机",
            "验证码 2026-12-30 前有效",
            "您的密码已修改，如有疑问请致电 95555",
            "取件码 123456",
        ):
            with self.subTest(message=message):
                self.assertIsNone(extract_code(message))
