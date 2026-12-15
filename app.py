import os
import tempfile
import shutil
import soundfile as sf
import gradio as gr
from faster_whisper import WhisperModel
from deep_translator import GoogleTranslator
import edge_tts
from pydub import AudioSegment
from moviepy.editor import VideoFileClip, AudioFileClip

whisper_model = WhisperModel("tiny", device="cpu", compute_type="int8")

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

async def process_video(video_path, voice_choice, keep_bg, bg_vol):
    if not video_path:
        return None, "Vui lòng tải video gốc lên trước!"

    work_dir = tempfile.mkdtemp()
    try:
        video = VideoFileClip(video_path)
        raw_audio_path = os.path.join(work_dir, "raw_audio.wav")
        # Xuất file WAV chuẩn 16kHz mono để Whisper đọc trực tiếp không cần qua thư viện av
        video.audio.write_audiofile(raw_audio_path, fps=16000, nbytes=2, codec="pcm_s16le", ffmpeg_params=["-ac", "1"], logger=None)

        base_audio = AudioSegment.from_wav(raw_audio_path)
        if keep_bg:
            bgm_audio = base_audio.low_pass_filter(300) + base_audio.high_pass_filter(3000)
            bgm_audio = bgm_audio - abs(bg_vol)
        else:
            bgm_audio = AudioSegment.silent(duration=len(base_audio))

        # Đọc mảng âm thanh bằng soundfile để tránh hoàn toàn lỗi av.open()
        audio_data, _ = sf.read(raw_audio_path, dtype="float32")
        segments, info = whisper_model.transcribe(audio_data, beam_size=3)
        detected_lang = info.language

        voice_name, base_pitch, base_rate_str = VOICE_OPTIONS[voice_choice]
        base_rate_val = int(base_rate_str.replace("%", "").replace("+", ""))
        translator = GoogleTranslator(source='auto', target='vi')

        transcript_log = [f"Ngôn ngữ gốc tự động nhận diện: {detected_lang.upper()}\n"]

        for idx, seg in enumerate(segments):
            orig_text = seg.text.strip()
            if not orig_text:
                continue

            start_ms = int(seg.start * 1000)
            end_ms = int(seg.end * 1000)
            target_duration_ms = end_ms - start_ms

            if target_duration_ms <= 0:
                continue

            vi_text = translator.translate(orig_text) 
            transcript_log.append(f"[{seg.start:.1f}s - {seg.end:.1f}s]: {orig_text} -> {vi_text}")

            temp_tts = os.path.join(work_dir, f"seg_{idx}_raw.mp3")
            await generate_tts_segment(vi_text, voice_name, base_pitch, base_rate_str, temp_tts)

            seg_audio = AudioSegment.from_mp3(temp_tts)
            actual_duration_ms = len(seg_audio)

            if actual_duration_ms > target_duration_ms:
                speed_ratio = actual_duration_ms / target_duration_ms
                extra_rate = min(int((speed_ratio - 1) * 100), 65)
                adjusted_rate = f"+{base_rate_val + extra_rate}%"

                synced_tts = os.path.join(work_dir, f"seg_{idx}_synced.mp3")
                await generate_tts_segment(vi_text, voice_name, base_pitch, adjusted_rate, synced_tts)
                seg_audio = AudioSegment.from_mp3(synced_tts)

            bgm_audio = bgm_audio.overlay(seg_audio, position=start_ms)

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
        return None, f"Lỗi xử lý: {str(e)}"
    finally:
        shutil.rmtree(work_dir, ignore_errors=True)

with gr.Blocks(title="AI Video Dubbing") as demo:
    gr.Markdown("## Tự Động Dịch & Lồng Tiếng Video AI")
    with gr.Row():
        with gr.Column():
            video_input = gr.Video(label="Tải video gốc lên")
            voice_dropdown = gr.Dropdown(
                choices=list(VOICE_OPTIONS.keys()),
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
        fn=process_video,
        inputs=[video_input, voice_dropdown, keep_bg, bg_vol],
        outputs=[video_output, log_output]
    )

if __name__ == "__main__":
    port = int(os.environ.get("PORT", 7860))
    demo.launch(server_name="0.0.0.0", server_port=port)
