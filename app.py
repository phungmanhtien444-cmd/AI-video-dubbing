import gradio as gr
import speech_recognition as sr
from deep_translator import GoogleTranslator
import edge_tts
import imageio_ffmpeg
import subprocess
import asyncio
import urllib.request
import urllib.parse
import json
import os
import uuid

FFMPEG_BIN = imageio_ffmpeg.get_ffmpeg_exe()

SOURCE_LANGS = {
    "Tiếng Trung (Phổ thông)": {"sr": "zh-CN", "iso": "zh-CN"},
    "Tiếng Anh (Mỹ/Anh)": {"sr": "en-US", "iso": "en"},
    "Tiếng Nhật": {"sr": "ja-JP", "iso": "ja"},
    "Tiếng Hàn": {"sr": "ko-KR", "iso": "ko"},
    "Tiếng Việt": {"sr": "vi-VN", "iso": "vi"},
    "Tiếng Pháp": {"sr": "fr-FR", "iso": "fr"}
}

TARGET_VOICES = {
    "Tiếng Việt - Nữ miền Nam (Hoài My)": {"iso": "vi", "voice": "vi-VN-HoaiMyNeural"},
    "Tiếng Việt - Nam miền Bắc (Nam Minh)": {"iso": "vi", "voice": "vi-VN-NamMinhNeural"},
    "Tiếng Anh - Nữ (Jenny)": {"iso": "en", "voice": "en-US-JennyNeural"},
    "Tiếng Anh - Nam (Guy)": {"iso": "en", "voice": "en-US-GuyNeural"},
    "Tiếng Trung - Nữ (Xiaoxiao)": {"iso": "zh-CN", "voice": "zh-CN-XiaoxiaoNeural"},
    "Tiếng Nhật - Nữ (Nanami)": {"iso": "ja", "voice": "ja-JP-NanamiNeural"},
    "Tiếng Hàn - Nữ (SunHi)": {"iso": "ko", "voice": "ko-KR-SunHiNeural"}
}

def translate_safe(text, src_iso, target_iso):
    if not text or src_iso == target_iso:
        return text

    # Cách 1: Gọi trực tiếp API MyMemory (Không bị chặn IP Render)
    try:
        query = urllib.parse.urlencode({
            "q": text.encode("utf-8"),
            "langpair": f"{src_iso}|{target_iso}"
        })
        api_url = "https://" + "api.mymemory.translated.net/get?" + query
        req = urllib.request.Request(api_url, headers={"User-Agent": "Mozilla/5.0"})
        with urllib.request.urlopen(req, timeout=15) as resp:
            raw = resp.read().decode("utf-8")
            data = json.loads(raw)
            result = data.get("responseData", {}).get("translatedText", "")
            if result and "MYMEMORY WARNING" not in result.upper():
                return result
    except Exception:
        pass

    # Cách 2: Dự phòng bằng GoogleTranslator
    return GoogleTranslator(source="auto", target=target_iso).translate(text)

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
        # 1. Tách âm thanh bằng FFmpeg
        cmd_extract = [
            FFMPEG_BIN, "-y", "-i", video_path,
            "-vn", "-acodec", "pcm_s16le", "-ar", "16000", "-ac", "1", wav_path
        ]
        subprocess.run(cmd_extract, stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL, check=True)

        if not os.path.exists(wav_path) or os.path.getsize(wav_path) < 1000:
            return None, "⚠️ Video này không có âm thanh hoặc âm thanh quá ngắn!"

        # 2. Nhận diện giọng nói thành văn bản
        recognizer = sr.Recognizer()
        with sr.AudioFile(wav_path) as source:
            audio_data = recognizer.record(source)

        src_info = SOURCE_LANGS[src_lang_label]
        try:
            orig_text = recognizer.recognize_google(audio_data, language=src_info["sr"])
        except sr.UnknownValueError:
            return None, "⚠️ AI không nghe rõ lời thoại trong video. Hãy thử video có giọng nói rõ hơn!"
        except sr.RequestError as e:
            return None, f"⚠️ Lỗi kết nối nhận diện giọng nói: {e}"

        # 3. Dịch văn bản sang ngôn ngữ đích
        target_info = TARGET_VOICES[target_voice_label]
        trans_text = translate_safe(orig_text, src_info["iso"], target_info["iso"])

        # 4. Tạo giọng đọc AI
        generate_tts(trans_text, target_info["voice"], tts_path)

        # 5. Ghép âm thanh mới vào video
        if keep_bgm:
            cmd_merge = [
                FFMPEG_BIN, "-y", "-i", video_path, "-i", tts_path,
                "-filter_complex", "[0:a]volume=0.15[a0];[1:a]volume=1.2[a1];[a0][a1]amix=inputs=2:duration=first[aout]",
                "-map", "0:v", "-map", "[aout]",
                "-c:v", "copy", "-c:a", "aac", out_video
            ]
        else:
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
        return None, f"❌ Lỗi xử lý: {str(e)}"

    finally:
        for temp_f in [wav_path, tts_path]:
            if os.path.exists(temp_f):
                try:
                    os.remove(temp_f)
                except Exception:
                    pass

def translate_text(text, src_lang, target_lang):
    if not text or not text.strip():
        return "⚠️ Vui lòng nhập văn bản cần dịch!"
    try:
        iso_map = {
            "Tiếng Việt": "vi",
            "Tiếng Anh": "en",
            "Tiếng Trung": "zh-CN",
            "Tiếng Nhật": "ja",
            "Tiếng Hàn": "ko",
            "Tiếng Pháp": "fr"
        }
        return translate_safe(text, iso_map[src_lang], iso_map[target_lang])
    except Exception as e:
        return f"❌ Lỗi dịch văn bản: {str(e)}"

with gr.Blocks(title="AI Dịch & Lồng Tiếng Video") as demo:
    gr.Markdown(
        """
        # 🎬 Ứng Dụng AI Tự Động Dịch & Lồng Tiếng Video Đa Ngôn Ngữ
        *Đồ án Training-Free AI: Sử dụng mô hình Pretrained **Speech-to-Text** + **Neural Machine Translation** + **Microsoft Edge-TTS**.*
        """
    )

    with gr.Tabs():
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
                    btn_vid = gr.Button("🚀 Bắt Đầu Dịch & Lồng Tiếng", variant="primary")

                with gr.Column(scale=1):
                    vid_out = gr.Video(label="Kết quả: Video đã lồng tiếng")
                    txt_out = gr.Textbox(label="Nội dung nhận diện & Bản dịch chi tiết", lines=8, interactive=False)

            btn_vid.click(
                fn=process_video,
                inputs=[vid_in, src_lang_dd, target_voice_dd, bgm_chk],
                outputs=[vid_out, txt_out]
            )

        with gr.TabItem("📝 Dịch Văn Bản Nhanh"):
            with gr.Row():
                with gr.Column():
                    txt_in = gr.Textbox(
                        label="Nhập văn bản cần dịch",
                        lines=7,
                        placeholder="Dán đoạn văn bản tiếng Trung, Anh, Nhật, Hàn... vào đây"
                    )
                    with gr.Row():
                        src_txt_dd = gr.Dropdown(
                            choices=["Tiếng Trung", "Tiếng Anh", "Tiếng Việt", "Tiếng Nhật", "Tiếng Hàn", "Tiếng Pháp"],
                            value="Tiếng Trung",
                            label="Ngôn ngữ gốc"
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
                inputs=[txt_in, src_txt_dd, lang_dd],
                outputs=txt_res
            )

if __name__ == "__main__":
    port = int(os.environ.get("PORT", 7860))
    demo.launch(server_name="0.0.0.0", server_port=port)
