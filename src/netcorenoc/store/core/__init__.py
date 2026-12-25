"""The database itself: the one writer, the reader pool, the lifecycle and the base every mixin
shares.

Nothing here knows a table of the domain except the ones the store keeps for itself
(`schema_migrations`, the standby's records). Every other package of `store/` builds on this one.
"""
