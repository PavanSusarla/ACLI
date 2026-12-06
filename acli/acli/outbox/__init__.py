"""ACLI outbox package.

Provides the transactional outbox pattern: write communication and outbox event
in one database session, then a separate publisher sends pending events to the
queue. Consumers are idempotent.
"""
