#!/usr/bin/env python3
"""음성 인식 테스트 스크립트"""

import speech_recognition as sr
import tempfile
import os

def test_speech_recognition():
    """Google Speech Recognition 테스트"""
    print("Google Speech Recognition 테스트 시작...")
    
    recognizer = sr.Recognizer()
    
    # 한국어 장문 인식에 최적화된 설정
    recognizer.energy_threshold = 200
    recognizer.dynamic_energy_threshold = True
    recognizer.pause_threshold = 2.0
    recognizer.phrase_threshold = 0.05
    recognizer.non_speaking_duration = 1.2
    
    print("마이크를 사용한 음성 인식 테스트...")
    
    try:
        with sr.Microphone() as source:
            print("배경 소음 조정 중...")
            recognizer.adjust_for_ambient_noise(source, duration=1)
            print("말씀해주세요 (5초 대기)...")
            
            # 5초간 오디오 녹음
            audio = recognizer.listen(source, timeout=5, phrase_time_limit=5)
            print("오디오 녹음 완료, 인식 중...")
            
            # Google 음성 인식
            text = recognizer.recognize_google(audio, language='ko-KR')
            print(f"인식 결과: '{text}'")
            return True
            
    except sr.WaitTimeoutError:
        print("타임아웃: 음성이 감지되지 않았습니다.")
        return False
    except sr.UnknownValueError:
        print("음성을 인식할 수 없습니다.")
        return False
    except sr.RequestError as e:
        print(f"Google Speech Recognition 서비스 오류: {e}")
        return False
    except Exception as e:
        print(f"예상치 못한 오류: {e}")
        return False

if __name__ == "__main__":
    test_speech_recognition()