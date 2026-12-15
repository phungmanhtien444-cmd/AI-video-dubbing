import os
import asyncio
import tempfile
import shutil
import gradio as gr
from faster_whisper import WhisperModel
from deep_translator import GoogleTranslator
import edge_tts
from pydub import AudioSegment
from moviepy.editor import VideoFileClip, AudioFileClip

# Dùng bản 'tiny' (chỉ ~75MB) để tự động nhận diện ngôn ngữ và không bao giờ tràn 512MB RAM của Render Free
whisper_model = WhisperModel("tiny", device="cpu", compute_type="int8")

# Danh sách đa dạng giọng đọc tiếng Việt
VOICE_OPTIONS = {
    "Nữ miền Nam - Hoài My (Tự nhiên)": ("vi-VN-HoaiMyNeural", "+0Hz", "+0%"),
    "Nam miền Bắc - Nam Minh (Trầm ấm)": ("vi-VN-NamMinhNeural", "+0Hz", "+0%"),
    "Giọng Review Phim - Nam nhanh": ("vi-VN-NamMinhNeural", "+2Hz", "+15%"),
    "Giọng Review Phim - Nữ nhanh": ("vi-VN-HoaiMyNeural", "+2Hz", "+15%"),
    "Giọng Kể Chuyện - Trầm sâu": ("vi-VN-NamMinhNeural", "-15Hz", "-5%"),
    "Giọng Trẻ Em / Hoạt Hình - Nhí nhảnh": ("vi-VN-HoaiMyNeural", "+35Hz", "+5%")
}

async def generate_tts_segment(text, voice, pitch, rate, output_path):
    communicate = edge_tts.Communicate(text, voice, pitch=pitch, rate=rate)
    await communicate.save(output_path)

def process_video(video_path, voice_choice, bgm_volume_db):
    if not video_path:
        return None, "Vui lòng tải video lên trước!"

    work_dir = tempfile.mkdtemp()
    try:
        # 1. Trích xuất âm thanh gốc từ video
        video = VideoFileClip(video_path)
        raw_audio_path = os.path.join(work_dir, "raw_audio.wav")
        video.audio.write_audiofile(raw_audio_path, logger=None)

        # 2. Xử lý giữ âm thanh nền (Giảm âm lượng nền gốc để làm nổi bật giọng lồng tiếng)
        base_audio = AudioSegment.from_wav(raw_audio_path)
        # Lọc bớt tần số giọng nói trung tâm và hạ âm lượng nền theo mức người dùng chọn
        bgm_audio = base_audio.low_pass_filter(300) + base_audio.high_pass_filter(3000)
        bgm_audio = bgm_audio - abs(bgm_volume_db)

        # 3. Tự động nhận diện ngôn ngữ & lấy mốc thời gian từng câu
        segments, info = whisper_model.transcribe(raw_audio_path, beam_size=3)
        detected_lang = info.language

        voice_name, base_pitch, base_rate_str = VOICE_OPTIONS[voice_choice]
        base_rate_val = int(base_rate_str.replace("%", "").replace("+", ""))
        translator = GoogleTranslator(source='auto', target='vi')

        transcript_log = [f"✅ Ngôn ngữ gốc tự động nhận diện: {detected_lang.upper()}\n"]

        # 4. Dịch từng câu và căn chỉnh tốc độ khớp với video
        for idx, seg in enumerate(segments):
            orig_text = seg.text.strip()
            if not orig_text:
                continue

            start_ms = int(seg.start * 1000)
            end_ms = int(seg.end * 1000)
            target_duration_ms = end_ms - start_ms if target_duration_ms <= 0:
                continue

            vi_text = translator.translate(orig_text)
            transcript_log.append(f"[{seg.start:.1f}s - {seg.end:.1f}s]: {orig_text} ➔ {vi_text}")

            # Tạo âm thanh thử để đo độ dài thực tế
            temp_tts = os.path.join(work_dir, f"seg_{idx}_raw.mp3")
            asyncio.run(generate_tts_segment(vi_text, voice_name, base_pitch, base_rate_str, temp_tts))
            
            seg_audio = AudioSegment.from_mp3(temp_tts)
            actual_duration_ms = len(seg_audio)

            # Tự động tăng tốc độ đọc nếu câu tiếng Việt dài hơn thời gian nhân vật nói
            if actual_duration_ms > target_duration_ms:
                speed_ratio = actual_duration_ms / target_duration_ms
                extra_rate = min(int((speed_ratio - 1) * 100), 65)
                adjusted_rate = f"+{base_rate_val + extra_rate}%"
                
                synced_tts = os.path.join(work_dir, f"seg_{idx}_synced.mp3")
                asyncio.run(generate_tts_segment(vi_text, voice_name, base_pitch, adjusted_rate, synced_tts))
                seg_audio = AudioSegment.from_mp3(synced_tts)

            # Chèn giọng lồng tiếng vào đúng mốc thời gian trên nền nhạc gốc
            bgm_audio = bgm_audio.overlay(seg_audio, position=start_ms)

        # 5. Xuất âm thanh và ghép vào video
        dubbed_audio_path = os.path.join(work_dir, "dubbed_audio.wav")
        bgm_audio.export(dubbed_audio_path, format="wav")

        output_video_path = os.path.join(tempfile.gettempdir(), "output_dubbed.mp4")
        new_audio_clip = AudioFileClip(dubbed_audio_path)
        final_video = video.set_audio(new_audio_clip)
        final_video.write_videofile(output_video_path, codec="libx264", audio_codec="aac", logger=None)

        video.close()
        new_audio_clip.close()
        final_video.close()

        return output_video_path, "\n".join(transcript_log)

    except Exception as e:
        return None, f"❌ Lỗi xử lý: {str(e)}"
    finally:
        shutil.rmtree(work_dir, ignore_errors=True)

# Giao diện Web
with gr.Blocks(theme=gr.themes.Soft()) as demo:
    gr.Markdown("# 🎬 AI Dịch & Lồng Tiếng Video Tự Động")
    gr.Markdown("Tự động nhận diện ngôn ngữ • Giữ âm thanh nền • Khớp thời gian từng câu • Đa dạng giọng đọc")
    
    with gr.Row():
        with gr.Column():
            video_input = gr.Video(label="1. Tải video lên (Khuyên dùng video dưới 1 phút)")
            voice_dropdown = gr.Dropdown(
                choices=list(VOICE_OPTIONS.keys()),
                value="Nữ miền Nam - Hoài My (Tự nhiên)",
                label="Chọn giọng đọc tiếng Việt"
            )
            bgm_slider = gr.Slider(
                minimum=5, maximum=25, value=12, step=1,label="Mức giảm âm thanh nền gốc (dB) - Kéo cao để nghe rõ tiếng Việt hơn"
            )
            submit_btn = gr.Button("🚀 Dịch & Lồng Tiếng Ngay", variant="primary")
            
        with gr.Column():
            video_output = gr.Video(label="2. Kết quả")
            log_output = gr.Textbox(label="Chi tiết bản dịch & mốc thời gian", lines=10)

    submit_btn.click(
        fn=process_video,
        inputs=[video_input, voice_dropdown, bgm_slider],
        outputs=[video_output, log_output]
    )

if __name__ == "__main__":
    port = int(os.environ.get("PORT", 7860))
    demo.launch(server_name="0.0.0.0", server_port=port)
