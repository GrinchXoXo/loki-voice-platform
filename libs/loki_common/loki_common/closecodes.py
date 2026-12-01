"""WebSocket close codes shared by the API, the worker and every client.

Clients map each code to a plain-English message, so they are part of the public contract.
"""

from enum import IntEnum


class CloseCode(IntEnum):
    NORMAL = 1000
    BAD_TICKET = 4401  # missing, expired or forged ticket
    OUT_OF_MINUTES = 4402  # the ticket's allowance ran out mid-session
    DUPLICATE = 4409  # a second connection for the same session id
    BUSY = 4429  # worker at capacity; client retries later
