#!/usr/bin/env bash
# Puts the saved product record (data/listings.json.gz) in place before a build.
# It lives in the GitHub release "product-data", not in git: every refresh added another 58 MB to the repo (25 Dec).
set -u
for i in 1 2 3 4 5 6; do
  err=$(gh api "repos/$GITHUB_REPOSITORY/releases/tags/product-data" --silent 2>&1) && {
    if gh release download product-data -p listings.json.gz -O data/listings.new.gz --clobber && gzip -t data/listings.new.gz; then
      mv data/listings.new.gz data/listings.json.gz; echo "product record: from the release"; exit 0
    fi; }
  case "$err" in *"HTTP 404"*)
    if [ -s data/listings.json.gz ]; then echo "product record: no release yet, using the copy in the repo"; exit 0; fi;; esac
  sleep 20
done
echo "Could not get the saved product record; stopping so an old or empty site is not published." >&2
exit 1
