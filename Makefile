export BLOOD_JOBS ?= 2

.PHONY: build test clean

build:
	blood build expac.main --release -o ./blood-expac

test: build
	blood test
	python3 tests/test_cli.py

clean:
	rm -f ./blood-expac
