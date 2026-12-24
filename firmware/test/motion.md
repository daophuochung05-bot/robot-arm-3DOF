# Motion v1: host test

From `robot-arm-pick-place/` with a C11 compiler:

```sh
cc -std=c11 -Wall -Wextra -Werror -Ifirmware/src/motion -Ifirmware/lib/ArmMath \
  firmware/test/motion_test.c firmware/src/motion/*.c firmware/lib/ArmMath/arm.c \
  -lm -o /tmp/motion-test
/tmp/motion-test
```

`motion_init` installs the fake clock, GPIO, PWM, random source and TX sink.
`motion_byte` accepts one byte at a time; `motion_tick` polls safety and
services at most one due edge. The harness uses the same C code as `pio run
-d firmware -e motion`, without Arduino, serial devices or real delays.
`pio run -d firmware` still builds only the interactive menu.

Host timing checks are not measurements of ESP32 latency, physical travel,
holding force or lost steps. P01 hardware acceptance remains outstanding.
