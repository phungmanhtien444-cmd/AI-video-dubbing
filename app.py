import streamlit as st
import subprocess
import asyncio
import wave
import numpy as np
import edge_tts
import imageio_ffmpeg
from faster_whisper import WhisperModel
from deep_translator import GoogleTranslator

st.set_page_config(page_title="AI Video Dubbing", page_icon="🎬", layout="wide")
st.title("🎬 AI Video Dubbing – Dịch thuật & Lồng tiếng Tự động")
st.caption("Đồ án môn học AI Project – Sử dụng Pretrained Models (Whisper & Edge-TTS)")

@st.cache_resource
def load_model():
    return WhisperModel("tiny", device="cpu", compute_type="int8")

whisper_model = load_model()

async def tao_giong_doc(text, voice, output_file):
    tts = edge_tts.Communicate(text, voice)
    await tts.save(output_file)

def doc_file_wav(wav_path):
    with wave.open(wav_path, "rb") as wf:
        frames = wf.readframes(wf.getnframes())
        audio_np = np.frombuffer(frames, dtype=np.int16).astype(np.float32) / 32768.0
    return audio_np

col1, col2 = st.columns(2)

with col1:
    uploaded_file = st.file_uploader("1. Tải video gốc lên (MP4, MOV, AVI - dưới 1 phút)", type=["mp4", "mov", "avi"])
    giong_doc = st.radio("Chọn giọng lồng tiếng:", ["Nữ (Hoài My)", "Nam (Nam Minh)"])
    btn_run = st.button("🚀 Dịch & Lồng tiếng ngay", type="primary", use_container_width=True)

with col2:
    st.subheader("2. Kết quả xử lý")
    if uploaded_file is not None and btn_run:
        with st.spinner("AI đang nghe, dịch và lồng tiếng cho video... Vui lòng đợi 15-30 giây..."):
            with open("input_video.mp4", "wb") as f:
                f.write(uploaded_file.read())
            ffmpeg_exe = imageio_ffmpeg.get_ffmpeg_exe()
            subprocess.run([ffmpeg_exe, "-y", "-i", "input_video.mp4", "-ar", "16000", "-ac", "1", "audio_goc.wav"], stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL)
            audio_data = doc_file_wav("audio_goc.wav")
            segments, _ = whisper_model.transcribe(audio_data)
            loi_thoai_goc = " ".join([seg.text for seg in segments])
            loi_thoai_dich = GoogleTranslator(source='auto', target='vi').translate(loi_thoai_goc)
            voice = "vi-VN-HoaiMyNeural" if giong_doc == "Nữ (Hoài My)" else "vi-VN-NamMinhNeural"
            asyncio.run(tao_giong_doc(loi_thoai_dich, voice, "giong_doc_ai.mp3"))
            video_ket_qua = "video_da_long_tieng.mp4"
            lenh_ghep = [ffmpeg_exe, "-y", "-i", "input_video.mp4", "-i", "giong_doc_ai.mp3", "-c:v", "copy", "-map", "0:v:0", "-map", "1:a:0", "-shortest", video_ket_qua]
            subprocess.run(lenh_ghep, stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL)
            st.success("Hoàn thành!")
            st.video(video_ket_qua)
            st.text_area("Lời thoại gốc AI nhận diện:", loi_thoai_goc, height=100)
            st.text_area("Bản dịch tiếng Việt:", loi_thoai_dich, height=100)
