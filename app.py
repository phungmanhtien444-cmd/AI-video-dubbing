import streamlit as st
import streamlit.components.v1 as components
import os
import asyncio
import tempfile
import speech_recognition as sr
from deep_translator import GoogleTranslator, MyMemoryTranslator
import edge_tts
from moviepy.editor import VideoFileClip, AudioFileClip

st.set_page_config(
    page_title="AI Video Dubbing - Dịch & Lồng Tiếng Video Tự Động",
    page_icon="🎙️",
    layout="wide"
)

st.markdown("""
<style>
    #MainMenu {visibility: hidden;}
    footer {visibility: hidden;}
    .main-header {
        text-align: center;
        padding: 1.5rem 0;
        background: linear-gradient(135deg, #4f46e5 0%, #7c3aed 100%);
        color: white;
        border-radius: 12px;
        margin-bottom: 1.5rem;
    }
    .ad-box {
        background-color: #f1f5f9;
        border: 2px dashed #94a3b8;
        border-radius: 8px;
        padding: 15px;
        text-align: center;
        color: #475569;
        font-size: 14px;
        margin: 15px 0;
    }
    .vip-card {
        background: #fffbeb;
        border: 2px solid #f59e0b;
        border-radius: 12px;
        padding: 20px;
    }
    .free-card {
        background: #f8fafc;
        border: 1px solid #cbd5e1;
        border-radius: 12px;
        padding: 20px;
    }
</style>
""", unsafe_allow_html=True)

st.markdown("""
<div class="main-header">
    <h1>🎙️ AI Video Dubbing - Dịch & Lồng Tiếng Video Tự Động</h1>
    <p>Chuyển đổi ngôn ngữ video sang Tiếng Việt tự nhiên chỉ trong 1 click - Miễn phí 100%</p>
</div>
""", unsafe_allow_html=True)

st.markdown('<div class="ad-box">📢 [VỊ TRÍ ĐẶT MÃ QUẢNG CÁO NGANG 728x90 - Dán mã Adsterra / Google AdSense vào đây]</div>', unsafe_allow_html=True)

col_left, col_main, col_right = st.columns([1, 2.5, 1])

with col_left:
    st.markdown('<div class="ad-box" style="height: 450px; display: flex; align-items: center; justify-content: center;">📢 [QUẢNG CÁO DỌC TRÁI<br>160x600]</div>', unsafe_allow_html=True)

with col_right:
    st.markdown('<div class="ad-box" style="height: 450px; display: flex; align-items: center; justify-content: center;">📢 [QUẢNG CÁO DỌC PHẢI<br>160x600]</div>', unsafe_allow_html=True)

async def generate_voice(text, voice, output_audio):
    communicate = edge_tts.Communicate(text, voice)
    await communicate.save(output_audio)

def smart_translate(text, src_lang, dest_lang):
    # Thử Google trước, nếu IP Render bị giới hạn sẽ tự động chuyển sang MyMemory ngay lập tức
    try:
        return GoogleTranslator(source='auto', target=dest_lang).translate(text)
    except Exception:
        # Chuyển đổi mã ngôn ngữ cho tương thích MyMemory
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

    if uploaded_file is not None:
        if st.button("🚀 Bắt đầu dịch & Lồng tiếng ngay", type="primary", use_container_width=True):
            st.markdown('<div class="ad-box">⏳ <b>Đang xử lý video bằng AI...</b><br>📢 [Vị trí đặt Quảng Cáo 300x250 khi người dùng chờ đợi]</div>', unsafe_allow_html=True)

            progress_bar = st.progress(0)
            status_text = st.empty()

            try:
                with tempfile.TemporaryDirectory() as tmpdir:
                    status_text.info("Bước 1/4: Đang tách âm thanh từ video...")
                    input_video_path = os.path.join(tmpdir, "input.mp4")
                    extracted_audio_path = os.path.join(tmpdir, "extracted.wav")

                    with open(input_video_path, "wb") as f:
                        f.write(uploaded_file.read())

                    video_clip = VideoFileClip(input_video_path)
                    if video_clip.audio is None:
                        video_clip.close()
                        st.error("Video này không có âm thanh gốc để dịch!")
                        st.stop()

                    video_clip.audio.write_audiofile(extracted_audio_path, fps=16000, nbytes=2, codec="pcm_s16le", logger=None)
                    progress_bar.progress(25)

                    status_text.info("Bước 2/4: AI đang nghe và chuyển giọng nói thành văn bản...")
                    recognizer = sr.Recognizer()
                    with sr.AudioFile(extracted_audio_path) as source:
                        audio_data = recognizer.record(source)
                        try:
                            full_text = recognizer.recognize_google(audio_data, language=source_lang[1])
                        except sr.UnknownValueError:
                            video_clip.close()
                            st.error("AI không nghe rõ lời thoại trong video (có thể do nhạc nền quá to hoặc chọn sai ngôn ngữ gốc).")
                            st.stop()
                    progress_bar.progress(50)

                    status_text.info("Bước 3/4: Đang dịch nội dung sang ngôn ngữ bạn chọn...")
                    translated_text = smart_translate(full_text, source_lang[1], target_lang[1])
                    progress_bar.progress(75)

                    status_text.info("Bước 4/4: Đang tạo giọng lồng tiếng AI và xuất video...")
                    dub_audio_path = os.path.join(tmpdir, "dub.mp3")
                    asyncio.run(generate_voice(translated_text, voice_choice[1], dub_audio_path))

                    audio_clip = AudioFileClip(dub_audio_path)
                    if audio_clip.duration > video_clip.duration:
                        audio_clip = audio_clip.subclip(0, video_clip.duration)

                    final_video = video_clip.set_audio(audio_clip)
                    output_video_path = os.path.join(tmpdir, "output_dubbed.mp4")
                    final_video.write_videofile(output_video_path, codec="libx264", audio_codec="aac", logger=None)

                    video_clip.close()
                    audio_clip.close()
                    final_video.close()
                    progress_bar.progress(100)
                    status_text.success("✅ Hoàn tất lồng tiếng video!")

                    with st.expander("📝 Xem văn bản gốc & bản dịch", expanded=True):
                        st.write("**Văn bản gốc:**", full_text)
                        st.write("**Bản dịch:**", translated_text)

                    with open(output_video_path, "rb") as f:
                        video_bytes = f.read()
                        st.video(video_bytes)
                        st.download_button(
                            label="⬇️ Tải Video Đã Lồng Tiếng Về Máy",
                            data=video_bytes,
                            file_name="ai_dubbed_video.mp4",
                            mime="video/mp4",
                            use_container_width=True
                        )

                    st.markdown("💡 *Mẹo: Muốn thêm hiệu ứng chữ đẹp cho video vừa tải? Dùng thử [CapCut Pro](https://capcut.com) tại đây.*")

            except Exception as e:
                st.error(f"Đã xảy ra lỗi: {str(e)}. Vui lòng thử lại sau ít giây.")

st.markdown("---")
st.header("💎 Nâng Cấp Tài Khoản Sáng Tạo")
p1, p2 = st.columns(2)

with p1:
    st.markdown("""
    <div class="free-card">
        <h3>Gói Cơ Bản (Miễn Phí)</h3>
        <h2>0đ / vĩnh viễn</h2>
        <ul>
            <li>✔️ Dịch & lồng tiếng tự động bằng AI</li>
            <li>✔️ Hỗ trợ video ngắn dưới 60 giây</li>
            <li>✔️ Đầy đủ giọng đọc Nam / Nữ chuẩn</li>
            <li>❌ Có hiển thị quảng cáo duy trì hệ thống</li>
        </ul>
    </div>
    """, unsafe_allow_html=True)

with p2:
    st.markdown("""
    <div class="vip-card">
        <h3>🔥 Gói Sáng Tạo VIP</h3>
        <h2>79.000đ / tháng</h2>
        <ul>
            <li>✅ <b>Không giới hạn</b> độ dài video (lên tới 15 phút)</li>
            <li>✅ <b>Tốc độ xử lý ưu tiên</b> không cần chờ đợi</li>
            <li>✅ <b>Tắt toàn bộ quảng cáo</b> trên trang web</li>
            <li>✅ Hỗ trợ kỹ thuật riêng 1-1 qua Zalo</li>
        </ul>
        <p><b>👉 Liên hệ nâng cấp VIP qua Zalo: 09xx.xxx.xxx (Thay số của bạn)</b></p>
    </div>
    """, unsafe_allow_html=True)

st.markdown("---")
with st.expander("📖 Hướng dẫn sử dụng & Câu hỏi thường gặp (FAQ)", expanded=True):
    st.write("**1. Công cụ hoạt động thế nào?** AI tự nhận diện lời thoại gốc, dịch sang ngôn ngữ bạn chọn và tạo giọng đọc mới ghép vào video.")
    st.write("**2. Mẹo để lồng tiếng chuẩn nhất:** Chọn đúng ngôn ngữ gốc của video (ví dụ video Douyin thì chọn Tiếng Trung) và dài dưới 60 giây.")
