# Backend - Sales Validator

## Run (Windows / Linux / Mac)

```bash
cd backend
python -m venv .venv
# Windows:
.venv\Scripts\activate
# mac/linux:
# source .venv/bin/activate

pip install -r requirements.txt

copy .env.example .env
# edit .env: SECRET_KEY dan (Windows) set TESSERACT_CMD jika perlu

uvicorn app.main:app --reload --host 0.0.0.0 --port 8000
