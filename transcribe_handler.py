from concurrent.futures import ThreadPoolExecutor
import base64
from pydub import AudioSegment
import tempfile
import os
import speech_recognition as sr

class TranscribeHandler:
    def __init__(self, aws_region=None, aws_access_key_id=None, aws_secret_access_key=None):
        # AWS 파라미터는 호환성을 위해 유지하지만 사용하지 않음
        self.executor = ThreadPoolExecutor(max_workers=4)
        self.current_callback = None
        
    def start_streaming_session(self, callback):
        """Google Speech Recognition 초기화"""
        print("Google Speech Recognition 초기화")
        self.current_callback = callback
        self.recognizer = sr.Recognizer()
        
        # 한국어 실시간 인식에 최적화된 설정
        self.recognizer.energy_threshold = 150  # 민감도 조정
        self.recognizer.dynamic_energy_threshold = True  # 동적 임계값으로 환경 적응
        self.recognizer.pause_threshold = 0.8  # 0.8초로 단축 (빠른 응답)
        self.recognizer.phrase_threshold = 0.02  # 더 빠른 시작
        self.recognizer.non_speaking_duration = 0.5  # 비발화 구간 감지 시간 단축
        
        print("Google Speech Recognition 준비 완료 (한국어 최적화)")
        return True
        
    def process_audio_chunk(self, audio_data, callback, audio_format=None, sample_rate=None):
        """Google Speech Recognition으로 오디오 청크 처리"""
        def process():
            try:
                # Base64 디코딩
                audio_bytes = base64.b64decode(audio_data)
                print(f"디코딩된 오디오 크기: {len(audio_bytes)} bytes, 형식: {audio_format}")
                
                # 오디오 헤더 검사 (음성 인식을 위한 최소 크기 - 1초 분량)
                if len(audio_bytes) < 32000:  # 약 1초 분량 (16000 * 1 * 2)
                    print(f"오디오 데이터가 너무 작음: {len(audio_bytes)} bytes (최소 32000 bytes 필요)")
                    return
                
                # PCM 데이터 처리
                if audio_format == 'pcm':
                    pcm_data = audio_bytes  # 이미 PCM 형식
                    print(f"PCM 데이터 직접 사용: {len(pcm_data)} bytes")
                else:
                    # WebM을 PCM으로 변환
                    pcm_data = self._convert_to_pcm(audio_bytes, audio_format)
                
                # Google Speech Recognition 사용
                if hasattr(self, 'recognizer') and self.recognizer and pcm_data:
                    print(f"Google Speech Recognition으로 오디오 전사: {len(pcm_data)} bytes")
                    transcript = self._transcribe_with_google(pcm_data)
                    print(f"전사 결과: '{transcript}'")
                    if transcript:
                        callback(transcript)
                    else:
                        print("전사 결과가 비어있음")
                
            except sr.UnknownValueError:
                print("음성을 인식할 수 없음 (소음 또는 비발화)")
            except sr.RequestError as e:
                print(f"Google Speech Recognition 서비스 오류: {e}")
            except Exception as e:
                print(f"오디오 처리 오류: {e}")
        
        self.executor.submit(process)
    
    def _transcribe_with_google(self, pcm_data):
        """Google Speech Recognition을 사용한 음성 인식"""
        try:
            print(f"음성 인식 시작: PCM 데이터 크기 {len(pcm_data)} bytes")
            
            # PCM 데이터를 일시적으로 WAV 파일로 저장
            with tempfile.NamedTemporaryFile(suffix='.wav', delete=False) as temp_file:
                # WAV 헤더 추가
                wav_data = self._add_wav_header(pcm_data)
                temp_file.write(wav_data)
                temp_file_path = temp_file.name
            
            print(f"WAV 파일 생성: {temp_file_path}, 크기: {len(wav_data)} bytes")
            
            # 음성 인식 수행
            with sr.AudioFile(temp_file_path) as source:
                # 배경 소음 조정 (실시간 처리를 위해 단축)
                self.recognizer.adjust_for_ambient_noise(source, duration=0.1)
                print("배경 소음 조정 완료")
                
                # 오디오 데이터 읽기
                audio = self.recognizer.record(source)
                print(f"오디오 데이터 로드 완료")
            
            # Google 음성 인식 API 사용 (한국어)
            print("Google Speech Recognition 호출...")
            try:
                results = self.recognizer.recognize_google(
                    audio, 
                    language='ko-KR',
                    show_all=True  # 모든 결과 받아오기 (실시간성 향상)
                )
                print(f"Google API 응답: {results}")
            except Exception as api_error:
                print(f"Google API 호출 오류: {api_error}")
                # 기본 인식 시도
                results = self.recognizer.recognize_google(audio, language='ko-KR')
                print(f"기본 인식 결과: {results}")
            
            # 가장 신뢰도 높은 결과 선택
            if results:
                if isinstance(results, dict) and 'alternative' in results:
                    text = results['alternative'][0]['transcript']
                elif isinstance(results, str):
                    text = results
                else:
                    text = str(results) if results else ""
            else:
                text = ""
            
            # 빈 문자열이거나 의미없는 결과는 빈 문자열로 반환
            if not text or not text.strip() or len(text.strip()) < 1:
                print(f"음성 인식 결과 없음 또는 빈 문자열: '{text}'")
                os.unlink(temp_file_path)
                return ""
            
            print(f"음성 인식 성공: '{text.strip()}'")
            
            # 임시 파일 삭제
            os.unlink(temp_file_path)
            
            return text.strip()
            
        except sr.UnknownValueError:
            print("음성을 인식할 수 없습니다 (소음이거나 말하지 않음)")
            return ""
        except sr.RequestError as e:
            print(f"Google Speech Recognition 서비스 오류: {e}")
            return ""
        except Exception as e:
            print(f"음성 인식 처리 오류: {e}")
            return ""
        finally:
            # 파일이 남아있으면 삭제
            try:
                if 'temp_file_path' in locals():
                    os.unlink(temp_file_path)
            except:
                pass
    
    def _add_wav_header(self, pcm_data):
        """PCM 데이터에 WAV 헤더 추가"""
        import struct
        
        # WAV 헤더 생성
        sample_rate = 16000
        channels = 1
        bits_per_sample = 16
        
        # 헤더 정보
        data_length = len(pcm_data)
        file_length = data_length + 36
        
        # WAV 헤더 구성
        header = struct.pack('<4sI4s4sIHHIIHH4sI',
                           b'RIFF', file_length, b'WAVE',
                           b'fmt ', 16, 1, channels, sample_rate,
                           sample_rate * channels * bits_per_sample // 8,
                           channels * bits_per_sample // 8, bits_per_sample,
                           b'data', data_length)
        
        return header + pcm_data
    
    
    def _convert_to_pcm(self, audio_bytes, mime_type=None):
        """WebM 오디오를 PCM으로 변환"""
        try:
            # 바이너리 데이터가 비어있는지 확인
            if not audio_bytes or len(audio_bytes) < 1000:  # 최소 크기 늘림
                print(f"오디오 데이터가 너무 작음: {len(audio_bytes) if audio_bytes else 0} bytes")
                return None
            
            print(f"오디오 변환 시도: {len(audio_bytes)} bytes, MIME: {mime_type}")
            
            # 임시 파일로 저장해서 변환
            with tempfile.NamedTemporaryFile(suffix='.webm', delete=False) as temp_file:
                temp_file.write(audio_bytes)
                temp_file_path = temp_file.name
            
            try:
                # pydub으로 변환 시도
                audio = AudioSegment.from_file(temp_file_path, format="webm")
                print(f"WebM 로드 성공: 길이 {len(audio)}ms")
                
                # PCM 16-bit, 16kHz, 모노로 변환
                audio = audio.set_frame_rate(16000).set_channels(1).set_sample_width(2)
                
                # 임시 파일 삭제
                os.unlink(temp_file_path)
                
                print(f"오디오 변환 완료: {len(audio.raw_data)} bytes")
                return audio.raw_data
                
            except Exception as webm_error:
                print(f"WebM 변환 실패: {webm_error}")
                
                # 다른 형식으로 시도
                formats_to_try = ["ogg", "wav", "mp3", "mp4"]
                
                for fmt in formats_to_try:
                    try:
                        audio = AudioSegment.from_file(temp_file_path, format=fmt)
                        print(f"{fmt} 로드 성공")
                        
                        # PCM 16-bit, 16kHz, 모노로 변환
                        audio = audio.set_frame_rate(16000).set_channels(1).set_sample_width(2)
                        
                        # 임시 파일 삭제
                        os.unlink(temp_file_path)
                        
                        print(f"오디오 변환 완료: {len(audio.raw_data)} bytes")
                        return audio.raw_data
                        
                    except Exception as format_error:
                        print(f"{fmt} 형식 로드 실패: {format_error}")
                        continue
                
                # 임시 파일 삭제
                os.unlink(temp_file_path)
                print("모든 오디오 형식 로드 실패")
                return None
            
        except ImportError as e:
            print(f"pydub 라이브러리 오류: {e}")
            return None
        except Exception as e:
            print(f"오디오 변환 오류: {e}")
            return None
    
    
    
    
    def stop_streaming(self):
        """Google Speech Recognition 중지"""
        if hasattr(self, 'recognizer'):
            self.recognizer = None
            print("Google Speech Recognition 중지")