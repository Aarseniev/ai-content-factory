import os
import shutil
import tempfile

os.environ.update(DATA_DIR=tempfile.mkdtemp(), OWN_CLIPS_DIR=tempfile.mkdtemp(), STUDIO_TOKEN="secret", WIDTH="270", X264_PRESET="ultrafast", ANTHROPIC_API_KEY="none", VIDEO_MAKER="ffmpeg")  # Remotion has its own tests: tests/test_motion.py and tests/motion/edges.py
if not os.environ.get("FFMPEG") and not shutil.which("ffmpeg"):
    import imageio_ffmpeg
    os.environ["FFMPEG"] = imageio_ffmpeg.get_ffmpeg_exe()
