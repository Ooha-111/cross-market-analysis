.PHONY: install etl run test docker

install:
	pip install -r requirements-dev.txt

etl:
	python -m cross_market.pipeline

run:
	streamlit run app.py

test:
	pytest -q

docker:
	docker compose up --build
