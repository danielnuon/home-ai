"""Sends the build work the Owner approved in Atlas's chat to the local queue (spec v2 19.3).

Security-critical: this is the only place where a card becomes work. The engine keeps the orders
(``aiplatform.pipeline_engine.build_orders``) and Brain's outbox carries them to the queue, which
checks every file again. The engine itself has no way to write the outbox, so a model can't send.

Queue task ad7 writes the bodies; the docstrings and signatures are the contract (pinned in
``test_pivot_contracts.py``).
"""

import os
from typing import NoReturn

from aiplatform.pipeline_engine.endpoints import ChatEndpoints
from control_center.backends.outbox import Outbox
from control_center.backends.protocols import Requests
from control_center.contract.build_orders import BuildOrderList


def _not_written(task: str) -> NoReturn:
    """Stand in for a body that local queue task ``task`` writes; that task deletes this.

    Args:
        task: The queue task id.

    Raises:
        NotImplementedError: Always.
    """
    raise NotImplementedError(f"written by queue task {task}")


class EngineBuildOrders:
    """``BuildOrders`` over the engine's operations and Brain's outbox.

    The operations are called with ``endpoints.handle(uid, {"op": ...})``: ``build.orders``
    (``thread``) answers ``orders``; ``build.check`` (``order``, ``digest``) and ``build.settle``
    (``order``, ``state``) answer ``order``. Each order is a dict of the fields of
    ``pipeline_engine.build_orders.BuildOrder``. An answer that isn't ``ok`` raises
    ``ConflictError`` with its ``reason``, or ``NotFoundError`` when the reason is "That card
    isn't there."
    """

    def __init__(self, endpoints: ChatEndpoints, outbox: Outbox, requests: Requests) -> None:
        """Keep the three ends.

        Args:
            endpoints: The engine's operations, called as this process's user.
            outbox: Where the queue picks up requests.
            requests: The factory requests, which refuse to cancel finished work.
        """
        self._endpoints = endpoints
        self._outbox = outbox
        self._requests = requests
        self._uid = os.getuid()

    def in_thread(self, thread_id: str) -> BuildOrderList:
        """The cards of one chat, oldest first; ``message_id`` is the order's ``reply_id``."""
        _ = thread_id
        _not_written("ad7-brain-orders")

    def send(self, order_id: str, digest: str) -> None:
        """Hand the order over, then mark it sent.

        First ``build.check``. Then, from the order it returned and never from the caller's
        words: ``new`` calls ``outbox.request(order["id"], order["text"])`` and ``stop`` calls
        ``requests.cancel(order["item"])``, which refuses merged work. Only when that returned
        does ``build.settle`` set ``sent``. Any error propagates and the card stays open. When
        Brain stops between the two steps the card is still open; a second tap hands over the
        same id, which the queue ignores as already there, so no work starts twice.
        """
        _ = order_id, digest
        _not_written("ad7-brain-orders")

    def dismiss(self, order_id: str) -> None:
        """Close the card without sending anything (``build.settle`` with ``dismissed``)."""
        _ = order_id
        _not_written("ad7-brain-orders")
