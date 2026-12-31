import time
import unittest

from otp_relay.parser import extract_code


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
            "654 123456 验证码",
            "123456 验证码（5分钟内有效）",
            "123456 是您的 验证码",
            "123456是您的验证码：5分钟内有效",
            "123456 is OTP for your transaction",
            "Enter 123456 as your verification code",
            "您的“登录验证码”：123456",
            "123456为您本次登录的短信验证码",
            "123456 是您的 SSL VPN 验证码",
            "123456（VPN登录验证码）",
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
            "Order 123456 (code 654321)",
            "Account 10086 is your username and the code is 654321",
            "Your code is 654321. Call 80012345 (never share code)",
            "您的验证码为654321，如有疑问请致电95555（请勿泄露验证码）",
            "您尾号1234（验证码654321）的手机正在登录",
            "10086为您服务 验证码654321",
            "请勿将验证码654321告知他人",
            "请勿泄露验证码654321，如非本人操作请忽略",
            "您通过尾号3308（短信验证码）登录，验证码为654321",
            "您通过尾号3308（短信验证码）登录 验证码654321",
            "尾号3308是您的验证码接收手机 验证码654321",
            "尾号3308为您的预留手机验证码654321",
            "尾号3308是您的短信验证码(接收手机)，验证码为654321",
            "Account 20190022 is your login ID and OTP 654321 is valid",
            "验证码654321/5分钟内有效",
            "验证码654321.5分钟内有效",
        ):
            with self.subTest(message=message):
                self.assertEqual(extract_code(message), "654321")

    def test_other_numbers_near_a_keyword_are_rejected(self):
        for message in (
            "验证码已发送至尾号1234的手机",
            "验证码 2026-12-30 前有效",
            "您的密码已修改，如有疑问请致电 95555",
            "取件码 123456",
            "验证码已发送至尾号1234（验证码5分钟内有效）",
            "95588为您提供动态密码服务",
            "【登录验证码】95588提醒您谨防诈骗",
            "请勿泄露动态密码 95588",
            "请勿向他人提供您的短信密码 4006001122",
            "95533是您的专属客服请勿泄露验证码",
            "尾号3308是您的短信验证码接收手机",
            "客服热线95555 验证码请勿泄露",
            "验证码2026年12月30日前有效",
            "30-12-2026 验证码 请勿泄露",
            "验证码 2026.12.30 前有效",
            "验证码 1234-5678",
            "Your code is 1234AB",
            "Your zip code 94105 was updated",
            "Your postal code 94105 was updated",
            "Error code 5001: login failed",
            "ABC1234 是您的验证码",
        ):
            with self.subTest(message=message):
                self.assertIsNone(extract_code(message))

    def test_two_different_labelled_numbers_return_none(self):
        for message in (
            "交易验证码654321，页面校验码：4406",
            "验证码654321，上一条验证码：110022已失效",
            "Booking code 88230019. Your login code is 654321",
        ):
            with self.subTest(message=message):
                self.assertIsNone(extract_code(message))
        self.assertEqual(extract_code("验证码654321。验证码：654321"), "654321")

    def test_long_padding_is_parsed_quickly(self):
        started = time.perf_counter()
        extract_code("1234是您的验证码" + " " * 20_000)
        # Backtracking over the padding twice would take several seconds.
        self.assertLess(time.perf_counter() - started, 1)
