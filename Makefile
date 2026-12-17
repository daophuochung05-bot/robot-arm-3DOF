CORE := firmware/lib/ArmMath
.PHONY: web test
web: server/arm.so
	python3 server/app.py

test: server/arm.so
	python3 -m unittest discover -s server -v

server/arm.so: $(CORE)/arm.c $(CORE)/arm.h
	$(CC) -std=c11 -Wall -Wextra -Werror -fPIC -shared $< -o $@ -lm
