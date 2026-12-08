-- A person's Brief Summary, shown on their profile. Forward-only.
--
-- Up to 600 characters a person writes about themselves — their role, their shift, what to ask
-- them — read by the colleagues who click their photo on a case's feed or a situation's verdict.
-- It is personal data, so it is sealed at rest like the display name (ADR #453): the column holds
-- the sealed text, whose length bounds the 600 characters the API accepts with room to spare.

ALTER TABLE app_user ADD COLUMN summary text COLLATE "C"
    CHECK (summary IS NULL OR length(summary) <= 8192);
