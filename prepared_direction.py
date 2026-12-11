"""Bounded off-thread preparation of the same-candle directional prediction."""

from collections import OrderedDict
from concurrent.futures import ThreadPoolExecutor
from threading import Lock
import time


class PreparedDirection:
    def __init__(self, analyze, *, clock=time.time, capacity=4, executor=None):
        self.analyze, self.clock, self.capacity = analyze, clock, capacity
        self.executor = executor or ThreadPoolExecutor(max_workers=1, thread_name_prefix="direction-fit")
        self.lock = Lock()
        self.work = OrderedDict()

    def _prepare(self, deadline, candles, frame, symbol, cost):
        if self.clock() >= deadline:
            return self.unavailable("direction_window_expired")
        return self.analyze(candles, frame, symbol, round_trip_cost_bps=cost)

    @staticmethod
    def unavailable(reason):
        return {"available": False, "approved": False, "signal": "WAIT", "reason": reason}

    def request(self, key, candles, frame, symbol, cost, deadline, *, enqueue):
        now = self.clock()
        if now >= deadline:
            return self.unavailable("direction_window_expired")
        with self.lock:
            expired = [k for k, (end, operation) in self.work.items() if end <= now and
                       (operation.done() or operation.cancel())]
            for old in expired:
                del self.work[old]
            current = self.work.get(key)
            if current is None:
                if not enqueue:
                    return self.unavailable("direction_not_requested")
                if sum(not future.done() for _, future in self.work.values()) >= self.capacity:
                    return self.unavailable("direction_queue_busy")
                snapshot = [dict(bar) for bar in candles[-5000:]]
                self.work[key] = (deadline, self.executor.submit(self._prepare, deadline, snapshot, frame, symbol, cost))
                while len(self.work) > 80:
                    old = next((k for k, (_, future) in self.work.items() if future.done()), None)
                    if old is None:
                        break
                    del self.work[old]
                return self.unavailable("direction_model_pending")
            _, future = current
            if not future.done():
                return self.unavailable("direction_model_pending")
            try:
                return {**future.result(), "prepared": True}
            except Exception:
                return self.unavailable("direction_preparation_failed")
