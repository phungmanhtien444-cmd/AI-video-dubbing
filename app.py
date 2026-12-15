import gradio as gr
import speech_recognition as sr
from deep_translator import GoogleTranslator
import edge_tts
import imageio_ffmpeg
import subprocess
import asyncio
import os
import uuid

# Lấy đường dẫn công cụ FFmpeg tích hợp sẵn
FFMPEG_BIN = imageio_ffmpeg.get_ffmpeg_exe()

# Danh sách ngôn ngữ gốc của video (Hỗ trợ nhận diện chính xác)
SOURCE_LANGS = {
    "Tiếng Trung (Phổ thông)": "zh-CN",
    "Tiếng Anh (Mỹ/Anh)": "en-US",
    "Tiếng Nhật": "ja-JP",
    "Tiếng Hàn": "ko-KR",
    "Tiếng Việt": "vi-VN",
    "Tiếng Pháp": "fr-FR"
}

# Danh sách giọng đọc AI lồng tiếng
TARGET_VOICES = {
    "Tiếng Việt - Nữ miền Nam (Hoài My)": {"code": "vi", "voice": "vi-VN-HoaiMyNeural"},
    "Tiếng Việt - Nam miền Bắc (Nam Minh)": {"code": "vi", "voice": "vi-VN-NamMinhNeural"},
    "Tiếng Anh - Nữ (Jenny)": {"code": "en", "voice": "en-US-JennyNeural"},
    "Tiếng Anh - Nam (Guy)": {"code": "en", "voice": "en-US-GuyNeural"},
    "Tiếng Trung - Nữ (Xiaoxiao)": {"code": "zh-CN", "voice": "zh-CN-XiaoxiaoNeural"},
    "Tiếng Nhật - Nữ (Nanami)": {"code": "ja", "voice": "ja-JP-NanamiNeural"},
    "Tiếng Hàn - Nữ (SunHi)": {"code": "ko", "voice": "ko-KR-SunHiNeural"}
}

async def _tts_async(text, voice, out_file):
    communicate = edge_tts.Communicate(text, voice)
    await communicate.save(out_file)

def generate_tts(text, voice, out_file):
    loop = asyncio.new_event_loop()
    asyncio.set_event_loop(loop)
    try:
        loop.run_until_complete(_tts_async(text, voice, out_file))
    finally:
        loop.close()

def process_video(video_path, src_lang_label, target_voice_label, keep_bgm):
    if not video_path:
        return None, "⚠️ Vui lòng tải video lên trước!"

    job_id = str(uuid.uuid4())[:8]
    wav_path = f"/tmp/audio_{job_id}.wav"
    tts_path = f"/tmp/tts_{job_id}.mp3"
    out_video = f"/tmp/out_{job_id}.mp4"

    try:
        # 1. Tách âm thanh từ video ra chuẩn WAV 16kHz bằng FFmpeg (Siêu nhẹ, 0 tốn RAM)
        cmd_extract = [
            FFMPEG_BIN, "-y", "-i", video_path,
            "-vn", "-acodec", "pcm_s16le", "-ar", "16000", "-ac", "1", wav_path
        ]
        subprocess.run(cmd_extract, stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL, check=True)

        if not os.path.exists(wav_path) or os.path.getsize(wav_path) < 1000:
            return None, "⚠️ Video này không có âm thanh hoặc âm thanh quá ngắn!"

        # 2. Nhận diện giọng nói thành văn bản (Pretrained Speech Recognition)
        recognizer = sr.Recognizer()
        with sr.AudioFile(wav_path) as source:
            audio_data = recognizer.record(source)

        src_code = SOURCE_LANGS[src_lang_label]
        try:
            orig_text = recognizer.recognize_google(audio_data, language=src_code)
        except sr.UnknownValueError:
            return None, "⚠️ AI không nghe rõ lời thoại trong video. Hãy thử video có giọng nói rõ hơn hoặc chọn đúng ngôn ngữ gốc!"
        except sr.RequestError as e:
            return None, f"⚠️ Lỗi kết nối dịch vụ nhận diện giọng nói: {e}"

        # 3. Dịch văn bản sang ngôn ngữ đích
        target_info = TARGET_VOICES[target_voice_label]
        trans_text = GoogleTranslator(source="auto", target=target_info["code"]).translate(orig_text)

        # 4. Tạo giọng đọc AI lồng tiếng (Microsoft Edge-TTS)
        generate_tts(trans_text, target_info["voice"], tts_path)

        # 5. Ghép âm thanh mới vào video bằng FFmpeg
        if keep_bgm:
            # Giữ tiếng gốc ở mức 15% làm nhạc nền, trộn cùng giọng đọc AI ở mức 120%
            cmd_merge = [
                FFMPEG_BIN, "-y", "-i", video_path, "-i", tts_path,
                "-filter_complex", "[0:a]volume=0.15[a0];[1:a]volume=1.2[a1];[a0][a1]amix=inputs=2:duration=first[aout]",
                "-map", "0:v", "-map", "[aout]",
                "-c:v", "copy", "-c:a", "aac", out_video
            ]
        else:
            # Thay thế hoàn toàn âm thanh gốc bằng giọng đọc AI
            cmd_merge = [
                FFMPEG_BIN, "-y", "-i", video_path, "-i", tts_path,
                "-map", "0:v", "-map", "1:a",
                "-c:v", "copy", "-c:a", "aac", out_video
            ]

        subprocess.run(cmd_merge, stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL, check=True)

        result_text = (
            f"🗣️ LỜI THOẠI GỐC ({src_lang_label}):\n{orig_text}\n\n"
            f"✅ BẢN DỊCH LỒNG TIẾNG ({target_voice_label}):\n{trans_text}"
        )
        return out_video, result_text

    except Exception as e:
        return None, f"❌ Đã xảy ra lỗi trong quá trình xử lý: {str(e)}"

    finally:
        # Xóa file tạm để giải phóng bộ nhớ máy chủ
        for temp_f in [wav_path, tts_path]:
            if os.path.exists(temp_f):
                try:
                    os.remove(temp_f)
                except:
                    pass

def translate_text(text, target_lang):
    if not text or not text.strip():
        return "⚠️ Vui lòng nhập văn bản cần dịch!"
    try:
        lang_map = {
            "Tiếng Việt": "vi",
            "Tiếng Anh": "en",
            "Tiếng Trung": "zh-CN",
            "Tiếng Nhật": "ja",
            "Tiếng Hàn": "ko",
            "Tiếng Pháp": "fr"
        }
        return GoogleTranslator(source="auto", target=lang_map[target_lang]).translate(text)
    except Exception as e:
        return f"❌ Lỗi dịch văn bản: {str(e)}"

# Giao diện Web 2 Tab hoàn chỉnh
with gr.Blocks(theme=gr.themes.Soft(), title="AI Dịch & Lồng Tiếng Video") as demo:
    gr.Markdown(
        """
        # 🎬 Ứng Dụng AI Tự Động Dịch & Lồng Tiếng Video Đa Ngôn Ngữ
        *Đồ án Training-Free AI: Sử dụng mô hình Pretrained **Speech-to-Text** + **Neural Machine Translation** + **Microsoft Edge-TTS**.*
        """
    )

    with gr.Tabs():
        # TAB 1: LỒNG TIẾNG VIDEO
        with gr.TabItem("🎥 Dịch & Lồng Tiếng Video"):
            with gr.Row():
                with gr.Column(scale=1):
                    vid_in = gr.Video(label="1. Tải video gốc lên (MP4, MOV - Khuyên dùng dưới 1 phút)")
                    src_lang_dd = gr.Dropdown(
                        choices=list(SOURCE_LANGS.keys()),
                        value="Tiếng Trung (Phổ thông)",
                        label="2. Ngôn ngữ nói trong video gốc"
                    )
                    target_voice_dd = gr.Dropdown(
                        choices=list(TARGET_VOICES.keys()),
                        value="Tiếng Việt - Nữ miền Nam (Hoài My)",
                        label="3. Chọn ngôn ngữ & giọng đọc lồng tiếng"
                    )
                    bgm_chk = gr.Checkbox(value=True, label="Giữ lại nhạc nền gốc (giảm nhỏ tiếng nhân vật)")
                    btn_vid = gr.Button("🚀 Bắt Đầu Dịch & Lồng Tiếng", variant="primary", size="lg")

                with gr.Column(scale=1):
                    vid_out = gr.Video(label="Kết quả: Video đã lồng tiếng")
                    txt_out = gr.Textbox(label="Nội dung nhận diện & Bản dịch chi tiết", lines=8, interactive=False)

            btn_vid.click(
                fn=process_video,
                inputs=[vid_in, src_lang_dd, target_voice_dd, bgm_chk],
                outputs=[vid_out, txt_out]
            )

        # TAB 2: DỊCH VĂN BẢN
        with gr.TabItem("📝 Dịch Văn Bản Nhanh"):
            with gr.Row():
                with gr.Column():
                    txt_in = gr.Textbox(
                        label="Nhập văn bản cần dịch",
                        lines=7,
                        placeholder="Dán đoạn văn bản tiếng Trung, Anh, Nhật, Hàn... vào đây"
                    )
                    lang_dd = gr.Dropdown(
                        choices=["Tiếng Việt", "Tiếng Anh", "Tiếng Trung", "Tiếng Nhật", "Tiếng Hàn", "Tiếng Pháp"],
                        value="Tiếng Việt",
                        label="Dịch sang ngôn ngữ"
                    )
                    btn_txt = gr.Button("✨ Dịch Văn Bản", variant="primary")

                with gr.Column():
                    txt_res = gr.Textbox(label="Kết quả bản dịch", lines=9, interactive=False)

            btn_txt.click(
                fn=translate_text,
                inputs=[txt_in, lang_dd],
                outputs=txt_res
            )

port = int(os.environ.get("PORT", 7860))
demo.launch(server_name="0.0.0.0", server_port=port)
