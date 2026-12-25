import streamlit as st
import streamlit.components.v1 as components
import os
import asyncio
import tempfile
import subprocess
import speech_recognition as sr
from deep_translator import GoogleTranslator, MyMemoryTranslator
import edge_tts

st.set_page_config(
    page_title="AI Video Dubbing - Dịch & Lồng Tiếng Video Tự Động",
    page_icon="🎙️",
    layout="wide"
)

if "result_video" not in st.session_state:
    st.session_state.result_video = None
if "orig_text" not in st.session_state:
    st.session_state.orig_text = ""
if "trans_text" not in st.session_state:
    st.session_state.trans_text = ""

st.markdown(
    '<style>#MainMenu {visibility: hidden;} footer {visibility: hidden;} '
    '.main-header {text-align: center; padding: 1.5rem 0; background: linear-gradient(135deg, #4f46e5 0%, #7c3aed 100%); color: white; border-radius: 12px; margin-bottom: 1.5rem;} '
    '.ad-box {background-color: #f1f5f9; border: 2px dashed #94a3b8; border-radius: 8px; padding: 15px; text-align: center; color: #475569; font-size: 14px; margin: 15px 0;} '
    '.vip-card {background: #fffbeb; border: 2px solid #f59e0b; border-radius: 12px; padding: 20px;} '
    '.free-card {background: #f8fafc; border: 1px solid #cbd5e1; border-radius: 12px; padding: 20px;}</style>',
    unsafe_allow_html=True
)

st.markdown(
    '<div class="main-header"><h1>🎙️ AI Video Dubbing - Dịch & Lồng Tiếng Video Tự Động</h1>'
    '<p>Chuyển đổi ngôn ngữ video sang Tiếng Việt tự nhiên - Giữ nguyên chất lượng & thời lượng gốc</p></div>',
    unsafe_allow_html=True
)

st.markdown('<div class="ad-box">📢 [VỊ TRÍ ĐẶT MÃ QUẢNG CÁO NGANG 728x90 - Dán mã Adsterra / Google AdSense vào đây]</div>', unsafe_allow_html=True)

col_left, col_main, col_right = st.columns([1, 2.5, 1])

with col_left:
    st.markdown('<div class="ad-box" style="height: 450px; display: flex; align-items: center; justify-content: center;">📢 [QUẢNG CÁO DỌC TRÁI<br>160x600]</div>', unsafe_allow_html=True)

with col_right:
    st.markdown('<div class="ad-box" style="height: 450px; display: flex; align-items: center; justify-content: center;">📢 [QUẢNG CÁO DỌC PHẢI<br>160x600]</div>', unsafe_allow_html=True)

def get_duration(file_path):
    cmd = [
        "ffprobe", "-v", "error", "-show_entries", "format=duration",
        "-of", "default=noprint_wrappers=1:nokey=1", file_path
    ]
    res = subprocess.run(cmd, stdout=subprocess.PIPE, stderr=subprocess.PIPE, text=True)
    try:
        return float(res.stdout.strip())
    except Exception:
        return 0.0

async def generate_voice(text, voice, rate_str, output_audio):
    communicate = edge_tts.Communicate(text, voice, rate=rate_str)
    await communicate.save(output_audio)

def smart_translate(text, src_lang, dest_lang):
    try:
        return GoogleTranslator(source='auto', target=dest_lang).translate(text)
    except Exception:
        src_map = {"zh-CN": "zh-CN", "en-US": "en-GB", "ko-KR": "ko-KR", "ja-JP": "ja-JP", "vi-VN": "vi-VN"}
        dest_map = {"vi": "vi-VN", "en": "en-GB", "zh-CN": "zh-CN", "ko": "ko-KR"}
        s_code = src_map.get(src_lang, "zh-CN")
        d_code = dest_map.get(dest_lang, "vi-VN")
        return MyMemoryTranslator(source=s_code, target=d_code).translate(text[:500])

with col_main:
    st.subheader("📤 Tải video của bạn lên")
    uploaded_file = st.file_uploader("Chọn file video (MP4, MOV, AVI - Khuyên dùng dưới 60 giây)", type=["mp4", "mov", "avi"])

    c1, c2, c3 = st.columns(3)
    with c1:
        source_lang = st.selectbox(
            "Ngôn ngữ gốc trong video:",
            options=[
                ("Tiếng Trung (Phổ thông)", "zh-CN"),
                ("Tiếng Anh (English)", "en-US"),
                ("Tiếng Hàn (Korean)", "ko-KR"),
                ("Tiếng Nhật (Japanese)", "ja-JP"),
                ("Tiếng Việt", "vi-VN")
            ],
            format_func=lambda x: x[0]
        )
    with c2:
        target_lang = st.selectbox(
            "Dịch sang ngôn ngữ:",
            options=[("Tiếng Việt", "vi"), ("Tiếng Anh (English)", "en"), ("Tiếng Trung", "zh-CN"), ("Tiếng Hàn", "ko")],
            format_func=lambda x: x[0]
        )
    with c3:
        voice_choice = st.selectbox(
            "Chọn giọng đọc AI:",
            options=[
                ("Nữ Tiếng Việt (Hoài My)", "vi-VN-HoaiMyNeural"),
                ("Nam Tiếng Việt (Nam Minh)", "vi-VN-NamMinhNeural"),
                ("Nữ Tiếng Anh (Jenny)", "en-US-JennyNeural"),
                ("Nam Tiếng Anh (Guy)", "en-US-GuyNeural")
            ],
            format_func=lambda x: x[0]
        )

    keep_bg_music = st.checkbox("🎵 Giữ lại nhạc nền gốc nhỏ phía sau giọng lồng tiếng", value=True)

    if uploaded_file is not None:
        if st.button("🚀 Bắt đầu dịch & Lồng tiếng ngay", type="primary", use_container_width=True):
            st.session_state.result_video = None
            st.markdown('<div class="ad-box">⏳ <b>Đang xử lý video bằng AI...</b><br>📢 [Vị trí đặt Quảng Cáo 300x250 khi người dùng chờ đợi]</div>', unsafe_allow_html=True)

            progress_bar = st.progress(0)
            status_text = st.empty()

            try:
                with tempfile.TemporaryDirectory() as tmpdir:
                    status_text.info("Bước 1/4: Đang tách & lọc tạp âm giọng nói bằng FFmpeg...")
                    input_video_path = os.path.join(tmpdir, "input.mp4")
                    extracted_audio_path = os.path.join(tmpdir, "extracted.wav")

                    with open(input_video_path, "wb") as f:
                        f.write(uploaded_file.getvalue())

                    video_dur = get_duration(input_video_path)

                    # Lọc tần số giọng nói (200Hz - 3500Hz) để loại bớt nhạc nền giúp nghe chuẩn hơn
                    cmd_extract = [
                        "ffmpeg", "-y", "-i", input_video_path,
                        "-vn", "-af", "highpass=f=200,lowpass=f=3500",
                        "-acodec", "pcm_s16le", "-ar", "16000", "-ac", "1",
                        extracted_audio_path
                    ]
                    subprocess.run(cmd_extract, stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL)

                    if not os.path.exists(extracted_audio_path):
                        st.error("Video này không có âm thanh gốc để dịch!")
                        st.stop()
                    progress_bar.progress(25)

                    status_text.info("Bước 2/4: AI đang phân tích từng đoạn lời thoại...")
                    recognizer = sr.Recognizer()
                    recognizer.energy_threshold = 300
                    recognizer.dynamic_energy_threshold = True

                    # Chia nhỏ file âm thanh mỗi 12 giây để AI nghe không bị sót câu
                    chunk_len = 12
                    texts = []
                    total_chunks = max(1, int(video_dur // chunk_len) + 1)

                    for i in range(total_chunks):
                        start_t = i * chunk_len
                        if start_t >= video_dur:
                            break
                        chunk_path = os.path.join(tmpdir, f"chunk_{i}.wav")
                        subprocess.run([
                            "ffmpeg", "-y", "-i", extracted_audio_path,
                            "-ss", str(start_t), "-t", str(chunk_len), chunk_path
                        ], stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL)

                        if os.path.exists(chunk_path):
                            with sr.AudioFile(chunk_path) as source:
                                audio_data = recognizer.record(source)
                                try:
                                    part_text = recognizer.recognize_google(audio_data, language=source_lang[1])
                                    if part_text.strip():
                                        texts.append(part_text.strip())
                                except Exception:
                                    pass

                    full_text = " ".join(texts).strip()
                    if not full_text:
                        st.error("AI không nghe rõ lời thoại trong video (có thể do nhạc nền quá to hoặc chọn sai ngôn ngữ gốc).")
                        st.stop()
                    progress_bar.progress(55)

                    status_text.info("Bước 3/4: Đang dịch mượt mà theo ngữ cảnh...")
                    translated_text = smart_translate(full_text, source_lang[1], target_lang[1])
                    progress_bar.progress(75)

                    status_text.info("Bước 4/4: Đang tạo giọng lồng tiếng & khớp thời lượng gốc...")
                    dub_audio_path = os.path.join(tmpdir, "dub.mp3")
                    output_video_path = os.path.join(tmpdir, "output_dubbed.mp4")
                    asyncio.run(generate_voice(translated_text, voice_choice[1], "+5%", dub_audio_path))

                    # Tự động điều chỉnh tốc độ giọng đọc nếu dài hơn video gốc
                    dub_dur = get_duration(dub_audio_path)
                    final_dub_path = os.path.join(tmpdir, "final_dub.mp3")
                    if video_dur > 0 and dub_dur > video_dur:
                        speed_ratio = min(1.5, max(1.0, dub_dur / video_dur))
                        subprocess.run([
                            "ffmpeg", "-y", "-i", dub_audio_path,
                            "-filter:a", f"atempo={speed_ratio:.2f}", final_dub_path
                        ], stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL)
                    else:
                        final_dub_path = dub_audio_path

                    # Ghép tiếng mới vào video (Giữ nguyên 100% độ dài video gốc, không cắt xén)
                    if keep_bg_music:
                        cmd_merge = [
                            "ffmpeg", "-y", "-i", input_video_path, "-i", final_dub_path,
                            "-filter_complex", "[0:a]volume=0.18[bg];[1:a]volume=1.3[fg];[bg][fg]amix=inputs=2:duration=first[aout]",
