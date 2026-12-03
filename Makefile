IMAGE := yubi-bond-engine

.PHONY: run test build serve

build:
	docker build -t $(IMAGE) .

run: build
	docker run --rm $(IMAGE)

test: build
	docker run --rm $(IMAGE) python -m pytest -q

serve: build
	docker run --rm -p 8000:8000 $(IMAGE) python -m uvicorn src.api.main:app --host 0.0.0.0 --port 8000
