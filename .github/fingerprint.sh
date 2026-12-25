#!/usr/bin/env bash
# One key for everything the site data is built from: scraper.py, data/ and the product record.
echo "key=site-data-$( (git ls-files -s scraper.py data | grep -v listings.json.gz; sha256sum data/listings.json.gz) | sha256sum | cut -c1-40)"
