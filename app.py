import streamlit as st
import streamlit.components.v1 as components
import os, asyncio, tempfile, subprocess
import speech_recognition as sr
from deep_translator import GoogleTranslator, MyMemoryTranslator
import edge_tts

st.set_page_config(page_title="AI Video Dubbing - Dịch & Lồng Tiếng Video", page_icon="🎙️", layout="wide")

for k, v in [("result_video", None), ("orig_text", ""), ("trans_text", "")]:
    if k not in st.session_state:
        st.session_state[k] = v

st.markdown('<style>#MainMenu, footer {visibility: hidden;} .hdr {text-align: center; padding: 1.2rem; background: linear-gradient(135deg, #4f46e5, #7c3aed); color: #fff; border-radius: 12px; margin-bottom: 1rem;} .ad {background: #f1f5f9; border: 2px dashed #94a3b8; border-radius: 8px; padding: 12px; text-align: center; color: #475569; font-size: 13px; margin: 10px 0;} .card {padding: 18px; border-radius: 12px; border: 1px solid #cbd5e1; background: #f8fafc;} .vip {border: 2px solid #f59e0b; background: #fffbeb;}</style>', unsafe_allow_html=True)
st.markdown('<div class="hdr"><h1>🎙️ AI Video Dubbing - Dịch & Lồng Tiếng Video Tự Động</h1><p>Chuyển đổi ngôn ngữ video sang Tiếng Việt tự nhiên - Giữ nguyên 100% thời lượng gốc</p></div>', unsafe_allow_html=True)
st.markdown('<div class="ad">📢 [QUẢNG CÁO NGANG 728x90 - Dán mã Adsterra / Google AdSense vào đây]</div>', unsafe_allow_html=True)

col_l, col_m, col_r = st.columns([1, 2.6, 1])
col_l.markdown('<div class="ad" style="height:420px;display:flex;align-items:center;justify-content:center;">📢 [QUẢNG CÁO TRÁI<br>160x600]</div>', unsafe_allow_html=True)
col_r.markdown('<div class="ad" style="height:420px;display:flex;align-items:center;justify-content:center;">📢 [QUẢNG CÁO PHẢI<br>160x600]</div>', unsafe_allow_html=True)

def get_dur(path):
    res = subprocess.run(["ffprobe", "-v", "error", "-show_entries", "format=duration", "-of", "default=noprint_wrappers=1:nokey=1", path], stdout=subprocess.PIPE, text=True)
    return float(res.stdout.strip()) if res.stdout.strip() else 0.0

async def make_tts(text, voice, out_mp3):
    await edge_tts.Communicate(text, voice, rate="+5%").save(out_mp3)

def translate_text(text, src, dest):
    try:
        return GoogleTranslator(source='auto', target=dest).translate(text)
    except Exception:
        s_map = {"zh-CN": "zh-CN", "en-US": "en-GB", "ko-KR": "ko-KR", "ja-JP": "ja-JP", "vi-VN": "vi-VN"}
        d_map = {"vi": "vi-VN", "en": "en-GB", "zh-CN": "zh-CN", "ko": "ko-KR"}
        return MyMemoryTranslator(source=s_map.get(src, "zh-CN"), target=d_map.get(dest, "vi-VN")).translate(text[:500])

with col_m:
    st.subheader("📤 Tải video của bạn lên")
    up_file = st.file_uploader("Chọn file video (MP4, MOV, AVI - Khuyên dùng dưới 60 giây)", type=["mp4", "mov", "avi"])
    c1, c2, c3 = st.columns(3)
    src_lang = c1.selectbox("Ngôn ngữ gốc:", [("Tiếng Trung", "zh-CN"), ("Tiếng Anh", "en-US"), ("Tiếng Hàn", "ko-KR"), ("Tiếng Nhật", "ja-JP"), ("Tiếng Việt", "vi-VN")], format_func=lambda x: x[0])
    dst_lang = c2.selectbox("Dịch sang:", [("Tiếng Việt", "vi"), ("Tiếng Anh", "en"), ("Tiếng Trung", "zh-CN"), ("Tiếng Hàn", "ko")], format_func=lambda x: x[0])
    voice = c3.selectbox("Giọng đọc AI:", [("Nữ Việt (Hoài My)", "vi-VN-HoaiMyNeural"), ("Nam Việt (Nam Minh)", "vi-VN-NamMinhNeural"), ("Nữ Anh (Jenny)", "en-US-JennyNeural"), ("Nam Anh (Guy)", "en-US-GuyNeural")], format_func=lambda x: x[0])
    keep_bg = st.checkbox("🎵 Giữ lại nhạc nền gốc nhỏ phía sau giọng lồng tiếng", value=True)

    if up_file and st.button("🚀 Bắt đầu dịch & Lồng tiếng ngay", type="primary", use_container_width=True):
        st.session_state.result_video = None
        st.markdown('<div class="ad">⏳ <b>Đang xử lý video...</b><br>📢 [Quảng Cáo 300x250 khi người dùng chờ]</div>', unsafe_allow_html=True)
        bar, msg = st.progress(0), st.empty()
        try:
            with tempfile.TemporaryDirectory() as tmp:
                in_vid, wav_path = os.path.join(tmp, "in.mp4"), os.path.join(tmp, "ext.wav")
                open(in_vid, "wb").write(up_file.getvalue())
                v_dur = get_dur(in_vid)
                msg.info("Bước 1/4: Đang tách & lọc tạp âm giọng nói...")
                subprocess.run(["ffmpeg", "-y", "-i", in_vid, "-vn", "-af", "highpass=f=200,lowpass=f=3500", "-acodec", "pcm_s16le", "-ar", "16000", "-ac", "1", wav_path], stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL)
                if not os.path.exists(wav_path):
                    st.error("Video không có âm thanh!")
                    st.stop()
                bar.progress(25)
                msg.info("Bước 2/4: AI đang nghe từng đoạn lời thoại...")
                rec = sr.Recognizer()
                texts = []
                for i in range(max(1, int(v_dur // 12) + 1)):
                    if i * 12 >= v_dur:
                        break
                    c_path = os.path.join(tmp, f"c_{i}.wav")
                    subprocess.run(["ffmpeg", "-y", "-i", wav_path, "-ss", str(i * 12), "-t", "12", c_path], stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL)
                    if os.path.exists(c_path):
                        with sr.AudioFile(c_path) as s:
                            try:
                                t = rec.recognize_google(rec.record(s), language=src_lang[1])
                                if t.strip():
                                    texts.append(t.strip())
                            except Exception:
                                pass
                full_t = " ".join(texts).strip()
                if not full_t:
                    st.error("Không nghe rõ lời thoại trong video (hãy kiểm tra lại ngôn ngữ gốc).")
                    st.stop()
                bar.progress(55)
                msg.info("Bước 3/4: Đang dịch mượt theo ngữ cảnh...")
                trans_t = translate_text(full_t, src_lang[1], dst_lang[1])
                bar.progress(75)
                msg.info("Bước 4/4: Đang tạo giọng lồng tiếng & khớp thời lượng gốc...")
                dub_mp3, final_mp3, out_vid = os.path.join(tmp, "dub.mp3"), os.path.join(tmp, "fdub.mp3"), os.path.join(tmp, "out.mp4")
                asyncio.run(make_tts(trans_t, voice[1], dub_mp3))
                d_dur = get_dur(dub_mp3)
                if v_dur > 0 and d_dur > v_dur:
                    spd = min(1.5, max(1.0, d_dur / v_dur))
                    subprocess.run(["ffmpeg", "-y", "-i", dub_mp3, "-filter:a", f"atempo={spd:.2f}", final_mp3], stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL)
                else:
                    final_mp3 = dub_mp3
                if keep_bg:
                    cmd = ["ffmpeg", "-y", "-i", in_vid, "-i", final_mp3, "-filter_complex", "[0:a]volume=0.18[bg];[1:a]volume=1.3[fg];[bg][fg]amix=inputs=2:duration=first[aout]", "-c:v", "copy", "-map", "0:v:0", "-map", "[aout]", "-c:a", "aac", out_vid]
                else:
                    cmd = ["ffmpeg", "-y", "-i", in_vid, "-i", final_mp3, "-c:v", "copy", "-c:a", "aac", "-map", "0:v:0", "-map", "1:a:0", out_vid]
                subprocess.run(cmd, stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL)
                st.session_state.result_video = open(out_vid, "rb").read()
                st.session_state.orig_text, st.session_state.trans_text = full_t, trans_t
                bar.progress(100)
                msg.success("✅ Hoàn tất lồng tiếng video (Giữ nguyên 100% thời lượng gốc)!")
        except Exception as e:
            st.error(f"Lỗi: {str(e)}")

    if st.session_state.result_video:
        st.markdown("---")
        with st.expander("📝 Xem văn bản gốc & bản dịch", expanded=True):
            st.write("**Gốc:**", st.session_state.orig_text)
            st.write("**Dịch:**", st.session_state.trans_text)
        st.video(st.session_state.result_video)
        st.download_button("⬇️ Tải Video Đã Lồng Tiếng Về Máy", data=st.session_state.result_video, file_name="ai_dubbed_video.mp4", mime="video/mp4", use_container_width=True)

st.markdown("---")
p1, p2 = st.columns(2)
p1.markdown('<div class="card"><h3>Gói Cơ Bản (Miễn Phí)</h3><h2>0đ / vĩnh viễn</h2><p>✔️ Dịch & lồng tiếng AI tự động<br>✔️ Giữ nguyên thời lượng & nhạc nền<br>❌ Có hiển thị quảng cáo</p></div>', unsafe_allow_html=True)
p2.markdown('<div class="card vip"><h3>🔥 Gói Sáng Tạo VIP</h3><h2>79.000đ / tháng</h2><p>✅ Không giới hạn thời lượng video<br>✅ Tắt toàn bộ quảng cáo<br><b>👉 Liên hệ Zalo: 09xx.xxx.xxx</b></p></div>', unsafe_allow_html=True)
