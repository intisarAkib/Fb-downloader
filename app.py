"""
Facebook Video Downloader - single file (page + server).

Setup:
    pip install -U flask flask-cors yt-dlp
    Install FFmpeg (needed for HD merge + MP3)

Run:
    python app.py
Then open http://localhost:5000 in your browser.
"""
import os
import shutil
import tempfile
from urllib.parse import urlparse

import yt_dlp
from flask import Flask, Response, jsonify, request, send_file, after_this_request
from flask_cors import CORS

app = Flask(__name__)
CORS(app)

ALLOWED_HOSTS = ("facebook.com", "fb.watch", "fb.com")

# ---------------------------------------------------------------------------
# The web page (same design and behavior as index.html)
# ---------------------------------------------------------------------------
INDEX_HTML = r"""<!DOCTYPE html>
<html lang="en">
<head>
<meta charset="UTF-8">
<meta name="viewport" content="width=device-width, initial-scale=1, viewport-fit=cover">
<title>Facebook Video Downloader – HD MP4 & MP3</title>
<meta name="description" content="Download Facebook videos, reels and stories in HD MP4 or MP3.">
<style>
  :root {
    --bg: #f4f6fb; --card: #ffffff; --text: #14181f; --muted: #5d6675;
    --border: #d9dee8; --accent: #1877f2; --accent-text: #ffffff; --err: #c62828; --ok: #1b7f3b;
  }
  @media (prefers-color-scheme: dark) {
    :root {
      --bg: #0f1115; --card: #181b21; --text: #eef1f6; --muted: #98a2b3;
      --border: #2a2f39; --accent: #3b8cff; --accent-text: #ffffff; --err: #ff6b6b; --ok: #4cd37b;
    }
  }
  * { box-sizing: border-box; }
  body {
    margin: 0; background: var(--bg); color: var(--text);
    font-family: system-ui, -apple-system, "Segoe UI", Roboto, sans-serif;
    min-height: 100vh; display: flex; align-items: center; justify-content: center;
    padding: 20px;
  }
  .card {
    width: 100%; max-width: 560px; background: var(--card);
    border: 1px solid var(--border); border-radius: 18px; padding: 26px;
    box-shadow: 0 8px 30px rgba(0,0,0,.08);
  }
  h1 { font-size: 1.5rem; margin: 0 0 6px; }
  p.sub { margin: 0 0 20px; color: var(--muted); font-size: .95rem; }
  input[type=url] {
    width: 100%; padding: 14px; font-size: 1rem; color: var(--text);
    background: var(--bg); border: 1px solid var(--border); border-radius: 12px; outline: none;
  }
  input[type=url]:focus { border-color: var(--accent); }
  .formats { display: flex; gap: 10px; margin: 14px 0; }
  .formats label {
    flex: 1; text-align: center; padding: 12px; border: 1px solid var(--border);
    border-radius: 12px; cursor: pointer; font-weight: 600; background: var(--bg);
  }
  .formats input { display: none; }
  .formats input:checked + span { color: var(--accent); }
  .formats label:has(input:checked) { border-color: var(--accent); box-shadow: 0 0 0 1px var(--accent) inset; }
  .formats small { display: block; font-weight: 400; color: var(--muted); margin-top: 2px; }
  button {
    width: 100%; padding: 14px; font-size: 1rem; font-weight: 700; border: 0; border-radius: 12px;
    background: var(--accent); color: var(--accent-text); cursor: pointer;
  }
  button:disabled { opacity: .6; cursor: wait; }
  #status { margin-top: 14px; font-size: .92rem; min-height: 1.3em; }
  .err { color: var(--err); } .ok { color: var(--ok); } .muted { color: var(--muted); }
  #preview { display: none; gap: 12px; align-items: center; margin-top: 14px; padding: 10px;
    border: 1px solid var(--border); border-radius: 12px; }
  #preview img { width: 96px; height: 64px; object-fit: cover; border-radius: 8px; background: var(--border); }
  #preview .t { font-weight: 600; font-size: .92rem; overflow: hidden; display: -webkit-box;
    -webkit-line-clamp: 2; -webkit-box-orient: vertical; }
  footer { margin-top: 18px; font-size: .78rem; color: var(--muted); line-height: 1.5; }
</style>
</head>
<body>
<main class="card">
  <h1>Facebook Video Downloader</h1>
  <p class="sub">Paste a Facebook video, reel, watch or story link. Get HD MP4 or MP3.</p>

  <input id="url" type="url" placeholder="https://www.facebook.com/..." autocomplete="off" inputmode="url">

  <div class="formats">
    <label><input type="radio" name="fmt" value="mp4" checked><span>MP4 <small>Best quality video</small></span></label>
    <label><input type="radio" name="fmt" value="mp3"><span>MP3 <small>Audio only</small></span></label>
  </div>

  <button id="go">Download</button>
  <div id="status" class="muted"></div>

  <div id="preview">
    <img id="thumb" alt="">
    <div class="t" id="title"></div>
  </div>

  <footer>
    Only download content you own or have permission to use. Respect Facebook's terms and creators' copyright.
  </footer>
</main>

<script>
  // Empty = same site as this page (server.py serves this page too).
  // Only set a full address (no trailing slash) if the page is hosted separately from server.py.
  const API_BASE = "";

  const $ = (id) => document.getElementById(id);
  const urlEl = $("url"), goEl = $("go"), statusEl = $("status");

  function setStatus(msg, cls = "muted") { statusEl.className = cls; statusEl.textContent = msg; }

  async function loadInfo(url) {
    try {
      const r = await fetch(`${API_BASE}/api/info?url=${encodeURIComponent(url)}`);
      if (!r.ok) return;
      const d = await r.json();
      $("title").textContent = d.title || "Video found";
      if (d.thumbnail) $("thumb").src = d.thumbnail;
      $("preview").style.display = "flex";
    } catch (e) { /* preview is optional */ }
  }

  urlEl.addEventListener("change", () => {
    $("preview").style.display = "none";
    const v = urlEl.value.trim();
    if (v) loadInfo(v);
  });

  goEl.addEventListener("click", async () => {
    const url = urlEl.value.trim();
    const fmt = document.querySelector("input[name=fmt]:checked").value;
    if (!/^https?:\/\//i.test(url)) { setStatus("Please paste a valid link.", "err"); return; }

    goEl.disabled = true;
    setStatus("Preparing your file… this can take a minute for long videos.");
    try {
      const r = await fetch(`${API_BASE}/api/download?url=${encodeURIComponent(url)}&format=${fmt}`);
      if (!r.ok) {
        let msg = "Download failed.";
        try { msg = (await r.json()).error || msg; } catch (e) {}
        throw new Error(msg);
      }
      const blob = await r.blob();
      const cd = r.headers.get("Content-Disposition") || "";
      const m = cd.match(/filename\*?=(?:UTF-8'')?"?([^";]+)"?/i);
      const name = m ? decodeURIComponent(m[1]) : `facebook-video.${fmt}`;

      const a = document.createElement("a");
      a.href = URL.createObjectURL(blob);
      a.download = name;
      document.body.appendChild(a); a.click(); a.remove();
      setTimeout(() => URL.revokeObjectURL(a.href), 10000);
      setStatus("Done! Your download has started.", "ok");
    } catch (e) {
      setStatus(e.message || "Something went wrong.", "err");
    } finally {
      goEl.disabled = false;
    }
  });
</script>
</body>
</html>
"""


def is_facebook(url: str) -> bool:
    host = (urlparse(url).hostname or "").lower()
    return any(host == d or host.endswith("." + d) for d in ALLOWED_HOSTS)


def base_opts():
    opts = {"quiet": True, "noplaylist": True, "retries": 5}
    # Optional: for stories / private content you can access, put a cookies.txt next to this file.
    if os.path.exists("cookies.txt"):
        opts["cookiefile"] = "cookies.txt"
    return opts


@app.get("/")
def home():
    return Response(INDEX_HTML, mimetype="text/html")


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
