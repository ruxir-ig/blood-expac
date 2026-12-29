export BLOOD_JOBS ?= 2
# Whole-program optimization saves about 5% of the CPU time, but needs LLVM's linker.
LTO ?= $(if $(shell command -v ld.lld),full,off)

.PHONY: build test clean

build:
	blood build expac.main --release --lto $(LTO) -o ./blood-expac

test: build
	blood test
	python3 tests/test_cli.py

clean:
	rm -f ./blood-expac
