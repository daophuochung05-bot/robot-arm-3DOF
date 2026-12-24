CORE := firmware/lib/ArmMath
.PHONY: web test test-motion
web: server/arm.so
	python3 server/app.py

test: server/arm.so test-motion
	python3 -m unittest discover -s server -v

test-motion:
	$(CC) -std=c11 -Wall -Wextra -Werror -Ifirmware/src/motion -I$(CORE) firmware/test/motion_test.c firmware/src/motion/*.c $(CORE)/arm.c -lm -o server/motion-test
	./server/motion-test

server/arm.so: $(CORE)/arm.c $(CORE)/arm.h
	$(CC) -std=c11 -Wall -Wextra -Werror -fPIC -shared $< -o $@ -lm
