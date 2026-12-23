.PHONY: run check test eval
.venv/ready: requirements.txt
	python3 -m venv .venv
	.venv/bin/python -m pip install -r requirements.txt
	touch $@
run: .venv/ready
	.venv/bin/python app.py
check: test eval
test: .venv/ready
	MODE=replay .venv/bin/python -m unittest -v
eval: .venv/ready
	.venv/bin/python evaluate.py
