"""A customer's plugins: documents that draw their own screen and say what to do (ADRs #579-#585).

Read (`yamldoc`, `manifest`, `parts`, `model`, `template`), filled in (`settings`), trusted
(`trust`, `official`), put to work (`live`: `call`, `mcpcall`), told what happens on that customer's
cases (`fanout`, `values`, `outbox`), listened to (`hearing`, `listen`), asked about their tickets
(`ticketdoc`, `signin`, `tickets`) and used by routines and agents (`use`).

A document is data: nothing in it is run, and nothing of one customer reaches another's plugin.
"""
