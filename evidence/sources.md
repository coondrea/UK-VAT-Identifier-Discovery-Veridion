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

## Companies House data licence (README Debate topic 4)

- Companies House FOI response, "Enquiry regarding Companies House Free Company Data Product":
  https://assets.publishing.service.gov.uk/media/5a7f6e7f40f0b6230268f75c/Disc_Log_362__Enquiry_regarding_Companies_House_Free_Company_Data_Product-ver0.2.pdf
  States that the free data product is not under the Open Government Licence.
- Owen Boswarva blog post (secondary source):
  https://owenboswarva.com/blog/archive/mg/20150217.htm
  Quotes Companies House saying it places no restrictions on use of the data.
- Both were provided by the user and not opened by our scripts. README says a legal check is
  needed before resale.
