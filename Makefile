VERSION ?= r15
RUN ?=
export RUN
.PHONY: release build test summary
release build test summary:
	@test "$(VERSION)" = r15 || { echo "Supported VERSION=r15"; exit 2; }
	python tools/r15_workflow.py $@
