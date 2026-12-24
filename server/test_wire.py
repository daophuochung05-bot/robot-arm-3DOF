"""Run the bridge against the real motion v1 C parser and scheduler over pipes."""

import json
from pathlib import Path
import select
import subprocess
import sys
import tempfile
import threading
import unittest
from concurrent.futures import ThreadPoolExecutor
from types import SimpleNamespace
from unittest.mock import patch

import serial_bridge


class PipeSerial:
    def __init__(self, executable):
        self.host = subprocess.Popen([executable], stdin=subprocess.PIPE,
                                     stdout=subprocess.PIPE, bufsize=0)
        self.commands = []
        self.moving = threading.Event()

    def reset_input_buffer(self):
        pass  # Fresh process, no boot log.

    def write(self, line):
        self.commands.append(json.loads(line)['cmd'])
        return self.host.stdin.write(line)

    def read_until(self, delimiter, size):
        output = self.host.stdout
        if not select.select([output], [], [], 0.02)[0]:
            return b''
        line = output.readline(size)
        if not line:
            raise OSError('host exited')
        if json.loads(line)['event'] == 'ack':
            self.moving.set()
        return line

    def close(self):
        self.host.stdin.close()
        self.host.wait(timeout=2)
        self.host.stdout.close()


class WireTests(unittest.TestCase):
    def test_firmware_session(self):
        firmware = Path(__file__).resolve().parents[1] / 'firmware'
        with tempfile.TemporaryDirectory() as tmp:
            executable = Path(tmp) / 'wire_host'
            subprocess.run(['cc', '-std=c11', '-Wall', '-Wextra', '-Werror',
                            '-Isrc/motion', '-Ilib/ArmMath', 'test/wire_host.c',
                            'src/motion/frame.c', 'src/motion/motion.c', 'lib/ArmMath/arm.c',
                            '-lm', '-o', executable], check=True, cwd=firmware)
            device = PipeSerial(executable)
            serial = SimpleNamespace(Serial=lambda *args, **kwargs: device)
            client = serial_bridge.Bridge('pipe')
            try:
                with patch.dict(sys.modules, serial=serial), patch.object(serial_bridge, '_BOOT_WAIT', 0):
                    self.assertEqual(client.connect()['state'], 'FAULT')
                self.assertEqual(client.execute('reset')['state'], 'UNREFERENCED')
                client.execute('zero')
                move = client.execute('move', joint=2, deg=-1.0125, speed=1.5)
                self.assertEqual(move['steps'], [0, -23, 0])
                self.assertGreaterEqual(device.commands.count('status'), 4)
                self.assertEqual(client.execute('grip', angle=90)['steps'], move['steps'])
                device.moving.clear()
                with ThreadPoolExecutor(1) as pool:
                    motion = pool.submit(client.execute, 'move', joint=1, deg=5, speed=2)
                    self.assertTrue(device.moving.wait(timeout=1))
                    self.assertEqual(client.stop()['state'], 'FAULT')
                    with self.assertRaisesRegex(RuntimeError, 'stop'):
                        motion.result(timeout=1)
                self.assertEqual(device.commands.count('hello'), 1)
                self.assertEqual(device.commands.count('stop'), 1)
                self.assertEqual(device.commands.count('move'), 2)
            finally:
                client.close()
