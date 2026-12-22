sim:
	docker run --rm -it --name px4 -v "$(PWD)":/work rb-sim bash -c "cd /px4 && make px4_sitl gz_x500"

test:
	pytest -q

nominal:
	python src/recoverbench/batch.py --n 30
