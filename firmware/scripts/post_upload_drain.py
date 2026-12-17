Import("env")
import time


def drain_serial_after_upload(source, target, env):
    """Drain initial ESP32 boot bytes after esptool reset so cp210x stays clean for Serial Monitor."""
    port = env.subst("$UPLOAD_PORT")
    if not port:
        return
    try:
        import serial

        ser = serial.Serial(port, 115200, timeout=0.1)
        ser.dtr = False
        ser.rts = False
        deadline = time.time() + 1.2
        while time.time() < deadline:
            ser.read(4096)
        ser.close()
    except Exception:
        pass


env.AddPostAction("upload", drain_serial_after_upload)
