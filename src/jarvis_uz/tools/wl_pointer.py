"""Mouse on wlroots compositors (Hyprland, Sway, ...): a zwlr virtual pointer. No root, no ydotool.

Coordinates are compositor layout coordinates (logical pixels); `box` is (x0, y0, x1, y1) of all outputs."""
import time

from pywayland.client import Display
from pywayland.protocol.wayland import WlSeat

from .wlproto.wlr_virtual_pointer_unstable_v1 import ZwlrVirtualPointerManagerV1

BTN = {"left": 0x110, "right": 0x111, "middle": 0x112}  # linux/input-event-codes.h


class Pointer:
    def __init__(self, box):
        self.box = box
        self.display = Display()
        self.display.connect()
        self.manager = self.seat = None
        reg = self.display.get_registry()
        reg.dispatcher["global"] = self._global
        self.display.roundtrip()
        if not self.manager:
            self.display.disconnect()
            raise RuntimeError("bu kompozitorda virtual sichqoncha (zwlr_virtual_pointer_manager_v1) yo'q")
        self.ptr = self.manager.create_virtual_pointer(self.seat)
        self.display.roundtrip()

    def _global(self, reg, name, iface, version):
        if iface == "zwlr_virtual_pointer_manager_v1":
            self.manager = reg.bind(name, ZwlrVirtualPointerManagerV1, min(version, 2))
        elif iface == "wl_seat" and self.seat is None:
            self.seat = reg.bind(name, WlSeat, 1)

    @staticmethod
    def _t():
        return int(time.monotonic() * 1000) & 0xFFFFFFFF

    def move(self, x, y):
        x0, y0, x1, y1 = self.box
        w, h = int(x1 - x0), int(y1 - y0)
        self.ptr.motion_absolute(self._t(), int(max(0, min(w - 1, x - x0))), int(max(0, min(h - 1, y - y0))), w, h)
        self.ptr.frame()
        self.display.flush()
        self.display.roundtrip()

    def click(self, x, y, button="left", double=False):
        self.move(x, y)
        time.sleep(0.05)
        for _ in range(2 if double else 1):
            for state in (1, 0):
                self.ptr.button(self._t(), BTN[button], state)
                self.ptr.frame()
                self.display.flush()
                time.sleep(0.04)
            time.sleep(0.06)
        self.display.roundtrip()

    def scroll(self, x, y, amount):
        """amount > 0 scrolls down, in wheel notches."""
        self.move(x, y)
        self.ptr.axis_source(0)
        self.ptr.axis_discrete(self._t(), 0, 15.0 * amount, int(amount))
        self.ptr.frame()
        self.display.flush()
        self.display.roundtrip()

    def close(self):
        self.ptr.destroy()
        self.display.flush()
        self.display.disconnect()
