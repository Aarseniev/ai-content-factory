# The moving video design (Remotion, in motion/). Bundled once here, so each video starts at once.
FROM node:22-trixie-slim AS motion
WORKDIR /motion
COPY motion/package.json motion/package-lock.json ./
RUN npm ci --omit=dev --no-audit --no-fund
COPY motion/remotion.config.ts motion/tsconfig.json ./
COPY motion/src src
COPY motion/public public
RUN npx remotion bundle src/index.ts --log=warn

FROM python:3.14-slim
WORKDIR /srv
ENV PYTHONUNBUFFERED=1 PYTHONDONTWRITEBYTECODE=1 HOME=/tmp
# ffmpeg, the libraries the headless Chrome of Remotion needs, and a font for emoji
RUN apt-get update && apt-get install -y --no-install-recommends ffmpeg \
      libnss3 libdbus-1-3 libatk1.0-0 libgbm1 libasound2t64 libxrandr2 libxkbcommon0 libxfixes3 libxcomposite1 libxdamage1 libatk-bridge2.0-0 libpango-1.0-0 libcairo2 libcups2 \
      fonts-noto-color-emoji \
    && rm -rf /var/lib/apt/lists/* && mkdir /models
COPY --from=motion /usr/local/bin/node /usr/local/bin/node
COPY --from=motion /motion /srv/motion
RUN cd /srv/motion && node node_modules/@remotion/cli/remotion-cli.js browser ensure
ENV MOTION_DIR=/srv/motion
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
