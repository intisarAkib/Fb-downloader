"""
Backend for index.html.

Setup:
    pip install -U flask flask-cors yt-dlp
    Install FFmpeg (needed for HD merge + MP3)

Run:
    python server.py            # http://localhost:5000

For production use a real server, e.g.:
    pip install gunicorn && gunicorn -w 2 -t 300 -b 0.0.0.0:5000 server:app
"""
import os
import shutil
import tempfile
from urllib.parse import urlparse

import yt_dlp
from flask import Flask, jsonify, request, send_file, send_from_directory, after_this_request
from flask_cors import CORS

app = Flask(__name__)
CORS(app)  # tighten with CORS(app, origins=["https://yourdomain.com"]) in production

ALLOWED_HOSTS = ("facebook.com", "fb.watch", "fb.com")


def is_facebook(url: str) -> bool:
    host = (urlparse(url).hostname or "").lower()
    return any(host == d or host.endswith("." + d) for d in ALLOWED_HOSTS)


def base_opts():
    opts = {"quiet": True, "noplaylist": True, "retries": 5}
    # Optional: for stories / private content you can access, export a cookies.txt
    # and place it next to this file.
    if os.path.exists("cookies.txt"):
        opts["cookiefile"] = "cookies.txt"
    return opts


@app.get("/")
def home():
    return send_from_directory(os.path.dirname(os.path.abspath(__file__)), "index.html")


@app.get("/api/info")
def info():
    url = request.args.get("url", "").strip()
    if not is_facebook(url):
        return jsonify(error="Please provide a Facebook link."), 400
    try:
        with yt_dlp.YoutubeDL(base_opts()) as ydl:
            d = ydl.extract_info(url, download=False)
        return jsonify(title=d.get("title"), thumbnail=d.get("thumbnail"), duration=d.get("duration"))
    except Exception as e:
        return jsonify(error=str(e)), 400


@app.get("/api/download")
def download():
    url = request.args.get("url", "").strip()
    fmt = request.args.get("format", "mp4").lower()
    if not is_facebook(url):
        return jsonify(error="Please provide a Facebook link."), 400
    if fmt not in ("mp4", "mp3"):
        return jsonify(error="Format must be mp4 or mp3."), 400

    tmp = tempfile.mkdtemp(prefix="fbdl_")
    opts = base_opts()
    opts["outtmpl"] = os.path.join(tmp, "%(title).80s [%(id)s].%(ext)s")

    if fmt == "mp3":
        opts["format"] = "bestaudio/best"
        opts["postprocessors"] = [{
            "key": "FFmpegExtractAudio", "preferredcodec": "mp3", "preferredquality": "320",
        }]
    else:
        opts["format"] = "bestvideo*+bestaudio/best"
        opts["merge_output_format"] = "mp4"

    try:
        with yt_dlp.YoutubeDL(opts) as ydl:
            ydl.download([url])
        files = os.listdir(tmp)
        if not files:
            raise RuntimeError("No file was produced.")
        path = os.path.join(tmp, files[0])
    except Exception as e:
        shutil.rmtree(tmp, ignore_errors=True)
        return jsonify(error=f"Could not download: {e}"), 400

    @after_this_request
    def cleanup(response):
        shutil.rmtree(tmp, ignore_errors=True)
        return response

    return send_file(path, as_attachment=True, download_name=os.path.basename(path))


if __name__ == "__main__":
    app.run(host="0.0.0.0", port=int(os.environ.get("PORT", 5000)))
