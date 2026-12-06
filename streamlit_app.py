import os
import shutil
import tempfile
from urllib.parse import urlparse

import streamlit as st
import yt_dlp

st.set_page_config(page_title="Facebook Video Downloader", page_icon="🎬")

ALLOWED_HOSTS = ("facebook.com", "fb.watch", "fb.com")


def is_facebook(url: str) -> bool:
    host = (urlparse(url).hostname or "").lower()
    return any(host == d or host.endswith("." + d) for d in ALLOWED_HOSTS)


def base_opts():
    opts = {"quiet": True, "noplaylist": True, "retries": 5}
    # Optional: for stories / private content you can access, add a cookies.txt next to this file.
    if os.path.exists("cookies.txt"):
        opts["cookiefile"] = "cookies.txt"
    return opts


def fetch_info(url):
    with yt_dlp.YoutubeDL(base_opts()) as ydl:
        return ydl.extract_info(url, download=False)


def download(url, fmt, tmp):
    opts = base_opts()
    opts["outtmpl"] = os.path.join(tmp, "%(title).80s [%(id)s].%(ext)s")
    if fmt == "MP3":
        opts["format"] = "bestaudio/best"
        opts["postprocessors"] = [{
            "key": "FFmpegExtractAudio", "preferredcodec": "mp3", "preferredquality": "320",
        }]
    else:
        opts["format"] = "bestvideo*+bestaudio/best"
        opts["merge_output_format"] = "mp4"
    with yt_dlp.YoutubeDL(opts) as ydl:
        ydl.download([url])
    files = os.listdir(tmp)
    if not files:
        raise RuntimeError("No file was produced.")
    return os.path.join(tmp, files[0])


st.title("🎬 Facebook Video Downloader")
st.caption("Paste a Facebook video, reel, watch or story link. Get HD MP4 or MP3.")

url = st.text_input("Facebook link", placeholder="https://www.facebook.com/...").strip()
fmt = st.radio("Format", ["MP4", "MP3"], horizontal=True,
               captions=["Best quality video", "Audio only"])

if url and is_facebook(url):
    try:
        info = fetch_info(url)
        c1, c2 = st.columns([1, 2])
        if info.get("thumbnail"):
            c1.image(info["thumbnail"])
        c2.write(info.get("title") or "Video found")
    except Exception:
        pass  # preview is optional

if st.button("Download", type="primary", use_container_width=True):
    if not url or not is_facebook(url):
        st.error("Please paste a valid Facebook link.")
    else:
        tmp = tempfile.mkdtemp(prefix="fbdl_")
        try:
            with st.spinner("Preparing your file… this can take a minute for long videos."):
                path = download(url, fmt, tmp)
                with open(path, "rb") as f:
                    data = f.read()
                name = os.path.basename(path)
            st.session_state["file"] = (name, data, fmt)
            st.success("Done! Tap the button below to save it.")
        except Exception as e:
            st.session_state.pop("file", None)
            st.error(f"Could not download: {e}")
        finally:
            shutil.rmtree(tmp, ignore_errors=True)

if "file" in st.session_state:
    name, data, f = st.session_state["file"]
    st.download_button(
        f"Save {name}",
        data=data,
        file_name=name,
        mime="video/mp4" if f == "MP4" else "audio/mpeg",
        use_container_width=True,
    )

st.caption("Only download content you own or have permission to use. "
           "Respect Facebook's terms and creators' copyright.")
