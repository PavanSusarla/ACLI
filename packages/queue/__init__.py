"""ACLI queue package.

Provides a unified queue abstraction with local (in-memory) and AWS SQS adapters.
All queue operations are idempotent where possible.
"""

from packages.outbox import OutboxRecord