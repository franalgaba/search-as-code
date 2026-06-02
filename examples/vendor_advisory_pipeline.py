templates = [
    "site:mozilla.org/en-US/security/advisories CVE Fixed in Impact high",
    "site:jenkins.io/security/advisory CVE Severity High Fix",
    "site:chromereleases.googleblog.com High CVE Stable channel has been updated",
]

hits_by_query = sdk.search.web_many(templates, limit_per_query=5, concurrency=4)
hits = [hit for group in hits_by_query for hit in group]
official_hits = sdk.filter.domains(
    hits,
    include=["mozilla.org", "jenkins.io", "googleblog.com"],
)

ranked = sdk.rank.lexical(
    "CVE high severity fixed advisory version",
    sdk.filter.unique_urls(official_hits),
)

result = {
    "count": len(ranked),
    "context": sdk.render.markdown(ranked[:10], max_chars=6000),
}

