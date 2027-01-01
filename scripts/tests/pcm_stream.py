"""Integration checks for the packaged libmpv PCM callback extension."""
import argparse
import ctypes as c
import os
from pathlib import Path
import threading
import time
import unittest

from filter_history import Event, Player


READ = c.CFUNCTYPE(c.c_int64, c.c_void_p, c.c_void_p, c.c_int64)
SEEK = c.CFUNCTYPE(c.c_int64, c.c_void_p, c.c_int64)
CLOSE = c.CFUNCTYPE(None, c.c_void_p)
CANCEL = c.CFUNCTYPE(None, c.c_void_p)


class Info(c.Structure):
    _fields_ = [
        ("struct_size", c.c_uint64), ("cookie", c.c_void_p),
        ("sample_rate", c.c_int), ("channels", c.c_int), ("format", c.c_int),
        ("num_frames", c.c_int64), ("read_fn", READ), ("seek_fn", SEEK),
        ("close_fn", CLOSE), ("cancel_fn", CANCEL),
        ("reserved", c.c_uint64 * 8),
    ]


OPEN = c.CFUNCTYPE(c.c_int, c.c_void_p, c.c_char_p, c.POINTER(Info))


class Source:
    def __init__(self, *, floating=False, unknown=False, blocking=False, frames=48000 * 2):
        self.frames = frames
        self.floating = floating
        self.unknown = unknown
        self.blocking = blocking
        self.states = {}
        self.seeks = []
        self.opened = self.closed = 0
        self.started = threading.Event()
        self.cancelled = threading.Event()
        self.read = READ(self._read)
        self.seek = SEEK(self._seek)
        self.close = CLOSE(self._close)
        self.cancel = CANCEL(self._cancel)
        self.open = OPEN(self._open)

    def _open(self, _, uri, info):
        self.opened += 1
        cookie = self.opened
        self.states[cookie] = 0
        value = info.contents
        value.cookie = cookie
        value.sample_rate = 48000
        value.channels = 2
        value.format = 2 if self.floating else 1
        value.num_frames = -1 if self.unknown else self.frames
        value.read_fn = self.read
        value.seek_fn = self.seek
        value.close_fn = self.close
        value.cancel_fn = self.cancel
        return 0

    def _read(self, cookie, buffer, frames):
        self.started.set()
        if self.blocking:
            self.cancelled.wait(10)
            return -1
        position = self.states[cookie]
        count = min(frames, self.frames - position, 733)
        if count <= 0:
            return 0
        c.memset(buffer, 0, count * (8 if self.floating else 4))
        self.states[cookie] = position + count
        return count

    def _seek(self, cookie, frame):
        if not 0 <= frame <= self.frames:
            return -1
        self.states[cookie] = frame
        self.seeks.append(frame)
        return frame

    def _close(self, cookie):
        self.states.pop(cookie)
        self.closed += 1

    def _cancel(self, cookie):
        self.cancelled.set()


class PcmTests(unittest.TestCase):
    def register(self, player, source):
        self.assertEqual(LIBRARY.mpv_pcm_cb_api_version(), 1)
        self.assertEqual(LIBRARY.mpv_pcm_cb_add_ro(
            player.handle, b"pcm-test", None, source.open), 0)
        self.assertLess(LIBRARY.mpv_pcm_cb_add_ro(
            player.handle, b"pcm-test", None, source.open), 0)

    def test_known_length_formats_and_frame_seeking(self):
        for floating in (False, True):
            with self.subTest(floating=floating):
                source = Source(floating=floating, frames=48000 * 60)
                with Player(LIBRARY, "") as player:
                    self.register(player, source)
                    player.command("set", "pause", "yes")
                    player.command("loadfile", "pcm-test://generated")
                    player.restart()
                    self.assertAlmostEqual(float(player.get_property("duration")), 60, places=3)
                    player.command("seek", "47.25", "absolute+exact")
                    player.restart()
                    self.assertAlmostEqual(float(player.get_property("time-pos")), 47.25, places=2)
                    self.assertTrue(any(frame > 0 for frame in source.seeks))
                self.assertGreater(source.opened, 0)
                self.assertEqual(source.opened, source.closed)
                self.assertFalse(source.states)

    def test_short_gapless_source_waits_for_unpause(self):
        for gapless in ("weak", "yes"):
            for frames in (960, 4800):
                with self.subTest(gapless=gapless, frames=frames):
                    source = Source(frames=frames)
                    with Player(LIBRARY, "") as player:
                        self.register(player, source)
                        player.command("set", "gapless-audio", gapless)
                        player.command("set", "pause", "yes")
                        player.command("loadfile", "pcm-test://short-paused")
                        player.restart()
                        self.assertNotEqual(player.get_property("eof-reached"), "yes")
                        player.command("set", "pause", "no")
                        deadline = time.monotonic() + 5
                        while time.monotonic() < deadline:
                            player.event()
                            if player.get_property("eof-reached") == "yes":
                                break
                        else:
                            self.fail("Short PCM did not finish after unpausing")
                    self.assertEqual(source.opened, source.closed)

    def test_unknown_length_source_finishes_without_a_disk_recording(self):
        source = Source(unknown=True)
        with Player(LIBRARY, "") as player:
            self.register(player, source)
            player.command("loadfile", "pcm-test://unknown")
            player.restart()
            deadline = time.monotonic() + 8
            while time.monotonic() < deadline:
                player.event()
                if player.get_property("eof-reached") == "yes":
                    break
            else:
                self.fail("Unknown-length PCM did not reach EOF")
        self.assertEqual(source.opened, source.closed)

    def test_stop_cancels_a_blocking_renderer_before_close(self):
        source = Source(blocking=True)
        try:
            with Player(LIBRARY, "") as player:
                self.register(player, source)
                player.command_async("loadfile", "pcm-test://blocking")
                self.assertTrue(source.started.wait(5))
                player.command_async("stop")
                deadline = time.monotonic() + 5
                while time.monotonic() < deadline and not source.closed:
                    player.event()
                self.assertTrue(source.cancelled.is_set())
                self.assertEqual(source.opened, source.closed)
        finally:
            source.cancelled.set()


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("directory", type=Path)
    args = parser.parse_args()
    directory = args.directory.resolve()
    cookies = [os.add_dll_directory(str(directory))]
    LIBRARY = c.CDLL(str(directory / "libmpv-2.dll"))
    LIBRARY.mpv_create.restype = c.c_void_p
    LIBRARY.mpv_set_option_string.argtypes = [c.c_void_p, c.c_char_p, c.c_char_p]
    LIBRARY.mpv_initialize.argtypes = [c.c_void_p]
    LIBRARY.mpv_command.argtypes = [c.c_void_p, c.POINTER(c.c_char_p)]
    LIBRARY.mpv_command_async.argtypes = [c.c_void_p, c.c_uint64, c.POINTER(c.c_char_p)]
    LIBRARY.mpv_wait_event.argtypes = [c.c_void_p, c.c_double]
    LIBRARY.mpv_wait_event.restype = c.POINTER(Event)
    LIBRARY.mpv_request_log_messages.argtypes = [c.c_void_p, c.c_char_p]
    LIBRARY.mpv_get_property_string.argtypes = [c.c_void_p, c.c_char_p]
    LIBRARY.mpv_get_property_string.restype = c.c_void_p
    LIBRARY.mpv_free.argtypes = [c.c_void_p]
    LIBRARY.mpv_terminate_destroy.argtypes = [c.c_void_p]
    LIBRARY.mpv_pcm_cb_api_version.restype = c.c_ulong
    LIBRARY.mpv_pcm_cb_add_ro.argtypes = [c.c_void_p, c.c_char_p, c.c_void_p, OPEN]
    unittest.main(argv=[__file__], verbosity=2)
