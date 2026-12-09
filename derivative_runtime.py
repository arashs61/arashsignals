"""Optional collection is isolated from tracking and never fetches in a request."""
import threading
from derivative_context import DerivativeContext


class DerivativeRuntime:
    def __init__(self, path, contexts, *, enabled=False, stop=None, service=None):
        self.enabled = enabled
        self.contexts = contexts
        self.stop = stop if stop is not None else threading.Event()
        self.path, self.service = path, service
        self._service_lock = threading.Lock()
        self.thread = None

    def _service(self):
        with self._service_lock:
            if self.service is None:
                self.service = DerivativeContext(self.path, enabled=self.enabled)
            return self.service

    def collect_once(self):
        if not self.enabled:
            return {'state': 'disabled'}
        # Only trusted, current watched contexts supplied by the application.
        return self._service().collect(list(self.contexts())[:2])

    def _worker(self):
        while not self.stop.is_set():
            try:
                self.collect_once()
            except Exception:
                # Optional public context must never interrupt SL/TP tracking.
                pass
            self.stop.wait(60)

    def start(self):
        if self.enabled and not (self.thread and self.thread.is_alive()):
            self.thread = threading.Thread(target=self._worker, name='arash-derivative-shadow', daemon=True)
            self.thread.start()
        return self.thread

    def evidence(self, context, *, as_of, now):
        if not self.enabled:
            return {'features': {'available': False, 'reason': 'derivative_collection_disabled',
                'mode': 'shadow', 'entry_authority': False, 'model_input_enabled': False},
                'coverage': {'collection_enabled': False, 'model_input_enabled': False}}
        service = self._service()
        return {'features': service.features_from_observations(context, as_of=as_of),
                'coverage': service.coverage_report(context, as_of=now)}
