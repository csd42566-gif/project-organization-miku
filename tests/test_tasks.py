"""后台任务器：线程归属、成功 / 失败派发和关闭行为。"""

from __future__ import annotations

import threading
import time
import unittest

from aetidy.services.tasks import TaskRunner


def _wait_for(runner: TaskRunner, timeout: float = 2.0) -> None:
    deadline = time.monotonic() + timeout
    while runner.busy and time.monotonic() < deadline:
        runner.poll()
        time.sleep(0.005)
    runner.poll()
    if runner.busy:
        raise AssertionError("后台任务在超时前没有完成")


class TaskRunnerTest(unittest.TestCase):
    def test_success_callback_runs_on_poll_thread(self) -> None:
        runner = TaskRunner()
        self.addCleanup(runner.close)
        seen = []
        worker_ids = []

        def job():
            worker_ids.append(threading.get_ident())
            return "已入库"

        runner.submit(job, on_done=lambda value: seen.append((threading.get_ident(), value)),
                      name="测试成功")
        _wait_for(runner)
        self.assertTrue(worker_ids[0] != threading.get_ident())
        self.assertEqual(seen, [(threading.get_ident(), "已入库")])
        self.assertFalse(runner.busy)

    def test_failure_is_delivered_to_the_callers_error_callback(self) -> None:
        runner = TaskRunner()
        self.addCleanup(runner.close)
        errors = []

        def broken():
            raise ValueError("样本读取失败")

        runner.submit(broken, on_error=lambda label, exc: errors.append((label, str(exc))),
                      name="测试失败")
        _wait_for(runner)
        self.assertEqual(errors, [("测试失败", "样本读取失败")])
        self.assertFalse(runner.busy)

    def test_wait_drains_queue_and_close_rejects_new_submissions(self) -> None:
        prefix = "aetidy-test-join"
        runner = TaskRunner(thread_prefix=prefix)
        done = []
        runner.submit(lambda: 42, on_done=done.append)
        self.assertTrue(runner.wait(timeout=2.0))
        self.assertEqual(done, [42])
        self.assertFalse(any(thread.name.startswith(prefix) and thread.is_alive()
                             for thread in threading.enumerate()))
        runner.close()
        with self.assertRaises(RuntimeError):
            runner.submit(lambda: None)


if __name__ == "__main__":
    unittest.main()
