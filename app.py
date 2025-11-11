import os
import asyncio
import threading
import time
import json
import base64
from flask import Flask, render_template, request
from flask_socketio import SocketIO, emit
import requests
from dotenv import load_dotenv
from transcribe_handler import TranscribeHandler

load_dotenv()

app = Flask(__name__)
app.config['SECRET_KEY'] = 'your-secret-key'
socketio = SocketIO(app, cors_allowed_origins="*")

# Dify API 설정
DIFY_API_URL = os.getenv('DIFY_API_URL')
DIFY_API_KEY = os.getenv('DIFY_API_KEY')

# AWS Transcribe 핸들러
transcribe_handler = TranscribeHandler()

class VoiceChatSession:
    def __init__(self):
        self.current_transcript = ""
        self.silence_timer = None
        self.is_recording = False
        self.conversation_id = None  # Dify 대화 맥락 유지용
        self.timer_lock = threading.Lock()  # 타이머 경합 방지
        self.is_processing_dify = False  # Dify API 처리 중인지 플래그
        self.api_key = None
        
    def start_silence_timer(self, callback):
        with self.timer_lock:
            if self.silence_timer:
                self.silence_timer.cancel()
            # 6초 후 백업 타이머 실행 (긴 발화 지원)
            self.silence_timer = threading.Timer(6.0, callback)
            self.silence_timer.start()
            
    def cancel_silence_timer(self):
        with self.timer_lock:
            if self.silence_timer:
                self.silence_timer.cancel()
                self.silence_timer = None
            
    
    def reset_transcript(self):
        self.current_transcript = ""
    
    def reset_conversation(self):
        """대화 맥락 초기화"""
        self.conversation_id = None
        self.reset_transcript()

# 세션 저장소
sessions = {}

@app.route('/')
def index():
    return render_template('index.html')

@socketio.on('select_app')
def handle_select_app(data):
    session_id = request.sid
    app_code = data.get('appCode')

    # 세션 초기화 (이전 내용 제거)
    session = VoiceChatSession()

    if app_code == 'app1':
        session.api_key = os.getenv('DIFY_API_KEY_APP1')
    elif app_code == 'app2':
        session.api_key = os.getenv('DIFY_API_KEY_APP2')
    else:
        emit('error', {'message': '유효하지 않은 앱입니다.'}, room=session_id)
        return

    # 새 세션 저장
    sessions[session_id] = session

    # suggestion 불러오기
    try:
        headers = {'Authorization': f'Bearer {session.api_key}'}
        param_res = requests.get(f"{DIFY_API_URL}/parameters", headers=headers, timeout=10)

        if param_res.status_code == 200:
            param_json = param_res.json()
            suggestions = param_json.get("suggested_questions", [])
            emit('suggestions', suggestions, room=session_id)
        else:
            print(f"[WARN] /parameters 호출 실패: {param_res.status_code} - {param_res.text}")
    except Exception as e:
        print(f"[ERROR] /parameters 조회 오류: {e}")

    # 클라이언트에게 상태 및 초기화 이벤트 전송
    emit('chat_cleared', room=session_id)
    emit('status', {
        'message': f'{app_code} 앱 선택 완료',
        'type': 'app_selected'
    }, room=session_id)

@socketio.on('suggestion_clicked')
def handle_suggestion_clicked(data):
    session_id = request.sid
    text = data.get('text')
    print(f"[추천 질문 클릭] {text}")
    send_to_dify(text, session_id)

@socketio.on('connect')
def handle_connect():
    session_id = request.sid
    sessions[session_id] = VoiceChatSession()
    emit('status', {'message': '연결됨', 'type': 'connected'})
    print(f'클라이언트 연결됨: {session_id}')

@socketio.on('disconnect')
def handle_disconnect():
    session_id = request.sid
    if session_id in sessions:
        sessions[session_id].cancel_silence_timer()
        del sessions[session_id]
    print(f'클라이언트 연결 해제됨: {session_id}')

@socketio.on('start_recording')
def handle_start_recording():
    session_id = request.sid
    print(f"녹음 시작 요청: session_id={session_id}")
    
    if session_id in sessions:
        session = sessions[session_id]
        session.is_recording = True
        print(f"세션 {session_id} 녹음 상태 설정 완료")
        
        # 음성 인식 서비스 스트리밍 세션 시작 시도
        def transcribe_callback(transcript):
            # 빈 문자열이나 공백만 있는 경우 비발화로 처리
            has_meaningful_transcript = transcript and transcript.strip() and len(transcript.strip()) > 0
            
            if has_meaningful_transcript:
                session.current_transcript += transcript + " "
                socketio.emit('transcript_update', {'transcript': session.current_transcript}, room=session_id)
                print(f"의미있는 전사: '{transcript.strip()}'")
                
                # 백업 타이머 설정 - session_id를 포함한 콜백
                def backup_callback():
                    if session.current_transcript.strip() and not session.is_processing_dify:
                        print(f"서버 백업 타이머 실행 - Dify 전송: '{session.current_transcript.strip()}'")
                        socketio.start_background_task(handle_silence_detected, session_id)
                
                session.cancel_silence_timer()
                session.start_silence_timer(backup_callback)
                print(f"발화 감지 - 서버 백업 타이머 시작")
            else:
                print(f"빈 전사 결과 무시: '{transcript if transcript else 'None'}'")
            
            # 기존 로직 제거 (백업 타이머로 대체)
        
        try:
            success = transcribe_handler.start_streaming_session(transcribe_callback)
            if success:
                emit('status', {'message': '음성 인식 중...', 'type': 'recording'})
            else:
                emit('status', {'message': '시뮬레이션 모드...', 'type': 'recording'})
        except ConnectionError as e:
            print(f"음성 인식 서비스 연결 오류: {e}")
            emit('error', {'message': '음성 인식 서비스 연결에 실패했습니다.'})
        except ValueError as e:
            print(f"음성 인식 서비스 설정 오류: {e}")
            emit('error', {'message': '음성 인식 설정이 올바르지 않습니다.'})
        except Exception as e:
            print(f"음성 인식 서비스 예상치 못한 오류: {e}")
            emit('status', {'message': '시뮬레이션 모드...', 'type': 'recording'})
            session.is_recording = True

@socketio.on('stop_recording')
def handle_stop_recording():
    session_id = request.sid
    if session_id in sessions:
        session = sessions[session_id]
        session.is_recording = False
        session.cancel_silence_timer()
        
        try:
            # 음성 인식 서비스 스트리밍 중지
            transcribe_handler.stop_streaming()
            emit('status', {'message': '대기 중...', 'type': 'waiting'})
            
            # 현재 전사 텍스트가 있으면 LLM에 전송
            if session.current_transcript.strip():
                send_to_dify(session.current_transcript, session_id)
        except Exception as e:
            print(f"녹음 중지 중 오류: {e}")
            emit('error', {'message': '녹음 중지 중 오류가 발생했습니다.'})

@socketio.on('audio_chunk')
def handle_audio_chunk(data):
    """실시간 오디오 청크 처리"""
    session_id = request.sid
    print(f"오디오 청크 수신: session_id={session_id}")
    
    if session_id not in sessions:
        print(f"세션 {session_id}을 찾을 수 없음")
        return
        
    session = sessions[session_id]
    if not session.is_recording:
        print(f"세션 {session_id}이 녹음 중이 아님")
        return
    
    print(f"오디오 청크 처리 시작: {len(data) if data else 0} 키 포함")
    
    try:
        # 오디오 데이터 직접 처리
        audio_base64 = data['audio']
        
        def transcribe_callback(result):
            # 빈 문자열이나 공백만 있는 경우 비발화로 처리
            has_meaningful_transcript = result and result.strip() and len(result.strip()) > 0
            
            if has_meaningful_transcript:
                session.current_transcript += result + " "
                socketio.emit('transcript_update', {'transcript': session.current_transcript}, room=session_id)
                print(f"의미있는 전사: '{result.strip()}'")
                
                # 백업 타이머 설정 - session_id를 포함한 콜백
                def backup_callback():
                    if session.current_transcript.strip() and not session.is_processing_dify:
                        print(f"서버 백업 타이머 실행 - Dify 전송: '{session.current_transcript.strip()}'")
                        handle_silence_detected(session_id)
                
                session.cancel_silence_timer()
                session.start_silence_timer(backup_callback)
                print(f"발화 감지 - 서버 백업 타이머 시작")
            else:
                print(f"빈 전사 결과 무시: '{result if result else 'None'}'")
            
            # 기존 로직 제거 (백업 타이머로 대체)
        
        # 음성 인식 서비스 처리
        audio_format = data.get('format', 'pcm')
        sample_rate = data.get('sampleRate', 16000)
        print(f"오디오 처리: 형식={audio_format}, 샘플레이트={sample_rate}, 데이터크기={len(audio_base64)}")
        
        transcribe_handler.process_audio_chunk(audio_base64, transcribe_callback, audio_format, sample_rate)
            
    except ValueError as e:
        print(f"오디오 데이터 형식 오류: {e}")
        emit('error', {'message': '오디오 데이터 형식이 올바르지 않습니다.'})
    except ConnectionError as e:
        print(f"음성 인식 서비스 연결 오류: {e}")
        emit('error', {'message': '음성 인식 서비스 연결에 실패했습니다.'})
    except Exception as e:
        print(f"오디오 처리 예상치 못한 오류: {e}")
        emit('error', {'message': '음성 처리 중 오류가 발생했습니다.'})



def handle_silence_detected(session_id):
    """실제 침묵 감지 시 처리 (발화 종료)"""
    if session_id not in sessions:
        return
        
    session = sessions[session_id]
    if session.current_transcript.strip():
        print(f"발화 종료 감지 - Dify로 전송: '{session.current_transcript.strip()}'")
        socketio.emit('audio_user_message', {
            'message': session.current_transcript.strip()
        }, room=session_id)

        send_to_dify(session.current_transcript, session_id)
    else:
        print("발화 종료되었지만 전사된 텍스트가 없습니다.")

def send_to_dify(text, session_id, extra_inputs=None):
    """Dify API로 텍스트 전송"""
    session = sessions.get(session_id)
    if not session:
        print(f"세션 {session_id}을 찾을 수 없습니다.")
        return

    if session.is_processing_dify:
        print(f"Dify API 이미 처리 중 - 중복 호출 방지: '{text}'")
        return

    try:
        session.is_processing_dify = True
        print(f"Dify API 호출 시작: '{text}'")

        headers = {
            'Authorization': f'Bearer {session.api_key}',
            'Content-Type': 'application/json'
        }

        from datetime import datetime
        today = datetime.now().strftime('%Y년 %m월 %d일')

        inputs = {
            'today': today
        }

        if extra_inputs:
            inputs.update(extra_inputs)

        payload = {
            'inputs': inputs,
            'query': text,
            'response_mode': 'streaming',
            'conversation_id': session.conversation_id or '',
            'user': session_id
        }

        print(f"[Dify 요청] {payload}")

        response = requests.post(
            f"{DIFY_API_URL}/chat-messages",
            headers=headers,
            json=payload,
            timeout=30,
            stream=True
        )
        print("[Dify 응답 상태코드]", response.status_code)

        full_response = ''
        new_conversation_id = None

        for line in response.iter_lines(decode_unicode=True):
            if line and line.startswith('data: '):
                try:
                    parsed = json.loads(line.removeprefix('data: '))
                    chunk = parsed.get('answer', '')

                    if chunk:
                        socketio.emit('llm_streaming_chunk', {'chunk': chunk}, room=session_id)
                        full_response += chunk

                    if not session.conversation_id and 'conversation_id' in parsed:
                        new_conversation_id = parsed['conversation_id']
                except Exception as e:
                    print(f"[스트리밍 파싱 오류] {e}")

        socketio.emit('llm_response', {
            'user_message': text,
            'ai_response': full_response or "응답이 생성되지 않았습니다.",
            'is_diary_complete': extra_inputs.get('isEnd') == "True" if extra_inputs else False
        }, room=session_id)

        if new_conversation_id:
            session.conversation_id = new_conversation_id

        session.reset_transcript()
        socketio.emit('transcript_clear', room=session_id)

    except requests.RequestException as e:
        print(f"[Dify API 요청 오류] {e}")
        socketio.emit('error', {'message': 'AI 응답 중 오류 발생'}, room=session_id)
    finally:
        session.is_processing_dify = False

def try_alternative_endpoint(text, session_id, headers):
    """대안 엔드포인트 시도"""
    from datetime import datetime
    today = datetime.now().strftime('%Y-%m-%d')
    
    # 세션 정보 가져오기
    session = sessions.get(session_id)
    if not session:
        print(f"세션 {session_id}을 찾을 수 없습니다.")
        return
    
    alternative_endpoints = [
        '/completion-messages',
        '/chat',
        '/conversations/messages'
    ]
    
    for endpoint in alternative_endpoints:
        try:
            api_url = f'{DIFY_API_URL}{endpoint}'
            print(f"대안 엔드포인트 시도: {api_url}")
            
            # conversation_id 사용
            conversation_id = session.conversation_id or ''
            
            payload = {
                'inputs': {
                    'today': today
                },
                'query': text,
                'response_mode': 'blocking',
                'conversation_id': conversation_id,
                'user': session_id
            }
            
            response = requests.post(api_url, headers=headers, json=payload, timeout=30)
            print(f"대안 엔드포인트 응답: {response.status_code}")
            
            if response.status_code == 200:
                result = response.json()
                ai_response = result.get('answer', result.get('text', '응답을 생성할 수 없습니다.'))
                
                # conversation_id 저장 (대화 맥락 유지)
                new_conversation_id = result.get('conversation_id')
                if new_conversation_id:
                    session.conversation_id = new_conversation_id
                    print(f"대화 ID 저장 (대안 엔드포인트): {new_conversation_id}")
                
                socketio.emit('llm_response', {
                    'user_message': text,
                    'ai_response': ai_response
                }, room=session_id)
                
                sessions[session_id].reset_transcript()
                socketio.emit('transcript_clear', room=session_id)
                return
                
        except Exception as e:
            print(f"대안 엔드포인트 {endpoint} 오류: {e}")
            continue
    
    # 모든 엔드포인트 실패
    socketio.emit('error', {
        'message': 'Dify API 연결에 실패했습니다.'
    }, room=session_id)

@socketio.on('text_input')
def handle_text_input(data):
    session_id = request.sid
    text = data.get('text', '').strip()

    if text:
        send_to_dify(text, session_id)

@socketio.on('silence_detected')
def handle_client_silence():
    """클라이언트에서 감지한 침묵 처리"""
    session_id = request.sid
    print(f"클라이언트 침묵 감지 이벤트 수신: session_id={session_id}")
    
    if session_id in sessions:
        session = sessions[session_id]
        if session.current_transcript.strip():
            print(f"클라이언트 침묵 감지 - Dify로 전송: '{session.current_transcript.strip()}'")
            send_to_dify(session.current_transcript, session_id)
        else:
            print("클라이언트 침묵 감지되었지만 전사된 텍스트가 없습니다.")
            # 빈 전사 결과일 때도 클라이언트 상태 복원
            socketio.emit('empty_transcript', room=session_id)
    else:
        print(f"세션 {session_id}을 찾을 수 없음")

@socketio.on('end_conversation')
def handle_end_conversation():
    session_id = request.sid
    session = sessions.get(session_id)

    if not session or not session.api_key or not session.conversation_id:
        emit('error', {'message': '대화 맥락 정보가 없습니다.'}, room=session_id)
        return

    try:
        # 대화 이력 조회
        headers = {
            'Authorization': f'Bearer {session.api_key}',
        }
        url = f"{DIFY_API_URL}/messages?user={session_id}&conversation_id={session.conversation_id}"
        res = requests.get(url, headers=headers, timeout=10)

        if res.status_code != 200:
            emit('error', {'message': '대화 이력 조회 실패'}, room=session_id)
            return

        data = res.json().get('data', [])
        if not data:
            emit('error', {'message': '대화 이력이 없습니다.'}, room=session_id)
            return

        # 최근 대화 요약
        summary = ""
        for m in data[-10:]:
            user_msg = m.get('query') or m.get('inputs', {}).get('text')
            ai_msg = m.get('answer')
            if user_msg:
                summary += f"사용자: {user_msg.strip()}\n"
            if ai_msg:
                summary += f"AI: {ai_msg.strip()}\n"

        # Dify로 전송 (query에 대화 요약, isEnd: true)
        send_to_dify(
            text=summary,
            session_id=session_id,
            extra_inputs={"isEnd": "True"}
        )

    except Exception as e:
        print(f"[ERROR] 종료 처리 중 오류: {e}")
        emit('error', {'message': '일기 생성 중 오류가 발생했습니다.'}, room=session_id)

@socketio.on('clear_chat')
def handle_clear_chat():
    """채팅 초기화"""
    session_id = request.sid
    if session_id in sessions:
        session = sessions[session_id]
        session.reset_conversation()  # 대화 맥락도 함께 초기화
        session.cancel_silence_timer()
        emit('chat_cleared')

if __name__ == '__main__':
    socketio.run(app, debug=True, host='0.0.0.0', port=5555, allow_unsafe_werkzeug=True)