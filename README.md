# AI Voice Chat (Python + Dify)

실시간 음성 인식 및 AI 대화 애플리케이션.

## 주요 기능

- 실시간 음성 인식 (Google Speech Recognition)
- 무음 감지 후 자동 Dify AI 응답
- 채팅 형태의 대화 인터페이스
- 대화 세션 관리 및 초기화

## 기술 스택

- **Backend**: Python, Flask, Flask-SocketIO
- **Frontend**: HTML, CSS, JavaScript, Socket.IO
- **음성 인식**: Google Speech Recognition
- **AI 응답**: Dify API
- **실시간 통신**: WebSocket (Socket.IO)

## 설치 및 실행

### 1. Python 가상환경 생성 및 활성화
```bash
python -m venv venv
source venv/bin/activate  # Linux/Mac
# 또는
venv\Scripts\activate     # Windows
```

### 2. 의존성 설치
```bash
pip install -r requirements.txt
brew install ffmpeg
```

### 3. 환경 변수 설정
`.env.example` 파일을 `.env`로 복사하고 필요한 값들을 설정:

```bash
cp .env .env
```

`.env` 파일에서 다음 값들을 설정:
- `DIFY_API_URL`: Dify API URL (예: https://api.dify.ai/v1)
- `DIFY_API_KEY`: Dify API 키

### 4. 서버 실행
```bash
python app.py
```

### 5. 웹 브라우저에서 접속
`http://localhost:5555`으로 접속.

## 사용 방법

1. 웹페이지에 접속하면 마이크 권한을 요창
2. "음성 시작" 버튼을 클릭하여 음성 인식을 시작
3. 말을 하면 실시간으로 텍스트가 변환
4. 1초간 침묵하면 자동으로 Dify AI가 응답
5. "대화 초기화" 버튼으로 대화 새로 시작

## 프로젝트 구조

```
ai-voice-chat/
├── app.py                 # Flask 메인 애플리케이션
├── transcribe_handler.py  # 음성 인식 서비스 처리 모듈
├── requirements.txt       # Python 의존성
├── .env.example          # 환경변수 예시
├── templates/
│   └── index.html        # 메인 HTML 템플릿
└── static/
    ├── style.css         # CSS 스타일
    └── script.js         # JavaScript 클라이언트
```

## API 설정

### Dify API
1. Dify 플랫폼에서 애플리케이션 생성
2. API 키 발급
3. API URL과 키를 `.env` 파일에 설정

## 주의사항

- HTTPS 환경에서만 마이크 접근이 가능합니다.
- 외부 서비스 사용에 따른 비용이 발생할 수 있습니다.