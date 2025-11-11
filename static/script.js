class VoiceChatApp {
    constructor() {
        this.socket = io();
        this.mediaRecorder = null;
        this.audioStream = null;
        this.isRecording = false;
        this.audioChunks = [];
        this.selectedApp = null;
        this.isDifyProcessing = false;
        this.partialBuffer = ''; // 스트리밍 응답 누적 버퍼
        this.streamedBubble = null;

        this.initializeElements();
        this.setupEventListeners();
        this.setupSocketListeners();
    }

    initializeElements() {
        this.micButton = document.getElementById('micButton');
        console.log("micButton:", this.micButton); 
        this.textInput = document.getElementById('textInput');
        this.sendButton = document.getElementById('sendButton');
        this.clearButton = document.getElementById('clearButton');
        this.chatMessages = document.getElementById('chatMessages');
        this.transcriptText = document.getElementById('transcriptText');
        this.status = document.getElementById('status');
        this.micText = this.micButton.querySelector('.mic-text');
        this.micStatus = document.getElementById('micStatus');
        this.chatSection = document.getElementById('chatSection');
        this.appSelect = document.getElementById('appSelect');
        this.appSelectButton = document.getElementById('appSelectButton');
        this.endConversationButton = document.getElementById('endConversationButton');
    }

    setupEventListeners() {
        this.micButton.addEventListener('click', () => {
            this.isRecording ? this.stopRecording() : this.startRecording();
        });

        this.sendButton.addEventListener('click', () => {
            this.sendTextMessage();
        });

        this.clearButton.addEventListener('click', () => this.clearChat());
        this.appSelectButton.addEventListener('click', () => this.selectApp());

        this.socket.on('suggestions', (s) => this.renderSuggestions(s));

        this.endConversationButton.addEventListener('click', () => {
            this.socket.emit('end_conversation');
        });
    }

    selectApp() {
        const selected = this.appSelect.value;
        if (!selected) return alert("앱을 선택해주세요.");
        this.selectedApp = selected;
        this.socket.emit('select_app', { appCode: selected });
        this.updateStatus(`${selected} 앱 선택됨`, 'app_selected');
        this.chatSection.style.display = 'block';
        this.sendButton.disabled = false;

        if (selected === 'app1') {
            this.endConversationButton.style.display = 'inline-block';
            this.endConversationButton.disabled = false;
            this.sendButton.disabled = false;
        } else {
            this.endConversationButton.style.display = 'none';
        }
    }

    sendTextMessage() {
        const text = this.textInput.value.trim();
        if (!text) return;

        this.addMessage(text, 'user');
        this.socket.emit('text_input', { text });
        this.textInput.value = '';
    }

    setupSocketListeners() {
        this.socket.on('connect', () => console.log('서버 연결됨'));
        this.socket.on('connect_error', (err) => console.error('연결 오류:', err));
        this.socket.on('disconnect', () => this.updateStatus('연결 끊어짐', 'disconnected'));

        this.socket.on('status', (data) => this.updateStatus(data.message, data.type));
        this.socket.on('transcript_update', (d) => {
            this.updateTranscript(d.transcript);
        });

        this.socket.on('llm_streaming_chunk', ({ chunk }) => {
            if (!this.streamedBubble) {
                const div = document.createElement('div');
                div.className = 'message ai';
                this.streamedBubble = document.createElement('div');
                this.streamedBubble.className = 'message-bubble';
                div.appendChild(this.streamedBubble);
                this.chatMessages.appendChild(div);
                this.chatMessages.scrollTop = this.chatMessages.scrollHeight;
            }
        
            // 한 글자씩 append
            for (let ch of chunk) {
                this.streamedBubble.textContent += ch;
            }
        
            // 스크롤 계속 따라가도록
            this.chatMessages.scrollTop = this.chatMessages.scrollHeight;
        });

        this.socket.on('audio_user_message', (data) => {
            const userText = data.message;
            if (userText) {
                this.addMessage(userText, 'user');  // 사용자 메시지로 화면에 표시
            }
        });

        this.socket.on('llm_response', ({ user_message, ai_response, is_diary_complete }) => {
            this.isDifyProcessing = false;
            this.streamedBubble = null;

            this.animateTextToBubble(user_message, () => {
                this.addMessage(this.partialBuffer);
                this.partialBuffer = '';
            });

            if (is_diary_complete) {
                this.addMessage("오늘 하루도 고생 많았어! ☀️ 내일도 행복하자!", 'ai');
                this.sendButton.disabled = true;
                this.endConversationButton.disabled = true;
            }

            this.updateMicStatus(this.isRecording ? 'listening' : 'idle');
        });

        this.socket.on('transcript_clear', () => this.clearTranscript());
        this.socket.on('chat_cleared', () => {
            this.resetChat();
            this.clearTranscript();
        });
        this.socket.on('error', (d) => this.showError(d.message));
        this.socket.on('empty_transcript', () => {
            this.isDifyProcessing = false;
            this.updateMicStatus(this.isRecording ? 'listening' : 'idle');
        });
    }

    addMessage(content, type) {
        const div = document.createElement('div');
        div.className = `message ${type}`;
        const bubble = document.createElement('div');
        bubble.className = 'message-bubble';
        bubble.textContent = content;
        div.appendChild(bubble);

        const welcome = this.chatMessages.querySelector('.welcome-message');
        if (welcome) welcome.remove();

        this.chatMessages.appendChild(div);
        this.chatMessages.scrollTop = this.chatMessages.scrollHeight;
    }

    animateTextToBubble(text, callback) {
        this.clearTranscript();
        const bubble = document.createElement('div');
        bubble.className = 'bubble-animation';
        bubble.textContent = text;

        const transcript = document.getElementById('currentTranscript');
        const tRect = transcript.getBoundingClientRect();
        const cRect = document.querySelector('.container').getBoundingClientRect();

        bubble.style.left = `${tRect.left - cRect.left + 20}px`;
        bubble.style.top = `${tRect.top - cRect.top + 50}px`;
        document.querySelector('.container').appendChild(bubble);

        setTimeout(() => bubble.classList.add('floating'), 100);
        setTimeout(() => {
            bubble.remove();
            callback && callback();
        }, 1300);
    }

    updateTranscript(text) {
        this.transcriptText.textContent = text;
    }

    clearTranscript() {
        this.transcriptText.textContent = '';
    }

    updateStatus(msg, type) {
        this.status.textContent = msg;
        this.status.className = `status ${type}`;
    }

    updateMicStatus(state) {
        const statusMap = {
            idle: '',
            listening: '🔴 인식 중',
            processing: '⏳ AI 응답 중'
        };
        this.micStatus.textContent = statusMap[state] || '';
        this.micStatus.className = `mic-status ${state}`;
    }

    resetChat() {
        this.chatMessages.innerHTML = `
            <div class="welcome-message">
                <p>마이크 버튼을 클릭하고 말씀해주세요!</p>
            </div>
        `;
    }

    clearChat() {
        this.socket.emit('clear_chat');
    }

    showError(msg) {
        const div = document.createElement('div');
        div.className = 'message error';
        div.innerHTML = `
            <div class="message-bubble" style="background: #f8d7da; color: #721c24; border: 1px solid #f5c6cb;">
                오류: ${msg}
            </div>`;
        this.chatMessages.appendChild(div);
        this.chatMessages.scrollTop = this.chatMessages.scrollHeight;
    }

    renderSuggestions(suggestions) {
        const container = document.getElementById('suggested-buttons');
        container.innerHTML = '';
        if (!suggestions?.length) return;

        suggestions.forEach((text) => {
            const btn = document.createElement('button');
            btn.textContent = text;
            btn.onclick = () => {
                container.innerHTML = '';
                this.socket.emit('suggestion_clicked', { text });
                this.addMessage(text, 'user');
            };
            container.appendChild(btn);
        });
    }

    async startRecording() {
        try {
            this.audioStream = await navigator.mediaDevices.getUserMedia({
                audio: {
                    sampleRate: 16000,
                    channelCount: 1,
                    echoCancellation: true,
                    noiseSuppression: true
                }
            });
            
            // Web Audio API를 사용하여 PCM 데이터 직접 추출
            this.audioContext = new (window.AudioContext || window.webkitAudioContext)({
                sampleRate: 16000
            });
            
            this.source = this.audioContext.createMediaStreamSource(this.audioStream);
            this.processor = this.audioContext.createScriptProcessor(4096, 1, 1);
            
            // 오디오 버퍼 및 볼륨 감지용 변수
            this.audioBuffer = [];
            this.lastSendTime = Date.now();
            this.volumeThreshold = 0.008; // 발화 감지 임계값 (더 민감하게)
            this.silenceCount = 0; // 연속 무음 카운트
            this.maxSilenceCount = 20; // 2초 정도 (4096 샘플씩 처리하므로 약 0.1초당 1회)
            this.hasSentAudio = false; // 오디오 전송 여부 추적
            
            this.processor.onaudioprocess = (event) => {
                if (this.isRecording) {
                    const inputBuffer = event.inputBuffer;
                    const inputData = inputBuffer.getChannelData(0);
                    
                    // 볼륨 레벨 계산 (RMS)
                    let sum = 0;
                    for (let i = 0; i < inputData.length; i++) {
                        sum += inputData[i] * inputData[i];
                    }
                    const rms = Math.sqrt(sum / inputData.length);
                    
                    // 발화/비발화 판단
                    const isSpeaking = rms > this.volumeThreshold;
                    
                    if (isSpeaking) {
                        this.silenceCount = 0; // 발화 감지시 무음 카운트 초기화
                        
                        // Float32Array를 Int16Array로 변환 (PCM)
                        const pcmData = new Int16Array(inputData.length);
                        for (let i = 0; i < inputData.length; i++) {
                            pcmData[i] = Math.max(-32768, Math.min(32767, inputData[i] * 32768));
                        }
                        
                        // 버퍼에 추가
                        this.audioBuffer.push(pcmData);
                        this.hasSentAudio = true; // 오디오 전송 플래그 설정
                        
                        console.log(`발화 감지: RMS=${rms.toFixed(4)}, 임계값=${this.volumeThreshold}`);
                    } else {
                        this.silenceCount++;
                        console.log(`무음 감지: RMS=${rms.toFixed(4)}, 무음카운트=${this.silenceCount}/${this.maxSilenceCount}`);
                        
                        // 2초간 연속 무음이고 이전에 오디오를 전송했다면 Dify로 전송
                        if (this.silenceCount >= this.maxSilenceCount && this.hasSentAudio && !this.isDifyProcessing) {
                            console.log('2초 무음 감지 - Dify로 전송');
                            
                            // 남은 버퍼가 있으면 전송
                            if (this.audioBuffer.length > 0) {
                                this.sendAudioBuffer();
                            }
                            
                            // Dify 처리 시작
                            this.isDifyProcessing = true;
                            this.updateMicStatus('processing');
                            
                            // 침묵 감지 신호 전송
                            this.socket.emit('silence_detected');
                            
                            // 상태 초기화
                            this.silenceCount = 0;
                            this.hasSentAudio = false;
                        }
                    }
                    
                    // 정기적 전송 (발화 중이고 Dify 처리 중이 아닐 때) - 1초마다
                    const currentTime = Date.now();
                    if (isSpeaking && !this.isDifyProcessing && (currentTime - this.lastSendTime >= 1000 || this.audioBuffer.length >= 25)) {
                        this.sendAudioBuffer();
                        this.lastSendTime = currentTime;
                    }
                }
            };
            
            this.source.connect(this.processor);
            this.processor.connect(this.audioContext.destination);
            
            this.isRecording = true;
            this.updateRecordingUI(true);
            console.log('start_recording 이벤트 전송');
            this.socket.emit('start_recording');
            
        } catch (error) {
            console.error('마이크 접근 오류:', error);
            this.showError('마이크에 접근할 수 없습니다. 권한을 확인해주세요.');
        }
    }
    
    sendAudioBuffer() {
        if (this.audioBuffer.length === 0) return;
        
        // 모든 청크를 하나로 합치기
        const totalLength = this.audioBuffer.reduce((sum, chunk) => sum + chunk.length, 0);
        const combinedBuffer = new Int16Array(totalLength);
        
        let offset = 0;
        for (const chunk of this.audioBuffer) {
            combinedBuffer.set(chunk, offset);
            offset += chunk.length;
        }
        
        // 최소 크기 체크 (약 1초 분량)
        if (combinedBuffer.length < 16000) {
            console.log('오디오 버퍼가 너무 작음:', combinedBuffer.length, '샘플 (최소 16000 샘플 필요)');
            return;
        }
        
        // Base64로 인코딩하여 전송
        const base64Data = this.arrayBufferToBase64(combinedBuffer.buffer);
        const duration = (combinedBuffer.length / 16000).toFixed(2);
        console.log('오디오 데이터 전송:', combinedBuffer.length, '샘플 (' + duration + '초)');
        
        console.log('서버로 오디오 청크 전송:', {
            size: base64Data.length,
            samples: combinedBuffer.length,
            duration: duration + 's'
        });
        
        this.socket.emit('audio_chunk', {
            audio: base64Data,
            timestamp: Date.now(),
            format: 'pcm',
            sampleRate: 16000,
            channels: 1,
            bitDepth: 16,
            duration: combinedBuffer.length / 16000
        });
        
        // 버퍼 초기화
        this.audioBuffer = [];
    }

    // 볼륨 임계값 동적 조정 메서드
    adjustVolumeThreshold(increase = true) {
        if (increase) {
            this.volumeThreshold = Math.min(0.05, this.volumeThreshold * 1.5);
            console.log('볼륨 임계값 증가:', this.volumeThreshold);
        } else {
            this.volumeThreshold = Math.max(0.005, this.volumeThreshold * 0.7);
            console.log('볼륨 임계값 감소:', this.volumeThreshold);
        }
    }

    arrayBufferToBase64(buffer) {
        let binary = '';
        const bytes = new Uint8Array(buffer);
        const len = bytes.byteLength;
        for (let i = 0; i < len; i++) {
            binary += String.fromCharCode(bytes[i]);
        }
        return window.btoa(binary);
    }

    stopRecording() {
        this.isRecording = false;
        
        // 남은 버퍼 전송
        if (this.audioBuffer && this.audioBuffer.length > 0) {
            this.sendAudioBuffer();
        }
        
        if (this.processor) {
            this.processor.disconnect();
            this.processor = null;
        }
        
        if (this.source) {
            this.source.disconnect();
            this.source = null;
        }
        
        if (this.audioContext) {
            this.audioContext.close();
            this.audioContext = null;
        }
        
        if (this.audioStream) {
            this.audioStream.getTracks().forEach(track => track.stop());
        }
        
        this.updateRecordingUI(false);
        this.socket.emit('stop_recording');
    }
    
    
    updateRecordingUI(recording) {
        if (recording) {
            this.micButton.classList.add('recording');
            this.micText.textContent = '음성 중지';
            this.updateMicStatus('listening');
        } else {
            this.micButton.classList.remove('recording');
            this.micText.textContent = '음성 시작';
            this.updateMicStatus('idle');
        }
    }
}

document.addEventListener('DOMContentLoaded', () => {
    new VoiceChatApp();
});