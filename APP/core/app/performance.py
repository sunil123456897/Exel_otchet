import concurrent.futures
import os
import threading
import weakref
from concurrent.futures import thread as _cf_thread
from typing import Any, Mapping


class DaemonThreadPoolExecutor(concurrent.futures.ThreadPoolExecutor):
    """ThreadPoolExecutor с daemon-воркерами.

    Воркер, зависший на сетевом диске (чтение calamine, stat, copy),
    не должен блокировать завершение процесса: non-daemon потоки
    дожидаются при выходе интерпретатора, и мёртвый SMB-сервер вешал бы
    закрытие приложения навсегда. Daemon-воркеры бросаются как есть.
    """

    _threads: set[threading.Thread]

    def _adjust_thread_count(self) -> None:
        # Копия приватной логики CPython 3.12 (Lib/concurrent/futures/thread.py)
        # с единственным отличием: daemon=True. daemon можно задать только
        # до start(), поэтому обойтись без копирования нельзя.
        if self._idle_semaphore.acquire(timeout=0):
            return

        def weakref_cb(_: Any, q: Any = self._work_queue) -> None:
            q.put(None)

        num_threads = len(self._threads)
        if num_threads < self._max_workers:
            thread_name = "%s_%d" % (
                self._thread_name_prefix or self,
                num_threads,
            )
            t = threading.Thread(
                name=thread_name,
                target=_cf_thread._worker,
                args=(
                    weakref.ref(self, weakref_cb),
                    self._work_queue,
                    self._initializer,
                    self._initargs,
                ),
                daemon=True,
            )
            t.start()
            self._threads.add(t)
            # Сознательно НЕ регистрируем воркер в _cf_thread._threads_queues:
            # atexit-джойнер concurrent.futures (thread._python_exit) ждёт все
            # потоки оттуда, включая daemon, и зависший сетевой воркер снова
            # заблокировал бы выход интерпретатора. Свои потоки executor
            # джойнит через self._threads (shutdown(wait=True)), а при
            # интерпретаторе daemon-воркер просто бросается.


def default_max_workers() -> int:
    return min(32, (os.cpu_count() or 4) * 2)


def resolve_max_workers(config: Mapping[str, Any] | None) -> int:
    if not isinstance(config, Mapping):
        return default_max_workers()
    performance = config.get("performance")
    if not isinstance(performance, Mapping):
        return default_max_workers()
    raw_value = performance.get("max_workers")
    # 0 / None / "" трактуются как «default» — это соответствует комментарию
    # в config.yaml («Empty keeps the current default»). Раньше явный 0
    # возвращал 1 (max(1, min(64, 0))), что молча замедляло чтение/сборку
    # на многоядерных ПК заказчика (F-PERF-1).
    if raw_value in (None, "", 0):
        return default_max_workers()
    assert raw_value is not None  # the guard above already excluded None
    try:
        value = int(raw_value)
    except (TypeError, ValueError):
        return default_max_workers()
    return max(1, min(64, value))
