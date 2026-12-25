import streamlit as st
import os, re, asyncio, tempfile, subprocess
import speech_recognition as sr
from deep_translator import GoogleTranslator, MyMemoryTranslator
import edge_tts

st.set_page_config(page_title="AI Video Dubbing - Dịch & Lồng Tiếng Video", page_icon="🎙️", layout="wide")

if "out_path" not in st.session_state:
    st.session_state.out_path = None
if "orig_text" not in st.session_state:
    st.session_state.orig_text = ""
if "trans_text" not in st.session_state:
    st.session_state.trans_text = ""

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
    await edge_tts.Communicate(text, voice, rate="+8%").save(out_mp3)

def translate_text(text, src, dest):
    try:
        return GoogleTranslator(source='auto', target=dest).translate(text)
    except Exception:
        s_map = {"zh-CN": "zh-CN", "en-US": "en-GB", "ko-KR": "ko-KR", "ja-JP": "ja-JP", "vi-VN": "vi-VN"}
        d_map = {"vi": "vi-VN", "en": "en-GB", "zh-CN": "zh-CN", "ko": "ko-KR"}
        return MyMemoryTranslator(source=s_map.get(src, "zh-CN"), target=d_map.get(dest, "vi-VN")).translate(text[:500])

def split_by_silence(wav_path, total_dur):
    cmd = ["ffmpeg", "-i", wav_path, "-af", "silencedetect=noise=-30dB:d=0.35", "-f", "null", "-"]
    res = subprocess.run(cmd, stderr=subprocess.PIPE, stdout=subprocess.DEVNULL, text=True)
    ends = [float(x) for x in re.findall(r"silence_end: ([0-9.]+)", res.stderr)]
    points = [0.0] + [p for p in ends if 1.5 < p < total_dur - 1.0] + [total_dur]
    chunks = []
    cur_start = 0.0
    for p in points[1:]:
        if p - cur_start >= 4.0 or p == total_dur:
            chunks.append((cur_start, p))
            cur_start = p
    return chunks if chunks else [(0.0, total_dur)]

with col_m:
    st.subheader("📤 Tải video của bạn lên")
    up_file = st.file_uploader("Chọn file video (MP4, MOV, AVI - Khuyên dùng dưới 60 giây)", type=["mp4", "mov", "avi"])
    c1, c2, c3 = st.columns(3)
    src_lang = c1.selectbox("Ngôn ngữ gốc:", [("Tiếng Trung", "zh-CN"), ("Tiếng Anh", "en-US"), ("Tiếng Hàn", "ko-KR"), ("Tiếng Nhật", "ja-JP"), ("Tiếng Việt", "vi-VN")], format_func=lambda x: x[0])
    dst_lang = c2.selectbox("Dịch sang:", [("Tiếng Việt", "vi"), ("Tiếng Anh", "en"), ("Tiếng Trung", "zh-CN"), ("Tiếng Hàn", "ko")], format_func=lambda x: x[0])
    voice = c3.selectbox("Giọng đọc AI:", [("Nữ Việt (Hoài My)", "vi-VN-HoaiMyNeural"), ("Nam Việt (Nam Minh)", "vi-VN-NamMinhNeural"), ("Nữ Anh (Jenny)", "en-US-JennyNeural"), ("Nam Anh (Guy)", "en-US-GuyNeural")], format_func=lambda x: x[0])
    keep_bg = st.checkbox("🎵 Giữ lại nhạc nền gốc nhỏ phía sau giọng lồng tiếng", value=True)

    if up_file and st.button("🚀 Bắt đầu dịch & Lồng tiếng ngay", type="primary", use_container_width=True):
        st.session_state.out_path = None
        bar, msg = st.progress(0), st.empty()
        try:
            tmp = tempfile.mkdtemp()
            in_vid, wav_path = os.path.join(tmp, "in.mp4"), os.path.join(tmp, "ext.wav")
            open(in_vid, "wb").write(up_file.getvalue())
            v_dur = get_dur(in_vid)

            msg.info("Bước 1/4: Đang tách âm thanh gốc...")
            subprocess.run(["ffmpeg", "-y", "-i", in_vid, "-vn", "-acodec", "pcm_s16le", "-ar", "16000", "-ac", "1", wav_path], stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL)
            bar.progress(20)

            msg.info("Bước 2/4: AI đang tách câu theo nhịp thở & nhận diện lời thoại...")
            rec = sr.Recognizer()
            segments = split_by_silence(wav_path, v_dur)
            orig_list, trans_list = [], []
            for idx, (s_t, e_t) in enumerate(segments):
                c_wav = os.path.join(tmp, f"seg_{idx}.wav")
                subprocess.run(["ffmpeg", "-y", "-i", wav_path, "-ss", str(s_t), "-t", str(e_t - s_t), c_wav], stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL)
                if os.path.exists(c_wav):
                    with sr.AudioFile(c_wav) as src_audio:
                        try:
                            txt = rec.recognize_google(rec.record(src_audio), language=src_lang[1]).strip()
                            if txt:
                                orig_list.append(txt)
                                trans_list.append(translate_text(txt, src_lang[1], dst_lang[1]))
                        except Exception:
                            pass
            full_t = " ".join(orig_list).strip()
            trans_t = " ".join(trans_list).strip()
            if not full_t:
                st.error("Không nghe rõ lời thoại trong video (kiểm tra lại ngôn ngữ gốc hoặc âm lượng lời nói).")
                st.stop()
            bar.progress(65)

            msg.info("Bước 3/4: Đang tạo giọng lồng tiếng AI...")
            dub_mp3, final_mp3, out_vid = os.path.join(tmp, "dub.mp3"), os.path.join(tmp, "fdub.mp3"), os.path.join(tmp, "out.mp4")
            asyncio.run(make_tts(trans_t, voice[1], dub_mp3))
            d_dur = get_dur(dub_mp3)
            if v_dur > 0 and d_dur > v_dur:
                spd = min(1.6, max(1.0, d_dur / v_dur))
                subprocess.run(["ffmpeg", "-y", "-i", dub_mp3, "-filter:a", f"atempo={spd:.2f}", final_mp3], stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL)
            else:
                final_mp3 = dub_mp3
            bar.progress(85)

            msg.info("Bước 4/4: Đang xuất video hoàn chỉnh...")
            if keep_bg:
                cmd = ["ffmpeg", "-y", "-i", in_vid, "-i", final_mp3, "-filter_complex", "[0:a]volume=0.18[bg];[1:a]volume=1.35[fg];[bg][fg]amix=inputs=2:duration=first[aout]", "-c:v", "copy", "-map", "0:v:0", "-map", "[aout]", "-c:a", "aac", out_vid]
            else:
                cmd = ["ffmpeg", "-y", "-i", in_vid, "-i", final_mp3, "-c:v", "copy", "-c:a", "aac", "-map", "0:v:0", "-map", "1:a:0", out_vid]
            subprocess.run(cmd, stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL)

            st.session_state.out_path = out_vid
            st.session_state.orig_text, st.session_state.trans_text = full_t, trans_t
            bar.progress(100)
            msg.success("✅ Hoàn tất lồng tiếng video!")
        except Exception as e:
            st.error(f"Lỗi: {str(e)}")

    if st.session_state.out_path and os.path.exists(st.session_state.out_path):
        st.markdown("---")
        with st.expander("📝 Xem toàn bộ lời thoại gốc & bản dịch", expanded=True):
            st.write("**Gốc AI nghe được:**", st.session_state.orig_text)
            st.write("**Bản dịch Tiếng Việt:**", st.session_state.trans_text)
        st.video(st.session_state.out_path)
        with open(st.session_state.out_path, "rb") as f:
            st.download_button("⬇️ Tải Video Đã Lồng Tiếng Về Máy", data=f, file_name="ai_dubbed_video.mp4", mime="video/mp4", use_container_width=True)

st.markdown("---")
p1, p2 = st.columns(2)
p1.markdown('<div class="card"><h3>Gói Cơ Bản (Miễn Phí)</h3><h2>0đ / vĩnh viễn</h2><p>✔️ Dịch & lồng tiếng AI chuẩn từng câu<br>✔️ Giữ nguyên thời lượng & nhạc nền<br>❌ Có hiển thị quảng cáo</p></div>', unsafe_allow_html=True)
p2.markdown('<div class="card vip"><h3>🔥 Gói Sáng Tạo VIP</h3><h2>79.000đ / tháng</h2><p>✅ Không giới hạn thời lượng video<br>✅ Tắt toàn bộ quảng cáo<br><b>👉 Liên hệ Zalo: 09xx.xxx.xxx</b></p></div>', unsafe_allow_html=True)
