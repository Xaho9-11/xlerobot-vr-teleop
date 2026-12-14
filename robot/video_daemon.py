"""Head-camera video for the reachy-vr-quest Quest app, pretending to be the Reachy Mini daemon's
GStreamer WebRTC producer.

The Quest app (Assets/Scripts/Runtime/Transport/WebRTCClient.cs) speaks the gst-plugins-rs
webrtcsink signalling protocol over plain ws://<host>:8443:
  server -> {"type":"welcome","peerId"}         client -> setPeerStatus(listener), list
  server -> {"type":"list","producers":[{id, meta:{name:"reachymini"}}]}
  client -> {"type":"startSession","peerId":<producer>}   server -> {"type":"sessionStarted",...}
  server -> {"type":"peer","sessionId","sdp":{"type":"offer",...}}   (the PRODUCER makes the offer)
  client -> {"type":"peer","sessionId","sdp":{"type":"answer",...}} and trickled {"ice":{...}}
This one process is both the signalling server and the producer (aiortc), so no GStreamer is needed.
The camera is opened once and shared (MediaRelay); H.264 is preferred so the Quest can decode in hardware.

Usage (via video_daemon.sh): video_daemon.py [--device PATH] [--size 1280x720] [--fps 30] [--port 8443]
"""
import argparse
import asyncio
import json
import os
import threading
import time
import uuid

import websockets
from aiortc import RTCPeerConnection, RTCSessionDescription
from aiortc.codecs import h264
from aiortc.contrib.media import MediaPlayer, MediaRelay
from aiortc.rtcrtpsender import RTCRtpSender
from aiortc.sdp import candidate_from_sdp

PRODUCER_ID = "xlerobot-head-camera"
PRODUCER_META = {"name": "reachymini"}  # the Quest app selects the producer by this name


def log(*a):
    print(time.strftime("%H:%M:%S"), *a, flush=True)


class StreamStats:
    """2026-11-30 (user: the picture stutters and lags while the head turns; capture stays at 30 fps, so the cause
    is after the camera): per-interval numbers of the streaming path - frames composed, compose and H.264 encode
    times, encoded bytes, keyframes, encoder re-creations (aiortc rebuilds libx264 whenever the receiver's bitrate
    estimate moves by > 10 %, which costs a keyframe), and the target bitrate. Logged every 2 s per session together
    with the receiver's RTCP report (round trip, loss)."""

    def __init__(self):
        self.lock = threading.Lock()
        self.reset()

    def reset(self):
        self.frames, self.compose_ms, self.enc_ms, self.bytes = 0, [], [], 0
        self.keyframes = self.recreated = self.keyreq = 0
        self.head_age_ms = []

    def snap(self):
        with self.lock:
            s = dict(frames=self.frames, compose_ms=self.compose_ms, enc_ms=self.enc_ms, bytes=self.bytes,
                     keyframes=self.keyframes, recreated=self.recreated, keyreq=self.keyreq, head_age_ms=self.head_age_ms)
            self.reset()
        return s


STATS = StreamStats()
_orig_encode_frame = h264.H264Encoder._encode_frame


# per-stream bitrate caps (2026-12-07: three streams at up to 5 Mbps each reached ~15 Mbps with packet loss on the
# Wi-Fi): head view up to 4 Mbps, each wrist view up to 1.2 Mbps
HEAD_MAX_BPS, WRIST_MAX_BPS = 4_000_000, 1_200_000


def _measured_encode_frame(self, frame, force_keyframe):
    cap = HEAD_MAX_BPS if frame.width >= 1000 else WRIST_MAX_BPS
    if self.target_bitrate > cap:
        self.target_bitrate = cap
    # aiortc rebuilds libx264 (and sends a keyframe) whenever the target moves > 10 % from the running bitrate;
    # small REMB swings did that every few seconds: ignore changes under 40 %
    if self.codec is not None and self.codec.bit_rate and             abs(self.target_bitrate - self.codec.bit_rate) / self.codec.bit_rate < 0.4:
        self.target_bitrate = self.codec.bit_rate
    before = self.codec
    t0 = time.perf_counter()
    out = list(_orig_encode_frame(self, frame, force_keyframe))
    ms = (time.perf_counter() - t0) * 1000
    with STATS.lock:
        STATS.enc_ms.append(ms)
        STATS.bytes += sum(len(x) for x in out)
        STATS.keyreq += bool(force_keyframe)
        STATS.recreated += self.codec is not before
        # IDR NAL (type 5) in the Annex-B output = a keyframe
        STATS.keyframes += any(len(x) > 0 and (x[0] & 0x1F) == 5 for x in out)
    yield from out


h264.H264Encoder._encode_frame = _measured_encode_frame


class LatestFrameCamera:
    """OpenCV capture thread that keeps only the newest frame (no queue, so no added latency).
    Self-healing (2026-11-13: during teleop the left wrist camera dropped off USB and came back, and the head camera
    stopped delivering; both stayed black until the daemon was restarted): when no frame has arrived for STALL_S,
    the device is closed and reopened by its by-path link (which follows a re-enumerated device), retried every
    STALL_S until frames come back. The recording sink stays attached, so a recording continues on its own; the
    gap shows in cam_<name>.csv."""
    STALL_S = 2.0

    def __init__(self, device, width, height, fps, name=""):
        import threading
        self.device, self.width, self.height, self.fps, self.name = device, width, height, fps, name or device
        self.reopens = 0
        self.cap = self._open()
        self.frame, self.stamp, self.ok = None, 0.0, self.cap.isOpened()
        self.sink = None  # recording: called with (frame, wall time) for EVERY captured frame
        if not self.ok:  # 2026-10-20: a silent failure here just streamed black frames
            import os
            denied = os.path.exists(device) and not os.access(os.path.realpath(device), os.R_OK | os.W_OK)
            why = ("permission denied (user not in the video group and not logged in at the desktop?)"
                   if denied else "cannot open")
            log(f"CAMERA ERROR {device}: {why}")
        self._run = True
        threading.Thread(target=self._loop, daemon=True).start()

    def _open(self):
        import cv2
        cap = cv2.VideoCapture(self.device, cv2.CAP_V4L2)
        cap.set(cv2.CAP_PROP_FOURCC, cv2.VideoWriter_fourcc(*"MJPG"))
        cap.set(cv2.CAP_PROP_FRAME_WIDTH, self.width)
        cap.set(cv2.CAP_PROP_FRAME_HEIGHT, self.height)
        cap.set(cv2.CAP_PROP_FPS, self.fps)
        try:  # 2026-11-25: auto exposure at a fixed frame rate, whatever an earlier program left in the camera
            import v4l2ctl
            res = v4l2ctl.set_controls(self.device, v4l2ctl.CAMERA_DEFAULTS)
            bad = {k: v for k, v in res.items() if v not in ("ok", "not supported")}
            if bad:
                log(f"camera {self.name}: controls not set {bad}")
        except Exception as e:  # never let this stop the camera
            log(f"camera {self.name}: controls skipped ({e})")
        return cap

    def _loop(self):
        last_ok = last_try = time.perf_counter()
        while self._run:
            ok, fr = self.cap.read() if self.cap is not None else (False, None)
            now = time.perf_counter()
            if ok:
                if self.reopens and now - last_ok > self.STALL_S:
                    log(f"camera {self.name}: frames back after {now - last_ok:.1f} s")
                last_ok = now
                self.frame, self.stamp = fr, now
                sink = self.sink
                if sink:
                    sink(fr, time.time())
                continue
            time.sleep(0.01)
            if now - last_ok > self.STALL_S and now - last_try > self.STALL_S and self._run:
                last_try = now
                log(f"camera {self.name}: no frame for {now - last_ok:.1f} s, reopening {self.device}")
                try:
                    if self.cap is not None:
                        self.cap.release()
                except Exception:  # noqa: BLE001 - a vanished device may fail to close; reopen anyway
                    pass
                time.sleep(0.3)
                self.cap = self._open()
                self.ok = self.cap.isOpened()
                self.reopens += 1
                if not self.ok:
                    log(f"camera {self.name}: reopen failed (device gone?), retrying")

    def stop(self):
        self._run = False
        time.sleep(0.05)
        self.cap.release()


class CamWriter:
    """Records one camera to <dir>/cam_<name>.mp4 (H.264, full captured resolution, variable frame rate: each
    frame's pts is its capture time) plus cam_<name>.csv (frame index, wall-clock capture time) - the same clock as
    the robot core's robot.csv/events.jsonl (2026-11-10 recording). Encoding runs in its own thread; if it falls
    behind, frames are dropped and counted rather than delaying the live stream."""

    def __init__(self, directory, name, fps=30):
        import queue
        self.q = queue.Queue(maxsize=60)
        self.path = os.path.join(directory, f"cam_{name}.mp4")
        self.csv = open(os.path.join(directory, f"cam_{name}.csv"), "w")
        self.csv.write("frame,t\n")
        self.fps, self.n, self.dropped, self.t0 = fps, 0, 0, None
        self.thread = threading.Thread(target=self._run, daemon=True)
        self.thread.start()

    def put(self, frame, t):
        try:
            self.q.put_nowait((frame, t))
        except Exception:
            self.dropped += 1

    def _run(self):
        import av
        from fractions import Fraction
        container, stream, last_pts = None, None, -1
        while True:
            item = self.q.get()
            if item is None:
                break
            frame, t = item
            if container is None:
                h, w = frame.shape[:2]
                container = av.open(self.path, "w")
                stream = container.add_stream("libx264", rate=self.fps)
                stream.width, stream.height, stream.pix_fmt = w, h, "yuv420p"
                stream.codec_context.time_base = Fraction(1, 1000)
                # 2026-11-27: a keyframe every second (was x264's default 250 = 8.3 s): dragging the playback bar
                # decoded up to 8 s of four videos per seek and felt laggy; files grow by roughly 10-20 %
                stream.options = {"preset": "veryfast", "crf": "21", "g": str(int(self.fps)), "keyint_min": str(int(self.fps))}
                self.t0 = t
            # pts in ms must rise strictly: two frames read within the same millisecond (2026-11-13, scene camera
            # after a reboot) made the muxer fail with EINVAL and killed this thread, which hung rec_stop. The csv
            # keeps the true capture time; the video pts is only nudged by 1 ms when needed.
            pts = max(int(round((t - self.t0) * 1000)), last_pts + 1)
            last_pts = pts
            try:
                vf = av.VideoFrame.from_ndarray(frame, format="bgr24")
                vf.pts, vf.time_base = pts, Fraction(1, 1000)
                for p in stream.encode(vf):
                    container.mux(p)
            except Exception as exc:  # noqa: BLE001 - one bad frame must not end the recording of this camera
                self.dropped += 1
                log(f"recording {os.path.basename(self.path)}: frame skipped ({exc})")
                continue
            self.csv.write(f"{self.n},{t:.4f}\n"); self.n += 1
        if container is not None:
            for p in stream.encode():
                container.mux(p)
            container.close()
        self.csv.close()

    def close(self):
        self.q.put(None)
        self.thread.join(timeout=10)
        return dict(frames=self.n, dropped=self.dropped)


class HudOverlay:
    """Short prompts from teleop.py (/dev/shm/fmp_hud.json, user request 2026-10-21: the terminal cannot be
    read with the headset on), drawn top-centre on a dark band. Ignored when the file is older than 1.5 s
    (teleop not running). Rendered with Pillow + Noto Sans CJK (OpenCV fonts have no Chinese), re-rendered
    only when the text changes."""
    PATH = "/dev/shm/fmp_hud.json"
    FONT = "/usr/share/fonts/opentype/noto/NotoSansCJK-Regular.ttc"

    def __init__(self, size=30):
        from PIL import ImageFont
        self.font = ImageFont.truetype(self.FONT, size)
        self.lines, self.patch, self.checked = (), None, 0.0

    def _read(self):
        now = time.perf_counter()
        if now - self.checked < 0.1:
            return
        self.checked = now
        try:
            with open(self.PATH) as fh:
                data = json.load(fh)
            lines = tuple(data.get("lines", ())) if time.time() - data.get("t", 0) < 1.5 else ()
        except (OSError, ValueError):
            lines = ()
        if lines != self.lines:
            self.lines, self.patch = lines, self._render(lines) if lines else None

    def _render(self, lines):
        from PIL import Image, ImageDraw
        import numpy as np
        pad, gap = 12, 6
        boxes = [self.font.getbbox(t) for t in lines]
        w = max(b[2] for b in boxes) + 2 * pad
        lh = max(b[3] for b in boxes)
        h = len(lines) * (lh + gap) - gap + 2 * pad
        im = Image.new("RGB", (w, h), (25, 25, 25))
        d = ImageDraw.Draw(im)
        for k, t in enumerate(lines):
            d.text((pad, pad + k * (lh + gap)), t, font=self.font, fill=(255, 255, 255))
        return np.asarray(im)[:, :, ::-1].copy()  # RGB -> BGR

    def draw(self, img):
        self._read()
        p = self.patch
        if p is None:
            return
        h, w = p.shape[:2]
        H, W = img.shape[:2]
        h, w = min(h, H), min(w, W)
        x0, y0 = (W - w) // 2, int(H * 0.06)
        roi = img[y0:y0 + h, x0:x0 + w]
        roi[:] = (roi * 0.25 + p[:h, :w] * 0.75).astype(roi.dtype)


class CompositeTrack:
    """Head camera with the two wrist cameras as picture-in-picture insets (left wrist bottom-left,
    right wrist bottom-right, as seen from the robot), composed on the robot so the Quest app is unchanged
    (user request 2026-10-20). Inset width = inset_frac * head width; a stale inset (> 0.5 s) is shown grey."""

    def __init__(self, head_dev, wrist_devs, size, fps, inset_frac=0.28, scene_dev=None, scene_size="1280x720"):
        from aiortc import VideoStreamTrack
        import cv2
        import numpy as np
        self.cv2, self.np = cv2, np
        w, h = (int(v) for v in size.split("x"))
        self.w, self.h, self.fps, self.inset_frac = w, h, fps, inset_frac
        self.head = LatestFrameCamera(head_dev, w, h, fps, name="head")
        self.wrists = [LatestFrameCamera(d, 640, 480, fps, name=n) if d else None
                       for d, n in zip(wrist_devs, ("left", "right"))]
        # third-person camera (2026-11-11, DJI Pocket 3 in UVC mode): recorded only, not part of the headset image
        sw, sh = (int(v) for v in scene_size.split("x"))
        self.scene = LatestFrameCamera(scene_dev, sw, sh, fps, name="scene") if scene_dev else None
        try:
            from hud import Hud  # HUD v2 (hud.py, 2026-11-13); HudOverlay above is the old one-line version
            self.hud = Hud()
        except Exception as exc:  # no Pillow / font: video still works, prompts only in the terminal
            log("HUD disabled:", exc)
            self.hud = None
        outer = self

        class _Track(VideoStreamTrack):
            async def recv(self):
                pts, time_base = await self.next_timestamp()
                import av
                t0 = time.perf_counter()
                img = outer.compose()
                with STATS.lock:  # 2026-11-30 stream diagnostics
                    STATS.frames += 1
                    STATS.compose_ms.append((time.perf_counter() - t0) * 1000)
                    if outer.head.frame is not None:
                        STATS.head_age_ms.append((t0 - outer.head.stamp) * 1000)
                frame = av.VideoFrame.from_ndarray(img, format="bgr24")
                frame.pts, frame.time_base = pts, time_base
                return frame

        self.track = _Track()

        # 2026-12-07 (Demo Day immersive view): the three cameras as separate tracks for the new app, which lays
        # them out itself (head with the HUD drawn in; wrists 640x480 at 15 fps). New tracks per session
        # (new_split), not through MediaRelay: after a reconnect the relay kept the old reader running, which read
        # the head track twice (60 calls/s) for the rest of the day (2026-12-07 evening).
        class _FnTrack(VideoStreamTrack):
            def __init__(self, fn, fps, count=False):
                super().__init__()
                self.fn, self.fps, self.count, self.t0, self.n = fn, fps, count, None, 0

            async def recv(self):
                from fractions import Fraction
                import av
                if self.t0 is None:
                    self.t0 = time.time()
                else:
                    self.n += 1
                wait = self.t0 + self.n / self.fps - time.time()
                if wait > 0:
                    await asyncio.sleep(wait)
                t0 = time.perf_counter()
                img = self.fn()
                if self.count:
                    with STATS.lock:
                        STATS.frames += 1
                        STATS.compose_ms.append((time.perf_counter() - t0) * 1000)
                        if outer.head.frame is not None:
                            STATS.head_age_ms.append((t0 - outer.head.stamp) * 1000)
                frame = av.VideoFrame.from_ndarray(img, format="bgr24")
                frame.pts, frame.time_base = int(self.n * 90000 / self.fps), Fraction(1, 90000)
                return frame

        self._FnTrack = _FnTrack

    def new_split(self):
        F = self._FnTrack
        return dict(head=F(self.compose_head, self.fps, count=True), left=F(lambda: self.wrist_frame(0), 15),
                    right=F(lambda: self.wrist_frame(1), 15))

    def compose_head(self):
        """head camera with the HUD, no insets (split mode)"""
        base = self.head.frame
        img = self.np.zeros((self.h, self.w, 3), self.np.uint8) if base is None else base.copy()
        if img.shape[1] != self.w or img.shape[0] != self.h:
            img = self.cv2.resize(img, (self.w, self.h))
        if self.hud:
            self.hud.draw(img)
        return img

    def wrist_frame(self, k):
        cam = self.wrists[k]
        fr = None if cam is None else cam.frame
        if fr is None or time.perf_counter() - cam.stamp > 0.5:
            return self.np.full((480, 640, 3), 60, self.np.uint8)
        if fr.shape[0] != 480 or fr.shape[1] != 640:
            fr = self.cv2.resize(fr, (640, 480), interpolation=self.cv2.INTER_AREA)
        return fr

    def teleop_mode(self):
        """'teleop' while the robot core teleoperates, else its mode ('idle', ...) or 'unknown' (no HUD state).
        Uses the core's "mode" field (added 2026-12-07); older cores: inferred from the arm status lines."""
        st = self.hud.read() if self.hud else None
        if not st:
            return "unknown"
        if st.get("mode"):
            return st["mode"]
        status = st.get("status") or []
        arm_lines = any(" · " in (s.get("text") or "") for s in status if isinstance(s, dict))
        return "teleop" if arm_lines else "idle"

    def compose(self):
        cv2, np = self.cv2, self.np
        base = self.head.frame
        img = np.zeros((self.h, self.w, 3), np.uint8) if base is None else base.copy()
        if img.shape[1] != self.w or img.shape[0] != self.h:
            img = cv2.resize(img, (self.w, self.h))
        iw = int(self.w * self.inset_frac); ih = iw * 3 // 4
        m = 10
        now = time.perf_counter()
        for k, cam in enumerate(self.wrists):
            if cam is None:
                continue
            x0 = m if k == 0 else self.w - iw - m
            y0 = self.h - ih - m
            fr = cam.frame
            if fr is None or now - cam.stamp > 0.5:
                inset = np.full((ih, iw, 3), 60, np.uint8)
            else:
                inset = cv2.resize(fr, (iw, ih), interpolation=cv2.INTER_AREA)
            img[y0:y0 + ih, x0:x0 + iw] = inset
            # hairline frame and a small label in the HUD's style (2026-11-13: the 2 px white frame and Hershey
            # "L"/"R" looked crude next to the new HUD)
            cv2.rectangle(img, (x0 - 1, y0 - 1), (x0 + iw, y0 + ih), (150, 150, 150), 1)
            if self.hud:
                self.hud.inset_label(img, "左手" if k == 0 else "右手", x0, y0)
        if self.hud:
            self.hud.draw(img)
        return img

    def cameras(self):
        """name -> camera for recording (the names become cam_<name>.mp4)."""
        return {k: c for k, c in (("head", self.head), ("left", self.wrists[0]), ("right", self.wrists[1]),
                                  ("scene", self.scene)) if c is not None}

    def stop(self):
        for cam in self.cameras().values():
            cam.stop()


class Daemon:
    def __init__(self, args):
        self.args = args
        self.player = None
        self.relay = MediaRelay()
        self.sessions = {}  # session_id -> (pc, websocket)
        self.writers = {}   # recording: camera name -> CamWriter

    def ensure_composite(self):
        if self.player is None:
            self.player = CompositeTrack(self.args.device, [self.args.left_wrist, self.args.right_wrist],
                                         self.args.size, self.args.fps, self.args.inset,
                                         scene_dev=self.args.scene, scene_size=self.args.scene_size)
            log(f"composite opened: head {self.args.device} {self.args.size}, wrists L={self.args.left_wrist} "
                f"R={self.args.right_wrist} 640x480, inset {self.args.inset:.0%} of width, "
                f"scene {self.args.scene or '-'} {self.args.scene_size if self.args.scene else ''}")
        return self.player

    def video_track(self):
        if self.args.pip:  # head + wrist insets composed here (one video track to the app)
            return self.relay.subscribe(self.ensure_composite().track, buffered=False)
        if self.player is None:
            w, h = self.args.size.split("x")
            self.player = MediaPlayer(self.args.device, format="v4l2", options={
                "video_size": f"{w}x{h}", "framerate": str(self.args.fps), "input_format": "mjpeg"})
            log(f"camera opened: {self.args.device} {self.args.size}@{self.args.fps} MJPEG")
        return self.relay.subscribe(self.player.video, buffered=False)

    async def send(self, ws, msg):
        await ws.send(json.dumps(msg))

    async def start_session(self, ws, split=False):
        sid = str(uuid.uuid4())
        await self.send(ws, {"type": "sessionStarted", "peerId": PRODUCER_ID, "sessionId": sid})
        pc = RTCPeerConnection()
        self.sessions[sid] = (pc, ws)

        @pc.on("connectionstatechange")
        async def _state():
            log(f"session {sid[:8]} connection: {pc.connectionState}")
            if pc.connectionState in ("failed", "closed"):
                await self.end_session(sid)

        caps = RTCRtpSender.getCapabilities("video").codecs
        prefer = [c for c in caps if c.mimeType.lower() == "video/h264"] + \
                 [c for c in caps if c.mimeType.lower() not in ("video/h264",)]
        split = split and self.args.pip
        if split:  # 2026-12-07: head, left wrist, right wrist = mid 0, 1, 2; data channel "fmp" for the mode
            comp = self.ensure_composite()
            tracks = comp.new_split()
            for name in ("head", "left", "right"):
                tr = pc.addTransceiver(tracks[name], direction="sendonly")
                tr.setCodecPreferences(prefer)
            dc = pc.createDataChannel("fmp")
            asyncio.ensure_future(self.mode_loop(sid, dc, comp))
        else:
            transceiver = pc.addTransceiver(self.video_track(), direction="sendonly")
            transceiver.setCodecPreferences(prefer)
        await pc.setLocalDescription(await pc.createOffer())  # aiortc gathers all ICE candidates here
        await self.send(ws, {"type": "peer", "sessionId": sid,
                             "sdp": {"type": "offer", "sdp": pc.localDescription.sdp}})
        log(f"session {sid[:8]}: offer sent{' (split: head, left, right + mode channel)' if split else ''}")
        asyncio.ensure_future(self.stats_loop(sid, pc))

    async def mode_loop(self, sid, dc, comp):
        """tell the app whether the robot is teleoperating (it switches to the immersive view); on change and
        every 2 s, so a reconnecting app gets it at once"""
        last, last_t = None, 0.0
        while sid in self.sessions:
            await asyncio.sleep(0.2)
            if dc.readyState != "open":
                continue
            mode, now = comp.teleop_mode(), time.monotonic()
            if mode != last or now - last_t > 2.0:
                try:
                    dc.send(json.dumps({"type": "fmp_mode", "mode": mode}))
                except Exception as e:  # noqa: BLE001 - closing channel
                    log(f"session {sid[:8]}: mode send failed ({e})")
                    continue
                if mode != last:
                    log(f"session {sid[:8]}: mode -> {mode}")
                last, last_t = mode, now

    async def stats_loop(self, sid, pc, every=2.0):
        """2026-11-30 stream diagnostics: one line per interval while the session is connected"""
        last_sent, last_lost, last_cpu, last_t = None, None, sum(os.times()[:2]), time.perf_counter()
        STATS.snap()
        while sid in self.sessions:
            await asyncio.sleep(every)
            if pc.connectionState != "connected":
                continue
            s = STATS.snap()
            now, cpu = time.perf_counter(), sum(os.times()[:2])
            dt = now - last_t
            rtt = lost = sent = tgt = None
            try:
                for st in (await pc.getStats()).values():
                    if st.type == "remote-inbound-rtp":
                        rtt, lost = st.roundTripTime, st.packetsLost
                    elif st.type == "outbound-rtp":
                        sent = st.packetsSent
                for tr in pc.getTransceivers():
                    enc = getattr(tr.sender, "_RTCRtpSender__encoder", None)
                    if enc is not None and hasattr(enc, "target_bitrate"):
                        tgt = enc.target_bitrate
            except Exception as e:  # noqa: BLE001 - diagnostics only
                log(f"stats {sid[:8]}: {e}")
            loss = (None if sent is None or lost is None or last_sent is None or sent == last_sent
                    else 100.0 * (lost - last_lost) / (sent - last_sent))
            mx = lambda v: max(v) if v else 0.0
            av_ = lambda v: sum(v) / len(v) if v else 0.0
            log(f"stats {sid[:8]}: out {s['frames'] / dt:4.1f} fps | compose {av_(s['compose_ms']):4.1f}/"
                f"{mx(s['compose_ms']):4.1f} ms | encode {av_(s['enc_ms']):4.1f}/{mx(s['enc_ms']):5.1f} ms | "
                f"{s['bytes'] * 8 / dt / 1e6:4.2f} Mbps (target {tgt / 1e6 if tgt else 0:.2f}) | key {s['keyframes']} "
                f"(asked {s['keyreq']}) | encoder rebuilt {s['recreated']} | head frame age {av_(s['head_age_ms']):3.0f}/"
                f"{mx(s['head_age_ms']):3.0f} ms | rtt {rtt * 1000 if rtt is not None else float('nan'):4.0f} ms | "
                f"loss {loss if loss is not None else float('nan'):4.1f} % | cpu {(cpu - last_cpu) / dt * 100:3.0f} %")
            last_sent, last_lost, last_cpu, last_t = sent, lost, cpu, now

    async def end_session(self, sid):
        entry = self.sessions.pop(sid, None)
        if entry:
            await entry[0].close()
            log(f"session {sid[:8]} closed")
        if not self.sessions and self.player is not None and self.args.close_camera_when_idle and not self.writers:
            (self.player.stop() if self.args.pip else self.player.video.stop())
            self.player = None
            log("camera released (no sessions)")

    async def on_peer(self, msg):
        sid = msg.get("sessionId")
        if sid not in self.sessions:
            return
        pc = self.sessions[sid][0]
        if "sdp" in msg and msg["sdp"].get("type") == "answer":
            await pc.setRemoteDescription(RTCSessionDescription(sdp=msg["sdp"]["sdp"], type="answer"))
            codec = [l for l in msg["sdp"]["sdp"].splitlines() if l.startswith("a=rtpmap:")][:1]
            log(f"session {sid[:8]}: answer received {codec}")
        elif "ice" in msg:
            ice = msg["ice"]
            cand_str = (ice.get("candidate") or "").strip()
            if not cand_str:
                return
            if cand_str.startswith("candidate:"):
                cand_str = cand_str[len("candidate:"):]
            cand = candidate_from_sdp(cand_str)
            cand.sdpMid = ice.get("sdpMid")
            cand.sdpMLineIndex = ice.get("sdpMLineIndex", 0)
            await pc.addIceCandidate(cand)

    async def handle(self, ws):
        peer_id = str(uuid.uuid4())
        log(f"client connected {ws.remote_address[0]} as {peer_id[:8]}")
        await self.send(ws, {"type": "welcome", "peerId": peer_id})
        try:
            async for raw in ws:
                try:
                    msg = json.loads(raw)
                except ValueError:
                    continue
                t = msg.get("type")
                if t == "setPeerStatus":
                    log(f"{peer_id[:8]} roles={msg.get('roles')} meta={msg.get('meta')}")
                elif t == "list":
                    await self.send(ws, {"type": "list",
                                         "producers": [{"id": PRODUCER_ID, "meta": PRODUCER_META}]})
                elif t == "startSession":
                    if msg.get("peerId") == PRODUCER_ID:
                        await self.start_session(ws, split=bool(msg.get("fmp_split")))
                elif t == "peer":
                    await self.on_peer(msg)
                elif t == "endSession":
                    await self.end_session(msg.get("sessionId"))
        finally:
            for sid, (_, w) in list(self.sessions.items()):
                if w is ws:
                    await self.end_session(sid)
            log(f"client {peer_id[:8]} disconnected")

    async def control(self, ws):
        """local recording channel for the robot core (127.0.0.1:8771): {"cmd":"rec_start","dir":...} /
        {"cmd":"rec_stop"}; answers with the cameras recorded and frame counts."""
        async for raw in ws:
            try:
                m = json.loads(raw)
                if m.get("cmd") == "rec_start":
                    if self.writers:
                        await self.stop_recording()
                    if not self.args.pip:
                        raise RuntimeError("recording needs the composite (pip) mode")
                    comp = self.ensure_composite()
                    for name, cam in comp.cameras().items():
                        if cam.ok:
                            self.writers[name] = w = CamWriter(m["dir"], name, self.args.fps)
                            cam.sink = w.put
                    log(f"recording {sorted(self.writers)} -> {m['dir']}")
                    await ws.send(json.dumps(dict(ok=True, cams=sorted(self.writers))))
                elif m.get("cmd") == "rec_stop":
                    await ws.send(json.dumps(dict(ok=True, stats=await self.stop_recording())))
                elif m.get("cmd") == "status":
                    await ws.send(json.dumps(dict(ok=True, recording=sorted(self.writers))))
            except Exception as exc:
                log("control error:", exc)
                await ws.send(json.dumps(dict(ok=False, error=str(exc))))

    async def stop_recording(self):
        comp, stats = self.player, {}
        if comp is not None and self.args.pip:
            for cam in comp.cameras().values():
                cam.sink = None
        for name, w in self.writers.items():
            stats[name] = await asyncio.get_running_loop().run_in_executor(None, w.close)
        self.writers = {}
        log("recording stopped", stats)
        return stats

    async def run(self):
        await websockets.serve(self.control, "127.0.0.1", 8771)
        async with websockets.serve(self.handle, "0.0.0.0", self.args.port):
            log(f"signalling on ws://0.0.0.0:{self.args.port}  producer '{PRODUCER_META['name']}'  "
                f"camera {self.args.device}  H.264 start {h264.DEFAULT_BITRATE / 1e6:.1f} Mbps, "
                f"max {h264.MAX_BITRATE / 1e6:.1f} Mbps")
            await asyncio.Future()


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("--device", required=True)
    ap.add_argument("--size", default="1280x720")
    ap.add_argument("--fps", type=int, default=30)
    ap.add_argument("--port", type=int, default=8443)
    ap.add_argument("--bitrate", type=float, default=2.5, help="H.264 start bitrate, Mbps")
    ap.add_argument("--max-bitrate", type=float, default=5.0, help="H.264 max bitrate, Mbps")
    ap.add_argument("--close-camera-when-idle", action="store_true")
    ap.add_argument("--no-pip", dest="pip", action="store_false", help="head camera only (MediaPlayer path)")
    ap.add_argument("--left-wrist", default=None, help="left wrist camera device (bottom-left inset)")
    ap.add_argument("--right-wrist", default=None, help="right wrist camera device (bottom-right inset)")
    ap.add_argument("--inset", type=float, default=0.28, help="inset width as a fraction of the head image width")
    ap.add_argument("--scene", default=None, help="third-person camera device (recorded as cam_scene, not streamed)")
    ap.add_argument("--scene-size", default="1280x720")
    args = ap.parse_args()
    h264.DEFAULT_BITRATE = int(args.bitrate * 1e6)  # module constants read when an encoder is created
    h264.MAX_BITRATE = int(args.max_bitrate * 1e6)
    try:
        asyncio.run(Daemon(args).run())
    except KeyboardInterrupt:
        log("stopped")


if __name__ == "__main__":
    main()
