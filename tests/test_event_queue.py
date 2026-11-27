"""Tests for Unified Worker Event Queue and Bus (Ticket 06)."""

import threading
from pathlib import Path
from typing import List

from core.infra.event_queue import (
    WorkerEventQueue,
    PipelineProgressEvent,
    LogMessageEvent,
    StatusChangedEvent,
    OperationCompletedEvent,
)


def test_worker_event_queue_publish_and_subscribe() -> None:
    """Verify events are published and received by registered listeners."""
    queue = WorkerEventQueue()
    received_events: List[object] = []

    def on_event(ev: object) -> None:
        received_events.append(ev)

    queue.subscribe(on_event)

    progress_ev = PipelineProgressEvent(
        percentage=0.5,
        message="Processing chunk 1/2",
        current_file="statement.xlsx",
        step=1,
        total_steps=2,
    )
    log_ev = LogMessageEvent(level="INFO", message="Started pipeline")
    status_ev = StatusChangedEvent(
        is_busy=True, operation_name="RSCH", status_message="Reading files"
    )
    completed_ev = OperationCompletedEvent(
        success=True, message="Finished", output_path=Path("output/report.xlsx")
    )

    queue.publish(progress_ev)
    queue.publish(log_ev)
    queue.publish(status_ev)
    queue.publish(completed_ev)

    assert len(received_events) == 4
    assert received_events[0] == progress_ev
    assert received_events[1] == log_ev
    assert received_events[2] == status_ev
    assert received_events[3] == completed_ev


def test_worker_event_queue_thread_safety() -> None:
    """Verify concurrent publishers across multiple worker threads."""
    queue = WorkerEventQueue()
    received_events: List[object] = []
    lock = threading.Lock()

    def on_event(ev: object) -> None:
        with lock:
            received_events.append(ev)

    queue.subscribe(on_event)

    num_threads = 8
    events_per_thread = 100

    def worker_fn(thread_id: int) -> None:
        for i in range(events_per_thread):
            queue.publish(LogMessageEvent(level="DEBUG", message=f"Thread {thread_id} event {i}"))

    threads = [threading.Thread(target=worker_fn, args=(t,)) for t in range(num_threads)]
    for t in threads:
        t.start()
    for t in threads:
        t.join()

    assert len(received_events) == num_threads * events_per_thread


def test_multiple_listeners_receive_events() -> None:
    queue = WorkerEventQueue()
    l1_events: List[object] = []
    l2_events: List[object] = []

    queue.subscribe(lambda ev: l1_events.append(ev))
    queue.subscribe(lambda ev: l2_events.append(ev))

    ev = LogMessageEvent(level="WARNING", message="Warning test")
    queue.publish(ev)

    assert len(l1_events) == 1
    assert len(l2_events) == 1
    assert l1_events[0] == ev
    assert l2_events[0] == ev
