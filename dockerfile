# Python 3.10 기반 이미지 사용 (audioop 포함됨)
FROM python:3.10-slim

# 시스템 패키지 설치
RUN apt-get update && apt-get install -y \
    ffmpeg \
    flac \
    libsndfile1 \
    build-essential \
    libffi-dev \
    libssl-dev \
    libasound2 \
    && rm -rf /var/lib/apt/lists/*

# 작업 디렉토리 설정
WORKDIR /app

# requirements 복사 및 설치
COPY requirements.txt .
RUN pip install --no-cache-dir -r requirements.txt

# 앱 파일 복사
COPY . .

# Flask 앱 실행
CMD ["python", "app.py"]