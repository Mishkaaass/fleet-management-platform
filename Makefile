.PHONY: test demo up
PYTHON ?= .venv/bin/python

test:
	go vet ./...
	go test -race ./...
	$(PYTHON) -m unittest discover -s tests -v

demo:
	$(PYTHON) scripts/lab.py demo

up:
	$(PYTHON) scripts/lab.py up
