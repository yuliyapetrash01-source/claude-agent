.PHONY: install run once tools joke test clean

install:
	python3 -m pip install -r requirements.txt

run:
	python3 agent.py

once:
	python3 agent.py --once "$(Q)"

tools:
	python3 agent.py --list-tools

joke:
	python3 agent.py --joke

test:
	python3 -m unittest -v

clean:
	rm -rf __pycache__ .pytest_cache
