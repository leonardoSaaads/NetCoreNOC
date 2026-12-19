-- 0061: a customer's mailbox read by UID, not by the unread flag (ADR #549). Forward-only, additive.
--
-- A reply was read only while it was unread (`UID SEARCH UNSEEN`): one a person opened in the
-- mailbox before the next pass — within the minute between passes — never reached its case. The
-- mailbox is now read the way RFC 9051 §2.3.1.1 and RFC 4549 have a client synchronise: by the
-- UIDs after the last one examined, while the mailbox's UIDVALIDITY is the one recorded with it.
-- `imap_box` is a digest of the server, port and account the position belongs to (never the
-- address itself), so a credential changed to another mailbox starts again rather than skipping.
-- No cursor yet (every row today): the next read looks at the last seven days, and the Message-ID
-- recorded with every message taken keeps one from being posted twice.
--
-- The appliance's own inbox (Settings → Email) serves every customer, so a reply read there finds
-- its case by the message it answers whoever the customer: `idx_noc_case_mail_sent` serves that.

ALTER TABLE noc_customer_mail
    ADD COLUMN imap_box text COLLATE "C" NOT NULL DEFAULT '' CHECK (imap_box ~ '^([0-9a-f]{32})?$'),
    ADD COLUMN imap_uidvalidity bigint NOT NULL DEFAULT 0 CHECK (imap_uidvalidity >= 0),
    ADD COLUMN imap_last_uid bigint NOT NULL DEFAULT 0 CHECK (imap_last_uid >= 0);

COMMENT ON COLUMN noc_customer_mail.imap_box IS 'Digest of the IMAP server, port and account the read position belongs to (ADR #549); empty: never read.';
COMMENT ON COLUMN noc_customer_mail.imap_uidvalidity IS 'The UIDVALIDITY of INBOX when imap_last_uid was recorded (ADR #549).';
COMMENT ON COLUMN noc_customer_mail.imap_last_uid IS 'The last UID of INBOX examined; the next read asks for the UIDs after it (ADR #549).';

CREATE INDEX idx_noc_case_mail_sent ON noc_case_mail (message_id) WHERE direction = 'out';
