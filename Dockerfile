FROM python:3.14-slim
WORKDIR /srv
ENV PYTHONUNBUFFERED=1 PYTHONDONTWRITEBYTECODE=1 HOME=/tmp
RUN apt-get update && apt-get install -y --no-install-recommends ffmpeg && rm -rf /var/lib/apt/lists/* && mkdir /models
# The open voice model Kokoro (Apache 2.0) in the version that also tells when each word is spoken, and its voices
ADD --checksum=sha256:c0c02b3299fd97c34ea92a98e6d41eaa1a739c8f77bf685aac34bd7b34c1132c --chmod=644 https://huggingface.co/onnx-community/Kokoro-82M-v1.0-ONNX-timestamped/resolve/dd4401a9add81ac692d20e240d22ec9dda82cc29/onnx/model_quantized.onnx /models/kokoro.onnx
ADD --checksum=sha256:bca610b8308e8d99f32e6fe4197e7ec01679264efed0cac9140fe9c29f1fbf7d --chmod=644 https://github.com/thewh1teagle/kokoro-onnx/releases/download/model-files-v1.0/voices-v1.0.bin /models/voices.bin
COPY requirements.txt .
RUN pip install --no-cache-dir -r requirements.txt
COPY studio studio
RUN useradd --uid 1000 studio && mkdir /data /clips && chown studio /data
USER studio
HEALTHCHECK --interval=30s --timeout=15s --start-period=20s CMD ["python", "-c", "import os, urllib.request as u; u.urlopen('http://127.0.0.1:' + os.environ.get('PORT', '8000') + '/healthz', timeout=12)"]
CMD ["python", "-m", "studio.app"]
