.PHONY: run test docker-run bench
run:            ## one command: build the image and run the end-to-end demo
	docker build -t yubi-bond-engine . && docker run --rm yubi-bond-engine
local:          ## same demo without Docker (Python 3.12, no third-party runtime deps)
	PYTHONPATH=src python3 -m bondengine demo
test:
	PYTHONPATH=src python3 -m pytest -q
bench:
	PYTHONPATH=src python3 -m bondengine bench --n 5000 --workers 2
