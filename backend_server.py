import os
import tempfile
import shutil
import replicate
from fastapi import FastAPI, UploadFile, File, Form, HTTPException, Header
from fastapi.middleware.cors import CORSMiddleware
from fastapi.responses import JSONResponse

# Inisialisasi aplikasi FastAPI
app = FastAPI(title="MOTION AI STUDIO - Backend API")

# Aktifkan CORS agar frontend HTML bisa berkomunikasi dengan backend ini
app.add_middleware(
    CORSMiddleware,
    allow_origins=["*"],  # Ganti dengan domain Anda saat production
    allow_credentials=True,
    allow_methods=["*"],
    allow_headers=["*"],
)

# API Key opsional untuk mengamankan endpoint backend Anda sendiri
SERVER_API_KEY = os.getenv("MOTION_AI_SERVER_KEY", "sk-motion-lokal-12345")

# Token asli dari akun Replicate Anda (wajib diisi di environment variable)
REPLICATE_API_TOKEN = os.getenv("REPLICATE_API_TOKEN", "")


@app.get("/")
def health_check():
    """Cek apakah server backend sedang berjalan."""
    return {
        "status": "online",
        "service": "MOTION AI STUDIO Backend",
        "endpoint": "/v1/motion-transfer"
    }


@app.post("/v1/motion-transfer")
async def motion_transfer(
    video_reference: UploadFile = File(...),
    image_reference: UploadFile = File(...),
    motion_strength: int = Form(85),
    aspect_ratio: str = Form("9:16"),
    quality: str = Form("1080p"),
    preserve_identity: str = Form("true"),
    authorization: str = Header(None)
):
    """
    Endpoint utama yang dipanggil oleh website MOTION AI STUDIO.
    """
    # 1. Validasi API Key Bearer Token dari Frontend
    if SERVER_API_KEY:
        expected_auth = f"Bearer {SERVER_API_KEY}"
        if authorization != expected_auth:
            raise HTTPException(status_code=401, detail="API Key tidak valid atau tidak ditemukan.")

    # 2. Pastikan Replicate API Token sudah diatur
    if not REPLICATE_API_TOKEN:
        raise HTTPException(
            status_code=500,
            detail="REPLICATE_API_TOKEN belum diatur di server. Silakan dapatkan token di replicate.com."
        )

    # 3. Simpan file sementara untuk dikirim ke AI Engine
    temp_dir = tempfile.mkdtemp()
    video_path = os.path.join(temp_dir, video_reference.filename or "ref_video.mp4")
    image_path = os.path.join(temp_dir, image_reference.filename or "ref_image.png")

    try:
        with open(video_path, "wb") as v_out:
            shutil.copyfileobj(video_reference.file, v_out)

        with open(image_path, "wb") as i_out:
            shutil.copyfileobj(image_reference.file, i_out)

        # 4. Jalankan model AI Motion Transfer via Replicate
        os.environ["REPLICATE_API_TOKEN"] = REPLICATE_API_TOKEN

        with open(video_path, "rb") as v_file, open(image_path, "rb") as i_file:
            output = replicate.run(
                "fofr/live-portrait:067dd98cc3e5cb396c4a9efb4bba3eec6c4a9d271211325c477518fc6485e146",
                input={
                    "driving_video": v_file,
                    "source_image": i_file,
                }
            )

        # 5. Ambil URL hasil video MP4 dari respons AI
        video_url = ""
        if isinstance(output, str):
            video_url = output
        elif isinstance(output, list) and len(output) > 0:
            video_url = str(output[0])
        elif hasattr(output, "url"):
            video_url = output.url

        if not video_url:
            raise HTTPException(status_code=500, detail="Model AI tidak mengembalikan URL video.")

        return JSONResponse(content={
            "status": "success",
            "video_url": video_url,
            "parameters": {
                "motion_strength": motion_strength,
                "aspect_ratio": aspect_ratio,
                "quality": quality,
                "preserve_identity": preserve_identity
            }
        })

    except Exception as e:
        raise HTTPException(status_code=500, detail=f"Gagal memproses motion transfer: {str(e)}")

    finally:
        # Bersihkan file sementara dari server
        shutil.rmtree(temp_dir, ignore_errors=True)
