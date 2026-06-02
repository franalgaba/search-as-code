.PHONY: sync test search-example pipeline-example bench-example

sync:
	uv sync

test:
	uv run python -m unittest discover -s tests

search-example:
	uv run sac --provider memory search "Python TaskGroup" --limit 1

pipeline-example:
	uv run sac --provider memory run examples/vendor_advisory_pipeline.py

bench-example:
	uv run sac-bench run --suite browsecomp --provider memory --planner template --limit 1
