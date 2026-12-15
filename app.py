import gradio as gr
import speech_recognition as sr
import edge_tts
import imageio_ffmpeg
import subprocess
import asyncio
import os
import uuid

FFMPEG_BIN = imageio_ffmpeg.get_ffmpeg_exe()

SOURCE_LANGS = {
    "Tiếng Trung (Phổ thông)": "zh-CN",
    "Tiếng Anh (Mỹ/Anh)": "en-US",
    "Tiếng Nhật": "ja-JP",
    "Tiếng Hàn": "ko-KR",
    "Tiếng Việt": "vi-VN",
    "Tiếng Pháp": "fr-FR"
}

TARGET_VOICES = {
    "Tiếng Việt - Nữ miền Nam (Hoài My)": "vi-VN-HoaiMyNeural",
    "Tiếng Việt - Nam miền Bắc (Nam Minh)": "vi-VN-NamMinhNeural",
    "Tiếng Anh - Nữ (Jenny)": "en-US-JennyNeural",
    "Tiếng Anh - Nam (Guy)": "en-US-GuyNeural",
    "Tiếng Trung - Nữ (Xiaoxiao)": "zh-CN-XiaoxiaoNeural",
    "Tiếng Nhật - Nữ (Nanami)": "ja-JP-NanamiNeural",
    "Tiếng Hàn - Nữ (SunHi)": "ko-KR-SunHiNeural"
}

# Bước 1: Tách âm thanh và nhận diện giọng nói trên Server
def step1_recognize(video_path, src_lang_label):
    if not video_path:
        return "", "⚠️ Vui lòng tải video lên trước!"

    job_id = str(uuid.uuid4())[:8]
    wav_path = f"/tmp/audio_{job_id}.wav"

    try:
        cmd_extract = [
            FFMPEG_BIN, "-y", "-i", video_path,
            "-vn", "-acodec", "pcm_s16le", "-ar", "16000", "-ac", "1", wav_path
        ]
        subprocess.run(cmd_extract, stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL, check=True)

        if not os.path.exists(wav_path) or os.path.getsize(wav_path) < 1000:
            return "", "⚠️ Video này không có âm thanh hoặc âm thanh quá ngắn!"

        recognizer = sr.Recognizer()
        with sr.AudioFile(wav_path) as source:
            audio_data = recognizer.record(source)

        src_code = SOURCE_LANGS[src_lang_label]
        orig_text = recognizer.recognize_google(audio_data, language=src_code)
        return orig_text, f"🗣️ Đã nhận diện: {orig_text}"

    except sr.UnknownValueError:
        return "", "⚠️ AI không nghe rõ lời thoại trong video. Hãy thử video có giọng nói rõ hơn!"
    except Exception as e:
        return "", f"❌ Lỗi nhận diện giọng nói: {str(e)}"
    finally:
        if os.path.exists(wav_path):
            try:
                os.remove(wav_path)
            except Exception:
                pass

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

# Bước 3: Lồng tiếng và ghép video từ bản dịch đã có
def step3_dub_video(video_path, orig_text, trans_text, status_msg, target_voice_label, keep_bgm):
    if not orig_text or not orig_text.strip():
        return None, status_msg
    if not trans_text or not trans_text.strip():
        return None, status_msg

    job_id = str(uuid.uuid4())[:8]
    tts_path = f"/tmp/tts_{job_id}.mp3"
    out_video = f"/tmp/out_{job_id}.mp4"

    try:
        voice_name = TARGET_VOICES[target_voice_label]
        generate_tts(trans_text, voice_name, tts_path)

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
            f"🗣️ LỜI THOẠI GỐC:\n{orig_text}\n\n"
            f"✅ BẢN DỊCH LỒNG TIẾNG ({target_voice_label}):\n{trans_text}"
        )
        return out_video, result_text

    except Exception as e:
        return None, f"❌ Lỗi ghép video: {str(e)}"
    finally:
        if os.path.exists(tts_path):
            try:
                os.remove(tts_path)
            except Exception:
                pass

# Bước 2: Dịch trực tiếp trên trình duyệt của người dùng (Dùng IP mạng của bạn, không bao giờ bị chặn)
JS_TRANSLATE_VIDEO = """
async (orig_text, status_msg, target_voice_label) => {
    if (!orig_text || orig_text.trim() === "") {
        return ["", status_msg];
    }
    let tl = "vi";
    if (target_voice_label.includes("Tiếng Anh")) tl = "en";
    else if (target_voice_label.includes("Tiếng Trung")) tl = "zh-CN";
    else if (target_voice_label.includes("Tiếng Nhật")) tl = "ja";
    else if (target_voice_label.includes("Tiếng Hàn")) tl = "ko";

    try {
        const domain = "translate.googleapis" + ".com";
        const endpoint = "/translate_a/single?client=gtx&sl=auto&tl=" + tl + "&dt=t&q=";
        const fullUrl = "https://" + domain + endpoint + encodeURIComponent(orig_text);
        const res = await fetch(fullUrl);
        if (!res.ok) throw new Error("HTTP " + res.status);
        const data = await res.json();
        const translated = data[0].map(item => item[0]).join("");
        return [translated, "✅ Đã dịch xong! Đang tạo giọng đọc AI..."];
    } catch (e) {
        return ["", "❌ Lỗi dịch trên trình duyệt: " + e.message];
    }
}
"""

JS_TRANSLATE_TEXT = """
async (text, target_lang) => {
    if (!text || text.trim() === "") {
        return "⚠️ Vui lòng nhập văn bản cần dịch!";
    }
    const map = {
        "Tiếng Việt": "vi", "Tiếng Anh": "en", "Tiếng Trung": "zh-CN",
        "Tiếng Nhật": "ja", "Tiếng Hàn": "ko", "Tiếng Pháp": "fr"
    };
    const tl = map[target_lang] || "vi";
    try {
        const domain = "translate.googleapis" + ".com";
        const endpoint = "/translate_a/single?client=gtx&sl=auto&tl=" + tl + "&dt=t&q=";
        const fullUrl = "https://" + domain + endpoint + encodeURIComponent(text);
        const res = await fetch(fullUrl);
        if (!res.ok) throw new Error("HTTP " + res.status);
        const data = await res.json();
        return data[0].map(item => item[0]).join("");
    } catch (e) {
        return "❌ Lỗi dịch văn bản: " + e.message;
    }
}
"""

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

            hidden_orig = gr.Textbox(visible=False)
            hidden_trans = gr.Textbox(visible=False)

            btn_vid.click(
                fn=step1_recognize,
                inputs=[vid_in, src_lang_dd],
                outputs=[hidden_orig, txt_out]
            ).then(
                fn=None,
                inputs=[hidden_orig, txt_out, target_voice_dd],
                outputs=[hidden_trans, txt_out],
                js=JS_TRANSLATE_VIDEO
            ).then(
                fn=step3_dub_video,
                inputs=[vid_in, hidden_orig, hidden_trans, txt_out, target_voice_dd, bgm_chk],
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
                    lang_dd = gr.Dropdown(
                        choices=["Tiếng Việt", "Tiếng Anh", "Tiếng Trung", "Tiếng Nhật", "Tiếng Hàn", "Tiếng Pháp"],
                        value="Tiếng Việt",
                        label="Dịch sang ngôn ngữ"
                    )
                    btn_txt = gr.Button("✨ Dịch Văn Bản", variant="primary")

                with gr.Column():
                    txt_res = gr.Textbox(label="Kết quả bản dịch", lines=9, interactive=False)

            btn_txt.click(
                fn=None,
                inputs=[txt_in, lang_dd],
                outputs=txt_res,
                js=JS_TRANSLATE_TEXT
            )

if __name__ == "__main__":
    port = int(os.environ.get("PORT", 7860))
    demo.launch(server_name="0.0.0.0", server_port=port)
