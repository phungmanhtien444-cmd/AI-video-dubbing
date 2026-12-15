import gradio as gr
import asyncio
import edge_tts
from faster_whisper import WhisperModel
from deep_translator import GoogleTranslator
from moviepy.editor import VideoFileClip, AudioFileClip, CompositeAudioClip
import gc
import os

# Khởi tạo biến trống để web mở lên ngay lập tức không bị treo khi deploy
whisper_model = None

VOICES = {
    "Nữ miền Nam - Hoài My (Tự nhiên)": "vi-VN-HoaiMyNeural",
    "Nam miền Bắc - Nam Minh (Tự nhiên)": "vi-VN-NamMinhNeural",
    "Tiếng Anh - Jenny": "en-US-JennyNeural"
}

LANG_CODES = {
    "Nữ miền Nam - Hoài My (Tự nhiên)": "vi",
    "Nam miền Bắc - Nam Minh (Tự nhiên)": "vi",
    "Tiếng Anh - Jenny": "en"
}

async def make_tts(text, voice, out_path):
    communicate = edge_tts.Communicate(text, voice)
    await communicate.save(out_path)

def process_video(video_path, voice_choice, keep_bgm):
    global whisper_model
    if not video_path:
        return None, "Vui lòng tải video lên trước!"
    
    # Chỉ tải model AI khi người dùng bấm nút chạy
    if whisper_model is None:
        whisper_model = WhisperModel("tiny", device="cpu", compute_type="int8")
        
    # 1. Tách âm thanh
    video = VideoFileClip(video_path)
    if video.audio is None:
        video.close()
        return None, "Video này không có âm thanh!"
        
    audio_path = "temp_audio.wav"
    video.audio.write_audiofile(audio_path, logger=None)
    
    # 2. Nhận diện giọng nói
    segments, _ = whisper_model.transcribe(audio_path)
    orig_text = " ".join([seg.text for seg in segments]).strip()
    if not orig_text:
        video.close()
        return None, "Không nghe thấy giọng nói rõ ràng trong video!"
        
    # 3. Dịch văn bản
    target_code = LANG_CODES[voice_choice]
    trans_text = GoogleTranslator(source='auto', target=target_code).translate(orig_text)
    
    # 4. Tạo giọng đọc AI
    tts_path = "temp_tts.mp3"
    asyncio.run(make_tts(trans_text, VOICES[voice_choice], tts_path))
    
    # 5. Ghép âm thanh vào video
    new_voice = AudioFileClip(tts_path)
    if keep_bgm:
        bg_music = video.audio.volumex(0.15)
        final_audio = CompositeAudioClip([bg_music, new_voice])
    else:
        final_audio = new_voice
        
    final_video = video.set_audio(final_audio)
    out_video_path = "output_dubbed.mp4"
    final_video.write_videofile(out_video_path, codec="libx264", audio_codec="aac", preset="ultrafast", logger=None)
    
    # Giải phóng RAM ngay lập tức
    video.close()
    new_voice.close()
    gc.collect()
    
    result_info = f"--- VĂN BẢN GỐC ---\n{orig_text}\n\n--- BẢN DỊCH ---\n{trans_text}"
    return out_video_path, result_info

def translate_text_only(text, target_lang):
    if not text.strip():
        return "Vui lòng nhập nội dung cần dịch!"
    codes = {"Tiếng Việt": "vi", "Tiếng Anh": "en", "Tiếng Trung": "zh-CN", "Tiếng Nhật": "ja", "Tiếng Hàn": "ko"}
    return GoogleTranslator(source='auto', target=codes[target_lang]).translate(text)

# Tạo giao diện 2 Tab bằng Gradio
with gr.Blocks(title="AI Dịch & Lồng Tiếng") as demo:
    gr.Markdown("# 🎬 Hệ Thống AI Tự Động Dịch & Lồng Tiếng Video")
    
    with gr.Tabs():
        with gr.TabItem("🎥 Lồng Tiếng Video"):
            with gr.Row():
                with gr.Column():
                    vid_in = gr.Video(label="Tải video gốc lên (Nên dùng video ngắn 10-30s)")
                    voice_dd = gr.Dropdown(list(VOICES.keys()), value="Nữ miền Nam - Hoài My (Tự nhiên)", label="Chọn giọng đọc")
                    bgm_chk = gr.Checkbox(value=True, label="Giữ lại nhạc nền gốc (giảm tiếng nhân vật)")
                    btn_vid = gr.Button("🚀 Bắt đầu Lồng Tiếng", variant="primary")
                with gr.Column():
                    vid_out = gr.Video(label="Video đã lồng tiếng")
                    txt_out = gr.Textbox(label="Nội dung đã dịch", lines=6)
            btn_vid.click(process_video, inputs=[vid_in, voice_dd, bgm_chk], outputs=[vid_out, txt_out])
            
        with gr.TabItem("📝 Dịch Văn Bản"):
            with gr.Row():
                with gr.Column():
                    txt_in = gr.Textbox(label="Nhập văn bản cần dịch", lines=6, placeholder="Dán văn bản vào đây...")
                    lang_dd = gr.Dropdown(["Tiếng Việt", "Tiếng Anh", "Tiếng Trung", "Tiếng Nhật", "Tiếng Hàn"], value="Tiếng Việt", label="Dịch sang")
                    btn_txt = gr.Button("✨ Dịch Ngay", variant="primary")
                with gr.Column():
                    txt_res = gr.Textbox(label="Kết quả bản dịch", lines=8)
            btn_txt.click(translate_text_only, inputs=[txt_in, lang_dd], outputs=txt_res)

# Cấu hình cổng chạy chuẩn cho Render
port = int(os.environ.get("PORT", 7860))
demo.launch(server_name="0.0.0.0", server_port=port)
