import time
import unittest

from otp_relay.store import CodeStore


class CodeStoreTests(unittest.TestCase):
    def setUp(self):
        self.wall_ms = 1_000_000
        self.elapsed_ms = 0
        self.store = CodeStore(
            ttl_seconds=300,
            clock_ms=lambda: self.wall_ms,
            monotonic_ms=lambda: self.elapsed_ms,
        )
        self.addCleanup(self.store.close)

    def test_latest_record_and_exact_expiry(self):
        self.assertIsNone(self.store.get())
        self.store.put("111111")
        self.store.put("022222")

        self.elapsed_ms += 299_999
        record = self.store.get()
        self.assertEqual(record.code, "022222")
        self.assertEqual(record.received_at_ms, 1_000_000)
        self.assertEqual(record.expires_at_ms, 1_300_000)
        self.assertEqual(self.store.get(), record)

        self.elapsed_ms += 1
        self.assertIsNone(self.store.get())

    def test_wall_clock_rollback_does_not_extend_ttl(self):
        self.store.put("111111")
        self.wall_ms -= 60_000
        self.elapsed_ms += 300_000
        self.assertIsNone(self.store.get())

    def test_expiry_clears_memory_without_a_read(self):
        store = CodeStore(ttl_seconds=1)
        self.addCleanup(store.close)
        store.put("111111")

        # Inspect the backing state because get() also clears expired entries.
        timeout = time.monotonic() + 4
        while time.monotonic() < timeout:
            with store._changed:
                if store._record is None:
                    return
            time.sleep(0.02)
        self.fail("the expiry worker did not clear the record")

    def test_close_clears_memory_and_blocks_late_writes(self):
        self.store.put("111111")
        self.store.close()
        self.assertIsNone(self.store.get())
        self.assertFalse(self.store.put("222222"))
