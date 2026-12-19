-- Unity Catalog Column Masking & Native ai_mask() PII Protection Templates
-- Run per environment catalog (e.g., ai_dev, ai_staging, ai_prod).
-- Restricts raw PII visibility to members of the 'pii-readers' account group.

CREATE OR REPLACE FUNCTION ${catalog}.governance.mask_email(val STRING)
RETURNS STRING
RETURN CASE
  WHEN is_account_group_member('pii-readers') THEN val
  WHEN val IS NULL THEN NULL
  ELSE CONCAT('***@', SPLIT_PART(val, '@', 2))
END;

CREATE OR REPLACE FUNCTION ${catalog}.governance.mask_phone(val STRING)
RETURNS STRING
RETURN CASE
  WHEN is_account_group_member('pii-readers') THEN val
  WHEN val IS NULL THEN NULL
  ELSE '[REDACTED_PHONE]'
END;

-- Example: Apply column masks to a Silver customer table
-- ALTER TABLE ${catalog}.silver.customers
--   ALTER COLUMN email SET MASK ${catalog}.governance.mask_email;
-- ALTER TABLE ${catalog}.silver.customers
--   ALTER COLUMN phone SET MASK ${catalog}.governance.mask_phone;

-- Example: Mask unstructured text natively with Databricks ai_mask() prior to chunking
-- SELECT
--   doc_id,
--   source_uri,
--   ai_mask(raw_text, ARRAY('person', 'email', 'phone number', 'address')) AS redacted_text
-- FROM ${catalog}.bronze.raw_documents;
