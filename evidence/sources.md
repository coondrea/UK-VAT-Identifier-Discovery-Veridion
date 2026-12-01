# External sources cited in README.md

Sources that are not outputs of our own scripts. Each entry says what it is used for.

## HMRC API rate limits (README Part 3, "HMRC verification at scale")

- HMRC Developer Hub reference guide:
  https://www.tax.service.gov.uk/api-documentation/docs/reference-guide
  States that HMRC rate-limits each application, but gives no number (as read by the user,
  1 Dec 2026).
- apis.io, HMRC rate limits profile (third party, not HMRC):
  https://apis.io/rate-limits/hmrc/hmrc-rate-limits/
  Puts the default at about 3 requests per second. README treats 3/s as an approximate
  assumption, not a documented HMRC figure.
