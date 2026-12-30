import queue
import unittest
from unittest.mock import Mock, patch

import rppt_app


class SerialWorkerTests(unittest.TestCase):
    def setUp(self):
        self.events = queue.Queue()
        self.worker = rppt_app.SerialWorker(self.events)

    @patch("rppt_app.serial.Serial")
    def test_probe_accepts_rppt_and_keeps_port_open(self, serial_open):
        port = Mock()
        port.readline.return_value = b"PONG RPPT\r\n"
        serial_open.return_value = port

        self.assertTrue(self.worker._probe("COM4", 115200, ("", 115200)))
        self.assertTrue(self.worker.is_connected())
        self.assertEqual(self.worker.connected_port, "COM4")
        self.assertEqual(self.events.get_nowait(), ("connected", "COM4"))
        self.assertTrue(self.worker.send("UP"))
        port.write.assert_called_with(b"UP\n")

    @patch("rppt_app.list_ports.comports")
    @patch("rppt_app.serial.Serial")
    def test_worker_discovers_a_port_automatically(self, serial_open,
                                                   list_serial_ports):
        port = Mock()
        port.readline.return_value = b"PONG RPPT\r\n"
        serial_open.return_value = port
        list_serial_ports.return_value = [Mock(device="COM7")]

        self.worker.start()
        try:
            self.assertEqual(self.events.get(timeout=1),
                             ("connected", "COM7"))
            self.assertTrue(self.worker.is_connected())
        finally:
            self.worker.stop()
            self.worker.join(timeout=1)

    @patch("rppt_app.time.monotonic", side_effect=[0, 0, 0, 0, 3])
    @patch("rppt_app.serial.Serial")
    def test_probe_rejects_other_serial_devices(self, serial_open, _clock):
        port = Mock()
        port.readline.return_value = b"PONG SOMETHING ELSE\r\n"
        serial_open.return_value = port

        self.assertFalse(self.worker._probe("COM4", 115200, ("", 115200)))
        self.assertFalse(self.worker.is_connected())
        self.assertTrue(port.close.called)
        self.assertTrue(self.events.empty())


if __name__ == "__main__":
    unittest.main()
