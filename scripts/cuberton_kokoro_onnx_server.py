"""Minimal Kokoro-FastAPI-compatible TTS server on kokoro-onnx (CPU, no torch).

A stand-in for remsky/Kokoro-FastAPI where that server is not installed (for
example a cloud test box). Same contract the pipeline already uses:
  GET  /v1/audio/voices  -> {"voices": [...]}
  POST /v1/audio/speech  {"input", "voice", "speed", "response_format": "mp3"|"wav"}

Model files (Apache-2.0) from https://github.com/thewh1teagle/kokoro-onnx/releases
(model-files-v1.0): kokoro-v1.0.onnx and voices-v1.0.bin.

python scripts/cuberton_kokoro_onnx_server.py --model-dir /opt/kokoro --port 8880
"""

import argparse
import io
import json
import subprocess
import threading
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer


def main():
    p = argparse.ArgumentParser()
    p.add_argument("--model-dir", default="/opt/kokoro")
    p.add_argument("--host", default="127.0.0.1")
    p.add_argument("--port", type=int, default=8880)
    args = p.parse_args()

    import soundfile as sf
    from kokoro_onnx import Kokoro

    tts = Kokoro(f"{args.model_dir}/kokoro-v1.0.onnx", f"{args.model_dir}/voices-v1.0.bin")
    voices = sorted(tts.get_voices())
    lock = threading.Lock()

    class Handler(BaseHTTPRequestHandler):
        def _send(self, code, body: bytes, ctype="application/json"):
            self.send_response(code)
            self.send_header("Content-Type", ctype)
            self.send_header("Content-Length", str(len(body)))
            self.end_headers()
            self.wfile.write(body)

        def do_GET(self):
            if self.path.rstrip("/") in ("/v1/audio/voices", "/audio/voices"):
                self._send(200, json.dumps({"voices": voices}).encode())
            else:
                self._send(404, b"{}")

        def do_POST(self):
            if self.path.rstrip("/") not in ("/v1/audio/speech", "/audio/speech"):
                return self._send(404, b"{}")
            req = json.loads(self.rfile.read(int(self.headers.get("Content-Length", 0))) or b"{}")
            text, voice = req.get("input", ""), req.get("voice", "am_adam")
            speed = float(req.get("speed", 1.0))
            fmt = req.get("response_format", "mp3")
            with lock:
                samples, rate = tts.create(text, voice=voice, speed=speed, lang="en-us")
            buf = io.BytesIO()
            sf.write(buf, samples, rate, format="WAV")
            data = buf.getvalue()
            if fmt == "mp3":
                data = subprocess.run(["ffmpeg", "-v", "error", "-f", "wav", "-i", "-", "-c:a", "libmp3lame",
                                       "-b:a", "192k", "-f", "mp3", "-"], input=data, capture_output=True,
                                      check=True).stdout
                return self._send(200, data, "audio/mpeg")
            self._send(200, data, "audio/wav")

        def log_message(self, *a):
            pass

    print(f"kokoro-onnx server on http://{args.host}:{args.port}/v1 ({len(voices)} voices)", flush=True)
    ThreadingHTTPServer((args.host, args.port), Handler).serve_forever()


if __name__ == "__main__":
    main()
