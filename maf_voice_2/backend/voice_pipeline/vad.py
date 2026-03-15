from __future__ import annotations

"""
Voice Activity Detection для voice pipeline.

Интерфейс согласно for_voice_robot.md:
- is_speech(pcm_chunk) -> bool

Для MVP реализуем простой энергетический VAD.
Позже можно заменить на WebRTC VAD или более сложные алгоритмы.
"""

import os
import struct

from backend import config


class VoiceActivityDetector:
    def __init__(
        self,
        speech_threshold: float | None = None,     # Порог энергии для речи
        silence_threshold: float | None = None,    # Порог энергии для тишины  
        sample_rate: int = 48000,
    ) -> None:
        # Позволяем переопределять пороги через конфиг / .env
        if speech_threshold is None:
            # Делаем VAD менее чувствительным к шуму:
            # по умолчанию порог речи выше, тишины — тоже выше.
            speech_threshold = float(os.getenv("VAD_SPEECH_THRESHOLD", "0.008"))
        if silence_threshold is None:
            silence_threshold = float(os.getenv("VAD_SILENCE_THRESHOLD", "0.003"))

        self.speech_threshold = speech_threshold
        self.silence_threshold = silence_threshold
        self.sample_rate = sample_rate
        
        # Для гистерезиса (избежание переключений на границе)
        self.current_state = "silence"  # "speech" | "silence"
    
    def is_speech(self, pcm_chunk: bytes) -> bool:
        """
        Определить, содержит ли аудиочанк речь.
        
        Args:
            pcm_chunk: bytes с Float32 LE mono samples
            
        Returns:
            bool: True если речь, False если тишина
        """
        
        energy = self._calculate_rms_energy(pcm_chunk)
        
        # Используем гистерезис для стабильности
        if self.current_state == "silence":
            if energy > self.speech_threshold:
                self.current_state = "speech"
                return True
            return False
        else:  # current_state == "speech"
            if energy < self.silence_threshold:
                self.current_state = "silence"
                return False
            return True
    
    def _calculate_rms_energy(self, pcm_chunk: bytes) -> float:
        """
        Вычислить RMS энергию аудиочанка.
        """
        if len(pcm_chunk) < 4:
            return 0.0
        
        # Декодируем Float32 samples
        samples = []
        for i in range(0, len(pcm_chunk), 4):
            if i + 4 <= len(pcm_chunk):
                sample = struct.unpack("<f", pcm_chunk[i:i+4])[0]
                samples.append(sample)
        
        if not samples:
            return 0.0
        
        # RMS = sqrt(mean(x^2))
        sum_squares = sum(sample * sample for sample in samples)
        mean_square = sum_squares / len(samples)
        return mean_square ** 0.5
    
    def reset(self) -> None:
        """
        Сбросить состояние VAD (для новой сессии).
        """
        self.current_state = "silence"