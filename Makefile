sim:
	docker run --rm -it --name px4 rb-px4 bash -c "make px4_sitl gz_x500"

test:
	pytest -q
