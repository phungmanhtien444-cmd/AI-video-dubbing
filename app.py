import streamlit as st
import subprocess, asyncio, wave, edge_tts, imageio_ffmpeg
import numpy as np
from faster_whisper import WhisperModel
from transformers import pipeline

st.set_page_config(page_title="AI Video Dubbing", layout="wide")
st.title("🎬 AI Dịch & Lồng Tiếng Video Tự Động")

@st.cache_resource
def load_ai():
    w = WhisperModel("tiny", device="cpu", compute_type="int8")
    t_zh = pipeline("translation", model="Helsinki-NLP/opus-mt-zh-vi")
    t_en = pipeline("translation", model="Helsinki-NLP/opus-mt-en-vi")
    return w, t_zh, t_en

m, tr_zh, tr_en = load_ai()

async def tts(t, v, o):
    await edge_tts.Communicate(t, v).save(o)

def r_wav(p):
    with wave.open(p, "rb") as w:
        return np.frombuffer(w.readframes(w.getnframes()), dtype=np.int16).astype(np.float32) / 32768.0

c1, c2 = st.columns(2)
with c1:
    up = st.file_uploader("1. Tải video (MP4, MOV, AVI)", type=["mp4", "mov", "avi"])
    lg = st.selectbox("Ngôn ngữ gốc:", ["Tiếng Trung", "Tiếng Anh"])
    vo = st.radio("Giọng đọc:", ["Nữ (Hoài My)", "Nam (Nam Minh)"])
    go = st.button("🚀 Dịch & Lồng tiếng", type="primary", use_container_width=True)

with c2:
    st.subheader("2. Kết quả")
    if up and go:
        with st.spinner("AI đang nghe, dịch và lồng tiếng..."):
            open("in.mp4", "wb").write(up.read())
            ff = imageio_ffmpeg.get_ffmpeg_exe()
            subprocess.run([ff, "-y", "-i", "in.mp4", "-ar", "16000", "-ac", "1", "a.wav"], capture_output=True)
            txt = " ".join([s.text for s in m.transcribe(r_wav("a.wav"))[0]])
            tr = tr_zh if "Trung" in lg else tr_en
            vi = tr(txt)[0]["translation_text"]
            v = "vi-VN-HoaiMyNeural" if "Nữ" in vo else "vi-VN-NamMinhNeural"
            asyncio.run(tts(vi, v, "out.mp3"))
            subprocess.run([ff, "-y", "-i", "in.mp4", "-i", "out.mp3", "-c:v", "copy", "-map", "0:v:0", "-map", "1:a:0", "-shortest", "out.mp4"], capture_output=True)
            st.success("Xong!")
            st.video("out.mp4")
            st.text_area("Lời gốc:", txt, height=80)
            st.text_area("Dịch:", vi, height=80)
