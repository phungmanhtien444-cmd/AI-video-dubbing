import os
import asyncio
import tempfile
import shutil
import gradio as gr
import edge_tts
from faster_whisper import WhisperModel
from deep_translator import GoogleTranslator
from moviepy.editor import VideoFileClip, AudioFileClip, CompositeAudioClip
from pydub import AudioSegment

# Khởi tạo model Whisper tiny tối ưu cho RAM Render Free
model = WhisperModel("tiny", device="cpu", compute_type="int8")

# Danh sách giọng đọc Edge-TTS tiếng Việt
VOICES = {
    "Nữ miền Nam - Hoài My (Tự nhiên)": "vi-VN-HoaiMyNeural",
    "Nam miền Bắc - Nam Minh (Trầm ấm)": "vi-VN-NamMinhNeural",
}

async def generate_tts(text, voice, output_path, rate="+0%"):
    communicate = edge_tts.Communicate(text, voice, rate=rate)
    await communicate.save(output_path)

def dub_video(video_path, voice_label, keep_bg_audio, bg_volume_db):
    if not video_path:
        return None, "Vui lòng tải video lên trước."

    voice_id = VOICES[voice_label]
    temp_dir = tempfile.mkdtemp()
    
    # Copy file đầu vào vào thư mục tạm để tránh lỗi đọc metadata từ đường dẫn Gradio
    safe_input_path = os.path.join(temp_dir, "input_video.mp4")
    shutil.copy(video_path, safe_input_path)

    orig_audio_path = os.path.join(temp_dir, "orig_audio.wav")
    final_tts_path = os.path.join(temp_dir, "final_tts.mp3")
    output_video_path = os.path.join(temp_dir, "dubbed_video.mp4")

    video = None
    final_video = None

    try:
        # 1. Tách âm thanh gốc
        video = VideoFileClip(safe_input_path)
        if video.audio is None:
            return None, "Video này không có âm thanh."
        
        duration = video.duration
        video_fps = video.fps if (video.fps and video.fps > 0) else 24
        video.audio.write_audiofile(orig_audio_path, fps=44100, logger=None)

        # 2. Nhận diện giọng nói & tự động phát hiện ngôn ngữ
        segments, info = model.transcribe(orig_audio_path, beam_size=5)
        detected_lang = info.language

        combined_tts = AudioSegment.silent(duration=int(duration * 1000))
        translator = GoogleTranslator(source="auto", target="vi")
        transcript_log = [f"Ngôn ngữ phát hiện: {detected_lang}\n"]

        # 3. Dịch và tạo giọng đọc khớp mốc thời gian
        for i, seg in enumerate(segments):
            orig_text = seg.text.strip()
            if not orig_text:
                continue

            translated_text = translator.translate(orig_text)
            transcript_log.append(f"[{seg.start:.1f}s - {seg.end:.1f}s]: {translated_text}")

            seg_tts_path = os.path.join(temp_dir, f"seg_{i}.mp3")
            asyncio.run(generate_tts(translated_text, voice_id, seg_tts_path))

            tts_clip = AudioSegment.from_file(seg_tts_path)
            target_duration_ms = int((seg.end - seg.start) * 1000)

            # Điều chỉnh tốc độ đọc nếu câu dịch dài hơn khung thoại gốc
            if len(tts_clip) > target_duration_ms and target_duration_ms > 300:
                speed_ratio = min(len(tts_clip) / target_duration_ms, 1.4)
                rate_str = f"+{int((speed_ratio - 1) * 100)}%"
                asyncio.run(generate_tts(translated_text, voice_id, seg_tts_path, rate=rate_str))
                tts_clip = AudioSegment.from_file(seg_tts_path)

            combined_tts = combined_tts.overlay(tts_clip, position=int(seg.start * 1000))

        combined_tts.export(final_tts_path, format="mp3")

        # 4. Xử lý giữ nhạc nền & lọc bớt giọng nói gốc
        tts_audio_clip = AudioFileClip(final_tts_path)
        if keep_bg_audio:
            bg_seg = AudioSegment.from_file(orig_audio_path)
            bg_filtered = bg_seg.low_pass_filter(300).overlay(bg_seg.high_pass_filter(3400))
            bg_filtered = bg_filtered + bg_volume_db
            bg_path = os.path.join(temp_dir, "bg_audio.mp3")
            bg_filtered.export(bg_path, format="mp3")

            bg_audio_clip = AudioFileClip(bg_path)
            final_audio = CompositeAudioClip([bg_audio_clip, tts_audio_clip])
        else:
            final_audio = tts_audio_clip

        # 5. Xuất video (dùng temp_audiofile cố định để tránh lỗi metadata_errors trên Linux/Render)
        temp_aac = os.path.join(temp_dir, "temp-audio.m4a")
        final_video = video.set_audio(final_audio)
        final_video.write_videofile(
            output_video_path,
            codec="libx264",
            audio_codec="aac",
            temp_audiofile=temp_aac,
            remove_temp=True,
            fps=video_fps,
            preset="ultrafast",
            logger=None
        )

        return output_video_path, "\n".join(transcript_log)

    except Exception as e:
        return None, f"Lỗi xử lý video: {str(e)}"

    finally:
        if video:
            video.close()
        if final_video:
            final_video.close()

# Giao diện Gradio
with gr.Blocks(title="AI Video Dubbing") as demo:
    gr.Markdown("## 🎬 Tự Động Dịch & Lồng Tiếng Video AI")
    with gr.Row():
        with gr.Column():
            video_input = gr.Video(label="Tải video gốc lên")
            voice_dropdown = gr.Dropdown(
                choices=list(VOICES.keys()),
                value="Nữ miền Nam - Hoài My (Tự nhiên)",
                label="Chọn giọng đọc tiếng Việt"
            )
            keep_bg = gr.Checkbox(value=True, label="Giữ lại nhạc nền gốc (giảm tiếng nhân vật)")
            bg_vol = gr.Slider(minimum=-30, maximum=0, value=-12, step=1, label="Âm lượng nhạc nền (dB)")
            run_btn = gr.Button("Bắt đầu lồng tiếng", variant="primary")
        with gr.Column():
            video_output = gr.Video(label="Video đã lồng tiếng")
            log_output = gr.Textbox(label="Nội dung đã dịch", lines=10)

    run_btn.click(
        fn=dub_video,
        inputs=[video_input, voice_dropdown, keep_bg, bg_vol],
        outputs=[video_output, log_output]
    )

if __name__ == "__main__":
    port = int(os.environ.get("PORT", 7860))
    demo.launch(server_name="0.0.0.0", server_port=port)
