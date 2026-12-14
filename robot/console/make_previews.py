"""Seek-friendly preview copies of the episode videos, for playback in the console (2026-12-04, user: dragging the
timeline in the data view stalled).

The recorded cam_*.mp4 keep a keyframe only every ~8 s (and the head camera runs at ~8 Mbit/s), so every seek has to
decode up to 8 s of video for four cameras over Wi-Fi. A preview copy has a keyframe every 0.5 s, no B-frames, the
index at the front of the file (faststart) and a lower bitrate. Frame timestamps are copied unchanged
(-fps_mode passthrough -enc_time_base demux), so the console's shared clock (video time 0 = first captured frame) holds.

The raw recording is never touched: copies go to <episode>/preview/cam_<name>.mp4, written to a temporary name and
renamed when complete. Playback (web/playback.js) uses a preview when it exists, else the raw file.
Analysis and exports keep using the raw files.

    python make_previews.py [--all] [--only-missing]   default: participants' final and repeat takes first, then the rest
"""
import glob, json, os, subprocess, sys, time

DATA = os.path.expanduser("~/fmp_data/sessions")
FF = os.path.expanduser("~/miniforge3/envs/lerobot/bin/ffmpeg")
ARGS = ["-an", "-c:v", "libx264", "-preset", "veryfast", "-crf", "26", "-g", "15", "-keyint_min", "15",
        "-sc_threshold", "0", "-bf", "0", "-pix_fmt", "yuv420p", "-fps_mode", "passthrough", "-enc_time_base", "demux",
        "-video_track_timescale", "1000", "-movflags", "+faststart"]


def episodes():
    out = []
    for m in glob.glob(os.path.join(DATA, "*", "*", "meta.json")):
        try:
            meta = json.load(open(m))
        except (OSError, ValueError):
            continue
        key = 0 if (meta.get("final") or meta.get("repeat_of_final")) else 1
        out.append((key, os.path.dirname(m)))
    return [d for _, d in sorted(out)]


def make(ep):
    done = 0
    for src in sorted(glob.glob(os.path.join(ep, "cam_*.mp4"))):
        dst = os.path.join(ep, "preview", os.path.basename(src))
        if os.path.exists(dst) and os.path.getmtime(dst) >= os.path.getmtime(src):
            continue
        os.makedirs(os.path.dirname(dst), exist_ok=True)
        tmp = dst + ".part.mp4"
        r = subprocess.run(["nice", "-n", "19", FF, "-y", "-v", "error", "-i", src, *ARGS, tmp])
        if r.returncode == 0:
            os.replace(tmp, dst); done += 1
        else:
            if os.path.exists(tmp):
                os.remove(tmp)
            print(f"failed: {src}", flush=True)
    return done


if __name__ == "__main__":
    t = time.time()
    eps = episodes()
    for i, ep in enumerate(eps, 1):
        n = make(ep)
        print(f"[{i}/{len(eps)}] {os.path.relpath(ep, DATA)}: {n} new", flush=True)
    print(f"ALLDONE {time.time() - t:.0f} s", flush=True)
