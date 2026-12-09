#!/usr/bin/env python3
"""Hardware-free smoke test of the installed compositor and WDP backend (protocol/wdp.h)."""
import mmap
import os
from pathlib import Path
import signal
import socket
import struct
import subprocess
import tempfile
import time

HEADER = struct.Struct("<II")
FRAME = struct.Struct("<5IQ96sI")
RECT = struct.Struct("<4i")


def smoke(root, transport):
    runtime = root / "r"
    runtime.mkdir(mode=0o700)
    address = str(root / "display")
    token = os.urandom(32)
    env = {k: v for k, v in os.environ.items() if not k.startswith(("WOMARCHY_", "AQ_"))}
    for name in ("WAYLAND_DISPLAY", "DISPLAY", "HYPRLAND_INSTANCE_SIGNATURE", "GALLIUM_DRIVER"):
        env.pop(name, None)
    env.update(XDG_RUNTIME_DIR=str(runtime), XDG_CONFIG_HOME=str(root), XDG_CACHE_HOME=str(root),
               HYPRLAND_BACKEND="wsl", WOMARCHY_LISTEN_UNIX=address, WOMARCHY_TOKEN=token.hex(),
               WOMARCHY_MONITORS="1:0:0:640:480:60000:1000:1:smoke", LIBGL_ALWAYS_SOFTWARE="1")
    shm = root / "shm"
    if transport == 2:
        shm.mkdir(mode=0o700)
        env["WOMARCHY_SHM_DIR"] = str(shm)
    config = root / "hyprland.lua"
    config.write_text('hl.monitor({output="WSL-1", mode="640x480@60", position="0x0", scale=1})\n'
                      'hl.config({misc={disable_hyprland_logo=true, disable_splash_rendering=true, '
                      'background_color="rgb(aa5522)"}})\n')
    log_path = root / "log"
    with log_path.open("w") as log, socket.socket(socket.AF_UNIX, socket.SOCK_STREAM) as sock:
        proc = subprocess.Popen(["Hyprland", "--config", str(config)], env=env, stdout=log,
                                stderr=subprocess.STDOUT, start_new_session=True)
        try:
            deadline = time.monotonic() + 25
            while not Path(address).is_socket():
                assert proc.poll() is None, "compositor exited before opening the WSL backend socket"
                assert time.monotonic() < deadline, "WSL backend socket never appeared"
                time.sleep(0.05)
            sock.settimeout(10)
            sock.connect(address)
            with sock.makefile("rb") as stream:
                hello = struct.pack("<I16sI", 2, token[:16], 1 << transport)
                sock.sendall(HEADER.pack(1, len(hello)) + hello)
                kind, size = HEADER.unpack(stream.read(HEADER.size))
                assert (kind, size) == (100, 64), "expected WDP_WELCOME"
                assert stream.read(size) == struct.pack("<2I40x16s", 2, transport, token[16:])
                while time.monotonic() < deadline:
                    kind, size = HEADER.unpack(stream.read(HEADER.size))
                    assert size < 4 << 20, "unexpected WDP payload size"
                    data = stream.read(size)
                    if kind != 103:
                        continue
                    output, width, height, stride, fmt, seq, buffer, rects = FRAME.unpack_from(data)
                    assert (output, width, height, fmt) == (1, 640, 480, int.from_bytes(b"XR24", "little"))
                    assert rects <= 64
                    rect_end = FRAME.size + rects * RECT.size
                    pixel_bytes = 0
                    sample = None
                    for x, y, w, h in RECT.iter_unpack(data[FRAME.size:rect_end]):
                        assert 0 <= x < x + w <= width and 0 <= y < y + h <= height
                        if x <= 320 < x + w and y <= 240 < y + h:
                            sample = rect_end + pixel_bytes + ((240 - y) * w + 320 - x) * 4
                        pixel_bytes += w * h * 4
                    assert len(data) == rect_end + (pixel_bytes if transport == 1 else 0)
                    if sample is not None:
                        if transport == 2:
                            name = buffer.rstrip(b"\0").decode("ascii")
                            assert name and Path(name).name == name and name not in (".", "..")
                            assert stride >= width * 4
                            with (shm / name).open("rb") as backing, mmap.mmap(backing.fileno(), 0, access=mmap.ACCESS_READ) as shared:
                                assert len(shared) >= stride * height
                                start = 240 * stride + 320 * 4
                                pixel = shared[start:start + 3]
                        else:
                            pixel = data[sample:sample + 3]
                        assert any(pixel), "rendered frame is black at the center of the colored background"
                    done = struct.pack("<IIQQ", output, 0, seq, 0)
                    sock.sendall(HEADER.pack(3, len(done)) + done)
                    if sample is not None:
                        break
                else:
                    raise AssertionError("compositor did not deliver a rendered frame")
                sock.sendall(HEADER.pack(20, 4) + struct.pack("<I", 0))
                assert proc.wait(timeout=10) == 0, "compositor did not exit cleanly"
        except Exception:
            print(log_path.read_text(errors="replace"))
            raise
        finally:
            if proc.poll() is None:
                os.killpg(proc.pid, signal.SIGKILL)
                proc.wait()
    name = "inline" if transport == 1 else "shared file"
    print(f"WSL compositor: authenticated, rendered a frame via {name}, and exited cleanly")


if __name__ == "__main__":
    if os.geteuid() == 0:
        raise SystemExit("Run the compositor smoke test as a non-root user")
    for transport in (1, 2):
        with tempfile.TemporaryDirectory(prefix="wsm-", dir="/tmp") as tmp:
            smoke(Path(tmp), transport)
