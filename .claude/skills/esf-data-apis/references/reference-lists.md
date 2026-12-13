# Code lists

- **UN M49** (unstats.un.org/unsd/methodology/m49/overview/): one HTML page, about 1.7 MB. The
  English table `#downloadTableEN` carries M49, ISO2/ISO3, region/sub-region/intermediate region,
  and LDC/LLDC/SIDS flags. It is parsed by `esf.etl.references.parse_m49_html`; that breaks
  loudly if the layout changes.
- **Comtrade Reporters.json / HS.json** (comtradeapi.un.org/files/v1/app/reference/): no key.
  HS.json includes every HS vintage's codes, so a code existing there doesn't mean it exists in a
  given year.
- **WTO `/reporters`**: economy code → iso3A, used to map WTO partners.
- All are downloaded once and cached under `data/raw/reference/`; `--refresh` re-fetches them.
